"""Structured JSONL telemetry logger and statistical wake-word analyzer for PocoBox.

Records wake-word triggers, gate rejections, false alarms (ducked with no valid command),
true positives, clipping warnings, and AEC3 performance so thresholds, trigger phrases,
and preamp gains can be tuned statistically from real-world living-room data.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import os
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

log = logging.getLogger("pocobox-voice.telemetry")

_KST = datetime.timezone(datetime.timedelta(hours=9))
DEFAULT_TELEMETRY_PATH = "/srv/pocobox/logs/voice_telemetry.jsonl"
DEFAULT_WAKE_CLIPS_DIR = "/srv/pocobox/logs/wake_clips"
DEFAULT_COMMAND_CLIPS_DIR = "/srv/pocobox/logs/command_clips"
MAX_LOG_BYTES = 10 * 1024 * 1024  # 10 MB rotation threshold
MIN_TUNING_SAMPLES_PER_CLASS = 5


def _secure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)


def _secure_file(path: Path) -> None:
    if path.exists() and not path.is_symlink():
        path.chmod(0o600)


def _normalize_private_tree(directory: Path) -> None:
    _secure_directory(directory)
    for path in directory.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            path.chmod(0o700)
        elif path.suffix in (".wav", ".json", ".jsonl") or path.name.endswith(".jsonl.1"):
            path.chmod(0o600)


def _write_private_bytes(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(data)


def _write_private_text(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        os.fchmod(handle.fileno(), 0o600)
        handle.write(text)


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = (len(s) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(len(s) - 1, lo + 1)
    frac = idx - lo
    return round(s[lo] + (s[hi] - s[lo]) * frac, 3)


class VoiceTelemetryLogger:
    """Thread-safe JSONL event recorder with automatic size rotation."""

    def __init__(
        self,
        path: str | Path | None = None,
        clips_dir: str | Path | None = None,
        command_clips_dir: str | Path | None = None,
        max_bytes: int = MAX_LOG_BYTES,
    ) -> None:
        env_path = os.environ.get("VOICE_TELEMETRY_LOG", DEFAULT_TELEMETRY_PATH).strip()
        env_clips = os.environ.get("VOICE_WAKE_CLIPS_DIR", DEFAULT_WAKE_CLIPS_DIR).strip()
        env_cmd_clips = os.environ.get("VOICE_COMMAND_CLIPS_DIR", DEFAULT_COMMAND_CLIPS_DIR).strip()
        self.path = Path(path) if path is not None else Path(env_path)
        self.clips_dir = Path(clips_dir) if clips_dir is not None else Path(env_clips)
        if command_clips_dir is not None:
            self.command_clips_dir = Path(command_clips_dir)
        elif clips_dir is not None:
            self.command_clips_dir = self.clips_dir.parent / "command_clips"
        else:
            self.command_clips_dir = Path(env_cmd_clips)
        self.max_bytes = max_bytes
        self.max_clip_files = max(10, int(os.environ.get("VOICE_WAKE_CLIP_MAX_FILES", "200")))
        self.max_command_clip_files = max(10, int(os.environ.get("VOICE_COMMAND_CLIP_MAX_FILES", "1000")))
        self.save_clips = os.environ.get("VOICE_SAVE_WAKE_CLIPS", "1").strip().lower() not in ("0", "false", "no", "off")
        self._lock = threading.Lock()
        self.enabled = os.environ.get("VOICE_TELEMETRY_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
        self._disabled_warned = False
        try:
            for directory in {self.path.parent, self.clips_dir, self.command_clips_dir}:
                if directory.exists():
                    _normalize_private_tree(directory)
            _secure_file(self.path)
            _secure_file(self.path.with_suffix(self.path.suffix + ".1"))
        except OSError as exc:
            log.warning("Cannot secure telemetry files under %s: %s", self.path.parent, exc)

    def _prune_clips_unlocked(self) -> None:
        """Keep total saved wake WAV clips <= max_clip_files by deleting oldest pairs."""
        try:
            wavs = sorted(self.clips_dir.rglob("*.wav"), key=lambda p: p.stat().st_mtime)
        except OSError:
            return
        excess = len(wavs) - self.max_clip_files
        for old_wav in wavs[: max(0, excess)]:
            try:
                old_wav.unlink(missing_ok=True)
                old_wav.with_suffix(".json").unlink(missing_ok=True)
            except OSError:
                pass

    def save_wake_clip(self, wav_bytes: bytes, label: str, meta: dict[str, Any]) -> str | None:
        """Save a 16kHz wake-window WAV + JSON metadata pair for offline regression testing."""
        if not self.enabled or not self.save_clips or not wav_bytes:
            return None
        safe_label = "".join(c for c in label.lower() if c.isalnum() or c in ("_", "-")) or "unknown"
        now = time.time()
        stamp = datetime.datetime.fromtimestamp(now, tz=_KST).strftime("%Y%m%d_%H%M%S")
        ms = int((now % 1.0) * 1000)
        phrase_slug = "".join(c for c in str(meta.get("phrase", "wake")).lower().replace(" ", "_") if c.isalnum() or c == "_")[:24]
        stem = f"{stamp}_{ms:03d}_{phrase_slug or 'wake'}"
        target_dir = self.clips_dir / safe_label
        wav_path = target_dir / f"{stem}.wav"
        meta_path = target_dir / f"{stem}.json"

        payload = {
            "ts": round(now, 3),
            "iso": datetime.datetime.fromtimestamp(now, tz=_KST).isoformat(timespec="seconds"),
            "label": safe_label,
            **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in meta.items() if v is not None},
        }
        with self._lock:
            try:
                _secure_directory(self.path.parent)
                _secure_directory(self.clips_dir)
                _secure_directory(target_dir)
                _write_private_bytes(wav_path, wav_bytes)
                _write_private_text(meta_path, json.dumps(payload, ensure_ascii=False, indent=2))
                self._prune_clips_unlocked()
                return str(wav_path)
            except OSError as exc:
                if not self._disabled_warned:
                    log.warning("Cannot save wake regression clip %s: %s", wav_path, exc)
                    self._disabled_warned = True
                return None

    def relabel_wake_clip(self, clip_path: str | None, new_label: str, extra_meta: dict[str, Any] | None = None) -> str | None:
        """Move a pending wake clip into its verified ground-truth folder (`tp` or `fp`)."""
        if not clip_path:
            return None
        src_wav = Path(clip_path)
        src_meta = src_wav.with_suffix(".json")
        safe_label = "".join(c for c in new_label.lower() if c.isalnum() or c in ("_", "-")) or "unknown"
        dst_dir = self.clips_dir / safe_label
        dst_wav = dst_dir / src_wav.name
        dst_meta = dst_dir / src_meta.name
        with self._lock:
            try:
                if not src_wav.exists():
                    return None
                _secure_directory(self.path.parent)
                _secure_directory(self.clips_dir)
                _secure_directory(dst_dir)
                src_wav.replace(dst_wav)
                _secure_file(dst_wav)
                meta_obj: dict[str, Any] = {}
                if src_meta.exists():
                    try:
                        meta_obj = json.loads(src_meta.read_text(encoding="utf-8"))
                    except Exception:
                        meta_obj = {}
                    src_meta.unlink(missing_ok=True)
                meta_obj["label"] = safe_label
                if extra_meta:
                    for k, v in extra_meta.items():
                        if v is not None:
                            meta_obj[k] = round(v, 4) if isinstance(v, float) else v
                _write_private_text(dst_meta, json.dumps(meta_obj, ensure_ascii=False, indent=2))
                return str(dst_wav)
            except OSError:
                return None

    def _prune_command_clips_unlocked(self) -> None:
        """Keep total saved command WAV clips <= max_command_clip_files by deleting oldest pairs."""
        try:
            wavs = sorted(self.command_clips_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime)
        except OSError:
            return
        excess = len(wavs) - self.max_command_clip_files
        for old_wav in wavs[: max(0, excess)]:
            try:
                old_wav.unlink(missing_ok=True)
                old_wav.with_suffix(".json").unlink(missing_ok=True)
            except OSError:
                pass

    def save_command_clip(self, wav_bytes: bytes, action: str, meta: dict[str, Any]) -> str | None:
        """Save a 16kHz command utterance WAV + JSON metadata pair for offline inspection & regression."""
        if not self.enabled or not self.save_clips or not wav_bytes:
            return None
        safe_action = "".join(c for c in (action or "unknown").lower() if c.isalnum() or c in ("_", "-")) or "unknown"
        now = time.time()
        stamp = datetime.datetime.fromtimestamp(now, tz=_KST).strftime("%Y%m%d_%H%M%S")
        ms = int((now % 1.0) * 1000)
        stem = f"{stamp}_{ms:03d}_{safe_action}"
        wav_path = self.command_clips_dir / f"{stem}.wav"
        meta_path = self.command_clips_dir / f"{stem}.json"

        payload = {
            "ts": round(now, 3),
            "iso": datetime.datetime.fromtimestamp(now, tz=_KST).isoformat(timespec="seconds"),
            "action": safe_action,
            **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in meta.items() if v is not None},
        }
        with self._lock:
            try:
                _secure_directory(self.path.parent)
                _secure_directory(self.command_clips_dir)
                _write_private_bytes(wav_path, wav_bytes)
                _write_private_text(meta_path, json.dumps(payload, ensure_ascii=False, indent=2))
                self._prune_command_clips_unlocked()
                return str(wav_path)
            except OSError as exc:
                if not self._disabled_warned:
                    log.warning("Cannot save command clip %s: %s", wav_path, exc)
                    self._disabled_warned = True
                return None

    def list_command_clips(
        self,
        limit: int = 50,
        action_filter: str | None = None,
        provider_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """List recently captured command clips with metadata, newest first."""
        if not self.command_clips_dir.exists():
            return []
        clips = []
        try:
            json_files = sorted(self.command_clips_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            for jf in json_files:
                if len(clips) >= limit:
                    break
                try:
                    meta = json.loads(jf.read_text(encoding="utf-8"))
                    if action_filter and meta.get("action", "").lower() != action_filter.lower():
                        continue
                    if provider_filter and provider_filter.lower() not in str(meta.get("provider", "")).lower():
                        continue
                    wav_file = jf.with_suffix(".wav")
                    meta["wav_exists"] = wav_file.exists()
                    meta["wav_size"] = wav_file.stat().st_size if meta["wav_exists"] else 0
                    meta["file"] = jf.stem
                    clips.append(meta)
                except Exception:
                    continue
        except OSError:
            return []
        return clips

    def record(self, event: str, **fields: Any) -> dict[str, Any]:
        now = time.time()
        entry: dict[str, Any] = {
            "ts": round(now, 3),
            "iso": datetime.datetime.fromtimestamp(now, tz=_KST).isoformat(timespec="seconds"),
            "event": event,
        }
        for k, v in fields.items():
            if v is not None:
                entry[k] = round(v, 4) if isinstance(v, float) else v

        if not self.enabled:
            return entry

        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._lock:
            try:
                _secure_directory(self.path.parent)
                if self.path.exists() and self.path.stat().st_size >= self.max_bytes:
                    rotated = self.path.with_suffix(self.path.suffix + ".1")
                    self.path.replace(rotated)
                    _secure_file(rotated)
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(line)
                _secure_file(self.path)
            except OSError as exc:
                if not self._disabled_warned:
                    log.warning("Cannot write telemetry log %s: %s", self.path, exc)
                    self._disabled_warned = True
        return entry

    def read_recent(self, limit: int = 100, since_ts: float | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            with self.path.open("r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if since_ts is not None and float(obj.get("ts", 0)) < since_ts:
                        continue
                    rows.append(obj)
        except OSError:
            return []
        return rows[-limit:] if limit > 0 else rows

    def summarize(self, hours: float = 24.0) -> dict[str, Any]:
        since_ts = time.time() - hours * 3600.0 if hours > 0 else None
        events = self.read_recent(limit=0, since_ts=since_ts)
        return summarize_events(events, window_hours=hours, log_path=str(self.path))


def record_command_result(
    logger: "VoiceTelemetryLogger",
    *,
    transcript: str,
    action: str,
    ok: bool,
    provider: str,
    confidence: float,
    stt_ms: float,
    music_playing: bool,
    wake_word_detected: bool = False,
    search_type: str = "",
    query: str = "",
    message: str = "",
    duration_sec: float = 0.0,
    **extra: Any,
) -> dict[str, Any]:
    """Record a command interpretation result for accuracy tracking.

    Stores an event tagged ``command_result`` with music_playing context so the
    dashboard can break down recognition accuracy by whether music was playing.
    """
    mode = "music" if music_playing else "quiet"
    return logger.record(
        "command_result",
        transcript=transcript,
        action=action,
        ok=bool(ok),
        provider=provider,
        confidence=round(confidence, 4) if isinstance(confidence, (int, float)) else confidence,
        stt_ms=round(stt_ms, 2) if isinstance(stt_ms, (int, float)) else stt_ms,
        music_playing=bool(music_playing),
        mode=mode,
        wake_word_detected=bool(wake_word_detected),
        search_type=search_type,
        query=query,
        message=message,
        duration_sec=round(duration_sec, 3) if isinstance(duration_sec, (int, float)) else duration_sec,
        **extra,
    )


def _accuracy_bucket(conf: float | None) -> str:
    if conf is None:
        return "unknown"
    if conf >= 0.9:
        return "high"
    if conf >= 0.7:
        return "medium"
    return "low"


def accuracy_summary(
    events: list[dict[str, Any]],
    window_hours: float = 24.0,
) -> dict[str, Any]:
    """Compute command recognition accuracy broken down by music_playing mode.

    Returns overall and per-mode success rate, latency percentiles, confidence
    distribution, and per-action accuracy. Only ``command_result`` events are
    considered.
    """
    results = [e for e in events if e.get("event") == "command_result"]
    modes: dict[str, dict[str, Any]] = {
        "music": {"total": 0, "ok": 0, "latencies": [], "confidences": [], "actions": {}},
        "quiet": {"total": 0, "ok": 0, "latencies": [], "confidences": [], "actions": {}},
    }
    action_stats: dict[str, dict[str, int]] = {}
    provider_stats: dict[str, dict[str, int]] = {}
    conf_distribution: dict[str, int] = {"high": 0, "medium": 0, "low": 0, "unknown": 0}
    all_latencies: list[float] = []

    for ev in results:
        mode = "music" if ev.get("music_playing") else "quiet"
        m = modes[mode]
        m["total"] += 1
        if ev.get("ok"):
            m["ok"] += 1

        lat = ev.get("stt_ms")
        if isinstance(lat, (int, float)):
            m["latencies"].append(float(lat))
            all_latencies.append(float(lat))

        conf = ev.get("confidence")
        if isinstance(conf, (int, float)):
            m["confidences"].append(float(conf))
            conf_distribution[_accuracy_bucket(float(conf))] += 1

        action = str(ev.get("action", "unknown"))
        m["actions"].setdefault(action, {"total": 0, "ok": 0})
        m["actions"][action]["total"] += 1
        if ev.get("ok"):
            m["actions"][action]["ok"] += 1
        action_stats.setdefault(action, {"total": 0, "ok": 0})
        action_stats[action]["total"] += 1
        if ev.get("ok"):
            action_stats[action]["ok"] += 1

        provider = str(ev.get("provider", "unknown"))
        provider_stats.setdefault(provider, {"total": 0, "ok": 0})
        provider_stats[provider]["total"] += 1
        if ev.get("ok"):
            provider_stats[provider]["ok"] += 1

    def _pct(vals: list[float], p: float) -> float | None:
        if not vals:
            return None
        s = sorted(vals)
        idx = (len(s) - 1) * (p / 100.0)
        lo = int(idx)
        hi = min(len(s) - 1, lo + 1)
        frac = idx - lo
        return round(s[lo] + (s[hi] - s[lo]) * frac, 2)

    def _mode_summary(m: dict[str, Any]) -> dict[str, Any]:
        total = m["total"]
        ok = m["ok"]
        acc = round(ok / total, 4) if total > 0 else None
        lat = m["latencies"]
        conf = m["confidences"]
        per_action = {}
        for act, st in sorted(m["actions"].items(), key=lambda kv: kv[1]["total"], reverse=True):
            denom = st["total"]
            per_action[act] = {
                "total": denom,
                "ok": st["ok"],
                "accuracy": round(st["ok"] / denom, 4) if denom > 0 else None,
            }
        return {
            "total": total,
            "ok": ok,
            "accuracy": acc,
            "accuracy_pct": round(acc * 100, 1) if acc is not None else None,
            "latency_p50_ms": _pct(lat, 50),
            "latency_p95_ms": _pct(lat, 95),
            "latency_avg_ms": round(sum(lat) / len(lat), 2) if lat else None,
            "confidence_avg": round(sum(conf) / len(conf), 3) if conf else None,
            "confidence_p50": _pct(conf, 50),
            "per_action": per_action,
        }

    overall_total = modes["music"]["total"] + modes["quiet"]["total"]
    overall_ok = modes["music"]["ok"] + modes["quiet"]["ok"]
    overall_acc = round(overall_ok / overall_total, 4) if overall_total > 0 else None

    per_action_out: dict[str, dict[str, Any]] = {}
    for act, st in sorted(action_stats.items(), key=lambda kv: kv[1]["total"], reverse=True):
        denom = st["total"]
        per_action_out[act] = {
            "total": denom,
            "ok": st["ok"],
            "accuracy": round(st["ok"] / denom, 4) if denom > 0 else None,
            "accuracy_pct": round(st["ok"] / denom * 100, 1) if denom > 0 else None,
        }

    per_provider_out: dict[str, dict[str, Any]] = {}
    for prov, st in sorted(provider_stats.items(), key=lambda kv: kv[1]["total"], reverse=True):
        denom = st["total"]
        per_provider_out[prov] = {
            "total": denom,
            "ok": st["ok"],
            "accuracy": round(st["ok"] / denom, 4) if denom > 0 else None,
            "accuracy_pct": round(st["ok"] / denom * 100, 1) if denom > 0 else None,
        }

    return {
        "window_hours": window_hours,
        "total_commands": overall_total,
        "overall_accuracy": overall_acc,
        "overall_accuracy_pct": round(overall_acc * 100, 1) if overall_acc is not None else None,
        "by_mode": {
            "music": _mode_summary(modes["music"]),
            "quiet": _mode_summary(modes["quiet"]),
        },
        "per_action": per_action_out,
        "per_provider": per_provider_out,
        "confidence_distribution": conf_distribution,
        "latency_p50_ms": _pct(all_latencies, 50),
        "latency_p95_ms": _pct(all_latencies, 95),
        "latency_avg_ms": round(sum(all_latencies) / len(all_latencies), 2) if all_latencies else None,
    }


def summarize_events(
    events: list[dict[str, Any]],
    window_hours: float = 24.0,
    log_path: str = "",
) -> dict[str, Any]:
    """Compute precision, per-phrase false-positive stats, acoustic distributions, and tuning hints."""
    counts: dict[str, int] = defaultdict(int)
    phrase_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "rejected": 0})
    mode_stats = {
        "music": {"tp": 0, "fp": 0, "rejected": 0},
        "quiet": {"tp": 0, "fp": 0, "rejected": 0},
    }

    tp_snr: list[float] = []
    fp_snr: list[float] = []
    tp_conf: list[float] = []
    fp_conf: list[float] = []
    aec_db_vals: list[float] = []
    clip_count = 0

    for ev in events:
        etype = str(ev.get("event", ""))
        counts[etype] += 1
        phrase = str(ev.get("phrase", "") or "")
        mode = "music" if ev.get("music_playing") else "quiet"
        snr = ev.get("snr_ratio")
        conf = ev.get("confidence")
        aec_db = ev.get("aec3_reduction_db")

        if isinstance(aec_db, (int, float)) and ev.get("aec3_active"):
            aec_db_vals.append(float(aec_db))

        if etype == "clip_detected":
            clip_count += 1
        elif etype == "wake_command_ok":
            mode_stats[mode]["tp"] += 1
            if phrase:
                phrase_stats[phrase]["tp"] += 1
            if isinstance(snr, (int, float)):
                tp_snr.append(float(snr))
            if isinstance(conf, (int, float)):
                tp_conf.append(float(conf))
        elif etype in ("wake_timeout_false_alarm", "wake_command_empty"):
            mode_stats[mode]["fp"] += 1
            if phrase:
                phrase_stats[phrase]["fp"] += 1
            if isinstance(snr, (int, float)):
                fp_snr.append(float(snr))
            if isinstance(conf, (int, float)):
                fp_conf.append(float(conf))
        elif etype in ("wake_rejected_energy", "wake_rejected_conf"):
            mode_stats[mode]["rejected"] += 1
            if phrase:
                phrase_stats[phrase]["rejected"] += 1

    total_tp = mode_stats["music"]["tp"] + mode_stats["quiet"]["tp"]
    total_fp = mode_stats["music"]["fp"] + mode_stats["quiet"]["fp"]
    total_rejected = mode_stats["music"]["rejected"] + mode_stats["quiet"]["rejected"]
    precision = round(total_tp / float(total_tp + total_fp), 4) if (total_tp + total_fp) > 0 else None

    per_phrase_out: dict[str, dict[str, Any]] = {}
    for p, st in sorted(phrase_stats.items(), key=lambda kv: (kv[1]["fp"], kv[1]["rejected"]), reverse=True):
        denom = st["tp"] + st["fp"]
        per_phrase_out[p] = {
            **st,
            "precision": round(st["tp"] / float(denom), 3) if denom > 0 else None,
        }

    # Generate concrete data-driven tuning recommendations
    recommendations: list[str] = []
    for p, st in per_phrase_out.items():
        if st["fp"] >= 3 and (st["precision"] is not None and st["precision"] < 0.35):
            detail = f"호출어 '{p}'의 오탐이 많음 (정탐 {st['tp']} / 오탐 {st['fp']}, 정밀도 {st['precision']*100:.0f}%)"
            if min(st["tp"], st["fp"]) >= MIN_TUNING_SAMPLES_PER_CLASS:
                recommendations.append(f"{detail} -> 트리거 화이트리스트에서 제외 검토")
            else:
                recommendations.append(f"{detail} -> 정탐/오탐 각 {MIN_TUNING_SAMPLES_PER_CLASS}건 이상 수집 후 조정 검토")
    fp_snr_p90 = _percentile(fp_snr, 90)
    tp_snr_p10 = _percentile(tp_snr, 10)
    enough_snr_samples = (
        len(fp_snr) >= MIN_TUNING_SAMPLES_PER_CLASS
        and len(tp_snr) >= MIN_TUNING_SAMPLES_PER_CLASS
    )
    if enough_snr_samples and fp_snr_p90 < tp_snr_p10:
        suggested_snr = round((fp_snr_p90 + tp_snr_p10) / 2.0, 2)
        recommendations.append(
            f"오탐 SNR p90({fp_snr_p90}) < 정탐 SNR p10({tp_snr_p10}) -> VOICE_WAKE_SNR_RATIO={suggested_snr} 상향 권장"
        )
    fp_conf_p90 = _percentile(fp_conf, 90)
    tp_conf_p10 = _percentile(tp_conf, 10)
    enough_conf_samples = (
        len(fp_conf) >= MIN_TUNING_SAMPLES_PER_CLASS
        and len(tp_conf) >= MIN_TUNING_SAMPLES_PER_CLASS
    )
    if enough_conf_samples and fp_conf_p90 < tp_conf_p10:
        suggested_conf = round((fp_conf_p90 + tp_conf_p10) / 2.0, 2)
        recommendations.append(
            f"오탐 신뢰도 p90({fp_conf_p90}) < 정탐 신뢰도 p10({tp_conf_p10}) -> VOICE_WAKE_MIN_CONF={suggested_conf} 조정 권장"
        )
    if clip_count >= 5:
        recommendations.append(
            f"마이크 하드웨어 클리핑 {clip_count}회 감지 -> WCD9340 DEC7 게인을 4~6dB 낮추는 것 권장 (DEC7=88)"
        )
    if not recommendations:
        recommendations.append("현재 수집된 데이터 기준 특이 오탐 패턴 없음 (데이터가 더 쌓이면 자동 제안이 표시됩니다).")

    return {
        "window_hours": window_hours,
        "log_path": log_path,
        "total_events": len(events),
        "wake_true_positives": total_tp,
        "wake_false_alarms": total_fp,
        "wake_gates_rejected": total_rejected,
        "wake_precision": precision,
        "by_mode": mode_stats,
        "by_phrase": per_phrase_out,
        "gemini": {
            "calls": counts.get("gemini_api_call", 0) + counts.get("gemini_audio_call", 0),
            "cache_hits": counts.get("gemini_cache_hit", 0),
            "skipped_ambient": counts.get("gemini_skipped_ambient", 0),
            "quota_blocked": counts.get("gemini_quota_blocked", 0),
        },
        "event_counts": dict(counts),
        "distributions": {
            "tp_snr_p10": tp_snr_p10,
            "tp_snr_p50": _percentile(tp_snr, 50),
            "fp_snr_p50": _percentile(fp_snr, 50),
            "fp_snr_p90": fp_snr_p90,
            "tp_conf_p10": tp_conf_p10,
            "tp_conf_p50": _percentile(tp_conf, 50),
            "fp_conf_p50": _percentile(fp_conf, 50),
            "fp_conf_p90": fp_conf_p90,
            "aec3_reduction_db_p50": _percentile(aec_db_vals, 50),
            "aec3_reduction_db_p90": _percentile(aec_db_vals, 90),
            "clip_events": clip_count,
        },
        "recommendations": recommendations,
    }


def _cli() -> int:
    parser = argparse.ArgumentParser(description="Analyze PocoBox voice wake-word telemetry JSONL")
    parser.add_argument("--log", default=os.environ.get("VOICE_TELEMETRY_LOG", DEFAULT_TELEMETRY_PATH))
    parser.add_argument("--hours", type=float, default=24.0)
    args = parser.parse_args()
    logger = VoiceTelemetryLogger(path=args.log)
    print(json.dumps(logger.summarize(hours=args.hours), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
