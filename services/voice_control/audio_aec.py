"""Decoupled WebRTC AEC3 and Squeezelite VISEXPORT shared-memory reference client.

Runs full multi-channel WebRTC Acoustic Echo Cancellation (AEC3) in userspace
using Squeezelite's non-blocking POSIX shared memory PCM tap (`/squeezelite-<MAC>`)
so USB DAC bit-perfect ALSA playback is NEVER interrupted by mic timestamp skew.

Gracefully disables itself when `libpocobox_aec3.so` or Squeezelite `-v` shm is
not yet installed on the host.
"""

from __future__ import annotations

import array
import collections
import ctypes
import logging
import math
import os
import subprocess
import threading
import time

log = logging.getLogger("pocobox-voice.aec3")

AEC3_SAMPLE_RATE = 16000
AEC3_FRAME_MS = 10
AEC3_FRAME_SAMPLES = AEC3_SAMPLE_RATE * AEC3_FRAME_MS // 1000  # 160 samples
AEC3_MONO_FRAME_BYTES = AEC3_FRAME_SAMPLES * 2  # 320 bytes
AEC3_STEREO_FRAME_BYTES = AEC3_FRAME_SAMPLES * 4  # 640 bytes
VIS_MAX_READ_FRAMES = 8192

_DEFAULT_LIB_CANDIDATES = (
    "/usr/local/lib/libpocobox_aec3.so",
    "/usr/lib/libpocobox_aec3.so",
)


def _find_aec3_library(lib_path: str | None = None) -> ctypes.CDLL | None:
    candidates = [lib_path, os.environ.get("POCOBOX_AEC3_LIB"), *_DEFAULT_LIB_CANDIDATES]
    for path in candidates:
        if not path:
            continue
        try:
            return ctypes.CDLL(path)
        except OSError:
            continue
    return None


def _pcm_rms(pcm_bytes: bytes) -> float:
    n = len(pcm_bytes) // 2
    if n == 0:
        return 0.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes[: n * 2])
    mean_sq = sum(s * s for s in samples) / n
    return math.sqrt(mean_sq)


