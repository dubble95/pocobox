"""Persistent, automatic-only ASR evaluation data and multi-engine consensus.

The realtime voice path stays unchanged. Background jobs may submit saved clips to
additional local/LAN ASR engines and store every result, including disagreement.
A silver label is emitted only when at least two independent engine families agree
on the same normalized transcript; a single model can never create one.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

from .aliases import normalize_asr_text

DEFAULT_EVAL_PATH = "/srv/pocobox/logs/asr_eval/records.jsonl"
DEFAULT_ENGINE_TIMEOUT_SEC = 30.0
MIN_CONSENSUS_FAMILIES = 2
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def normalize_transcript(text: str) -> str:
    """Normalize a transcript for agreement/CER without changing Korean words."""
    normalized = normalize_asr_text(text or "").lower()
    return re.sub(r"[^\w가-힣]+", "", normalized, flags=re.UNICODE)


def levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[j] + 1,
                    previous[j - 1] + (ca != cb),
                )
            )
        previous = current
    return previous[-1]


def transcript_metrics(reference: str, candidate: str) -> dict[str, Any]:
    ref = normalize_transcript(reference)
    cand = normalize_transcript(candidate)
    distance = levenshtein_distance(ref, cand)
    return {
        "exact": bool(ref and ref == cand),
        "distance": distance,
        "reference_chars": len(ref),
        "cer": round(distance / len(ref), 6) if ref else (0.0 if not cand else 1.0),
    }


def percentile(values: Iterable[float], pct: float) -> float | None:
    ordered = sorted(float(v) for v in values)
    if not ordered:
        return None
    index = (len(ordered) - 1) * pct / 100.0
    low = int(index)
    high = min(len(ordered) - 1, low + 1)
    fraction = index - low
    return round(ordered[low] + (ordered[high] - ordered[low]) * fraction, 3)


def is_local_asr_url(url: str) -> bool:
    """Allow loopback, RFC1918/ULA addresses, and mDNS names for audio submission."""
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except ValueError:
        return False
    host = host.strip().lower().rstrip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(address.is_loopback or address.is_private or address.is_link_local)


@dataclass(frozen=True)
class AsrEngineSpec:
    name: str
    url: str
    engine: str = ""
    family: str = ""
    timeout_sec: float = DEFAULT_ENGINE_TIMEOUT_SEC

    @property
    def independent_family(self) -> str:
        return (self.family or self.engine or self.name).strip().lower()

    @classmethod
    def parse(cls, value: str, *, timeout_sec: float = DEFAULT_ENGINE_TIMEOUT_SEC) -> "AsrEngineSpec":
        """Parse name=http://host:port/transcribe-base|engine|family shorthand."""
        name, separator, remainder = value.strip().partition("=")
        name = name.strip()
        if not separator or not name or not remainder:
            raise ValueError(f"Invalid ASR engine spec: {value!r}")
        parts = remainder.split("|")
        url = parts[0].strip().rstrip("/")
        engine = parts[1].strip() if len(parts) > 1 else ""
        family = parts[2].strip() if len(parts) > 2 else ""
        if not is_local_asr_url(url):
            raise ValueError(f"ASR audio endpoints must be loopback/private/.local: {url!r}")
        return cls(name=name.strip(), url=url, engine=engine, family=family, timeout_sec=timeout_sec)

    def transcribe(self, wav_bytes: bytes) -> dict[str, Any]:
        params = {"language": "ko"}
        if self.engine:
            params["engine"] = self.engine
        url = f"{self.url}/transcribe?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, data=wav_bytes, headers={"Content-Type": "audio/wav"}, method="POST")
        started = time.perf_counter()
        try:
            with _NO_PROXY_OPENER.open(request, timeout=self.timeout_sec) as response:
                payload = json.loads(response.read().decode("utf-8"))
            text = str(payload.get("text") or "").strip()
            return {
                "text": text,
                "normalized": normalize_transcript(text),
                "ok": bool(payload.get("ok", True)),
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 1),
                "engine_latency_ms": payload.get("latency_ms"),
                "family": self.independent_family,
                "error": "",
            }
        except (OSError, ValueError, urllib.error.URLError) as exc:
            return {
                "text": "",
                "normalized": "",
                "ok": False,
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 1),
                "engine_latency_ms": None,
                "family": self.independent_family,
                "error": str(exc)[:200],
            }


def engines_from_env(env: dict[str, str] | None = None) -> list[AsrEngineSpec]:
    source = os.environ if env is None else env
    raw = source.get("VOICE_ASR_EVAL_ENGINES", "").strip()
    if not raw:
        return []
    timeout = float(source.get("VOICE_ASR_EVAL_TIMEOUT_SEC", str(DEFAULT_ENGINE_TIMEOUT_SEC)))
    specs: list[AsrEngineSpec] = []
    if raw.startswith("["):
        payload = json.loads(raw)
        if not isinstance(payload, list):
            raise ValueError("VOICE_ASR_EVAL_ENGINES JSON must be a list")
        for item in payload:
            if not isinstance(item, dict):
                raise ValueError("Each ASR engine JSON entry must be an object")
            spec = AsrEngineSpec(
                name=str(item.get("name") or "").strip(),
                url=str(item.get("url") or "").strip().rstrip("/"),
                engine=str(item.get("engine") or "").strip(),
                family=str(item.get("family") or "").strip(),
                timeout_sec=float(item.get("timeout_sec") or timeout),
            )
            if not spec.name or not is_local_asr_url(spec.url):
                raise ValueError(f"Invalid or non-local ASR engine entry: {item!r}")
            specs.append(spec)
        return specs
    return [AsrEngineSpec.parse(item, timeout_sec=timeout) for item in raw.split(",") if item.strip()]


