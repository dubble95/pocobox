"""Automatic background ASR evaluation and conservative correction learning.

Every new command clip is re-transcribed by the realtime engine plus any configured
independent local/LAN engines. All outputs and disagreements are persisted as an
append-only evaluation dataset. Only unanimous agreement between at least two
independent model families can propose a correction, and the adaptive learner still
requires the same pair from two distinct clips before activation. Manual labels are
never required; ambiguous clips remain unlabeled measurement data.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

from .adaptive_learning import KoreanAdaptiveLearner
from .asr_eval import (
    AsrEngineSpec,
    AsrEvalStore,
    build_eval_record,
    consensus_label,
    engines_from_env,
    normalize_transcript,
    transcript_metrics,
)
from .cloud_stt_intent import HybridVoiceInterpreter
from .intent_schema import IntentAction
from .rule_parser import parse_command
from .telemetry import VoiceTelemetryLogger

log = logging.getLogger("pocobox-voice.bg-verifier")

DEFAULT_SCAN_INTERVAL_SEC = 60.0
DEFAULT_MAX_CLIPS_PER_SCAN = 20
DEFAULT_MIN_AGE_SEC = 30.0  # Don't re-verify clips still being written
DEFAULT_LEARNING_PATH = "/srv/pocobox/learning/korean_corrections.json"
# Only record corrections when re-interpretation confidence is at least this high
MIN_REINTERP_CONFIDENCE = 0.90
# Only record corrections when transcripts are meaningfully different
MIN_TRANSCRIPT_DIFF_RATIO = 0.3


class BackgroundVerifier:
    """Periodically re-verifies saved command clips and feeds corrections back
    into the ASR normalization table for continuous recognition improvement."""

    def __init__(
        self,
        interpreter: HybridVoiceInterpreter,
        telemetry: VoiceTelemetryLogger | None = None,
        clips_dir: str | Path | None = None,
        learning_path: str | Path | None = None,
        scan_interval_sec: float = DEFAULT_SCAN_INTERVAL_SEC,
        max_clips_per_scan: int = DEFAULT_MAX_CLIPS_PER_SCAN,
        min_age_sec: float = DEFAULT_MIN_AGE_SEC,
        enabled: bool | None = None,
        learner: KoreanAdaptiveLearner | None = None,
        eval_store: AsrEvalStore | None = None,
        asr_engines: list[AsrEngineSpec] | None = None,
    ) -> None:
        self.interpreter = interpreter
        self.telemetry = telemetry
        if clips_dir is not None:
            self.clips_dir = Path(clips_dir)
        elif telemetry is not None:
            self.clips_dir = telemetry.command_clips_dir
        else:
            self.clips_dir = Path(
                os.environ.get("VOICE_COMMAND_CLIP_DIR", "/srv/pocobox/logs/command_clips")
            )
        self.learning_path = Path(
            learning_path or os.environ.get("VOICE_LEARNING_PATH", DEFAULT_LEARNING_PATH)
        )
        # Share the live interpreter's learner so activated rules apply without a restart.
        shared_learner = getattr(self.interpreter, "adaptive_learner", None)
        self.learner = learner or (
            shared_learner
            if isinstance(shared_learner, KoreanAdaptiveLearner)
            else KoreanAdaptiveLearner(path=self.learning_path)
        )
        eval_path = os.environ.get("VOICE_ASR_EVAL_PATH", str(self.clips_dir.parent / "asr_eval" / "records.jsonl"))
        self.eval_store = eval_store or AsrEvalStore(eval_path)
        try:
            self.asr_engines = engines_from_env() if asr_engines is None else asr_engines
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            log.warning("Ignoring invalid VOICE_ASR_EVAL_ENGINES: %s", exc)
            self.asr_engines = []
        self.scan_interval_sec = scan_interval_sec
        self.max_clips_per_scan = max_clips_per_scan
        self.min_age_sec = min_age_sec
        if enabled is not None:
            self.enabled = bool(enabled)
        else:
            self.enabled = (
                os.environ.get("VOICE_BG_VERIFIER_ENABLED", "1").strip().lower()
                not in ("0", "false", "no", "off")
            )
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._verified: set[str] = set()  # clip stems already verified
        self._lock = threading.Lock()
        self.stats: dict[str, int] = {
            "scans": 0,
            "clips_verified": 0,
            "mismatches": 0,
            "corrections_recorded": 0,
            "silver_labels": 0,
            "eval_records": 0,
            "skipped_recent": 0,
            "errors": 0,
        }

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        if not self.enabled:
            log.info("Background verifier disabled via VOICE_BG_VERIFIER_ENABLED")
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run_loop, name="bg-verifier", daemon=True)
        self._thread.start()
        log.info(
            "Background verifier started (interval=%.0fs, max_clips=%d, min_age=%.0fs, dir=%s, learning=%s)",
            self.scan_interval_sec,
            self.max_clips_per_scan,
            self.min_age_sec,
            self.clips_dir,
            self.learning_path,
        )

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.scan_once()
            except Exception as exc:
                log.warning("Background verifier scan error: %s", exc)
                with self._lock:
                    self.stats["errors"] += 1
            self._stop.wait(self.scan_interval_sec)

    @staticmethod
    def _repeat_feedback(metadata: dict[str, Any], all_metadata: list[dict[str, Any]]) -> dict[str, Any]:
        """Infer a negative label when a failed utterance is quickly followed by success."""
        if bool(metadata.get("ok", False)) or str(metadata.get("action")) == "ignored_speech":
            return {}
        ts = float(metadata.get("ts") or 0.0)
        if ts <= 0:
            return {}
        later = [
            item
            for item in all_metadata
            if bool(item.get("ok", False))
            and 0.0 < float(item.get("ts") or 0.0) - ts <= 90.0
            and str(item.get("transcript") or "").strip()
        ]
        if not later:
            return {}
        nearest = min(later, key=lambda item: float(item.get("ts") or 0.0) - ts)
        return {
            "repeat_after_failure": True,
            "next_success_transcript": str(nearest.get("transcript") or ""),
            "next_success_action": str(nearest.get("action") or ""),
            "gap_sec": round(float(nearest.get("ts") or 0.0) - ts, 3),
        }

    def _should_record_correction(
        self,
        recorded_action: str,
        recorded_transcript: str,
        consensus: dict[str, Any] | None,
        target_intent: Any,
    ) -> bool:
        """Only unanimous independent-model consensus can create a correction candidate."""
        if recorded_action == "ignored_speech" or not consensus or target_intent is None:
            return False
        if target_intent.action == IntentAction.UNKNOWN or target_intent.confidence < 0.85:
            return False
        if float(consensus.get("agreement") or 0.0) < MIN_REINTERP_CONFIDENCE:
            return False
        if len(consensus.get("families") or []) < 2:
            return False
        target = str(consensus.get("text") or "")
        if not recorded_transcript or not target:
            return False
        metrics = transcript_metrics(recorded_transcript, target)
        if metrics["exact"]:
            return False
        return bool(metrics["cer"] >= MIN_TRANSCRIPT_DIFF_RATIO)

    def scan_once(self) -> dict[str, int]:
        """Re-transcribe new clips and persist automatic-only evaluation evidence."""
        empty = {"scanned": 0, "verified": 0, "mismatches": 0, "corrections_recorded": 0, "silver_labels": 0, "eval_records": 0}
        if not self.clips_dir.exists():
            return empty

        now = time.time()
        cutoff = now - self.min_age_sec
        try:
            json_files = sorted(self.clips_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return empty

        all_metadata: list[dict[str, Any]] = []
        for path in json_files:
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(item, dict):
                    all_metadata.append(item)
            except (OSError, ValueError, json.JSONDecodeError):
                continue

        scanned = 0
        verified = 0
        mismatches = 0
        corrections_recorded = 0
        silver_labels = 0
        eval_records = 0
        skipped_recent = 0

        for jf in json_files:
            if scanned >= self.max_clips_per_scan:
                break
            stem = jf.stem
            with self._lock:
                if stem in self._verified:
                    continue
            try:
                mtime = jf.stat().st_mtime
            except OSError:
                continue
            if mtime > cutoff:
                skipped_recent += 1
                continue
            wav_path = jf.with_suffix(".wav")
            if not wav_path.exists():
                continue
            try:
                meta = json.loads(jf.read_text(encoding="utf-8"))
                wav_bytes = wav_path.read_bytes()
            except (OSError, ValueError, json.JSONDecodeError):
                continue

            digest = self.eval_store.audio_sha256(wav_bytes)
            if self.eval_store.contains(digest):
                with self._lock:
                    self._verified.add(stem)
                continue

            recorded_action = str(meta.get("action", "unknown"))
            recorded_ok = bool(meta.get("ok", False))
            recorded_transcript = str(meta.get("transcript", ""))
            primary_started = time.perf_counter()
            try:
                intent = self.interpreter.interpret_audio(
                    wav_bytes,
                    enforce_wake_word=False,
                    use_cloud_fallback=False,
                )
            except Exception as exc:
                log.debug("Re-interpretation failed for %s: %s", stem, exc)
                with self._lock:
                    self.stats["errors"] += 1
                    self._verified.add(stem)
                continue

            re_action = intent.action.value
            re_ok = intent.action != IntentAction.UNKNOWN
            re_confidence = intent.confidence
            re_provider = intent.provider
            re_transcript = intent.raw_text or ""
            primary_family = str(getattr(self.interpreter, "local_stt_engine", "") or "sensevoice")
            engine_results: dict[str, dict[str, Any]] = {
                "realtime": {
                    "text": re_transcript,
                    "normalized": normalize_transcript(re_transcript),
                    "ok": True,
                    "latency_ms": round((time.perf_counter() - primary_started) * 1000.0, 1),
                    "engine_latency_ms": None,
                    "family": primary_family,
                    "provider": re_provider,
                    "error": "",
                }
            }
            for spec in self.asr_engines:
                engine_results[spec.name] = spec.transcribe(wav_bytes)
            consensus = consensus_label(engine_results)
            reviewer_consensus = consensus_label({name: result for name, result in engine_results.items() if name != "realtime"})
            consensus_intent = parse_command(str(reviewer_consensus.get("text") or "")) if reviewer_consensus else None
            implicit_feedback = self._repeat_feedback(meta, all_metadata)

            try:
                record = build_eval_record(
                    clip_stem=stem,
                    wav_path=wav_path,
                    wav_bytes=wav_bytes,
                    metadata=meta,
                    engine_results=engine_results,
                    consensus=consensus,
                    implicit_feedback=implicit_feedback,
                    reviewer_consensus=reviewer_consensus,
                )
                if self.eval_store.append(record):
                    eval_records += 1
                    with self._lock:
                        self.stats["eval_records"] += 1
            except OSError as exc:
                log.warning("Cannot persist ASR evaluation record for %s: %s", stem, exc)
                with self._lock:
                    self.stats["errors"] += 1

            if consensus:
                silver_labels += 1
                with self._lock:
                    self.stats["silver_labels"] += 1

            is_mismatch = recorded_action != re_action or recorded_ok != re_ok
            with self._lock:
                self._verified.add(stem)
                self.stats["clips_verified"] += 1
                verified += 1

            if self._should_record_correction(recorded_action, recorded_transcript, reviewer_consensus, consensus_intent):
                status = self.learner.record_correction(
                    recorded_transcript,
                    str(reviewer_consensus.get("text") or ""),
                    allow_low_similarity=True,
                )
                if status in ("active", "pending"):
                    corrections_recorded += 1
                    with self._lock:
                        self.stats["corrections_recorded"] += 1
                    log.info(
                        "Consensus correction recorded: %r -> %r (status=%s, engines=%s)",
                        recorded_transcript,
                        reviewer_consensus.get("text"),
                        status,
                        ",".join(reviewer_consensus.get("engines") or []),
                    )

            if is_mismatch:
                mismatches += 1
                with self._lock:
                    self.stats["mismatches"] += 1
                if self.telemetry is not None:
                    self.telemetry.record(
                        "command_verification_mismatch",
                        clip_stem=stem,
                        recorded_action=recorded_action,
                        recorded_ok=recorded_ok,
                        re_action=re_action,
                        re_ok=re_ok,
                        re_confidence=round(re_confidence, 4),
                        re_provider=re_provider,
                        recorded_transcript=recorded_transcript,
                        re_transcript=re_transcript,
                        consensus_transcript=str((consensus or {}).get("text") or ""),
                        consensus_engines=(consensus or {}).get("engines") or [],
                        repeat_after_failure=bool(implicit_feedback.get("repeat_after_failure")),
                        music_playing=bool(meta.get("music_playing", False)),
                        verified_at=round(now, 3),
                    )
                message = (
                    "Verification mismatch for %s: recorded=%s(ok=%s) re=%s(ok=%s, conf=%.2f)",
                    stem,
                    recorded_action,
                    recorded_ok,
                    re_action,
                    re_ok,
                    re_confidence,
                )
                if not recorded_ok and not re_ok:
                    log.debug(*message)
                else:
                    log.warning(*message)
            scanned += 1

        with self._lock:
            self.stats["scans"] += 1
            self.stats["skipped_recent"] += skipped_recent
        log.debug(
            "Verification scan: scanned=%d verified=%d mismatches=%d corrections=%d silver=%d skipped_recent=%d",
            scanned,
            verified,
            mismatches,
            corrections_recorded,
            silver_labels,
            skipped_recent,
        )
        return {
            "scanned": scanned,
            "verified": verified,
            "mismatches": mismatches,
            "corrections_recorded": corrections_recorded,
            "silver_labels": silver_labels,
            "eval_records": eval_records,
        }

    def stats_dict(self) -> dict[str, Any]:
        with self._lock:
            stats = dict(self.stats)
        stats["learner"] = self.learner.stats()
        stats["asr_eval"] = self.eval_store.stats()
        stats["additional_engines"] = [
            {"name": spec.name, "family": spec.independent_family, "url": spec.url}
            for spec in self.asr_engines
        ]
        stats["automatic_labels_only"] = True
        return stats


def _cli() -> int:
    import argparse

    from .cloud_stt_intent import HybridVoiceInterpreter
    from .telemetry import VoiceTelemetryLogger

    parser = argparse.ArgumentParser(description="Run PocoBox background verifier once")
    parser.add_argument("--clips-dir", default=None)
    parser.add_argument("--learning-path", default=None)
    parser.add_argument("--max-clips", type=int, default=DEFAULT_MAX_CLIPS_PER_SCAN)
    args = parser.parse_args()

    interp = HybridVoiceInterpreter()
    tel = VoiceTelemetryLogger()
    verifier = BackgroundVerifier(
        interpreter=interp,
        telemetry=tel,
        clips_dir=args.clips_dir,
        learning_path=args.learning_path,
        max_clips_per_scan=args.max_clips,
    )
    result = verifier.scan_once()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