def resample_stereo_pcm(stereo_pcm: bytes, src_rate: int, dst_rate: int = AEC3_SAMPLE_RATE) -> bytes:
    """Resample interleaved stereo s16le PCM from arbitrary Squeezelite rate to dst_rate (16kHz)."""
    n_frames = len(stereo_pcm) // 4
    if n_frames == 0 or src_rate <= 0 or dst_rate <= 0:
        return b""
    if src_rate == dst_rate:
        return stereo_pcm[: n_frames * 4]

    out_frames = max(1, int(round(n_frames * dst_rate / float(src_rate))))
    try:
        import numpy as np  # type: ignore

        arr = np.frombuffer(stereo_pcm[: n_frames * 4], dtype=np.int16).reshape(n_frames, 2).astype(np.float32)

        # Light anti-alias pre-binning when downsampling >= 3x (48k/88.2k/96k/192k -> 16k)
        decim = int(src_rate // dst_rate)
        if decim >= 3 and n_frames >= decim:
            trimmed = (n_frames // decim) * decim
            arr = arr[:trimmed].reshape(trimmed // decim, decim, 2).mean(axis=1)
            eff_rate = src_rate / float(decim)
            if abs(eff_rate - dst_rate) < 1.0:
                return np.clip(np.rint(arr), -32768, 32767).astype(np.int16).tobytes()
            n_cur = arr.shape[0]
            out_frames = max(1, int(round(n_cur * dst_rate / eff_rate)))
        else:
            n_cur = n_frames

        if n_cur == 1:
            out = np.repeat(arr, out_frames, axis=0)
        else:
            step = float(src_rate) / float(dst_rate)
            dst_x = np.clip(np.arange(out_frames, dtype=np.float32) * step, 0.0, float(n_cur - 1))
            src_x = np.arange(n_cur, dtype=np.float32)
            left = np.interp(dst_x, src_x, arr[:, 0])
            right = np.interp(dst_x, src_x, arr[:, 1])
            out = np.stack((left, right), axis=1)
        return np.clip(np.rint(out), -32768, 32767).astype(np.int16).tobytes()
    except Exception:
        # Pure-Python fallback (keeps unit tests and minimal environments dependency-free)
        samples = array.array("h")
        samples.frombytes(stereo_pcm[: n_frames * 4])
        out = array.array("h", [0] * (out_frames * 2))
        scale = (n_frames - 1) / float(max(1, out_frames - 1)) if out_frames > 1 else 0.0
        for i in range(out_frames):
            pos = i * scale
            idx0 = int(pos)
            idx1 = min(n_frames - 1, idx0 + 1)
            frac = pos - idx0
            l0, r0 = samples[idx0 * 2], samples[idx0 * 2 + 1]
            l1, r1 = samples[idx1 * 2], samples[idx1 * 2 + 1]
            out[i * 2] = int(round(l0 + (l1 - l0) * frac))
            out[i * 2 + 1] = int(round(r0 + (r1 - r0) * frac))
        return out.tobytes()


class StatefulStereoResampler:
    """Streaming stereo resampler with fractional phase and decimator remainder carry."""

    def __init__(self, dst_rate: int = AEC3_SAMPLE_RATE) -> None:
        self.dst_rate = dst_rate
        self.input_frames = 0
        self.output_frames = 0
        self.dropped_remainder_frames = 0
        self._src_rate = 0
        self._pending = bytearray()
        self._pending_start = 0
        self._next_pos_num = 0

    @property
    def carried_remainder_frames(self) -> int:
        return len(self._pending) // 4

    def reset(self) -> None:
        self._src_rate = 0
        self._pending.clear()
        self._pending_start = 0
        self._next_pos_num = 0

    def _reset_stream(self, src_rate: int) -> None:
        self._pending.clear()
        self._pending_start = 0
        self._next_pos_num = 0
        self._src_rate = src_rate

    def process(self, stereo_pcm: bytes, src_rate: int) -> bytes:
        n_frames = len(stereo_pcm) // 4
        if n_frames == 0 or src_rate <= 0 or self.dst_rate <= 0:
            return b""
        if src_rate != self._src_rate:
            self._reset_stream(src_rate)
        self.input_frames += n_frames
        raw = stereo_pcm[: n_frames * 4]
        if src_rate == self.dst_rate:
            self.output_frames += n_frames
            return raw

        decim = src_rate // self.dst_rate
        if decim >= 3 and src_rate == self.dst_rate * decim:
            return self._process_integer_decim(raw, decim)
        return self._process_linear(raw, src_rate)

    def _process_integer_decim(self, raw: bytes, decim: int) -> bytes:
        self._pending.extend(raw)
        n_frames = len(self._pending) // 4
        trimmed = (n_frames // decim) * decim
        if trimmed == 0:
            return b""
        block = bytes(self._pending[: trimmed * 4])
        del self._pending[: trimmed * 4]
        self._pending_start += trimmed
        out_frames = trimmed // decim
        self.output_frames += out_frames
        try:
            import numpy as np  # type: ignore

            arr = np.frombuffer(block, dtype=np.int16).reshape(out_frames, decim, 2).mean(axis=1)
            return np.clip(np.rint(arr), -32768, 32767).astype(np.int16).tobytes()
        except Exception:
            samples = array.array("h")
            samples.frombytes(block)
            out = array.array("h", [0] * (out_frames * 2))
            for frame in range(out_frames):
                base = frame * decim * 2
                for channel in range(2):
                    start = base + channel
                    total = sum(samples[start + offset * 2] for offset in range(decim))
                    out[frame * 2 + channel] = int(round(total / decim))
            return out.tobytes()

    def _process_linear(self, raw: bytes, src_rate: int) -> bytes:
        self._pending.extend(raw)
        n_pending = len(self._pending) // 4
        if n_pending < 2:
            return b""

        # Keep one future source frame for interpolation. Output positions use
        # exact rational arithmetic so callback boundaries never reset phase.
        last_base = self._pending_start + n_pending - 2
        last_pos_num = last_base * self.dst_rate
        if self._next_pos_num > last_pos_num:
            return b""
        out_frames = (last_pos_num - self._next_pos_num) // src_rate + 1
        try:
            import numpy as np  # type: ignore

            arr = np.frombuffer(bytes(self._pending), dtype=np.int16).reshape(n_pending, 2).astype(np.float32)
            pos_num = self._next_pos_num + np.arange(out_frames, dtype=np.int64) * src_rate
            idx = pos_num // self.dst_rate - self._pending_start
            frac = (pos_num % self.dst_rate).astype(np.float32) / self.dst_rate
            out = arr[idx] * (1.0 - frac[:, None]) + arr[idx + 1] * frac[:, None]
            result = np.clip(np.rint(out), -32768, 32767).astype(np.int16).tobytes()
        except Exception:
            samples = array.array("h")
            samples.frombytes(self._pending)
            out = array.array("h", [0] * (out_frames * 2))
            for i in range(out_frames):
                pos_num = self._next_pos_num + i * src_rate
                idx = pos_num // self.dst_rate - self._pending_start
                frac = (pos_num % self.dst_rate) / self.dst_rate
                for channel in range(2):
                    first = samples[idx * 2 + channel]
                    second = samples[(idx + 1) * 2 + channel]
                    out[i * 2 + channel] = int(round(first + (second - first) * frac))
            result = out.tobytes()

        self._next_pos_num += out_frames * src_rate
        self.output_frames += out_frames
        next_base = self._next_pos_num // self.dst_rate
        drop = max(0, next_base - self._pending_start)
        if drop:
            del self._pending[: drop * 4]
            self._pending_start = next_base
        return result


class SqueezeliteVisClient:
    """Non-blocking reader for Squeezelite `-v` (VISEXPORT) shared memory reference audio."""

    def __init__(
        self,
        shm_name: str | None = None,
        target_rate: int = AEC3_SAMPLE_RATE,
        lib_path: str | None = None,
        max_fifo_ms: int = 160,
        _lib: ctypes.CDLL | None = None,
    ) -> None:
        self.shm_name = shm_name or os.environ.get("VOICE_VIS_SHM", "/squeezelite-02:70:6f:63:6f:01")
        self.target_rate = target_rate
        self.max_fifo_bytes = (target_rate * max_fifo_ms // 1000) * 4

        self._lib = _lib if _lib is not None else _find_aec3_library(lib_path)
        self._handle = None
        self._buf = (ctypes.c_int16 * (VIS_MAX_READ_FRAMES * 2))()
        self._fifo = bytearray()
        self._resampler = StatefulStereoResampler(target_rate)
        self._last_open_attempt = 0.0
        self.fifo_underruns = 0
        self.zero_padding_frames = 0
        self.fifo_overflow_frames = 0
        self.reference_resets = 0

        self.library_available = False
        self.connected = False
        self.is_playing = False
        self.current_rate = 0

        if self._lib is not None:
            try:
                self._lib.pocobox_vis_open.argtypes = [ctypes.c_char_p]
                self._lib.pocobox_vis_open.restype = ctypes.c_void_p
                self._lib.pocobox_vis_read_new.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_int16),
                    ctypes.c_int,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_int),
                ]
                self._lib.pocobox_vis_read_new.restype = ctypes.c_int
                self._lib.pocobox_vis_close.argtypes = [ctypes.c_void_p]
                self.library_available = True
                self.ensure_open()
            except AttributeError:
                self._lib = None
                self.library_available = False

    def ensure_open(self) -> bool:
        if self._handle:
            return True
        if not self.library_available or self._lib is None:
            return False
        now = time.monotonic()
        if now - self._last_open_attempt < 3.0:
            return False
        self._last_open_attempt = now
        handle = self._lib.pocobox_vis_open(self.shm_name.encode("utf-8"))
        if handle:
            self._handle = handle
            self.connected = True
            self._fifo.clear()
            self._resampler.reset()
            log.info("Attached to Squeezelite VISEXPORT shm %s for AEC3 reference", self.shm_name)
            return True
        self.connected = False
        return False

    def poll_reference(self) -> None:
        """Read any newly written Squeezelite stereo PCM frames and append resampled 16kHz stereo to FIFO."""
        if not self.ensure_open() or self._lib is None or not self._handle:
            return
        rate_out = ctypes.c_uint32(0)
        running_out = ctypes.c_int(0)
        n_frames = int(
            self._lib.pocobox_vis_read_new(
                self._handle,
                self._buf,
                VIS_MAX_READ_FRAMES,
                ctypes.byref(rate_out),
                ctypes.byref(running_out),
            )
        )
        if n_frames < 0:
            self.close()
            return

        self.current_rate = int(rate_out.value)
        new_is_playing = bool(running_out.value)

        # Clear stale reference audio when playback restarts after pause/stop.
        if new_is_playing and not self.is_playing:
            self._fifo.clear()
            self._resampler.reset()
            self.reference_resets += 1
        self.is_playing = new_is_playing

        if not self.is_playing:
            self._fifo.clear()
            self._resampler.reset()
            return

        if n_frames > 0 and self.current_rate > 0:
            raw_bytes = ctypes.string_at(self._buf, n_frames * 4)
            pcm16_stereo = self._resampler.process(raw_bytes, self.current_rate)
            self._fifo.extend(pcm16_stereo)
            if len(self._fifo) > self.max_fifo_bytes:
                excess = len(self._fifo) - self.max_fifo_bytes
                # Keep 4-byte stereo frame alignment
                excess -= excess % 4
                if excess > 0:
                    self.fifo_overflow_frames += excess // 4
                    del self._fifo[:excess]

    def pull_16k_stereo(self, num_frames: int) -> bytes | None:
        """Poll VISEXPORT and return exactly num_frames of 16kHz stereo s16le reference, or None if stopped."""
        self.poll_reference()
        if not self.is_playing:
            return None
        need_bytes = num_frames * 4
        if len(self._fifo) >= need_bytes:
            out = bytes(self._fifo[:need_bytes])
            del self._fifo[:need_bytes]
            return out
        if len(self._fifo) > 0:
            out = bytes(self._fifo) + b"\x00" * (need_bytes - len(self._fifo))
            self.fifo_underruns += 1
            self.zero_padding_frames += num_frames - len(self._fifo) // 4
            self._fifo.clear()
            return out
        self.fifo_underruns += 1
        self.zero_padding_frames += num_frames
        return b"\x00" * need_bytes

    def reference_status(self) -> dict[str, int]:
        return {
            "input_frames": self._resampler.input_frames,
            "output_frames": self._resampler.output_frames,
            "carried_remainder_frames": self._resampler.carried_remainder_frames,
            "dropped_remainder_frames": self._resampler.dropped_remainder_frames,
            "fifo_underruns": self.fifo_underruns,
            "zero_padding_frames": self.zero_padding_frames,
            "fifo_overflow_frames": self.fifo_overflow_frames,
            "resets": self.reference_resets,
            "degraded": int(
                self.fifo_underruns > 1000
                or self.zero_padding_frames > 500000
                or self.fifo_overflow_frames > 1000000
            ),
        }

    def close(self) -> None:
        if self._lib is not None and self._handle:
            try:
                self._lib.pocobox_vis_close(self._handle)
            except Exception:
                pass
        self._handle = None
        self.connected = False
        self.is_playing = False
        self._fifo.clear()
        self._resampler.reset()


def _pulse_env() -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("XDG_RUNTIME_DIR", "/run/user/10000")
    env.setdefault("PULSE_SERVER", "unix:/run/user/10000/pulse/native")
    return env


def parse_active_monitor_source(sinks_output: str, default_sink: str = "") -> str | None:
    """Pick the PulseAudio playback sink monitor to tap as AEC3 reference.

    `pactl list short sinks` columns: index, name, driver, sample spec, state.
    Prefers a RUNNING sink (e.g. USB DAC during kiosk YouTube playback), then the
    configured default sink, then the first available sink.
    """
    sinks: list[tuple[str, str]] = []
    for line in (sinks_output or "").splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2 or not parts[1] or parts[1].endswith(".monitor"):
            continue
        state = parts[4].strip().upper() if len(parts) >= 5 else ""
        sinks.append((parts[1], state))
    if not sinks:
        return None
    default_sink = (default_sink or "").strip()
    running = [name for name, state in sinks if state == "RUNNING"]
    if default_sink and default_sink in running:
        return f"{default_sink}.monitor"
    if running:
        return f"{running[0]}.monitor"
    if default_sink and any(name == default_sink for name, _ in sinks):
        return f"{default_sink}.monitor"
    return f"{sinks[0][0]}.monitor"


class PulseMonitorReferenceClient:
    """Streaming AEC3 render reference tapped from the active PulseAudio sink monitor.

    Squeezelite's VISEXPORT only carries LMS/Squeezelite audio. Browser/kiosk YouTube
    playback outputs through PulseAudio, so this client spawns `parecord` on the
    active playback sink's `.monitor` source, converts it to 16kHz stereo PCM, and
    serves the same `pull_16k_stereo(num_frames)` contract as `SqueezeliteVisClient`.
    """

    def __init__(
        self,
        target_rate: int = AEC3_SAMPLE_RATE,
        source_name: str | None = None,
        max_fifo_ms: int = 240,
        latency_msec: int = 30,
        max_restarts: int = 10,
        restart_backoff_sec: float = 5.0,
        _popen=None,
        _run=None,
    ) -> None:
        self.target_rate = target_rate
        raw_source = (
            source_name
            if source_name is not None
            else os.environ.get("VOICE_PULSE_MONITOR_SOURCE", "").strip()
        )
        if raw_source and not raw_source.endswith(".monitor"):
            raw_source = f"{raw_source}.monitor"
        self.source_name = raw_source or None
        self.max_fifo_bytes = (target_rate * max_fifo_ms // 1000) * 4
        self.latency_msec = latency_msec
        self._popen = _popen or subprocess.Popen
        self._run = _run or subprocess.run
        self._proc = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._fifo = bytearray()
        self._last_source_check = 0.0
        self.active = False
        self.source = ""
        self.fifo_underruns = 0
        self.zero_padding_frames = 0
        self.fifo_overflow_frames = 0
        self.restarts = 0
        # Restart backoff / upper limit: prevents a pulse monitor reference that
        # keeps crashing (underrun storms) from restarting in a tight loop and
        # pounding PulseAudio / the CPU. When restarts exceed max_restarts the
        # client stops attempting and reports degraded so health can reflect it.
        self.max_restarts = max(0, int(max_restarts))
        self.restart_backoff_sec = max(0.0, float(restart_backoff_sec))
        self._last_restart_time: float = 0.0
        self.restart_give_up = False

    def _detect_source(self) -> str | None:
        if self.source_name:
            return self.source_name
        env = _pulse_env()
        try:
            res = self._run(
                ["pactl", "list", "short", "sinks"],
                capture_output=True,
                text=True,
                timeout=1.5,
                env=env,
                check=False,
            )
            if res.returncode != 0:
                return None
            default_sink = ""
            try:
                dres = self._run(
                    ["pactl", "get-default-sink"],
                    capture_output=True,
                    text=True,
                    timeout=1.0,
                    env=env,
                    check=False,
                )
                if dres.returncode == 0:
                    default_sink = (dres.stdout or "").strip()
            except Exception:
                pass
            return parse_active_monitor_source(res.stdout or "", default_sink)
        except Exception:
            return None

    def _start(self, source: str) -> bool:
        # Upper limit: stop restarting once max_restarts is exceeded.
        if self.max_restarts > 0 and self.restarts >= self.max_restarts:
            if not self.restart_give_up:
                self.restart_give_up = True
                log.warning(
                    "Pulse monitor reference %s gave up restarting after %d restarts "
                    "(underruns=%d, zero_padding=%d); reporting degraded",
                    source,
                    self.restarts,
                    self.fifo_underruns,
                    self.zero_padding_frames,
                )
            self.active = False
            return False
        # Backoff: avoid a tight restart loop when the monitor keeps crashing.
        now = time.monotonic()
        if self.restarts > 0 and now - self._last_restart_time < self.restart_backoff_sec:
            log.debug(
                "Pulse monitor reference %s restart backoff active (%.1fs remaining)",
                source,
                self.restart_backoff_sec - (now - self._last_restart_time),
            )
            self.active = False
            return False
        self.stop()
        cmd = [
            "parecord",
            "--raw",
            "--format=s16le",
            f"--rate={self.target_rate}",
            "--channels=2",
            f"--latency-msec={self.latency_msec}",
            "--device",
            source,
        ]
        try:
            proc = self._popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_pulse_env())
        except Exception as exc:
            log.debug("Pulse monitor reference start failed (%s): %s", source, exc)
            self.active = False
            return False
        self._proc = proc
        self.source = source
        self.active = True
        self._stop_event = threading.Event()
        thread = threading.Thread(
            target=self._reader_loop,
            args=(proc, self._stop_event),
            daemon=True,
            name="pulse-monitor-ref",
        )
        self._thread = thread
        thread.start()
        self.restarts += 1
        self._last_restart_time = now
        log.info("Attached PulseAudio sink monitor %s for AEC3 reference", source)
        return True

    def _reader_loop(self, proc, stop_event: threading.Event) -> None:
        stream = getattr(proc, "stdout", None)
        if stream is None:
            return
        read_bytes = (self.target_rate * 20 // 1000) * 4  # 20ms stereo s16le
        try:
            while not stop_event.is_set():
                data = stream.read(read_bytes)
                if not data:
                    break
                if len(data) % 4:
                    data = data[: len(data) - (len(data) % 4)]
                if not data:
                    continue
                with self._lock:
                    self._fifo.extend(data)
                    if len(self._fifo) > self.max_fifo_bytes:
                        excess = len(self._fifo) - self.max_fifo_bytes
                        excess -= excess % 4
                        if excess > 0:
                            self.fifo_overflow_frames += excess // 4
                            del self._fifo[:excess]
        except Exception:
            pass

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._stop_event.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.5)
        self.active = False
        self.source = ""
        with self._lock:
            self._fifo.clear()

    def close(self) -> None:
        self.stop()

    def pull_16k_stereo(self, num_frames: int) -> bytes | None:
        """Return num_frames of 16kHz stereo s16le monitor reference, or None if unavailable."""
        if not self.active:
            now = time.monotonic()
            if now - self._last_source_check < 2.0:
                return None
            self._last_source_check = now
            source = self._detect_source()
            if not source or not self._start(source):
                return None
        proc = self._proc
        if proc is not None:
            try:
                if proc.poll() is not None:
                    self.stop()
                    return None
            except Exception:
                pass
        need_bytes = num_frames * 4
        with self._lock:
            if len(self._fifo) >= need_bytes:
                out = bytes(self._fifo[:need_bytes])
                del self._fifo[:need_bytes]
                return out
            if len(self._fifo) > 0:
                out = bytes(self._fifo) + b"\x00" * (need_bytes - len(self._fifo))
                self.zero_padding_frames += num_frames - len(self._fifo) // 4
                self.fifo_underruns += 1
                self._fifo.clear()
                return out
        self.fifo_underruns += 1
        self.zero_padding_frames += num_frames
        return b"\x00" * need_bytes

    def status_dict(self) -> dict[str, object]:
        return {
            "active": self.active,
            "source": self.source,
            "fifo_underruns": self.fifo_underruns,
            "zero_padding_frames": self.zero_padding_frames,
            "fifo_overflow_frames": self.fifo_overflow_frames,
            "restarts": self.restarts,
            "max_restarts": self.max_restarts,
            "restart_backoff_sec": self.restart_backoff_sec,
            "restart_give_up": self.restart_give_up,
            "degraded": self.restart_give_up
            or self.fifo_underruns > 1000
            or self.zero_padding_frames > 500000,
        }


class AdaptiveDelayEstimator:
    """Estimate render->capture acoustic/system delay from 10ms energy envelopes.

    Works across playback paths (Squeezelite VISEXPORT, PulseAudio sink monitor,
    different speakers/DACs) without manual per-device tuning. Delay estimates are
    tracked per reference source so switching between LMS and kiosk YouTube keeps
    each path's calibrated delay.
    """

    def __init__(
        self,
        sample_rate: int = AEC3_SAMPLE_RATE,
        frame_ms: int = 10,
        history_sec: float = 2.0,
        max_delay_ms: int = 500,
        min_confidence: float = 0.50,
        min_prominence: float = 0.08,
        update_interval_sec: float = 0.5,
        default_delay_ms: int = 150,
        snap_tolerance_ms: int = 30,
        min_hold_sec: float = 3.0,
        min_delta_ms: int = 10,
    ) -> None:
        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_samples = sample_rate * frame_ms // 1000
        self.history_frames = max(10, int(history_sec * 1000 // frame_ms))
        self.max_lag_frames = max(1, int(max_delay_ms // frame_ms))
        self.min_confidence = min_confidence
        self.min_prominence = min_prominence
        self.update_interval_sec = update_interval_sec
        self.default_delay_ms = max(0, min(500, int(default_delay_ms)))
        self.snap_tolerance_ms = snap_tolerance_ms
        # Hysteresis: suppress jittery delay flips that reset the AEC3 path and
        # produce clicks/ticks. A new delay is only applied when (a) confidence
        # and prominence are high enough, (b) the change is large enough to matter,
        # and (c) the minimum hold time since the last change has elapsed.
        self.min_hold_sec = max(0.0, float(min_hold_sec))
        self.min_delta_ms = max(0, int(min_delta_ms))
        self._cap: collections.deque[float] = collections.deque(maxlen=self.history_frames)
        self._ren: collections.deque[float] = collections.deque(maxlen=self.history_frames)
        self._estimates: collections.deque[int] = collections.deque(maxlen=5)
        self._last_update = 0.0
        self._last_change_time: float = 0.0
        self.current_source = "default"
        self.current_delay_ms = self.default_delay_ms
        self.source_delays: dict[str, int] = {}
        self.last_confidence = 0.0
        self.last_prominence = 0.0
        self.delay_change_count = 0
        self.delay_suppressed_count = 0

    def set_source(self, source: str) -> None:
        source = (source or "default").strip() or "default"
        if source == self.current_source:
            return
        self.current_source = source
        self.current_delay_ms = self.source_delays.get(source, self.default_delay_ms)
        self._cap.clear()
        self._ren.clear()
        self._estimates.clear()
        self._last_update = 0.0
        self._last_change_time = 0.0
        self.last_confidence = 0.0
        self.last_prominence = 0.0

    def set_manual_delay(self, delay_ms: int) -> None:
        value = max(0, min(500, int(delay_ms)))
        self.current_delay_ms = value
        self.source_delays[self.current_source] = value
        self._estimates.clear()
        self._last_change_time = 0.0

    def _append_rms(self, target: collections.deque[float], pcm: bytes, channels: int) -> None:
        frame_bytes = self.frame_samples * channels * 2
        if frame_bytes <= 0 or len(pcm) < frame_bytes:
            return
        for offset in range(0, len(pcm) - frame_bytes + 1, frame_bytes):
            samples = array.array("h")
            samples.frombytes(pcm[offset : offset + frame_bytes])
            n = len(samples)
            if n == 0:
                continue
            total = 0.0
            for s in samples:
                total += float(s) * float(s)
            target.append(math.sqrt(total / n))

    def feed(
        self,
        capture_pcm16: bytes,
        render_stereo16: bytes,
        now: float,
        source: str = "default",
    ) -> int | None:
        """Append one chunk and return updated delay (ms) when a confident new value is available."""
        self.set_source(source)
        self._append_rms(self._cap, capture_pcm16, channels=1)
        self._append_rms(self._ren, render_stereo16, channels=2)
        if now - self._last_update < self.update_interval_sec:
            return None
        if len(self._cap) < 40 or len(self._ren) < 40:
            return None
        self._last_update = now
        est_ms = self._estimate_lag_ms()
        if est_ms is None:
            return None
        self._estimates.append(est_ms)
        if len(self._estimates) >= 3:
            ordered = sorted(self._estimates)
            median = ordered[len(ordered) // 2]
            if ordered[-1] - ordered[0] <= self.snap_tolerance_ms:
                candidate = median
            else:
                candidate = int(round(self.current_delay_ms * 0.7 + median * 0.3))
        else:
            candidate = int(round(self.current_delay_ms * 0.7 + est_ms * 0.3))
        candidate = max(0, min(self.max_lag_frames * self.frame_ms, candidate))
        if candidate == self.current_delay_ms:
            return None
        # Hysteresis: suppress small/jittery changes. Low confidence/prominence
        # estimates already returned None above; here we additionally require a
        # meaningful delta and a minimum hold time so the AEC3 delay does not
        # flip back and forth every few seconds (which resets the filter and
        # creates audible clicks/ticks).
        delta_ms = abs(candidate - self.current_delay_ms)
        if delta_ms < self.min_delta_ms:
            self.delay_suppressed_count += 1
            return None
        if now - self._last_change_time < self.min_hold_sec:
            self.delay_suppressed_count += 1
            return None
        self.current_delay_ms = candidate
        self.source_delays[self.current_source] = candidate
        self._last_change_time = now
        self.delay_change_count += 1
        return candidate

    def _estimate_lag_ms(self) -> int | None:
        window = min(len(self._cap), len(self._ren), self.history_frames)
        if window < 40:
            return None
        cap = list(self._cap)[-window:]
        ren = list(self._ren)[-window:]
        max_lag = min(self.max_lag_frames, window - 30)
        if max_lag < 0:
            return None

        corrs: list[tuple[int, float]] = []
        best_lag = 0
        best_corr = -2.0
        for lag in range(0, max_lag + 1):
            n = window - lag
            if n < 20:
                break
            xs = cap[lag:]
            ys = ren[:n]
            mx = sum(xs) / n
            my = sum(ys) / n
            num = 0.0
            dx = 0.0
            dy = 0.0
            for x, y in zip(xs, ys):
                a = x - mx
                b = y - my
                num += a * b
                dx += a * a
                dy += b * b
            if dx <= 1e-6 or dy <= 1e-6:
                corr = 0.0
            else:
                corr = num / math.sqrt(dx * dy)
            corrs.append((lag, corr))
            if corr > best_corr:
                best_corr = corr
                best_lag = lag

        second_corr = -2.0
        for lag, corr in corrs:
            if abs(lag - best_lag) <= 2:
                continue
            if corr > second_corr:
                second_corr = corr
        prominence = best_corr - max(0.0, second_corr)
        self.last_confidence = max(0.0, best_corr)
        self.last_prominence = max(0.0, prominence)
        if best_corr < self.min_confidence or prominence < self.min_prominence:
            return None
        return best_lag * self.frame_ms

    def status_dict(self) -> dict[str, object]:
        return {
            "current_delay_ms": self.current_delay_ms,
            "source": self.current_source,
            "confidence": round(self.last_confidence, 2),
            "prominence": round(self.last_prominence, 2),
            "source_delays": dict(self.source_delays),
            "delay_change_count": self.delay_change_count,
            "delay_suppressed_count": self.delay_suppressed_count,
            "min_hold_sec": self.min_hold_sec,
            "min_delta_ms": self.min_delta_ms,
        }


class WebRTCAEC3Processor:
    """Real-time userspace WebRTC AEC3 processor (16kHz stereo render -> mono capture cancellation)."""

    def __init__(
        self,
        sample_rate: int = AEC3_SAMPLE_RATE,
        render_channels: int = 2,
        capture_channels: int = 1,
        delay_ms: int | None = None,
        enable_hp_filter: bool = True,
        lib_path: str | None = None,
        _lib: ctypes.CDLL | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.render_channels = render_channels
        self.capture_channels = capture_channels
        self.delay_ms = delay_ms if delay_ms is not None else int(os.environ.get("VOICE_AEC3_DELAY_MS", "150"))
        self.frame_samples = sample_rate * AEC3_FRAME_MS // 1000
        self.render_frame_bytes = self.frame_samples * render_channels * 2
        self.capture_frame_bytes = self.frame_samples * capture_channels * 2

        self._lib = _lib if _lib is not None else _find_aec3_library(lib_path)
        self._handle = None
        self._out_buf = (ctypes.c_int16 * (self.frame_samples * capture_channels))()
        self.available = False
        self.active = False
        self.echo_reduction_db = 0.0
        self._tail_silent_frames = 0

        if self._lib is None:
            return

        try:
            self._lib.pocobox_aec3_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
            self._lib.pocobox_aec3_create.restype = ctypes.c_void_p
            self._lib.pocobox_aec3_set_delay_ms.argtypes = [ctypes.c_void_p, ctypes.c_int]
            self._lib.pocobox_aec3_set_delay_ms.restype = ctypes.c_int
            self._lib.pocobox_aec3_process_render.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16)]
            self._lib.pocobox_aec3_process_render.restype = ctypes.c_int
            self._lib.pocobox_aec3_process_capture.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_int16),
                ctypes.POINTER(ctypes.c_int16),
            ]
            self._lib.pocobox_aec3_process_capture.restype = ctypes.c_int
            self._lib.pocobox_aec3_destroy.argtypes = [ctypes.c_void_p]

            handle = self._lib.pocobox_aec3_create(
                self.sample_rate,
                self.render_channels,
                self.capture_channels,
                1 if enable_hp_filter else 0,
            )
            if handle:
                self._handle = handle
                self._lib.pocobox_aec3_set_delay_ms(self._handle, self.delay_ms)
                self.available = True
                log.info(
                    "Loaded WebRTC AEC3 processor (%dHz, render=%dch, capture=%dch, delay=%dms)",
                    self.sample_rate,
                    self.render_channels,
                    self.capture_channels,
                    self.delay_ms,
                )
        except Exception as exc:
            log.warning("Failed initializing WebRTC AEC3: %s", exc)
            self.available = False

    def set_delay_ms(self, delay_ms: int) -> None:
        self.delay_ms = max(0, min(500, int(delay_ms)))
        if self.available and self._lib is not None and self._handle:
            self._lib.pocobox_aec3_set_delay_ms(self._handle, self.delay_ms)

    def process_chunk(self, capture_pcm: bytes, render_pcm: bytes | None) -> bytes:
        """Cancel far-end speaker echo from capture_pcm (multiple of 10ms).

        When `render_pcm` is None (music stopped), drains a short 300ms room-reverb
        tail with silent render frames, then passes capture through untouched so
        quiet-room speech has zero processing overhead or distortion.
        """
        if not self.available or self._lib is None or not self._handle:
            self.active = False
            self.echo_reduction_db = 0.0
            return capture_pcm

        n_frames = len(capture_pcm) // self.capture_frame_bytes
        if n_frames == 0:
            return capture_pcm

        if render_pcm is None:
            if self._tail_silent_frames >= 30:  # 300ms room decay finished -> bypass cleanly
                self.active = False
                self.echo_reduction_db *= 0.8
                return capture_pcm
            self._tail_silent_frames += n_frames
            render_pcm = b"\x00" * (n_frames * self.render_frame_bytes)
        else:
            self._tail_silent_frames = 0

        self.active = True
        in_rms = _pcm_rms(capture_pcm[: n_frames * self.capture_frame_bytes])
        out_chunks = bytearray()
        zero_render = b"\x00" * self.render_frame_bytes

        for i in range(n_frames):
            r_start = i * self.render_frame_bytes
            r_slice = render_pcm[r_start : r_start + self.render_frame_bytes]
            if len(r_slice) < self.render_frame_bytes:
                r_slice = zero_render
            r_arr = (ctypes.c_int16 * (self.frame_samples * self.render_channels)).from_buffer_copy(r_slice)
            self._lib.pocobox_aec3_process_render(self._handle, r_arr)
            self._lib.pocobox_aec3_set_delay_ms(self._handle, self.delay_ms)

            c_start = i * self.capture_frame_bytes
            c_slice = capture_pcm[c_start : c_start + self.capture_frame_bytes]
            c_arr = (ctypes.c_int16 * (self.frame_samples * self.capture_channels)).from_buffer_copy(c_slice)
            rc = self._lib.pocobox_aec3_process_capture(self._handle, c_arr, self._out_buf)
            if rc == 0:
                out_chunks.extend(ctypes.string_at(self._out_buf, self.capture_frame_bytes))
            else:
                out_chunks.extend(c_slice)

        out_bytes = bytes(out_chunks)
        out_rms = _pcm_rms(out_bytes)
        if in_rms > 30.0:
            inst_db = max(0.0, min(45.0, 20.0 * math.log10(in_rms / max(out_rms, 1.0))))
            self.echo_reduction_db = self.echo_reduction_db * 0.75 + inst_db * 0.25
        return out_bytes

    def close(self) -> None:
        if self._lib is not None and self._handle:
            try:
                self._lib.pocobox_aec3_destroy(self._handle)
            except Exception:
                pass
        self._handle = None
        self.available = False
        self.active = False