def consensus_label(results: dict[str, dict[str, Any]], *, min_families: int = MIN_CONSENSUS_FAMILIES) -> dict[str, Any] | None:
    """Return a silver label only for exact agreement across independent families."""
    groups: dict[str, dict[str, Any]] = {}
    for engine_name, result in results.items():
        normalized = str(result.get("normalized") or normalize_transcript(str(result.get("text") or "")))
        if not result.get("ok", True) or result.get("error") or not normalized:
            continue
        group = groups.setdefault(normalized, {"engines": [], "families": set(), "texts": []})
        group["engines"].append(engine_name)
        group["families"].add(str(result.get("family") or engine_name).lower())
        group["texts"].append(str(result.get("text") or "").strip())
    if not groups:
        return None
    ranked = sorted(
        groups.items(),
        key=lambda item: (len(item[1]["families"]), len(item[1]["engines"])),
        reverse=True,
    )
    normalized, best = ranked[0]
    families = sorted(best["families"])
    successful = sum(1 for result in results.values() if result.get("ok", True) and not result.get("error") and result.get("normalized"))
    if len(families) < min_families:
        return None
    disagreeing = [name for name, result in results.items() if name not in best["engines"] and result.get("normalized")]
    texts = best["texts"]
    return {
        "text": min(texts, key=len) if texts else "",
        "normalized": normalized,
        "engines": sorted(best["engines"]),
        "families": families,
        "disagreeing_engines": sorted(disagreeing),
        "agreement": round(len(best["engines"]) / successful, 4) if successful else 0.0,
        "source": "automatic_multi_engine_consensus",
    }


class AsrEvalStore:
    """Append-only JSONL dataset with a persistent processed-audio index."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.environ.get("VOICE_ASR_EVAL_PATH", DEFAULT_EVAL_PATH))
        self._lock = threading.Lock()
        self._hashes: set[str] = set()
        self._records = 0
        self._silver_labels = 0
        self._load_index()

    def _load_index(self) -> None:
        if not self.path.exists():
            return
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(record, dict):
                        continue
                    digest = str(record.get("clip_sha256") or "")
                    if digest:
                        self._hashes.add(digest)
                    self._records += 1
                    if record.get("consensus"):
                        self._silver_labels += 1
        except OSError:
            return

    @staticmethod
    def audio_sha256(wav_bytes: bytes) -> str:
        return hashlib.sha256(wav_bytes).hexdigest()

    def contains(self, clip_sha256: str) -> bool:
        with self._lock:
            return clip_sha256 in self._hashes

    def append(self, record: dict[str, Any]) -> bool:
        digest = str(record.get("clip_sha256") or "")
        if not digest:
            raise ValueError("ASR eval record requires clip_sha256")
        with self._lock:
            if digest in self._hashes:
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(self.path, 0o600)
            self._hashes.add(digest)
            self._records += 1
            if record.get("consensus"):
                self._silver_labels += 1
            return True

    def records(self) -> Iterator[dict[str, Any]]:
        if not self.path.exists():
            return
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, dict):
                    yield record

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "path": str(self.path),
                "records": self._records,
                "silver_labels": self._silver_labels,
                "disagreements": self._records - self._silver_labels,
                "processed_hashes": len(self._hashes),
            }


def build_eval_record(
    *,
    clip_stem: str,
    wav_path: Path,
    wav_bytes: bytes,
    metadata: dict[str, Any],
    engine_results: dict[str, dict[str, Any]],
    consensus: dict[str, Any] | None,
    implicit_feedback: dict[str, Any] | None = None,
    reviewer_consensus: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vad = metadata.get("vad") if isinstance(metadata.get("vad"), dict) else {}
    return {
        "version": 1,
        "clip_stem": clip_stem,
        "clip_sha256": AsrEvalStore.audio_sha256(wav_bytes),
        "wav_path": str(wav_path),
        "ts": float(metadata.get("ts") or time.time()),
        "recorded_transcript": str(metadata.get("transcript") or ""),
        "recorded_action": str(metadata.get("action") or "unknown"),
        "recorded_ok": bool(metadata.get("ok", False)),
        "recorded_provider": str(metadata.get("provider") or ""),
        "music_playing": bool(metadata.get("music_playing", False)),
        "quality": {
            "duration_sec": vad.get("duration_sec"),
            "rms_mean": vad.get("rms_mean"),
            "rms_peak": vad.get("rms_peak"),
            "speech_chunks": vad.get("speech_chunks"),
            "total_chunks": vad.get("total_chunks"),
        },
        "engines": engine_results,
        "consensus": consensus,
        "reviewer_consensus": reviewer_consensus,
        "implicit_feedback": implicit_feedback or {},
        "verified_at": round(time.time(), 3),
    }
