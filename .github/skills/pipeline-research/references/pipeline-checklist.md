# PocoBox whole-pipeline coverage checklist

Use this as a coverage and metric checklist. Inspect current files and runtime state instead of assuming that names, versions, or architecture described here are still current.

| Area | Inspect | Useful comparisons and guardrails |
| --- | --- | --- |
| Hardware, OS, boot, kernel | POCO F1/ARM64 resources, postmarketOS/Alpine, kernel/DTB, USB host mode, big.LITTLE scheduling | boot/restart recovery, thermals, power, CPU affinity, architecture support; never risk the only bootable image without a verified rollback |
| Network and always-on system | Wi-Fi power save, suspend, mDNS, firewall, systemd dependencies/restarts | reconnect time, packet loss, service recovery, least-open ports, no DNS regression with Docker host networking |
| LMS and catalog services | `infra/lms/`, LMS plugins, TIDAL/YouTube/local media, `services/lms_client/` | search success and ranking, playback start latency, API/cloud calls, authentication, plugin/version compatibility, empty/failed responses |
| Playback engine | `infra/squeezelite/`, ALSA configuration, codecs/resampling, VISEXPORT | underruns/dropouts, CPU, start/stop latency, sample-rate behavior, bit-perfect claims, direct-ALSA path |
| USB DAC automation | `services/usb_dac_autoplay/`, `infra/usb-dac/`, udev/systemd | attach/detach/resume races, repeated hotplug, DAC vs microphone detection, pause-on-detach, no unexpected internal-speaker playback |
| Microphone and speaker routing | `infra/audio/`, PulseAudio, internal sink selection, chimes/TTS routing | correct capture device, built-in-speaker isolation, music on DAC only, recovery after device changes |
| AEC and audio DSP | `audio_aec.py`, `audio_dsp.py`, AEC3 wrapper, RNNoise, decimation/filtering | echo residual, speech distortion, RMS/SNR, CPU, buffer alignment, music-playing and silence cases |
| VAD and recording | `audio_capture.py`, `rolling_recorder.py`, dynamic post-wake floor, preroll/timeouts | clipping, endpointer latency, truncation, noisy-room completion, post-duck floor; never replace dynamic VAD with the prohibited low static threshold |
| Wake word | `wakeword.py`, Vosk model/grammar, normalization and gates | TP/FN, FP/TN, recall/precision/FAR, `포코야` and `Hey Poco`, music/TV/noise, true/false wake trade-off |
| Local STT | `infra/stt/`, SenseVoice model/version/language, server and container pins | Korean/English/mixed/no-speech accuracy, p50/p95 latency, memory/CPU, container rebuild reproducibility; do not substitute incompatible model revisions |
| ASR correction and context | `adaptive_learning.py`, `aliases.py`, `jamo_util.py`, `context.py`, `dynamic_catalog.py` | confirmed corrections, false rewrites, persistence safety, new catalog entries, blind-quiz exclusion |
| Intent understanding | `rule_parser.py`, `semantic_intent.py`, `intent_schema.py`, local/cloud fallback in `cloud_stt_intent.py` | full command dataset, per-category and negative accuracy, parser latency, local-only routing, network failure, no unnecessary cloud escalation |
| Execution and verification | `executor.py`, `background_verifier.py`, `feedback.py` | actual LMS/TIDAL result, dry-run parity, retries/timeouts, duplicate actions, recovery and truthful feedback |
| TTS and spoken feedback | `tts.py`, local/edge/Google paths, model/service configuration | Korean/English quality, first-audio latency, offline fallback, memory, speaker isolation, failure without network |
| Quiz engine | `english_quiz.py`, question bank, daily quiz timer | question/answer correctness, scoring, session state, TTS fallback; `transcribe_blind_audio()` must never receive expected answers |
| Display and dashboard | `display_ui.py`, `dashboard_ui.py`, `daemon.py`, `infra/display/` | kiosk startup, SSE/UI freshness, touch/rotation/backlight, idle power, no sensitive telemetry exposure |
| Telemetry and diagnostics | `telemetry.py`, health endpoints, service/container logs, benchmark artifacts | useful p50/p95 and error signals, bounded logs/storage, no credentials/private audio, low observer overhead |
| Testing and deployment | `tests/`, fixtures/datasets, `scripts/deploy.sh`, service/env templates | deterministic offline suite, representative target tests, reproducible deploy, pinned dependencies, rollback, no secret leakage |
| Security and privacy | env files/permissions, firewall, local/cloud boundaries, dependencies/models, update supply chain | local-first behavior, text-only cloud escalation, TLS/token handling, license/provenance, no unreviewed remote installer |

## Existing commands to reuse

Run from the repository root unless noted otherwise. Record the exact command and environment in the report.

```sh
# Mandatory offline regression suite
python3 -m unittest discover -s tests -p "test_*.py" -v

# Offline intent accuracy and latency
python3 tests/run_voice_benchmark.py

# Live daemon dry-run benchmark; does not justify non-dry-run playback mutations
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100

# Explicit live integration checks when target access is available
POCOBOX_LIVE=1 POCOBOX_HOST=pocobox.local python3 -m unittest tests/test_live_pocobox_e2e.py -v

# Wake regression requires a Vosk model and representative local clips
python3 tests/run_wake_regression.py --dir tests/fixtures/wake_regression

# Health and logs; avoid printing environment values or credentials
curl -s http://pocobox.local:8765/health
ssh pocobox 'journalctl -u pocobox-voice -n 80 --no-pager'
ssh pocobox 'docker logs --tail 50 pocobox-stt'

# Deploy only an accepted, fully tested unit when repository policy requires it
./scripts/deploy.sh pocobox
```

A missing Vosk model, empty wake-clip directory, unavailable DAC/microphone, or unreachable target is an evidence limitation. Report it explicitly rather than converting the absence of samples into a passing result.

## Metric selection guide

Choose only metrics tied to the hypothesis, while keeping universal correctness/privacy/audio guardrails.

- **Accuracy:** total and per-category pass rate, negative/unknown commands, confusion examples; use the same immutable dataset for baseline and candidate.
- **Wake/audio:** TP/FN/FP/TN, false alarms per hour where measurable, end-to-end detection delay, truncation/dropouts; never optimize recall alone.
- **Latency:** end-to-end and component p50/p95 after warmup, timeout rate, paired runs on the target for target claims.
- **Resources:** RSS/peak memory, CPU under equal load, model/disk size, thermals and power where measurable.
- **Reliability:** reconnect/restart recovery, hotplug races, retries, queue preservation, failure injection and offline behavior.
- **Privacy/cost:** local versus cloud route counts, payload type, API calls/cost per successful command, secret and recording handling.
- **Maintainability:** dependency/license/support status and migration/rollback complexity; these alone do not prove a runtime improvement.
