#!/usr/bin/env python3
"""Measure STT engines against the automatically accumulated PocoBox ASR dataset.

Two modes:
  * stored mode (default): score engine outputs already persisted in the evaluation
    dataset using leave-one-out consensus references, so an engine never grades itself.
  * live mode (--engine): re-transcribe saved clips with additional local/LAN HTTP
    engines and score them against the stored consensus reference.

Metrics per engine: coverage, empty/error rate, latency p50/p95, exact match, mean CER,
and local intent accuracy. No manual labels are required.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.asr_eval import (  # noqa: E402
    AsrEngineSpec,
    AsrEvalStore,
    consensus_label,
    engines_from_env,
    normalize_transcript,
    percentile,
    transcript_metrics,
)
from voice_control.rule_parser import parse_command  # noqa: E402

DEFAULT_RECORDS = "/srv/pocobox/logs/asr_eval/records.jsonl"


def _intent_action(text: str) -> str:
    return parse_command(text).action.value


def _reference_for(record: dict[str, Any], excluded: str | None) -> dict[str, Any] | None:
    """Leave-one-out consensus reference from stored engine outputs."""
    engines = record.get("engines") or {}
    if excluded:
        engines = {name: result for name, result in engines.items() if name != excluded}
    return consensus_label(engines)


def _engine_results_from_record(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    results = record.get("engines") or {}
    return {name: dict(result) for name, result in results.items() if isinstance(result, dict)}


def _score_engine(
    name: str,
    samples: list[dict[str, Any]],
    references: list[dict[str, Any] | None],
    pairwise: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    latencies = [float(s["latency_ms"]) for s in samples if s.get("latency_ms") is not None]
    errors = sum(1 for s in samples if s.get("error"))
    empty = sum(1 for s in samples if not s.get("error") and not normalize_transcript(str(s.get("text") or "")))
    scored = [(s, r) for s, r in zip(samples, references) if r]
    exact = 0
    cer_total = 0.0
    intent_correct = 0
    for sample, reference in scored:
        metrics = transcript_metrics(reference["text"], str(sample.get("text") or ""))
        if metrics["exact"]:
            exact += 1
        cer_total += metrics["cer"]
        if _intent_action(reference["text"]) == _intent_action(str(sample.get("text") or "")):
            intent_correct += 1
    count = len(scored)
    pairs = pairwise or []
    pair_exact = sum(1 for candidate, other in pairs if normalize_transcript(candidate) == normalize_transcript(other))
    pair_intent = sum(1 for candidate, other in pairs if _intent_action(candidate) == _intent_action(other))
    return {
        "engine": name,
        "samples": len(samples),
        "errors": errors,
        "empty_outputs": empty,
        "coverage": round((len(samples) - errors - empty) / len(samples), 4) if samples else 0.0,
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
        "reference_samples": count,
        "exact_match": round(exact / count, 4) if count else None,
        "mean_cer": round(cer_total / count, 4) if count else None,
        "intent_accuracy": round(intent_correct / count, 4) if count else None,
        "pairwise_comparisons": len(pairs),
        "pairwise_exact_agreement": round(pair_exact / len(pairs), 4) if pairs else None,
        "pairwise_intent_agreement": round(pair_intent / len(pairs), 4) if pairs else None,
    }


def _load_dataset(path: Path, limit: int | None, category: str = "all") -> list[dict[str, Any]]:
    store = AsrEvalStore(path)
    records = list(store.records())
    if category == "command":
        records = [record for record in records if record.get("recorded_action") != "ignored_speech"]
    elif category == "ignored_speech":
        records = [record for record in records if record.get("recorded_action") == "ignored_speech"]
    records.sort(key=lambda item: float(item.get("ts") or 0.0))
    if limit:
        records = records[-limit:]
    return records


def run_stored(records: list[dict[str, Any]]) -> dict[str, Any]:
    per_engine_samples: dict[str, list[dict[str, Any]]] = {}
    per_engine_refs: dict[str, list[dict[str, Any] | None]] = {}
    per_engine_pairs: dict[str, list[tuple[str, str]]] = {}
    for record in records:
        results = _engine_results_from_record(record)
        for name, result in results.items():
            per_engine_samples.setdefault(name, []).append(result)
            per_engine_refs.setdefault(name, []).append(_reference_for(record, excluded=name))
            for other_name, other in results.items():
                if other_name != name and other.get("normalized"):
                    per_engine_pairs.setdefault(name, []).append((str(result.get("text") or ""), str(other.get("text") or "")))
    engines = {
        name: _score_engine(name, per_engine_samples[name], per_engine_refs[name], per_engine_pairs.get(name))
        for name in sorted(per_engine_samples)
    }
    return {
        "mode": "stored",
        "records": len(records),
        "silver_records": sum(1 for record in records if record.get("consensus")),
        "reviewer_silver_records": sum(1 for record in records if record.get("reviewer_consensus")),
        "engines": engines,
    }


def run_live(records: list[dict[str, Any]], specs: list[AsrEngineSpec], clips_dir: Path | None) -> dict[str, Any]:
    live_samples: dict[str, list[dict[str, Any]]] = {spec.name: [] for spec in specs}
    live_refs: dict[str, list[dict[str, Any] | None]] = {spec.name: [] for spec in specs}
    live_pairs: dict[str, list[tuple[str, str]]] = {spec.name: [] for spec in specs}
    for record in records:
        wav_path = Path(str(record.get("wav_path") or ""))
        if not wav_path.is_file() and clips_dir is not None:
            candidate = clips_dir / f"{record.get('clip_stem')}.wav"
            wav_path = candidate if candidate.is_file() else wav_path
        if not wav_path.is_file():
            for spec in specs:
                live_samples[spec.name].append({"text": "", "latency_ms": None, "error": "audio missing"})
                live_refs[spec.name].append(None)
            continue
        wav_bytes = wav_path.read_bytes()
        stored_results = _engine_results_from_record(record)
        for spec in specs:
            result = spec.transcribe(wav_bytes)
            live_samples[spec.name].append(result)
            live_refs[spec.name].append(_reference_for(record, excluded=None))
            for stored in stored_results.values():
                if stored.get("normalized"):
                    live_pairs[spec.name].append((str(result.get("text") or ""), str(stored.get("text") or "")))
    engines = {
        spec.name: _score_engine(spec.name, live_samples[spec.name], live_refs[spec.name], live_pairs[spec.name])
        for spec in specs
    }
    return {"mode": "live", "records": len(records), "engines": engines}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", default=os.environ.get("VOICE_ASR_EVAL_PATH", DEFAULT_RECORDS))
    parser.add_argument("--clips-dir", default=None, help="Fallback directory for clip audio")
    parser.add_argument("--engine", action="append", default=[], help="name=url|engine|family (repeatable)")
    parser.add_argument("--limit", type=int, default=0, help="Only score the newest N records")
    parser.add_argument("--category", choices=("all", "command", "ignored_speech"), default="all")
    parser.add_argument("--output", default=None, help="Write the JSON report to this path")
    args = parser.parse_args()

    records = _load_dataset(Path(args.records), args.limit or None, args.category)
    if not records:
        print(json.dumps({"error": "no evaluation records", "path": args.records}, ensure_ascii=False))
        return 2

    if args.engine:
        specs = [AsrEngineSpec.parse(item) for item in args.engine]
        report = run_live(records, specs, Path(args.clips_dir) if args.clips_dir else None)
    else:
        specs = engines_from_env()
        if specs:
            report = run_live(records, specs, Path(args.clips_dir) if args.clips_dir else None)
        else:
            report = run_stored(records)

    report["dataset_path"] = str(args.records)
    report["category"] = args.category
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
