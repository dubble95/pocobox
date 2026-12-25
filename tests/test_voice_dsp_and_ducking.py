"""Unit tests for PocoBox Voice 2.0 DSP bandpass filter, channel extraction, and Auto-Ducking."""

from __future__ import annotations

import array
import json
import math
import os
import struct
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.audio_aec import (  # noqa: E402
    AdaptiveDelayEstimator,
    PulseMonitorReferenceClient,
    SqueezeliteVisClient,
    StatefulStereoResampler,
    WebRTCAEC3Processor,
    parse_active_monitor_source,
    resample_stereo_pcm,
)
from voice_control.audio_capture import chunk_rms, pcm_to_wav_bytes  # noqa: E402
from voice_control.audio_dsp import (  # noqa: E402
    AntiAliasDecimator48kTo16k,
    SpeechBandpassFilter,
    decimate_48k_to_16k,
    extract_mono_channel,
    filter_wav_speech_band,
    measure_pcm_peak_and_clip,
)
from voice_control.continuous_listener import ContinuousVoiceListener  # noqa: E402
from voice_control.daemon import VoiceController  # noqa: E402
from lms_client import LMSClient  # noqa: E402
from voice_control.intent_schema import IntentAction, VoiceIntent  # noqa: E402
from voice_control.wakeword import VoskWakeWordSpotter  # noqa: E402


def _make_sine_pcm(freq_hz: float, dur_sec: float = 0.5, sample_rate: int = 16000, amp: int = 10000) -> bytes:
    n = int(sample_rate * dur_sec)
    samples = [int(amp * math.sin(2.0 * math.pi * freq_hz * i / sample_rate)) for i in range(n)]
    return struct.pack(f"<{n}h", *samples)


class _FakeLMS:
    def __init__(self, mode: str = "play", volume: int = 85) -> None:
        self.mode = mode
        self.volume = volume
        self.volume_history: list[int] = []

    def resolve_player_id(self, name: str | None = None, timeout: float = 2.5, **kwargs) -> str:
        return "02:70:6f:63:6f:01"

    def find_player_id(self, name: str | None = None, timeout: float | None = None) -> str | None:
        return "02:70:6f:63:6f:01"

    def player_status(self, player_id: str, timeout: float | None = None) -> dict:
        return {"mode": self.mode, "mixer volume": self.volume}

    def set_volume(self, player_id: str, value: int, timeout: float | None = None) -> dict:
        self.volume = int(value)
        self.volume_history.append(self.volume)
        return {"volume": self.volume}

    def get_volume(self, player_id: str) -> int:
        return self.volume

    def next_track(self, player_id: str) -> dict:
        return {"ok": True}

    def list_players(self) -> list[dict]:
        return [{"name": "pocobox", "playerid": "02:70:6f:63:6f:01", "connected": 1}]

    def now_playing(self, player_id: str) -> dict:
        return {"mode": self.mode, "volume": self.volume, "title": "Yellow", "artist": "Coldplay"}


