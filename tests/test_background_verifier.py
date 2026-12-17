"""Regression tests for BackgroundVerifier mismatch log-level routing.

Both-failure mismatches (recorded ok=False AND re-interpretation ok=False) are
downgraded to DEBUG because the label difference is not actionable, while real
mismatches (ok/failure disagreement or label mismatch while ok) keep WARNING.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.asr_eval import AsrEvalStore  # noqa: E402
from voice_control.background_verifier import BackgroundVerifier  # noqa: E402
from voice_control.intent_schema import IntentAction  # noqa: E402


class _StubTelemetry:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def record(self, event: str, **fields) -> dict:
        self.events.append((event, fields))
        return {"event": event}


def _make_intent(action: IntentAction, raw_text: str = "", confidence: float = 0.0):
    return mock.Mock(
        action=action,
        confidence=confidence,
        provider="local",
        raw_text=raw_text,
    )


class TestBackgroundVerifierMismatchLogging(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.clips_dir = Path(self._tmp.name)
        self.telemetry = _StubTelemetry()
        self.interpreter = mock.Mock()
        # Real learner with an isolated path; corrections should not trigger
        # for these cases, so it stays untouched.
        self.learner_path = Path(self._tmp.name) / "learning" / "corrections.json"
        self.learner_path.parent.mkdir(parents=True, exist_ok=True)

    def _make_verifier(self) -> BackgroundVerifier:
        return BackgroundVerifier(
            interpreter=self.interpreter,
            telemetry=self.telemetry,
            clips_dir=self.clips_dir,
            learning_path=self.learner_path,
            scan_interval_sec=60.0,
            max_clips_per_scan=10,
            min_age_sec=0.0,
            enabled=False,
            eval_store=AsrEvalStore(self.clips_dir / "asr_eval" / "records.jsonl"),
        )

    def _write_clip(self, stem: str, meta: dict) -> None:
        wav_path = self.clips_dir / f"{stem}.wav"
        wav_path.write_bytes(b"RIFF\x24\x00\x00\x00WAVE")
        jf = self.clips_dir / f"{stem}.json"
        jf.write_text(json.dumps(meta), encoding="utf-8")
        # Age the metadata so the clip is not skipped as "still being written".
        old = os.path.getmtime(jf) - 120.0
        os.utime(jf, (old, old))
        os.utime(wav_path, (old, old))

    def test_reinterpretation_disables_cloud_fallback(self) -> None:
        self._write_clip("clip00", {"action": "unknown", "ok": False, "transcript": "질문"})
        self.interpreter.interpret_audio.return_value = _make_intent(IntentAction.UNKNOWN, raw_text="질문")
        verifier = self._make_verifier()

        verifier.scan_once()

        self.interpreter.interpret_audio.assert_called_once_with(
            mock.ANY,
            enforce_wake_word=False,
            use_cloud_fallback=False,
        )

    def test_both_failed_mismatch_downgraded_to_debug(self) -> None:
        self._write_clip("clip01", {"action": "ignored_speech", "ok": False, "transcript": ""})
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.UNKNOWN, raw_text="", confidence=0.0
        )
        verifier = self._make_verifier()

        with self.assertNoLogs("pocobox-voice.bg-verifier", level="WARNING"):
            with self.assertLogs("pocobox-voice.bg-verifier", level="DEBUG") as captured:
                result = verifier.scan_once()

        self.assertTrue(
            any("Verification mismatch" in line for line in captured.output),
            f"expected DEBUG mismatch log, got: {captured.output}",
        )
        self.assertEqual(result["mismatches"], 1)

    def test_both_failed_mismatch_telemetry_record_kept(self) -> None:
        self._write_clip("clip02", {"action": "ignored_speech", "ok": False, "transcript": ""})
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.UNKNOWN, raw_text="", confidence=0.0
        )
        verifier = self._make_verifier()

        with self.assertNoLogs("pocobox-voice.bg-verifier", level="WARNING"):
            verifier.scan_once()

        events = [e for e, _ in self.telemetry.events if e == "command_verification_mismatch"]
        self.assertEqual(len(events), 1, "telemetry record must be kept for both-fail cases")

    def test_recorded_ok_re_failed_still_warning(self) -> None:
        self._write_clip("clip03", {"action": "pause", "ok": True, "transcript": "일시정지"})
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.UNKNOWN, raw_text="", confidence=0.0
        )
        verifier = self._make_verifier()

        with self.assertLogs("pocobox-voice.bg-verifier", level="WARNING") as captured:
            verifier.scan_once()

        self.assertTrue(any("Verification mismatch" in line for line in captured.output))

    def test_recorded_failed_re_ok_still_warning(self) -> None:
        self._write_clip("clip04", {"action": "ignored_speech", "ok": False, "transcript": ""})
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.PAUSE, raw_text="일시정지", confidence=0.95
        )
        verifier = self._make_verifier()

        with self.assertLogs("pocobox-voice.bg-verifier", level="WARNING") as captured:
            verifier.scan_once()

        self.assertTrue(any("Verification mismatch" in line for line in captured.output))

    def test_ignored_speech_reclassification_cannot_learn_correction(self) -> None:
        self._write_clip(
            "clip06",
            {"action": "ignored_speech", "ok": False, "transcript": "쇼핑 녹턴 틀어줘"},
        )
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.PLAY_SEARCH,
            raw_text="쇼팽 녹턴 틀어줘",
            confidence=0.99,
        )
        verifier = self._make_verifier()

        with self.assertLogs("pocobox-voice.bg-verifier", level="WARNING"):
            result = verifier.scan_once()

        self.assertEqual(result["mismatches"], 1)
        self.assertEqual(result["corrections_recorded"], 0)
        self.assertEqual(verifier.learner.stats()["pending_rules"], 0)
        self.assertEqual(verifier.learner.stats()["active_rules"], 0)

    def test_ignored_speech_reclassification_keeps_mismatch_telemetry(self) -> None:
        self._write_clip(
            "clip07",
            {"action": "ignored_speech", "ok": False, "transcript": "쇼핑 녹턴 틀어줘"},
        )
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.PLAY_SEARCH,
            raw_text="쇼팽 녹턴 틀어줘",
            confidence=0.99,
        )
        verifier = self._make_verifier()

        verifier.scan_once()

        events = [e for e, _ in self.telemetry.events if e == "command_verification_mismatch"]
        self.assertEqual(len(events), 1, "mismatch telemetry must remain observable")

    def test_label_mismatch_while_ok_still_warning(self) -> None:
        self._write_clip("clip05", {"action": "pause", "ok": True, "transcript": "일시정지해줘"})
        self.interpreter.interpret_audio.return_value = _make_intent(
            IntentAction.NEXT, raw_text="일시정지해줘", confidence=0.95
        )
        verifier = self._make_verifier()

        with self.assertLogs("pocobox-voice.bg-verifier", level="WARNING") as captured:
            verifier.scan_once()

        self.assertTrue(any("Verification mismatch" in line for line in captured.output))


if __name__ == "__main__":
    unittest.main()
