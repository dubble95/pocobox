"""Automatic ASR dataset, model-consensus, and correction-promotion tests."""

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

from voice_control.adaptive_learning import KoreanAdaptiveLearner  # noqa: E402
from voice_control.asr_eval import (  # noqa: E402
    AsrEngineSpec,
    AsrEvalStore,
    build_eval_record,
    consensus_label,
    engines_from_env,
    transcript_metrics,
)
from voice_control.background_verifier import BackgroundVerifier  # noqa: E402
from voice_control.intent_schema import IntentAction  # noqa: E402


def _result(text: str, family: str) -> dict:
    from voice_control.asr_eval import normalize_transcript

    return {
        "text": text,
        "normalized": normalize_transcript(text),
        "ok": True,
        "family": family,
        "error": "",
    }


class _FakeEngine:
    def __init__(self, name: str, family: str, text: str) -> None:
        self.name = name
        self.family = family
        self.independent_family = family
        self.url = "http://127.0.0.1:9999"
        self._text = text
        self.calls = 0

    def transcribe(self, wav_bytes: bytes) -> dict:
        self.calls += 1
        return _result(self._text, self.family)


class TestAsrEvaluation(unittest.TestCase):
    def test_transcript_metrics_ignore_spacing_and_punctuation(self) -> None:
        self.assertEqual(transcript_metrics("버전 몇이야?", " 버전몇이야 ")["cer"], 0.0)
        self.assertGreater(transcript_metrics("어떤 몇야", "버전 몇이야")["cer"], 0.3)

    def test_consensus_requires_independent_families(self) -> None:
        results = {
            "sensevoice-a": _result("다음 곡", "sensevoice"),
            "sensevoice-b": _result("다음 곡", "sensevoice"),
        }
        self.assertIsNone(consensus_label(results))

    def test_two_of_three_labels_but_is_not_unanimous(self) -> None:
        results = {
            "sensevoice": _result("버전 몇이야", "sensevoice"),
            "whisper": _result("버전 몇이야", "whisper"),
            "qwen": _result("어떤 몇야", "qwen"),
        }
        label = consensus_label(results)
        self.assertIsNotNone(label)
        self.assertEqual(label["text"], "버전 몇이야")
        self.assertAlmostEqual(label["agreement"], 2 / 3, places=3)
        self.assertEqual(label["disagreeing_engines"], ["qwen"])

    def test_store_deduplicates_audio_across_instances(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wav = root / "clip.wav"
            wav.write_bytes(b"wav-one")
            store = AsrEvalStore(root / "records.jsonl")
            record = build_eval_record(
                clip_stem="clip",
                wav_path=wav,
                wav_bytes=b"wav-one",
                metadata={"transcript": "다음 곡", "action": "next", "ok": True},
                engine_results={"a": _result("다음 곡", "one")},
                consensus=None,
            )
            self.assertTrue(store.append(record))
            self.assertFalse(store.append(record))
            reopened = AsrEvalStore(root / "records.jsonl")
            self.assertTrue(reopened.contains(record["clip_sha256"]))
            self.assertEqual(len(list(reopened.records())), 1)
            self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)

    def test_engine_configuration_is_local_only(self) -> None:
        specs = engines_from_env({
            "VOICE_ASR_EVAL_ENGINES": "whisper=http://macbook.local:9000|whisper|whisper,qwen=http://192.168.1.20:8766|qwen3|qwen"
        })
        self.assertEqual([spec.independent_family for spec in specs], ["whisper", "qwen"])
        with self.assertRaises(ValueError):
            AsrEngineSpec.parse("cloud=https://example.com/transcribe|whisper")

    def test_repeat_after_failure_is_implicit_negative_evidence(self) -> None:
        verifier = BackgroundVerifier(
            interpreter=mock.Mock(),
            clips_dir="/does/not/exist",
            enabled=False,
            eval_store=AsrEvalStore(Path(tempfile.gettempdir()) / "unused-asr-eval.jsonl"),
        )
        failure = {"ts": 100.0, "ok": False, "action": "unknown", "transcript": "어떤 몇야"}
        success = {"ts": 145.0, "ok": True, "action": "answer_qa", "transcript": "버전 몇이야"}
        evidence = verifier._repeat_feedback(failure, [failure, success])
        self.assertTrue(evidence["repeat_after_failure"])
        self.assertEqual(evidence["gap_sec"], 45.0)