class TestVoiceDSPAndDucking(unittest.TestCase):
    def test_speech_bandpass_rejects_bass_and_preserves_voice(self) -> None:
        bass_pcm = _make_sine_pcm(60.0, dur_sec=0.5, amp=10000)
        voice_pcm = _make_sine_pcm(1000.0, dur_sec=0.5, amp=10000)
        hiss_pcm = _make_sine_pcm(6800.0, dur_sec=0.5, amp=10000)

        bp_bass = SpeechBandpassFilter(16000, 250.0, 3500.0).process_pcm(bass_pcm)
        bp_voice = SpeechBandpassFilter(16000, 250.0, 3500.0).process_pcm(voice_pcm)
        bp_hiss = SpeechBandpassFilter(16000, 250.0, 3500.0).process_pcm(hiss_pcm)

        # Skip initial 100ms filter transient
        rms_bass = chunk_rms(bp_bass[3200:])
        rms_voice = chunk_rms(bp_voice[3200:])
        rms_hiss = chunk_rms(bp_hiss[3200:])

        self.assertGreater(rms_voice, 5500.0)
        self.assertLess(rms_bass, rms_voice * 0.15)
        self.assertLess(rms_hiss, rms_voice * 0.25)

    def test_filter_wav_speech_band_roundtrip(self) -> None:
        wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.3, amp=8000))
        filtered = filter_wav_speech_band(wav)
        self.assertTrue(filtered.startswith(b"RIFF"))
        self.assertEqual(len(filtered), len(wav))

    def test_extract_mono_channel_and_decimate(self) -> None:
        # Left = 100, Right = 3000 across 6 stereo frames
        interleaved = struct.pack("<12h", 100, 3000, 100, 3000, 100, 3000, 100, 3000, 100, 3000, 100, 3000)
        left = extract_mono_channel(interleaved, "left")
        right = extract_mono_channel(interleaved, "right")
        mono = extract_mono_channel(interleaved, "mono")
        both = extract_mono_channel(interleaved, "both")
        diff = extract_mono_channel(interleaved, "diff")
        self.assertEqual(struct.unpack("<6h", left), (100,) * 6)
        self.assertEqual(struct.unpack("<6h", right), (3000,) * 6)
        self.assertEqual(struct.unpack("<6h", mono), (1550,) * 6)
        # (100 + 3000) * 0.70710678 = 2192
        self.assertEqual(struct.unpack("<6h", both), (2192,) * 6)
        # 100 - 3000 = -2900
        self.assertEqual(struct.unpack("<6h", diff), (-2900,) * 6)

        dec = decimate_48k_to_16k(right)
        self.assertEqual(struct.unpack("<2h", dec), (3000, 3000))

    def test_wake_spotter_phrase_matching_without_model(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off"}):
            spotter = VoskWakeWordSpotter()
        self.assertFalse(spotter.available)
        # Default: only "poco ya" triggers; "hey poco" is a decoy (low precision)
        self.assertEqual(spotter._match_text("poco ya"), "poco ya")
        self.assertIsNone(spotter._match_text("hey poco [unk]"))
        self.assertIsNone(spotter._match_text("coco ya"))
        self.assertIsNone(spotter._match_text("boko ya"))
        self.assertIsNone(spotter._match_text("[unk] [unk]"))
        self.assertIsNone(spotter._match_text(""))

    def test_auto_duck_saves_and_restores_volume_on_normal_command(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl.executor.lms = fake_lms  # type: ignore[assignment]
        ctrl.interpreter.provider = "gemini"

        ctrl.handle_wake_detected("poco")
        self.assertEqual(fake_lms.volume, 18)

        wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.5, amp=4000))
        with mock.patch.object(
            ctrl.interpreter,
            "interpret_audio",
            return_value=VoiceIntent(action=IntentAction.NEXT, raw_text="다음 곡", wake_word_detected=False),
        ), mock.patch("voice_control.daemon.speak_text", return_value=True) as mock_speak:
            ctrl.handle_wake_utterance(wav, "poco")

        mock_speak.assert_called_once()
        self.assertEqual(mock_speak.call_args[0][0], "네, 다음 곡으로 넘어갈게요.")
        self.assertEqual(fake_lms.volume, 90)
        self.assertEqual(fake_lms.volume_history, [18, 90])

    def test_auto_duck_does_not_overwrite_explicit_volume_command(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl.executor.lms = fake_lms  # type: ignore[assignment]
        ctrl.interpreter.provider = "gemini"

        ctrl.handle_wake_detected("poco")
        self.assertEqual(fake_lms.volume, 18)

        wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.5, amp=4000))
        with mock.patch.object(
            ctrl.interpreter,
            "interpret_audio",
            return_value=VoiceIntent(action=IntentAction.VOLUME_SET, volume=55, raw_text="볼륨 55", wake_word_detected=False),
        ), mock.patch("voice_control.daemon.speak_text", return_value=True) as mock_speak:
            ctrl.handle_wake_utterance(wav, "poco")

        mock_speak.assert_called_once()
        self.assertEqual(mock_speak.call_args[0][0], "네, 볼륨을 55로 맞출게요.")
        self.assertEqual(fake_lms.volume, 55)

    def test_dac_mode_auto_ducking(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=100)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl.executor.lms = fake_lms  # type: ignore[assignment]

        with mock.patch.object(ctrl, "is_dac_mode", return_value=True):
            ctrl.dac_duck_enabled = True
            self.assertTrue(ctrl._begin_duck())
            self.assertEqual(fake_lms.volume, 18)
            ctrl._restore_duck()
            self.assertEqual(fake_lms.volume, 100)

            # When explicitly disabled for DAC mode:
            ctrl.dac_duck_enabled = False
            self.assertFalse(ctrl._begin_duck())
            self.assertEqual(fake_lms.volume, 100)

    def test_find_player_id_is_single_shot_without_polling(self) -> None:
        class _NoPlayersLMS(LMSClient):
            def __init__(self) -> None:
                super().__init__(host="127.0.0.1", port=9000)
                self.rpc_calls = 0

            def call(self, player_id: str, command: list, timeout: float | None = None) -> dict:
                self.rpc_calls += 1
                return {"players_loop": []}

        lms = _NoPlayersLMS()
        t0 = time.monotonic()
        self.assertIsNone(lms.find_player_id("pocobox", timeout=0.2))
        self.assertEqual(lms.rpc_calls, 1)
        self.assertLess(time.monotonic() - t0, 0.2)

        # resolve_player_id keeps its blocking poll-until-connected contract.
        lms.rpc_calls = 0
        with self.assertRaises(RuntimeError):
            lms.resolve_player_id("pocobox", timeout=0.12, poll_interval=0.04)
        self.assertGreaterEqual(lms.rpc_calls, 2)

    def test_wake_duck_without_lms_player_returns_immediately(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        fake_lms.find_player_id = lambda *a, **kw: None  # type: ignore[method-assign]
        ctrl.lms = fake_lms  # type: ignore[assignment]

        t0 = time.monotonic()
        self.assertFalse(ctrl._begin_duck())
        self.assertFalse(ctrl._is_music_playing())
        self.assertLess(time.monotonic() - t0, 0.2)
        self.assertIsNone(ctrl._duck_saved)
        self.assertEqual(fake_lms.volume, 90)

        # DAC safety restore must also skip quickly when no LMS player is connected.
        with mock.patch.object(ctrl, "is_dac_mode", return_value=True):
            t1 = time.monotonic()
            ctrl._restore_duck()
            self.assertLess(time.monotonic() - t1, 0.2)

    def test_wake_chime_starts_before_ducking_side_effects(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "ENABLE_CHIME": "1"}):
            ctrl = VoiceController()
        ctrl.enable_chime = True
        chime_started = threading.Event()
        observed: dict[str, bool] = {}

        def _fake_chime(kind: str = "listen") -> None:
            chime_started.set()

        def _slow_duck() -> bool:
            time.sleep(0.25)
            observed["chime_during_duck"] = chime_started.is_set()
            return False

        with mock.patch.object(ctrl, "_play_chime", side_effect=_fake_chime), \
             mock.patch.object(ctrl, "_begin_duck", side_effect=_slow_duck):
            ctrl.handle_wake_detected("poco")

        self.assertTrue(chime_started.is_set())
        self.assertTrue(observed.get("chime_during_duck"))

    def test_dac_mode_volume_command_rejected_and_duck_restored_to_100(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=100)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl.executor.lms = fake_lms  # type: ignore[assignment]
        ctrl.interpreter.provider = "gemini"

        with mock.patch.object(ctrl, "is_dac_mode", return_value=True), \
             mock.patch.object(ctrl.executor, "is_dac_mode_fn", return_value=True):
            ctrl.handle_wake_detected("poco")
            self.assertEqual(fake_lms.volume, 18)

            wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.5, amp=4000))
            with mock.patch.object(
                ctrl.interpreter,
                "interpret_audio",
                return_value=VoiceIntent(action=IntentAction.VOLUME_SET, volume=55, raw_text="볼륨 55", wake_word_detected=False),
            ), mock.patch("voice_control.daemon.speak_text", return_value=True) as mock_speak:
                ctrl.handle_wake_utterance(wav, "poco")

            mock_speak.assert_called_once()
            self.assertIn("100%로 고정되어 있습니다", mock_speak.call_args[0][0])
            self.assertEqual(fake_lms.volume, 100)
            self.assertEqual(fake_lms.volume_history, [18, 100])

    def test_auto_duck_watchdog_restores_volume_on_timeout(self) -> None:
        """When an unhandled error or hang occurs after wake, watchdog timer forces volume restoration."""
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        ctrl.lms = fake_lms  # type: ignore[assignment]

        self.assertTrue(ctrl._begin_duck())
        self.assertEqual(fake_lms.volume, 18)
        self.assertIsNotNone(ctrl._duck_watchdog)

        # Trigger watchdog timeout directly
        ctrl._on_duck_watchdog_timeout()
        self.assertEqual(fake_lms.volume, 90)
        self.assertIsNone(ctrl._duck_saved)

    def test_duck_watchdog_refreshed_for_long_tts_answer(self) -> None:
        """Watchdog must be extended to cover TTS duration so music does not blast mid-answer."""
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl.enable_tts = True
        ctrl._duck_saved = ("02:70:6f:63:6f:01", 90)
        ctrl._start_duck_watchdog(5.0)
        long_text = "가" * 120
        seen: dict[str, float | None] = {}

        def _fake_speak(*args, **kwargs):
            seen["interval"] = ctrl._duck_watchdog.interval if ctrl._duck_watchdog else None
            return True

        try:
            with mock.patch("voice_control.daemon.speak_text", side_effect=_fake_speak):
                self.assertTrue(ctrl._speak_answer(long_text))
        finally:
            ctrl._cancel_duck_watchdog()
            ctrl._duck_saved = None
        self.assertIsNotNone(seen.get("interval"))
        self.assertGreaterEqual(float(seen["interval"] or 0.0), 6.0 + len(long_text) * 0.25)

    def test_duck_watchdog_default_timeout_covers_slow_command_execution(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "VOICE_DUCK_VOLUME": "18", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=90)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        try:
            self.assertTrue(ctrl._begin_duck())
            self.assertIsNotNone(ctrl._duck_watchdog)
            self.assertGreaterEqual(float(ctrl._duck_watchdog.interval), 20.0)
        finally:
            ctrl._restore_duck()

    def test_dac_mode_stuck_duck_volume_safety_recovery(self) -> None:
        """If DAC volume was stuck at duck volume with no saved state, restore_duck safely recovers to 100%."""
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        fake_lms = _FakeLMS(mode="play", volume=18)
        ctrl.lms = fake_lms  # type: ignore[assignment]
        ctrl._duck_saved = None

        with mock.patch.object(ctrl, "is_dac_mode", return_value=True):
            ctrl._restore_duck(skip_restore=False)
            self.assertEqual(fake_lms.volume, 100)

    def test_bare_wake_word_triggers_followup_listen_once(self) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "VOICE_DUCK_ENABLED": "1", "ENABLE_CHIME": "0"}):
            ctrl = VoiceController()
        ctrl.interpreter.provider = "gemini"
        wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.5, amp=4000))
        with mock.patch.object(
            ctrl.interpreter,
            "interpret_audio",
            return_value=VoiceIntent(action=IntentAction.UNKNOWN, raw_text="포코야", wake_word_detected=True),
        ), mock.patch.object(ctrl, "listen_once") as mock_listen:
            ctrl.handle_continuous_wav(wav)
            mock_listen.assert_called_once_with(dry_run=False)

    def test_antialias_decimator_rejects_12khz_alias_and_preserves_1khz(self) -> None:
        # 12kHz at 48kHz would fold straight to 4kHz with naive decimation; FIR anti-alias must crush it
        hf_48k = _make_sine_pcm(12000.0, dur_sec=0.2, sample_rate=48000, amp=12000)
        voice_48k = _make_sine_pcm(1000.0, dur_sec=0.2, sample_rate=48000, amp=12000)

        dec_hf = AntiAliasDecimator48kTo16k()
        # Process in 20ms streaming sub-chunks (1920 bytes @ 48kHz mono) to verify boundary continuity
        hf_out = b"".join(dec_hf.process_48k_to_16k(hf_48k[i : i + 1920]) for i in range(0, len(hf_48k), 1920))

        dec_v = AntiAliasDecimator48kTo16k()
        v_out = b"".join(dec_v.process_48k_to_16k(voice_48k[i : i + 1920]) for i in range(0, len(voice_48k), 1920))

        rms_hf = chunk_rms(hf_out[640:])
        rms_v = chunk_rms(v_out[640:])
        self.assertGreater(rms_v, 7500.0)
        self.assertLess(rms_hf, rms_v * 0.05)  # > 26 dB stopband rejection

    def test_measure_pcm_peak_and_clip(self) -> None:
        pcm = struct.pack("<4h", 500, -31500, 32700, -1000)
        peak, ratio = measure_pcm_peak_and_clip(pcm, clip_level=30000)
        self.assertEqual(peak, 32700)
        self.assertAlmostEqual(ratio, 0.5, places=3)

    def test_wake_spotter_music_mode_filtering_and_confirmation(self) -> None:
        import json as _json

        class _FakeRec:
            def __init__(self, responses: list[tuple[bool, dict]]) -> None:
                self._responses = list(responses)
                self.resets = 0

            def AcceptWaveform(self, data: bytes) -> bool:
                return self._responses[0][0]

            def Result(self) -> str:
                return _json.dumps(self._responses.pop(0)[1])

            def PartialResult(self) -> str:
                return _json.dumps(self._responses.pop(0)[1])

            def Reset(self) -> None:
                self.resets += 1

        with mock.patch.dict(
            os.environ,
            {"VOICE_WAKE_ENGINE": "off", "VOICE_WAKE_TRIGGER_PHRASES": "hey poco,poco ya,poco box"},
        ):
            spotter = VoskWakeWordSpotter(music_confirm_chunks=2, music_min_confidence=0.6)

        # Bare 2-syllable 'poco' ignored in both quiet and music to prevent false-triggers
        self.assertIsNone(spotter._match_text("poco", music_playing=True))
        self.assertIsNone(spotter._match_text("poco", music_playing=False))
        self.assertEqual(spotter._match_text("poco ya", music_playing=True), "poco ya")
        self.assertEqual(spotter._match_text("poco ya", music_playing=False), "poco ya")

        # Require 2 consecutive partials during music; 1 transient blip must not fire
        spotter.available = True
        spotter._rec = _FakeRec([
            (False, {"partial": "poco ya"}),
            (False, {"partial": "[unk]"}),
            (False, {"partial": "poco ya"}),
            (False, {"partial": "poco ya"}),
        ])
        chunk = b"\x00\x01" * 160
        self.assertIsNone(spotter.accept_pcm16k(chunk, music_playing=True))
        self.assertIsNone(spotter.accept_pcm16k(chunk, music_playing=True))
        self.assertIsNone(spotter.accept_pcm16k(chunk, music_playing=True))
        self.assertEqual(spotter.accept_pcm16k(chunk, music_playing=True), "poco ya")

        # Stricter confirmation for vocal-prone 'hey poco' during music playback
        spotter2 = VoskWakeWordSpotter(
            music_confirm_chunks=3,
            music_min_confidence=0.70,
            trigger_phrases=("hey poco", "poco ya", "poco box"),
        )
        spotter2.available = True
        spotter2._last_trigger_time = 0.0  # Reset anti-spam cooldown for test
        spotter2._rec = _FakeRec([
            (False, {"partial": "hey poco"}),
            (False, {"partial": "hey poco"}),
            (False, {"partial": "hey poco"}),
            (False, {"partial": "hey poco"}),
        ])
        self.assertIsNone(spotter2.accept_pcm16k(chunk, music_playing=True))
        self.assertIsNone(spotter2.accept_pcm16k(chunk, music_playing=True))
        self.assertIsNone(spotter2.accept_pcm16k(chunk, music_playing=True))
        self.assertEqual(spotter2.accept_pcm16k(chunk, music_playing=True), "hey poco")

        # Low-confidence final result rejected during music; high-confidence accepted
        spotter._last_trigger_time = 0.0
        spotter._rec = _FakeRec([
            (True, {"text": "poco ya", "result": [{"word": "poco", "conf": 0.3}, {"word": "ya", "conf": 0.4}]}),
            (True, {"text": "poco ya", "result": [{"word": "poco", "conf": 0.9}, {"word": "ya", "conf": 0.85}]}),
        ])
        self.assertIsNone(spotter.accept_pcm16k(chunk, music_playing=True))
        self.assertEqual(spotter.accept_pcm16k(chunk, music_playing=True), "poco ya")

    def test_wake_korean_variants_normalize_to_poco_ya(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off"}):
            spotter = VoskWakeWordSpotter(
                trigger_phrases=("hey poco", "poco ya", "poco box")
            )
        ya_variants = [
            "포코야",
            "포코 야",
            "폭호야",
            "포코아",
            "포코얌",
            "포코약",
            "포코얘",
            "boco ya",
            "poko ya",
            "polco ya",
            "pork ya",
            "pocco ya",
            "poco yah",
            "poco ya ya",
            "poco ya poco ya",
        ]
        for variant in ya_variants:
            self.assertEqual(spotter._match_text(variant, music_playing=True), "poco ya", variant)
            self.assertEqual(spotter._match_text(variant, music_playing=False), "poco ya", variant)
        for variant in ("포코박스", "포코 박스", "포코박서", "포코박쓰"):
            self.assertEqual(spotter._match_text(variant, music_playing=True), "poco box", variant)
            self.assertEqual(spotter._match_text(variant, music_playing=False), "poco box", variant)
        for variant in ("헤이 포코", "헤이포코", "안녕 포코", "안녕포코"):
            self.assertEqual(spotter._match_text(variant, music_playing=False), "hey poco", variant)

    def test_wake_variant_confidence_matches_normalized_phrase(self) -> None:
        import json as _json

        class _FakeRec:
            def __init__(self, is_final: bool, payload: dict) -> None:
                self.is_final = is_final
                self.payload = payload

            def AcceptWaveform(self, data: bytes) -> bool:
                return self.is_final

            def Result(self) -> str:
                return _json.dumps(self.payload)

            def PartialResult(self) -> str:
                return _json.dumps(self.payload)

            def Reset(self) -> None:
                pass

        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off"}):
            spotter = VoskWakeWordSpotter(music_min_confidence=0.60)
        spotter.available = True
        spotter._rec = _FakeRec(
            True,
            {"text": "boco ya", "result": [{"word": "boco", "conf": 0.9}, {"word": "ya", "conf": 0.85}]},
        )
        chunk = b"\x00\x01" * 160
        self.assertEqual(spotter.accept_pcm16k(chunk, music_playing=True), "poco ya")

        spotter.reset()
        spotter._rec = _FakeRec(
            True,
            {"text": "boco ya", "result": [{"word": "boco", "conf": 0.3}, {"word": "ya", "conf": 0.4}]},
        )
        self.assertIsNone(spotter.accept_pcm16k(chunk, music_playing=True))

    def test_wake_music_min_conf_default_is_looser_than_quiet(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off"}, clear=False):
            os.environ.pop("VOICE_WAKE_MUSIC_MIN_CONF", None)
            os.environ.pop("VOICE_WAKE_MIN_CONF", None)
            spotter = VoskWakeWordSpotter()
        self.assertEqual(spotter.music_min_confidence, 0.65)
        self.assertEqual(spotter.quiet_min_confidence, 0.60)

        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off", "VOICE_WAKE_MIN_CONF": "0.65"}):
            spotter = VoskWakeWordSpotter()
        self.assertEqual(spotter.music_min_confidence, 0.65)
        self.assertEqual(spotter.quiet_min_confidence, 0.60)

    def test_wake_rms_window_preserves_speech_peak_across_kaldi_is_final_delay(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off", "VOICE_USE_AEC3": "0", "VOICE_USE_RNNOISE": "0"}):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)
        listener.music_playing = True
        listener.wake_ambient_rms = 468.1

        # Simulate user shouting '포코야' 1.0s (10 chunks) ago, followed by 9 chunks of trailing silence
        # True speech peak: 2395.7 RMS. Trailing silence: ~35.0 RMS.
        chunks_rms = [35.0] * 5 + [2395.7, 1051.5, 186.8] + [35.0] * 12
        for r in chunks_rms:
            listener._wake_rms_window.append(r)

        # 20-chunk window covers the entire 2.0s buffer so speech peak is NOT lost
        recent_peak = max(listener._wake_rms_window)
        self.assertAlmostEqual(recent_peak, 2395.7)
        self.assertTrue(listener.passes_wake_energy_gate(recent_peak))

    def test_rms_fallback_suppressed_during_music_when_wake_active(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off", "VOICE_USE_AEC3": "0", "VOICE_USE_RNNOISE": "0"}):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)
        listener.wake_spotter.available = True
        listener.music_playing = True
        self.assertFalse(listener.should_allow_rms_fallback())
        listener.music_playing = False
        self.assertTrue(listener.should_allow_rms_fallback())
        listener.music_playing = True
        listener.rms_fallback_during_music = True
        self.assertTrue(listener.should_allow_rms_fallback())

    def test_resample_stereo_pcm_and_aec3_graceful_fallback(self) -> None:
        # 480 stereo frames @ 48kHz (10ms) with L=2000, R=-4000 -> 160 stereo frames @ 16kHz
        stereo_48k = struct.pack("<" + "hh" * 480, *([2000, -4000] * 480))
        stereo_16k = resample_stereo_pcm(stereo_48k, src_rate=48000, dst_rate=16000)
        self.assertEqual(len(stereo_16k), 160 * 4)
        s = struct.unpack("<" + "hh" * 160, stereo_16k)
        self.assertEqual(s[0], 2000)
        self.assertEqual(s[1], -4000)

        # 44.1kHz -> 16kHz preserves stereo separation and expected frame count
        stereo_44k = struct.pack("<" + "hh" * 441, *([1500, -2500] * 441))
        stereo_16k_b = resample_stereo_pcm(stereo_44k, src_rate=44100, dst_rate=16000)
        self.assertEqual(len(stereo_16k_b), 160 * 4)

        # Without native .so, WebRTCAEC3Processor passes audio through untouched
        aec = WebRTCAEC3Processor(lib_path="/nonexistent/libpocobox_aec3.so")
        self.assertFalse(aec.available)
        cap = b"\x01\x02" * 160
        self.assertEqual(aec.process_chunk(cap, stereo_16k), cap)

    def test_streaming_resampler_preserves_fractional_phase_across_chunks(self) -> None:
        chunk_sizes = [1, 17, 440, 441, 442, 883, 1000, 2, 3, 1200]
        frames = []
        for i in range(sum(chunk_sizes)):
            left = int(10000 * math.sin(2 * math.pi * 997 * i / 44100))
            right = int(8000 * math.cos(2 * math.pi * 1234 * i / 44100))
            frames.extend((left, right))
        pcm = struct.pack(f"<{len(frames)}h", *frames)

        resampler = StatefulStereoResampler()
        outputs = []
        offset = 0
        for size in chunk_sizes:
            outputs.append(resampler.process(pcm[offset * 4 : (offset + size) * 4], 44100))
            offset += size
        actual = array.array("h")
        actual.frombytes(b"".join(outputs))

        expected = array.array("h")
        pos_num = 0
        while pos_num // 16000 + 1 < len(frames) // 2:
            idx = pos_num // 16000
            frac = (pos_num % 16000) / 16000
            for channel in range(2):
                first = frames[idx * 2 + channel]
                second = frames[(idx + 1) * 2 + channel]
                expected.append(int(round(first + (second - first) * frac)))
            pos_num += 44100
        self.assertEqual(actual, expected)
        self.assertEqual(resampler.dropped_remainder_frames, 0)

    def test_streaming_decimator_carries_remainder_and_stereo_phase(self) -> None:
        resampler = StatefulStereoResampler()
        outputs = []
        for chunk_index in range(10):
            frames = []
            for i in range(961):
                absolute = chunk_index * 961 + i
                frames.extend((absolute % 30000, -(absolute % 30000)))
            outputs.append(resampler.process(struct.pack(f"<{len(frames)}h", *frames), 48000))

        self.assertEqual(sum(len(out) // 4 for out in outputs), 9610 // 3)
        self.assertEqual(resampler.carried_remainder_frames, 1)
        self.assertEqual(resampler.dropped_remainder_frames, 0)
        first = array.array("h")
        first.frombytes(outputs[0])
        self.assertEqual(first[:2], array.array("h", [1, -1]))

    def test_reference_padding_counters(self) -> None:
        client = SqueezeliteVisClient(lib_path="/nonexistent/libpocobox_aec3.so")
        client.is_playing = True
        client._fifo.extend(b"\x01\x00" * 2)
        with mock.patch.object(client, "poll_reference", return_value=None):
            padded = client.pull_16k_stereo(160)
        self.assertEqual(len(padded), 640)
        self.assertEqual(client.fifo_underruns, 1)
        self.assertEqual(client.zero_padding_frames, 159)
        self.assertEqual(client.reference_status()["dropped_remainder_frames"], 0)

    def test_decoy_phrases_rejected_and_wake_energy_gate_blocks_reverb(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off"}):
            spotter = VoskWakeWordSpotter()
        # False-positive magnets must NEVER trigger (incl. low-precision 'hey poco' / 'poco box' kept as decoys)
        for decoy in ("boko ya", "coco ya", "ok coco", "hey coco", "coco box", "poker ya", "okay", "vocal", "local", "hey poco", "poco box"):
            self.assertIsNone(spotter._match_text(decoy, music_playing=True), f"decoy should not match: {decoy}")
            self.assertIsNone(spotter._match_text(decoy, music_playing=False), f"decoy should not match: {decoy}")
        # Legitimate wake phrase still matches
        self.assertEqual(spotter._match_text("poco ya", music_playing=True), "poco ya")
        # Korean '포코야' / '포코아' transcribed as 'poco a' matches 'poco ya', while 'poco a poco' remains a decoy
        self.assertEqual(spotter._match_text("poco a", music_playing=True), "poco ya")
        self.assertIsNone(spotter._match_text("poco a poco", music_playing=True))

        # Energy/SNR gate blocks weak residual music
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off", "VOICE_USE_AEC3": "0", "VOICE_USE_RNNOISE": "0"}):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)
        listener.music_playing = True
        listener.wake_ambient_rms = 300.0
        self.assertFalse(listener.passes_wake_energy_gate(174.5))
        self.assertFalse(listener.passes_wake_energy_gate(315.0))  # 315 < 300 * 1.08 = 324 and diff=15 < 25
        self.assertTrue(listener.passes_wake_energy_gate(450.0))

        # AEC3-active music playback loosens the gate further because echo is already cancelled (even at 2.0 dB)
        class _FakeAec:
            available = True
            active = True
            echo_reduction_db = 2.0

        listener.aec3 = _FakeAec()  # type: ignore[assignment]
        self.assertTrue(listener.passes_wake_energy_gate(320.0))  # >= 300 * 1.01 = 303 with AEC
        self.assertFalse(listener.passes_wake_energy_gate(302.0))  # < 303 and diff=2 < 8 even with AEC

    def test_telemetry_logging_clip_relabeling_and_recommendations(self) -> None:
        import tempfile
        from voice_control.telemetry import VoiceTelemetryLogger

        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "telemetry.jsonl"
            clips_dir = Path(td) / "clips"
            tel = VoiceTelemetryLogger(path=log_path, clips_dir=clips_dir)

            # Save a pending wake clip and relabel it to fp / tp
            wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.3, amp=4000))
            pending = tel.save_wake_clip(wav, "pending", {"phrase": "coco ya", "music_playing": True, "snr_ratio": 1.3})
            self.assertIsNotNone(pending)
            moved = tel.relabel_wake_clip(pending, "fp", {"fp_reason": "timeout_no_speech"})
            self.assertIsNotNone(moved)
            self.assertTrue(Path(moved).exists())
            self.assertEqual(Path(moved).parent.name, "fp")

            # Record synthetic TP/FP distribution and verify statistical analyzer + recommendations
            for _ in range(5):
                tel.record("wake_timeout_false_alarm", phrase="coco ya", music_playing=True, snr_ratio=1.3, confidence=0.65)
            for _ in range(5):
                tel.record("wake_command_ok", phrase="poco ya", music_playing=True, snr_ratio=2.4, confidence=0.88, aec3_active=True, aec3_reduction_db=18.5)
            tel.record("wake_rejected_energy", phrase="poco ya", music_playing=True, snr_ratio=0.7)

            # Save command clips and verify listing & pruning
            cmd_wav = pcm_to_wav_bytes(_make_sine_pcm(800.0, dur_sec=0.5, amp=5000))
            saved_cmd = tel.save_command_clip(cmd_wav, "now_playing", {"transcript": "지금 노래 뭐야", "ok": True})
            self.assertIsNotNone(saved_cmd)
            self.assertTrue(Path(saved_cmd).exists())
            clips = tel.list_command_clips(limit=10)
            self.assertEqual(len(clips), 1)
            self.assertEqual(clips[0]["action"], "now_playing")
            self.assertEqual(clips[0]["transcript"], "지금 노래 뭐야")
            self.assertTrue(clips[0]["wav_exists"])

            summary = tel.summarize(hours=24.0)
            self.assertEqual(summary["wake_true_positives"], 5)
            self.assertEqual(summary["wake_false_alarms"], 5)
            self.assertEqual(summary["wake_gates_rejected"], 1)
            self.assertAlmostEqual(summary["wake_precision"], 0.5, places=3)
            self.assertEqual(summary["by_phrase"]["coco ya"]["fp"], 5)
            self.assertTrue(any("coco ya" in r for r in summary["recommendations"]))
            self.assertTrue(any("VOICE_WAKE_SNR_RATIO" in r for r in summary["recommendations"]))
            self.assertTrue(any("VOICE_WAKE_MIN_CONF" in r for r in summary["recommendations"]))

    def test_telemetry_files_are_private_and_existing_modes_normalized(self) -> None:
        import tempfile
        from voice_control.telemetry import VoiceTelemetryLogger

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log_path = root / "telemetry.jsonl"
            clips_dir = root / "clips"
            pending_dir = clips_dir / "pending"
            command_dir = root / "command_clips"
            pending_dir.mkdir(parents=True)
            command_dir.mkdir()
            for directory in (clips_dir, pending_dir, command_dir):
                directory.chmod(0o755)
            old_wav = pending_dir / "old.wav"
            old_json = pending_dir / "old.json"
            old_wav.write_bytes(b"wav")
            old_json.write_text("{}")
            log_path.write_text("{}\n")
            for path in (old_wav, old_json, log_path):
                path.chmod(0o644)

            tel = VoiceTelemetryLogger(path=log_path, clips_dir=clips_dir)
            for directory in (root, clips_dir, pending_dir, command_dir):
                self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            for path in (old_wav, old_json, log_path):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

            wav = pcm_to_wav_bytes(_make_sine_pcm(1000.0, dur_sec=0.1, amp=4000))
            pending = tel.save_wake_clip(wav, "pending", {"phrase": "poco ya"})
            moved = tel.relabel_wake_clip(pending, "tp")
            command = tel.save_command_clip(wav, "pause", {"transcript": "멈춰"})
            tel.record("wake_command_ok", phrase="poco ya")
            for path in (Path(moved), Path(moved).with_suffix(".json"), Path(command), Path(command).with_suffix(".json"), log_path):
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(Path(moved).parent.stat().st_mode & 0o777, 0o700)

            fresh_root = root / "fresh"
            fresh = VoiceTelemetryLogger(path=fresh_root / "telemetry.jsonl", clips_dir=fresh_root / "wake")
            fresh_pending = Path(fresh.save_wake_clip(wav, "pending", {"phrase": "poco ya"}))
            for directory in (fresh_root, fresh_root / "wake", fresh_pending.parent):
                self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            self.assertEqual(fresh_pending.stat().st_mode & 0o777, 0o600)

    def test_telemetry_tuning_recommendations_require_representative_samples(self) -> None:
        from voice_control.telemetry import summarize_events

        events = [
            {
                "event": "wake_timeout_false_alarm",
                "phrase": "poco ya",
                "music_playing": True,
                "snr_ratio": 3.0,
                "confidence": 0.65,
            }
            for _ in range(10)
        ]
        events.extend(
            {
                "event": "wake_command_ok",
                "phrase": "poco ya",
                "music_playing": True,
                "snr_ratio": 6.0,
                "confidence": 0.9,
            }
            for _ in range(2)
        )

        recommendations = summarize_events(events)["recommendations"]
        self.assertTrue(any("오탐이 많음" in item for item in recommendations))
        self.assertTrue(any("수집 후 조정 검토" in item for item in recommendations))
        self.assertFalse(any("트리거 화이트리스트" in item for item in recommendations))
        self.assertFalse(any("VOICE_WAKE_SNR_RATIO" in item for item in recommendations))
        self.assertFalse(any("VOICE_WAKE_MIN_CONF" in item for item in recommendations))

    def test_runtime_config_reset_defaults_restores_all_values(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "CONTINUOUS_LISTEN": "1",
                "VOICE_WAKE_ENGINE": "off",
                "VOICE_USE_AEC3": "0",
                "VOICE_USE_RNNOISE": "0",
                "VOICE_VAD_THRESHOLD": "40.0",
                "VOICE_PLAYING_VAD_THRESHOLD": "180.0",
                "VOICE_PLAYING_MULTIPLIER": "2.1",
                "VOICE_DUCK_VOLUME": "18",
                "VOICE_DUCK_ENABLED": "1",
                "REQUIRE_WAKE_WORD": "1",
                "VOICE_RMS_FALLBACK_DURING_MUSIC": "0",
            },
        ):
            ctrl = VoiceController()
        ctrl.update_runtime_config({
            "quiet_threshold": 320,
            "playing_threshold": 550,
            "multiplier": 4.2,
            "duck_volume": 45,
            "duck_enabled": False,
            "require_wake_word": False,
            "rms_fallback_during_music": True,
        })
        self.assertEqual(ctrl.vad_threshold, 320.0)
        self.assertFalse(ctrl.duck_enabled)
        self.assertTrue(ctrl.continuous_listener.rms_fallback_during_music)

        res = ctrl.update_runtime_config({"reset_defaults": True})
        self.assertTrue(res["ok"])
        self.assertTrue(res["reset"])
        self.assertEqual(ctrl.vad_threshold, 40.0)
        self.assertEqual(ctrl.duck_volume, 18)
        self.assertTrue(ctrl.duck_enabled)
        self.assertTrue(ctrl.require_wake_word)
        self.assertEqual(ctrl.continuous_listener.min_threshold, 40.0)
        self.assertEqual(ctrl.continuous_listener.playing_min_threshold, 180.0)
        self.assertAlmostEqual(ctrl.continuous_listener.playing_multiplier, 2.1)
        self.assertFalse(ctrl.continuous_listener.rms_fallback_during_music)

    def test_select_internal_speaker_sink_ignores_usb_dac_and_headphones(self) -> None:
        from voice_control.feedback import select_internal_speaker_sink

        sample = (
            "0\talsa_output.usb-Burr-Brown_from_TI_USB_Audio_DAC-00.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 44100Hz\tIDLE\n"
            "1\talsa_output.platform-sound.Voice_Call__Headphones__sink\tmodule-alsa-card.c\ts16le 2ch 44100Hz\tSUSPENDED\n"
            "2\talsa_output.platform-sound.Voice_Call__Speaker__sink\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tIDLE\n"
        )
        self.assertEqual(
            select_internal_speaker_sink(sample),
            "alsa_output.platform-sound.Voice_Call__Speaker__sink",
        )

    def test_speaker_and_voice_prefs_update_persist_and_reset(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            prefs_file = Path(td) / "voice_prefs.json"
            with mock.patch.dict(
                os.environ,
                {"CONTINUOUS_LISTEN": "0", "VOICE_PREFS_FILE": str(prefs_file)},
            ), mock.patch("voice_control.daemon.get_internal_speaker_volume", return_value=100), mock.patch(
                "voice_control.daemon.set_internal_speaker_volume", side_effect=lambda v: max(0, min(150, int(v)))
            ):
                ctrl = VoiceController()
                res = ctrl.update_runtime_config({
                    "speaker_volume": 75,
                    "chime_volume_pct": 40,
                    "tts_voice": "ko-KR-InJoonNeural",
                    "tts_rate_pct": 10,
                    "tts_pitch_hz": -3,
                    "enable_chime": False,
                    "enable_tts": True,
                })
                self.assertTrue(res["ok"])
                self.assertEqual(ctrl.speaker_volume, 75)
                self.assertEqual(ctrl.tts_voice, "ko-KR-InJoonNeural")
                self.assertEqual(ctrl.tts_rate_pct, 10)
                self.assertEqual(ctrl.tts_pitch_hz, -3)
                self.assertFalse(ctrl.enable_chime)
                self.assertTrue(prefs_file.exists())

                # Reload into a new controller to confirm persistence
                ctrl2 = VoiceController()
                self.assertEqual(ctrl2.speaker_volume, 75)
                self.assertEqual(ctrl2.tts_voice, "ko-KR-InJoonNeural")
                self.assertEqual(ctrl2.tts_rate_pct, 10)

                # Reset speaker/voice defaults
                r2 = ctrl2.update_runtime_config({"reset_speaker_defaults": True})
                self.assertTrue(r2["ok"])
                self.assertEqual(ctrl2.speaker_volume, 100)
                self.assertEqual(ctrl2.tts_rate_pct, 0)
                self.assertEqual(ctrl2.tts_pitch_hz, 0)
                self.assertTrue(ctrl2.enable_chime)

    def test_local_wake_verifier_phrase_matching_and_queue(self) -> None:
        from voice_control.continuous_listener import LocalWakeVerifier

        # Matching wake variants
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("포코야."), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("코코야"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("포코향"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("포코아"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("포코양"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("뽀코야"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("보코야"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("포고야"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("고야."), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("헤이 포코!"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("hey poco!"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("오케이 포코"), "poco ya")
        self.assertEqual(LocalWakeVerifier.match_wake_phrase("안녕 포코"), "poco ya")

        # Decoys and non-wake speech
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("안녕하세요"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("그."))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("알았어"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("피아노 협주곡 1번"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("갈 거야"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("최고야"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("뭐야?"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("덥구야"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("복구요"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("바꾸요"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("카고야"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase("그렇고 말고"))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase(""))
        self.assertIsNone(LocalWakeVerifier.match_wake_phrase(None))

        # Test queue submission and worker loop with mock STT
        wake_calls: list[tuple[str, str, float, float, float]] = []

        def on_wake(phrase: str, text: str, stt_ms: float, peak: float, amb: float) -> None:
            wake_calls.append((phrase, text, stt_ms, peak, amb))

        verifier = LocalWakeVerifier(
            stt_url="http://127.0.0.1:8766",
            enabled=True,
            on_wake=on_wake,
        )

        fake_resp = json.dumps({"text": "포코야."}).encode("utf-8")
        with mock.patch("voice_control.continuous_listener.create_local_session", return_value=None), \
             mock.patch("voice_control.continuous_listener.open_local_url") as mock_url:
            mock_cm = mock.MagicMock()
            mock_cm.read.return_value = fake_resp
            mock_url.return_value.__enter__.return_value = mock_cm

            # Submit 1600 samples (0.1s PCM)
            pcm = struct.pack("<160h", *([1000] * 160))
            submitted = verifier.submit(pcm, peak_rms=500.0, ambient_rms=50.0)
            self.assertTrue(submitted)

            # Wait briefly for worker loop to invoke callback
            time.sleep(0.1)

        self.assertGreaterEqual(len(wake_calls), 1)
        self.assertEqual(wake_calls[0][0], "poco ya")
        self.assertEqual(wake_calls[0][1], "포코야.")
        self.assertEqual(wake_calls[0][3], 500.0)

        verifier.close()

    def test_parse_active_monitor_source_prefers_running_sink(self) -> None:
        sinks = (
            "0\talsa_output.platform-sound.Voice_Call__Speaker__sink\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tIDLE\n"
            "1\talsa_output.usb-DAC.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tRUNNING\n"
        )
        self.assertEqual(
            parse_active_monitor_source(sinks, "alsa_output.platform-sound.Voice_Call__Speaker__sink"),
            "alsa_output.usb-DAC.analog-stereo.monitor",
        )
        self.assertEqual(
            parse_active_monitor_source(sinks, "alsa_output.usb-DAC.analog-stereo"),
            "alsa_output.usb-DAC.analog-stereo.monitor",
        )
        idle = "0\talsa_output.speaker\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tIDLE\n"
        self.assertEqual(parse_active_monitor_source(idle, "alsa_output.speaker"), "alsa_output.speaker.monitor")
        self.assertIsNone(parse_active_monitor_source(""))

    def test_pulse_monitor_reference_fifo_and_underrun(self) -> None:
        client = PulseMonitorReferenceClient(target_rate=16000, source_name="alsa_output.usb-DAC")
        self.assertEqual(client.source_name, "alsa_output.usb-DAC.monitor")
        with mock.patch.object(client, "_detect_source", return_value=None):
            self.assertIsNone(client.pull_16k_stereo(160))
        client.active = True
        client._fifo.extend(b"\x01\x00\x02\x00" * 160)
        out = client.pull_16k_stereo(160)
        self.assertEqual(len(out), 640)
        self.assertEqual(out[:4], b"\x01\x00\x02\x00")
        self.assertEqual(client.fifo_underruns, 0)
        padded = client.pull_16k_stereo(160)
        self.assertEqual(padded, b"\x00" * 640)
        self.assertEqual(client.fifo_underruns, 1)
        self.assertEqual(client.zero_padding_frames, 160)

    def test_pulse_monitor_start_builds_parecord_command(self) -> None:
        fake_proc = mock.MagicMock()
        fake_proc.stdout.read.return_value = b""
        calls: list[list[str]] = []

        def fake_popen(cmd, **kwargs):
            calls.append(cmd)
            return fake_proc

        client = PulseMonitorReferenceClient(target_rate=16000, source_name="sink.monitor", _popen=fake_popen)
        self.assertTrue(client._start("sink.monitor"))
        cmd = calls[0]
        self.assertEqual(cmd[0], "parecord")
        self.assertIn("--rate=16000", cmd)
        self.assertIn("--channels=2", cmd)
        self.assertEqual(cmd[cmd.index("--device") + 1], "sink.monitor")
        client.stop()

    def test_adaptive_delay_estimator_tracks_sources_independently(self) -> None:
        import random

        rng = random.Random(7)
        amps = [rng.randint(300, 8000) for _ in range(320)]

        def make_chunk(chunk_idx: int, delay_frames: int, channels: int) -> bytes:
            out: list[int] = []
            for j in range(2):
                idx = chunk_idx * 2 + j - delay_frames
                a = amps[idx % len(amps)] if idx >= 0 else 0
                out.extend([a] * (160 * channels))
            return struct.pack(f"<{len(out)}h", *out)

        est = AdaptiveDelayEstimator(default_delay_ms=150, min_hold_sec=0.0)
        for ci in range(100):
            est.feed(make_chunk(ci, 12, 1), make_chunk(ci, 0, 2), ci * 0.02, "vis")
        self.assertAlmostEqual(est.current_delay_ms, 120, delta=10)
        self.assertEqual(est.source_delays.get("vis"), est.current_delay_ms)

        est.set_source("pulse")
        self.assertEqual(est.current_delay_ms, 150)
        for ci in range(100):
            est.feed(make_chunk(ci, 6, 1), make_chunk(ci, 0, 2), ci * 0.02, "pulse")
        self.assertAlmostEqual(est.current_delay_ms, 60, delta=10)
        self.assertAlmostEqual(est.source_delays["vis"], 120, delta=10)
        self.assertAlmostEqual(est.source_delays["pulse"], 60, delta=10)

        est.set_source("vis")
        self.assertAlmostEqual(est.current_delay_ms, est.source_delays["vis"], delta=0)
        est.set_manual_delay(180)
        self.assertEqual(est.current_delay_ms, 180)

        # Silent render yields no confident estimate
        silent = AdaptiveDelayEstimator(default_delay_ms=150)
        silence = b"\x00" * 1280
        cap = struct.pack("<" + "h" * 320, *([2000] * 320))
        for ci in range(60):
            silent.feed(cap, silence, ci * 0.02, "vis")
        self.assertEqual(silent.current_delay_ms, 150)

    def test_refresh_music_state_honors_youtube_browser_playback(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_WAKE_ENGINE": "off", "VOICE_USE_AEC3": "0", "VOICE_USE_RNNOISE": "0"}):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None, is_music_playing_fn=lambda: True)

        class _FakeVis:
            connected = True
            is_playing = False

        listener.vis_client = _FakeVis()  # type: ignore[assignment]
        listener._refresh_music_state(100.0)
        self.assertTrue(listener.music_playing)

        # Squeezelite playing takes precedence over app-level callback
        listener.is_music_playing_fn = lambda: False
        listener.vis_client.is_playing = True
        listener._refresh_music_state(101.0)
        self.assertTrue(listener.music_playing)

        # Transition playing -> paused re-checks immediately
        listener.vis_client.is_playing = False
        listener._refresh_music_state(101.1)
        self.assertFalse(listener.music_playing)

    def test_chunk_uses_pulse_monitor_reference_when_vis_not_playing(self) -> None:
        with mock.patch.dict(os.environ, {
            "VOICE_STT_USE_RAW_BANDPASS": "1",
            "VOICE_USE_AEC3": "1",
            "VOICE_USE_RNNOISE": "0",
            "VOICE_LOCAL_STT_WAKE": "0",
            "VOICE_AEC3_ADAPTIVE_DELAY": "0",
        }):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)

        class _FakeAec:
            available = True
            active = True
            echo_reduction_db = 0.0
            delay_ms = 150

            def __init__(self) -> None:
                self.refs: list[bytes | None] = []
                self.delays: list[int] = []

            def set_delay_ms(self, value: int) -> None:
                self.delay_ms = value
                self.delays.append(value)

            def process_chunk(self, cap: bytes, ref: bytes | None) -> bytes:
                self.refs.append(ref)
                return cap

            def close(self) -> None:
                pass

        class _FakeVis:
            connected = True
            is_playing = False

            def pull_16k_stereo(self, n: int) -> bytes | None:
                return None

            def close(self) -> None:
                pass

        class _FakePulse:
            active = True

            def __init__(self) -> None:
                self.pulls = 0
                self.stop_calls = 0

            def pull_16k_stereo(self, n: int) -> bytes:
                self.pulls += 1
                return b"\x01\x00\x02\x00" * n

            def stop(self) -> None:
                self.active = False
                self.stop_calls += 1

            def close(self) -> None:
                pass

            def status_dict(self) -> dict:
                return {"active": self.active}

        fake_aec = _FakeAec()
        fake_pulse = _FakePulse()
        listener.aec3 = fake_aec  # type: ignore[assignment]
        listener.vis_client = _FakeVis()  # type: ignore[assignment]
        listener.pulse_ref = fake_pulse  # type: ignore[assignment]
        listener.music_playing = True
        listener.delay_estimator = None

        subchunk = struct.pack("<" + "hh" * 960, *([2000, 2000] * 960))
        mock_proc = mock.MagicMock()
        mock_proc.stdout.read.side_effect = [subchunk] * 5 + [b""]
        listener._read_clean_16k_chunk(mock_proc)
        self.assertEqual(fake_pulse.pulls, 5)
        self.assertEqual(len(fake_aec.refs), 5)
        self.assertTrue(all(r is not None and len(r) == 1280 for r in fake_aec.refs))

        # VISEXPORT playing takes priority and stops the Pulse monitor capture
        class _FakeVisPlaying(_FakeVis):
            is_playing = True

            def pull_16k_stereo(self, n: int) -> bytes:
                return b"\x03\x00\x04\x00" * n

        listener.vis_client = _FakeVisPlaying()  # type: ignore[assignment]
        fake_pulse.active = True
        mock_proc2 = mock.MagicMock()
        mock_proc2.stdout.read.side_effect = [subchunk] * 5 + [b""]
        listener._read_clean_16k_chunk(mock_proc2)
        self.assertEqual(fake_pulse.pulls, 5)
        self.assertGreaterEqual(fake_pulse.stop_calls, 1)
        self.assertEqual(fake_aec.refs[-1][:4], b"\x03\x00\x04\x00")
        listener.stop()

    def test_stt_path_bypasses_aec3_with_raw_bandpass(self) -> None:
        with mock.patch.dict(os.environ, {
            "VOICE_STT_USE_RAW_BANDPASS": "1",
            "VOICE_USE_AEC3": "1",
            "VOICE_USE_RNNOISE": "0",
            "VOICE_LOCAL_STT_WAKE": "0",
        }):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)

        self.assertTrue(listener.stt_use_raw_bandpass)

        # Mock proc with 48k stereo audio
        # 100ms = 5 subchunks of 3840 bytes (48k stereo)
        subchunk_bytes = 3840
        stereo_48k = struct.pack("<" + "hh" * 960, *([2000, 2000] * 960))
        full_chunk = stereo_48k * 5

        mock_proc = mock.MagicMock()
        mock_proc.stdout.read.side_effect = [stereo_48k, stereo_48k, stereo_48k, stereo_48k, stereo_48k, b""]

        raw_pcm, wake_pcm, stt_pcm = listener._read_clean_16k_chunk(mock_proc)
        self.assertEqual(len(raw_pcm), 3200)  # 1600 samples @ 16kHz mono = 100ms
        self.assertEqual(len(wake_pcm), 3200)
        self.assertEqual(len(stt_pcm), 3200)

        # With stt_use_raw_bandpass=True, stt_pcm is processed through stt_bandpass directly from clean16
        # without being touched by AEC3
        self.assertIsNotNone(listener.stt_bandpass)
        listener.stop()

    # ── AEC3 adaptive-delay hysteresis (ticking prevention) ──────────────

    def _make_delayed_chunks(self, rng: "random.Random", n_chunks: int, delay_frames: int, channels: int) -> list:
        amps = [rng.randint(300, 8000) for _ in range(400)]
        chunks = []
        for ci in range(n_chunks):
            out: list[int] = []
            for j in range(channels):
                idx = ci * 2 + j - delay_frames
                a = amps[idx % len(amps)] if idx >= 0 else 0
                out.extend([a] * 160)
            chunks.append(struct.pack(f"<{len(out)}h", *out))
        return chunks

    def test_adaptive_delay_hysteresis_suppresses_small_flips(self) -> None:
        """Changes below min_delta_ms are suppressed; delay stays at default."""
        import random

        rng = random.Random(1)
        capture = self._make_delayed_chunks(rng, 200, 12, 1)
        render = self._make_delayed_chunks(rng, 200, 0, 2)

        # min_delta_ms=1000: no realistic estimate can exceed this, so every
        # change is suppressed and the delay stays at the default.
        est = AdaptiveDelayEstimator(
            default_delay_ms=150,
            min_delta_ms=1000,
            min_hold_sec=0.0,
            min_confidence=0.0,
            min_prominence=0.0,
        )
        for ci in range(200):
            est.feed(capture[ci], render[ci], ci * 0.02, "vis")
        self.assertEqual(est.current_delay_ms, 150)
        self.assertGreater(est.delay_suppressed_count, 0)

    def test_adaptive_delay_hysteresis_applies_large_change(self) -> None:
        """A change larger than min_delta_ms is applied despite hysteresis."""
        import random

        rng = random.Random(2)
        capture = self._make_delayed_chunks(rng, 200, 50, 1)
        render = self._make_delayed_chunks(rng, 200, 0, 2)

        est = AdaptiveDelayEstimator(
            default_delay_ms=150,
            min_delta_ms=1,
            min_hold_sec=0.0,
            min_confidence=0.0,
            min_prominence=0.0,
        )
        for ci in range(200):
            est.feed(capture[ci], render[ci], ci * 0.02, "vis")
        # A far-from-default delay produces a change well above min_delta_ms=1.
        self.assertNotEqual(est.current_delay_ms, 150)
        self.assertGreater(est.delay_change_count, 0)

    def test_adaptive_delay_hysteresis_enforces_min_hold_sec(self) -> None:
        """Even a confident large change is suppressed within min_hold_sec."""
        import random

        rng = random.Random(3)
        capture = self._make_delayed_chunks(rng, 200, 50, 1)
        render = self._make_delayed_chunks(rng, 200, 0, 2)

        est = AdaptiveDelayEstimator(
            default_delay_ms=150,
            min_delta_ms=1,
            min_hold_sec=10.0,
            update_interval_sec=0.0,
            min_confidence=0.0,
            min_prominence=0.0,
        )
        # Feed enough to produce at least one applied change.
        for ci in range(200):
            est.feed(capture[ci], render[ci], ci * 0.02, "vis")
        changes_after_feed = est.delay_change_count
        # Simulate a recent change: set _last_update and _last_change_time so
        # the hold window is active for the next feeds (all within 10s).
        est._last_update = 1000.0
        est._last_change_time = 1000.0
        suppressed_before = est.delay_suppressed_count
        for ci in range(200):
            est.feed(capture[ci], render[ci], 1000.0 + ci * 0.01, "vis")
        self.assertEqual(est.delay_change_count, changes_after_feed)
        self.assertGreater(est.delay_suppressed_count, suppressed_before)

    def test_adaptive_delay_hysteresis_status_dict(self) -> None:
        est = AdaptiveDelayEstimator(default_delay_ms=150, min_delta_ms=5, min_hold_sec=3.0)
        st = est.status_dict()
        self.assertIn("delay_change_count", st)
        self.assertIn("delay_suppressed_count", st)
        self.assertIn("min_hold_sec", st)
        self.assertIn("min_delta_ms", st)
        self.assertEqual(st["min_hold_sec"], 3.0)
        self.assertEqual(st["min_delta_ms"], 5)

    # ── Pulse monitor reference restart backoff / upper limit ────────────

    def test_pulse_monitor_reference_restart_backoff(self) -> None:
        def fake_popen(cmd, **kwargs):
            proc = mock.MagicMock()
            proc.stdout.read.return_value = b""
            return proc

        client = PulseMonitorReferenceClient(
            target_rate=16000,
            source_name="alsa_output.usb-DAC.monitor",
            max_restarts=3,
            restart_backoff_sec=2.0,
            _popen=fake_popen,
        )
        # First start succeeds.
        self.assertTrue(client._start("alsa_output.usb-DAC.monitor"))
        self.assertEqual(client.restarts, 1)

        # Immediate re-start within backoff window should be suppressed.
        self.assertFalse(client._start("alsa_output.usb-DAC.monitor"))
        self.assertEqual(client.restarts, 1)

        # After max_restarts, give up. Bypass backoff for restarts 2 and 3.
        client._last_restart_time = 0.0
        self.assertTrue(client._start("alsa_output.usb-DAC.monitor"))  # restart 2
        client._last_restart_time = 0.0
        self.assertTrue(client._start("alsa_output.usb-DAC.monitor"))  # restart 3
        client._last_restart_time = 0.0
        self.assertFalse(client._start("alsa_output.usb-DAC.monitor"))  # would be 4 > max_restarts=3
        self.assertTrue(client.restart_give_up)
        client.stop()

    def test_pulse_monitor_reference_degraded_status(self) -> None:
        client = PulseMonitorReferenceClient(target_rate=16000, source_name="alsa_output.usb-DAC.monitor")
        client.fifo_underruns = 2000
        st = client.status_dict()
        self.assertTrue(st["degraded"])
        self.assertFalse(st["restart_give_up"])

        client.restart_give_up = True
        st = client.status_dict()
        self.assertTrue(st["degraded"])
        self.assertTrue(st["restart_give_up"])

    def test_continuous_listener_status_audio_degraded(self) -> None:
        with mock.patch.dict(os.environ, {"VOICE_USE_AEC3": "0", "VOICE_USE_RNNOISE": "0"}):
            listener = ContinuousVoiceListener(on_utterance=lambda b: None)

        # Not degraded by default.
        st = listener.status_dict()
        self.assertFalse(st.get("audio_degraded", True))

        # Simulate pulse reference degraded.
        class _FakePulseRef:
            def status_dict(self):
                return {"active": False, "restarts": 50, "degraded": True}

            def close(self):
                pass

        class _FakeVis:
            connected = False
            current_rate = 0

            def reference_status(self):
                return {"fifo_underruns": 0, "degraded": False}

            def close(self):
                pass

        listener.pulse_ref = _FakePulseRef()  # type: ignore[assignment]
        listener.vis_client = _FakeVis()  # type: ignore[assignment]
        st = listener.status_dict()
        self.assertTrue(st["audio_degraded"])
        listener.stop()


if __name__ == "__main__":
    unittest.main()
