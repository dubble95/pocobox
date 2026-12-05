# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-05

## 1. 요약

- **범위:** 전체 파이프라인(19개 체크리스트 영역). 실기기(`pocobox.local:8765`, SSH 22) 접속 가능 → 오프라인 + 실기기 측정 모두 수행.
- **기준:** `3202d49` (`agents/pocobox-audio-pipeline-improvements`), 작업 트리 깨끗함. 어제 리포트(`pipeline-research-2026-12-04.md`)의 23개 후목(C01–C23)을 기반으로 신규 관찰 문제와 신규 릴리스만 추가 조사.
- **결과:** **채택 1건**, **보류 1건(TODO 위임)**, 신규 후보 기각 0건, 현행 유지(전일 재확인) 22건.
- **핵심 결론:**
  1. 오프라인 회귀 221건 OK(skip 3) → 변경 후 224건 OK(skip 3, 신규 3건 포함). 의도 벤치마크 전 카테고리 100%.
  2. 실기기 지표: `ok:true`, STT `sensevoice-int8` available, `lms_connected:true`, `vis_connected:true`, Squeezelite/DAC-autoplay/voice 모두 active, 메모리 available 1,838 MB, 디스크 19%, 온도 43.6/45.9°C.
  3. **관찰된 신규(미처리) 문제:** 저널에 `BrokenPipeError` 트레이스백 스팸(12시간 2건, 전일 24시간 5건) — 대시보드/디스플레이 폴링 클라이언트가 응답 중 끊길 때마다 `socketserver.handle_error` 기본 동작이 트레이스백을 출력. → **채택·수정**.
  4. **관찰된 2차 문제:** `background_verifier`의 "Verification mismatch" 경고가 기록·재판정 모두 실패(`ok=False` 양쪽)인 무의미한 케이스까지 12시간 21건 경고 스팸. → 보류, TODO 위임.
  5. 전일 보류 후보의 업스트림 변화 확인: `edge-tts` 7.4.2(변동 없음), `sherpa-onnx` v2.0.3(이미 사용 중, 변동 없음) → 신규 채택 근거 없음.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| HTTP 데몬/텔레메트리 | `daemon.py` ThreadingHTTPServer, `ui_version:129` | 폴링 클라이언트 단절마다 `BrokenPipeError` 트레이스백(12h 2건) | Python 공식 문서: `handle_error`가 기본 동작이며 재정의가 공식 확장점([socketserver — BaseServer.handle_error](https://docs.python.org/3/library/socketserver.html#socketserver.BaseServer.handle_error), 2026-12-05 확인) | 채택 | `VoiceHTTPServer.handle_error` 오버라이드 + 회귀 테스트 3건 |
| 나머지 18개 영역 | 전일 리포트 §2 참조 | 변동 없음(동일 커밋 기반, 하드웨어 구성 동일) | 전일 리포트 C02–C23 | keep-current / 보류 유지 | 24시간 내 신규 릴리스·근거 변동 없음(§4) |

## 3. 기준선과 제약

### 3.1 명령 및 결과

```sh
# 변경 전 오프라인 기준선
python3 -m unittest discover -s tests -p "test_*.py" -v   # 221 tests OK (skipped=3), 8.5s
python3 tests/run_voice_benchmark.py                      # 전 카테고리 100% (169/169)
# 변경 후
python3 -m unittest discover -s tests -p "test_*.py" -v   # 224 tests OK (skipped=3), 8.3s
python3 tests/run_voice_benchmark.py                      # 전 카테고리 100%
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v  # 3/3 OK (7.7s)
```

### 3.2 실기기 스냅샷 (배포 전, 2026-12-05 00:00 UTC 기준)

| 지표 | 값 |
| --- | --- |
| 서비스 | voice 14h / squeezelite 24h / dac-autoplay 14h, 모두 active |
| 컨테이너 | pocobox-stt Up 34h, pocobox-lms Up 2 days |
| STT | sensevoice-int8 (2024-07-17, ko), threads 4, available |
| 메모리/디스크/온도 | available 1,838 MB / 19% / 43.6–45.9°C |
| 오디오 | `lms_connected:true`, `vis_connected:true` (44.1 kHz), AEC3 enabled, RNNoise enabled |
| 웨이크/VAD | wake_snr_ratio 1.08, ambient_rms 78.8, false_wake_rejected 0 |

### 3.3 기존 문제와 실험 회귀 구분

- `Verification mismatch` 경고(12h 21건)와 그 전 기록은 **기존 문제**로, 이번 변경 전에도 존재.
- BrokenPipeError 트레이스백도 기존 문제이나, 이번 실행의 채택 대상으로 명시적 실험·수정함.
- 저널에서 그 외 error/traceback 없음.

## 4. 신규 리서치 (전일 대비 변동분)

| 항목 | 확인 내용 | 출처(확인일 2026-12-05) | 결정 |
| --- | --- | --- | --- |
| `edge-tts` | 최신 7.4.2 — 전일 보류(C12) 버전과 동일, 신규 근거 없음 | [PyPI edge-tts JSON](https://pypi.org/pypi/edge-tts/json) | 보류 유지 |
| `sherpa-onnx` | 최신 릴리스 v2.0.3 (2026-11-22) — 이미 사용 중(C04) | [GitHub releases](https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/latest) | 현행 유지 |
| `socketserver.handle_error` | "called if the handle() method of a RequestHandlerClass instance raises an exception. The default action is to print the traceback to standard error and continue" → 오버라이드가 공식 확장점 | [Python docs socketserver](https://docs.python.org/3/library/socketserver.html#socketserver.BaseServer.handle_error) | 채택 근거 |

## 5. 실험 상세 — V01 HTTP 클라이언트 단절 트레이스백 억제

1. **가설/변수 1개:** `VoiceHTTPServer.handle_error`에서 `BrokenPipeError`/`ConnectionResetError`를 무시하면 클라이언트 단절 시 저널 트레이스백이 0건이 되고 나머지 동작은 동일하다.
2. **대조:** 기준 `3202d49`(기본 socketserver handle_error) vs 후보(오버라이드).
3. **1차 지표/사전 임계치:** 클라이언트 단절 시 트레이스백 출력 건수 — 후보 0건이어야 채택. 예기치 않은 예외는 기준과 동일하게 트레이스백 출력(가드레일).
4. **가드레일:** 오프라인 전체 스위트 통과, 의도 벤치마크 100%, 라이브 E2E 3/3, `/health ok:true`, NRestarts=0.
5. **방법:** 단위 테스트로 `handle_error`를 BrokenPipe/ConnectionReset/ValueError 각각 호출해 stderr 출력 검증(`tests/test_daemon_http.py`); 배포 후 저널에서 `BrokenPipeError` 0건 확인.
6. **롤백:** `git revert 8b34e5b`.

**결정: 채택** — 커밋 `8b34e5b`, 푸시 + `./scripts/deploy.sh pocobox` 완료, 배포 후 검증 통과.

## 6. 채택 및 검증 결과

| 변경 | 측정 결과 | 추가 테스트 | 전체 회귀 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| `fix(voice): silence traceback noise from HTTP client disconnects` | 단절 예외 stderr 출력 0건(2 예외 유형), 배포 후 저널 BrokenPipeError 0건, NRestarts=0 | `tests/test_daemon_http.py` 3건 | 224/224 OK(skip 3), 벤치마크 100%, 라이브 E2E 3/3 | `8b34e5b` | 푸시 + 배포 완료(00:04:42 GMT 기동) | `git revert 8b34e5b` |

## 7. 보류·현행 유지 및 향후 기회

| ID | 상태 | 내용 | 다음 실험 |
| --- | --- | --- | --- |
| V02 | **보류(TODO 위임)** | `background_verifier`의 기록·재판정 모두 실패(`ok=False`) 케이스까지 WARNING 스팸(12h 21건). 두 실패 라벨의 차이(ignored_speech vs unknown)는 행동 교정에 사용되지 않음 | 양쪽 모두 실패인 경우 DEBUG로 강등하는 최소 변경 + 회귀 테스트. telemetry `command_verification_mismatch` 기록은 유지 여부 결정 필요 |
| C02–C23 | 전일 유지 | 전일 리포트 §7 참조(Silero VAD, 한국어 Vosk, APM 2.1, 구조화 JSON, Qwen3 SLM, edge-tts 7.4.2, Squeezelite -r, LMS 이미지, 하드닝 등) | 각 항목의 전제조건 충족 시 |

## 8. 재현 방법

```sh
git log --oneline -2            # 8b34e5b, 3202d49
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py
python3 -m unittest tests.test_daemon_http -v
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
./scripts/deploy.sh pocobox
ssh pocobox 'journalctl -u pocobox-voice --since "00:04:42" --no-pager | grep -c BrokenPipeError'
```

## 9. 출처 (모두 2026-12-05 확인)

- https://docs.python.org/3/library/socketserver.html#socketserver.BaseServer.handle_error
- https://pypi.org/pypi/edge-tts/json
- https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/latest
- 전일 전체 조사 출처: `docs/reports/pipeline-research-2026-12-04.md` §9

## 한국어 요약

- **범위/상태:** 전체 파이프라인 관찰 + 실기기 접속 검증. 어제 23개 후보 조사 결과에 이어 오늘의 신규 변동분만 조사.
- **채택(측정 완료):** HTTP 폴링 클라이언트 단절 시 저널에 쌓이던 `BrokenPipeError` 트레이스백을 억제(`VoiceHTTPServer.handle_error` 오버라이드). 배포 후 BrokenPipeError 0건, NRestarts=0, `/health ok:true`, 라이브 E2E 3/3. 커밋 `8b34e5b`.
- **보류(미검증):** background verifier의 무의미한 mismatch 경고 스팸 — todos.md에 TODO로 등록하고 별도 세션에 위임.
- **현행 유지:** edge-tts 7.4.2·sherpa-onnx v2.0.3 모두 이미 사용 중이거나 신규 근거 없음. 나머지는 전일 리포트 결정 유지.
- **검증 상태 표기:** 채택 항목은 `측정 완료`, V02는 `미검증(위임)`.
