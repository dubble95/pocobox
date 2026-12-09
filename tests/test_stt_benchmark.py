"""STT benchmark reference-independence and agreement-metric tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.run_stt_benchmark import _load_dataset, run_stored
from voice_control.asr_eval import AsrEvalStore, normalize_transcript


def _result(text: str, family: str) -> dict:
    return {
        "text": text,
        "normalized": normalize_transcript(text),
        "ok": True,
        "family": family,
        "latency_ms": 100.0,
        "error": "",
    }


class TestSttBenchmark(unittest.TestCase):
    def test_leave_one_out_reference_never_grades_engine_with_itself(self) -> None:
        record = {
            "engines": {
                "realtime": _result("어떤 몇야", "sensevoice"),
                "whisper": _result("버전 몇이야", "whisper"),
                "qwen": _result("버전 몇이야", "qwen"),
            }
        }
        report = run_stored([record])
        realtime = report["engines"]["realtime"]
        self.assertEqual(realtime["reference_samples"], 1)
        self.assertEqual(realtime["exact_match"], 0.0)
        self.assertEqual(realtime["intent_accuracy"], 0.0)
        self.assertEqual(report["engines"]["whisper"]["reference_samples"], 0)
        self.assertEqual(report["engines"]["qwen"]["reference_samples"], 0)

    def test_category_filter_separates_commands_from_ambient_audio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = AsrEvalStore(Path(tmp) / "records.jsonl")
            for digest, action in (("a" * 64, "answer_qa"), ("b" * 64, "ignored_speech")):
                store.append({"clip_sha256": digest, "recorded_action": action, "ts": 1.0})
            self.assertEqual(len(_load_dataset(store.path, None, "command")), 1)
            self.assertEqual(len(_load_dataset(store.path, None, "ignored_speech")), 1)
            self.assertEqual(len(_load_dataset(store.path, None, "all")), 2)

    def test_pairwise_agreement_is_available_without_silver_label(self) -> None:
        record = {
            "engines": {
                "one": _result("다음 곡", "sensevoice"),
                "two": _result("다음 곡", "whisper"),
            }
        }
        report = run_stored([record])
        for engine in report["engines"].values():
            self.assertEqual(engine["reference_samples"], 0)
            self.assertEqual(engine["pairwise_exact_agreement"], 1.0)
            self.assertEqual(engine["pairwise_intent_agreement"], 1.0)


if __name__ == "__main__":
    unittest.main()