class TestAutomaticCorrectionLoop(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.clips_dir = self.root / "command_clips"
        self.clips_dir.mkdir()
        self.store = AsrEvalStore(self.root / "asr_eval" / "records.jsonl")
        self.learner = KoreanAdaptiveLearner(self.root / "learning.json")
        self.interpreter = mock.Mock()
        self.interpreter.adaptive_learner = self.learner
        self.interpreter.local_stt_engine = "sensevoice"
        self.interpreter.interpret_audio.return_value = mock.Mock(
            action=IntentAction.ANSWER_QA,
            confidence=0.85,
            provider="sensevoice+rule",
            raw_text="어떤 몇야?",
        )

    def _write_clip(self, stem: str, content: bytes, *, action: str = "answer_qa") -> None:
        (self.clips_dir / f"{stem}.wav").write_bytes(content)
        path = self.clips_dir / f"{stem}.json"
        path.write_text(json.dumps({
            "ts": 100.0,
            "action": action,
            "ok": action != "ignored_speech",
            "transcript": "어떤 몇야?",
        }), encoding="utf-8")
        old = path.stat().st_mtime - 120
        os.utime(path, (old, old))

    def _verifier(self, engines: list[_FakeEngine]) -> BackgroundVerifier:
        return BackgroundVerifier(
            interpreter=self.interpreter,
            clips_dir=self.clips_dir,
            learning_path=self.root / "learning.json",
            min_age_sec=0,
            enabled=False,
            eval_store=self.store,
            asr_engines=engines,
        )

    def test_unanimous_low_similarity_pair_needs_two_distinct_clips(self) -> None:
        engines = [_FakeEngine("whisper", "whisper", "버전 몇이야"), _FakeEngine("qwen", "qwen", "버전 몇이야")]
        self._write_clip("one", b"wav-one")
        verifier = self._verifier(engines)
        first = verifier.scan_once()
        self.assertEqual(first["silver_labels"], 1)
        self.assertEqual(first["corrections_recorded"], 1)
        self.assertEqual(self.learner.stats()["pending_rules"], 1)
        self.assertEqual(self.learner.stats()["active_rules"], 0)

        self._write_clip("two", b"wav-two")
        verifier.scan_once()
        self.assertEqual(self.learner.stats()["active_rules"], 1)
        self.assertEqual(self.learner.apply("어떤 몇야?"), "버전 몇이야")

    def test_persistent_hash_prevents_duplicate_confirmation_after_restart(self) -> None:
        engines = [_FakeEngine("whisper", "whisper", "버전 몇이야"), _FakeEngine("qwen", "qwen", "버전 몇이야")]
        self._write_clip("one", b"wav-one")
        self._verifier(engines).scan_once()
        self.interpreter.interpret_audio.reset_mock()
        second = self._verifier(engines).scan_once()
        self.assertEqual(second["verified"], 0)
        self.interpreter.interpret_audio.assert_not_called()
        self.assertEqual(self.learner.stats()["active_rules"], 0)

    def test_majority_without_unanimity_is_data_but_not_learning(self) -> None:
        engines = [
            _FakeEngine("whisper", "whisper", "버전 몇이야"),
            _FakeEngine("qwen", "qwen", "버전 몇이야"),
            _FakeEngine("other", "other", "어떤 며칠야"),
        ]
        self._write_clip("one", b"wav-one")
        result = self._verifier(engines).scan_once()
        self.assertEqual(result["silver_labels"], 1)
        self.assertEqual(result["corrections_recorded"], 0)
        self.assertEqual(self.learner.stats()["pending_rules"], 0)

    def test_same_family_agreement_cannot_learn(self) -> None:
        engines = [_FakeEngine("one", "whisper", "버전 몇이야"), _FakeEngine("two", "whisper", "버전 몇이야")]
        self._write_clip("one", b"wav-one")
        result = self._verifier(engines).scan_once()
        self.assertEqual(result["silver_labels"], 0)
        self.assertEqual(result["corrections_recorded"], 0)

    def test_ignored_speech_cannot_learn_even_with_consensus(self) -> None:
        engines = [_FakeEngine("whisper", "whisper", "버전 몇이야"), _FakeEngine("qwen", "qwen", "버전 몇이야")]
        self._write_clip("one", b"wav-one", action="ignored_speech")
        result = self._verifier(engines).scan_once()
        self.assertEqual(result["silver_labels"], 1)
        self.assertEqual(result["corrections_recorded"], 0)


if __name__ == "__main__":
    unittest.main()
