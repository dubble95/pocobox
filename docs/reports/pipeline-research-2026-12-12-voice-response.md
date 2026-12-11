# PocoBox 음성 명령 응답 지연 개선 리포트 — 2026-12-12

## 1. 요약

- **범위:** 사용자가 체감하는 음성 명령의 응답 지연에 한정했다. 우선 `포코야` 뒤 명령이 실행되기 전까지의 지연을 분석했고, 실행 순서만 변경하는 최소 수정으로 개선했다. TTS 엔진·STT 모델·wake word·VAD·오디오 라우팅·YouTube 추출기·퀴즈 정확도는 변경하지 않았다.
- **기준:** `0b72c5dd48430983528cf4a0376e722f87ee77e5` (`main`), 작업 트리 clean.
- **환경:** 로컬 macOS / Python 3.15.2. 대상 POCO F1은 postmarketOS Alpine 3.24.4, Linux `7.1.0-rc1-sdm845`, aarch64, Python 3.14.10이다.
- **검증 범위:** 오프라인 전체 테스트·의도 벤치마크, 실기기 무음 paired benchmark, 배포 후 동일 benchmark, 라이브 E2E, 라이브 dry-run 100건, `/health`·`/ready`, 배포 파일 해시 비교.
- **결과:** 채택 1건, 기각 1건, 보류 1건, 차단 0건, 현행 유지/범위 밖 16건.
- **핵심 결론:**
  1. 최근 실기기 로그에서 STT는 약 0.2–0.7초였지만, 실행 가능한 명령은 spoken acknowledgement가 끝날 때까지 약 5.3초 동안 시작하지 않았다. **측정 완료**.
  2. 승인된 execute-first 방식은 동일 실기기 조건에서 동작 시작 p50을 **5,268.9ms → 2.1ms**로 줄였고, 배포 후 재측정에서도 **1.8ms**를 확인했다. 전체 완료 p50은 **7,269.4ms → 7,225.9ms**로 악화되지 않았다. **측정 완료**.
  3. acknowledgement TTS와 실행을 병렬 실행하는 후보는 전체 완료 p50을 7,357.9ms에서 6,299.8ms로 14.4% 줄였지만 사전 임계치 25%를 넘지 않아 **기각**했다. **측정 완료**.
  4. YouTube URL 명령의 전체 완료 시간은 별도로 15–21초가 관측됐다. 이번 변경은 명령 시작을 앞당겼지만 YouTube 실행 경로의 추가 지연 원인은 별도 조사가 필요하므로 **보류**했다. **미검증**.
- **남은 최우선 기회:** 동일 YouTube URL을 반복 실행하는 paired A/B로 `yt-dlp` resolve/캐시/플레이어 클라이언트별 지연을 분리하고, 스트림 resolve p95를 줄이는 실험을 수행한다.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다. 실행하지 않은 실험은 성공으로 세지 않았다.

## 2. 전체 파이프라인 커버리지

이번 작업은 응답 지연의 제한 범위였다. 변경하지 않은 영역도 판정과 이유를 명시했다.

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1, Alpine 3.24.4, kernel 7.1.0-rc1-sdm845 | 명령 순서 지연이 동일 환경에서 재현됨 | 부하·커널 변경은 범위 밖 | keep-current | OS·커널 변경 없이 검증 |
| Network/always-on | systemd, Wi-Fi no-powersave, mDNS | 이번 측정에서 네트워크 재전송 오류 없음 | 네트워크 경로 변경은 범위 밖 | keep-current | health/readiness 정상 |
| LMS/catalog | LMS Docker, TIDAL plugin | 검색·실행은 acknowledgement 뒤 1–2초 수준 | 실행 순서 변경으로 우회 | keep-current | LMS 핀·설정 유지 |
| Playback/Squeezelite | native ARM64 Squeezelite, direct ALSA | 음성 지연의 주 병목 아님 | 오디오 경로 변경은 범위 밖 | keep-current | DAC 라우팅 회귀 없음 |
| USB DAC automation | udev/systemd watcher | 이번 지연과 무관 | 무관 | keep-current | 변경하지 않음 |
| Mic/speaker routing | PulseAudio 17, internal speaker sink | TTS는 DAC가 아닌 내장 스피커로 분리됨 | 기존 routing 유지 | keep-current | 테스트는 내부 스피커 음량 0으로 수행 |
| AEC/DSP | WebRTC AEC3 + bandpass + RNNoise | STT 지연 로그 0.2–0.7초로 주요 병목 아님 | AEC/DSP 변경은 정확도 위험 | keep-current | 현행 유지 |
| VAD/recording | dynamic `wake_cmd_floor`, 0.7초 post-wake silence | 고정 저임계치로 바꾸면 명령이 timeout됨 | 낮은 정적 threshold 금지 | keep-current | 현행 유지 |
| Wake word | Vosk grammar + local SenseVoice verifier | wake 자체는 정상 | wake 모델 변경은 범위 밖 | keep-current | 현행 유지 |
| Local STT | SenseVoice-Small INT8 2024-07-17, sherpa-onnx 2.0.4 | 실기기 로그에서 0.2–0.7초 | 모델 교체는 정확도·호환성 위험 | keep-current | 최신 안정 핀 유지 |
| ASR correction/context | adaptive learner + aliases/context | 이번 지연의 병목 아님 | 교정 경로 변경은 범위 밖 | keep-current | 현행 유지 |
| Intent/routing | rule fast-path + local SLM/cloud fallback | 오프라인 rule parser 평균 3.5–6.0ms | execute-first 적용 | keep-current | 의도 정확도 169/169 유지 |
| Execution/verification | `VoiceExecutor` + LMS/TIDAL/YouTube | spoken ACK가 끝나기 전 명령 실행이 지연됨 | C01 병렬 실행 기각, C02 execute-first 채택 | **adopted** | 동작 시작 p50 5,268.9ms → 1.8ms |
| TTS/feedback | local Supertonic + Edge/Google fallback | ACK TTS 자체는 약 5.2초를 소비 | TTS step/음성 변경은 별도 품질 실험 필요 | keep-current | 엔진·음성·품질 설정 유지 |
| Quiz | bilingual listening quiz, blind STT | 이번 변경과 무관 | quiz 경로 미변경 | keep-current | blind answer 격리 유지 |
| Display/dashboard | kiosk/SSE/dashboard UI 231 | ACK event는 실행 전에 즉시 게시됨 | UI 변경 없음 | keep-current | 현행 유지 |
| Telemetry/diagnostics | voice telemetry, health/readiness | historical ACK→completion 로그 확보 | 로그 보강은 범위 밖 | keep-current | 신규 telemetry schema 변경 없음 |
| Testing/deployment | unittest, live E2E, dry-run benchmark | concurrency/order regression 위험 | 순서·dry-run·failure·volume 회귀 테스트 | **adopted** | 전체 302건, E2E 3/3, dry-run 100/100 |
| Security/privacy/supply chain | local-first STT, text-only cloud fallback | 오디오 외부 전송 없음 | 관련 변경 없음 | keep-current | 시크릿·원본 음성 미포함 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | ---: | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | 로컬 macOS | 302 tests | OK (skip 3) | 기존 실패 없음 |
| `python3 tests/run_voice_benchmark.py` | 로컬 macOS | 169 commands | 169/169, 3.489ms/cmd | 기존 실패 없음 |
| 실기기 24시간 journal `CMD ACK`→`AUDIO`/`TEXT` | POCO F1 | 13 non-dry-run samples | 약 5.8–23.8초 | YouTube URL 완료는 15.3–21.5초 |
| sequential baseline paired benchmark | POCO F1, 내부 스피커 0% | warmup 1 + 5 | action start p50 5,268.9ms, total p50 7,269.4ms | 2초 mock executor, 실제 TTS |
| concurrent candidate paired benchmark | POCO F1, 내부 스피커 0% | warmup 1 + 5 | total p50 6,299.8ms | C01, 사전 임계치 미달 |

### 3.2 기존 문제와 실험 회귀의 구분

- **기존 문제:** 실행 전에 spoken acknowledgement를 동기 재생해 실제 명령이 약 5.3초 늦게 시작됐다. YouTube 실행 경로도 전체 완료 기준 15–21초의 추가 지연을 보였다.
- **재현 여부:** journal과 실기기 paired benchmark 모두 재현했다.
- **이번 작업에서 변경하지 않은 문제:** YouTube `yt-dlp` resolve/cache 지연, TTS 생성 시간 자체, STT·wake·VAD·AEC의 추가 최적화.
- **측정 제한:** paired benchmark는 실제 LMS 검색 대신 2초 mock executor를 사용해 ACK와 실행 스케줄러를 분리했다. 실제 사용자 음성 명령의 end-to-end p50/p95는 사용자 사용 표본이 부족해 **미검증**이다.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Execution/TTS | ACK TTS와 실행 병렬 | ACK와 실행 시간이 겹쳐 전체 지연 감소 | CPU 경합, TTS/duck race, volume 명령 race | 저장소 `daemon.py` 및 paired benchmark (2026-12-12) | 1순위, **기각** |
| C02 | Execution/TTS | execute-first | 명령 실행을 즉시 시작하고 ACK는 실행 후 출력 | ACK가 늦게 들릴 수 있음, failure 문구 순서 유지 | 저장소 `daemon.py` 및 paired benchmark (2026-12-12) | 2순위, **채택** |
| C03 | YouTube | stream resolve/cache/client별 paired A/B | YouTube URL의 15–21초 완료 지연 감소 | 외부 YouTube 상태 변동, 계정/네트워크 영향 | YouTube/yt-dlp 상류는 다음 실험에서 공식 출처 확인 | 보류, 이번 범위 밖 |

## 5. 실험 상세

### C01 — ACK TTS와 명령 실행 병렬

- **가설:** ACK TTS와 명령 실행을 겹치면 전체 완료 시간을 25% 이상 줄일 수 있다.
- **변경 변수 하나:** ACK spoken TTS를 별도 thread에서 실행하고 executor와 병렬 진행.
- **Control / Candidate:** deployed 순차 실행 / 임시 candidate module. 서비스는 변경하지 않았고 임시 module만 `/tmp`에 사용했다.
- **1차 지표 및 사전 채택 임계치:** 동일 실기기·2초 mock executor·warmup 후 5회 전체 완료 p50 **25% 이상 또는 3초 이상 단축**.
- **Guardrail 및 허용 회귀 상한:** 명령 결과 동일, 실패 apology 유지, dry-run 무음, volume/mute 최종 볼륨 유지, 전체 테스트·의도 정확도 동일.
- **데이터/환경/반복:** POCO F1, 내부 스피커 0%, 실제 TTS, warmup 1 + 5.
- **정확한 실행 명령:** `/srv/pocobox/bin`에서 deployed `VoiceController`와 `/tmp/pocobox-ack-candidate/daemon.py`를 각각 import해 동일 fake executor와 동일 intent로 측정.
- **롤백 방법:** 임시 module 삭제. 운영 코드 미변경.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 전체 완료 p50 | 7,357.9ms | 6,299.8ms | -1,058.1ms (-14.4%) | -25% 또는 -3,000ms | **기각** |
| 전체 테스트 | 302 OK | 302 OK | 동일 | 동일 | 통과 |
| 의도 정확도 | 169/169 | 169/169 | 동일 | 동일 | 통과 |

- **원시 결과/분포:** baseline `[7227.4, 7329.4, 7357.9, 7367.1, 7368.8]ms`; candidate `[6228.9, 6316.8, 6299.8, 6249.2, 7499.0]ms`.
- **소음 및 재현성:** candidate 한 표본이 7,499ms로 늘었다. CPU 경합 가능성은 있으나 원인은 별도로 측정하지 않았다.
- **결정:** **기각**. 실행 시작은 빨라졌지만 전체 완료 지연의 사전 임계치를 넘지 못했다.
- **근거:** 14.4% 단축은 25% 기준에 미달한다. 실행 가능한 교차점(thread/duck/volume race)보다 단순한 execute-first가 더 안전하다.

### C02 — 명령 실행 우선, acknowledgement 후행

- **가설:** 실제 명령을 먼저 시작하면 사용자 체감 응답이 즉시 시작되고, 전체 완료 시간은 악화되지 않는다.
- **변경 변수 하나:** ACK spoken TTS의 실행 순서를 executor 뒤로 이동.
- **Control / Candidate:** deployed 순차 실행 / 임시 candidate module, 이후 production `daemon.py`에 동일 변경 적용.
- **1차 지표 및 사전 채택 임계치:** 실기기 동작 시작 p50 **3,000ms 이상 단축**.
- **Guardrail 및 허용 회귀 상한:** 전체 완료 p50 **10% 미만 악화**, 명령 결과 동일, failure apology 유지, dry-run 무음, explicit volume 최종값 유지, 전체 테스트·의도 100%, live E2E·dry-run 100/100.
- **데이터/환경/반복:** POCO F1, 내부 스피커 0%, 실제 TTS, 2초 mock executor, warmup 1 + 5.
- **정확한 실행 명령:** production 변경 전후 동일한 `/srv/pocobox/bin` Python paired benchmark. 배포 후에는 deployed module을 다시 import해 동일 측정.
- **롤백 방법:** `git revert 70c627f` 후 `./scripts/deploy.sh pocobox`.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 동작 시작 p50 (isolated candidate) | 5,268.9ms | 2.1ms | -5,266.8ms (-99.96%) | -3,000ms | **통과** |
| 동작 시작 p50 (deployed recheck) | 5,268.9ms | 1.8ms | -5,267.1ms (-99.97%) | -3,000ms | **통과** |
| 전체 완료 p50 | 7,269.4ms | 7,225.9ms | -43.5ms (-0.6%) | 10% 미만 악화 | **통과** |
| 오프라인 회귀 | 302 OK | 302 OK | 동일 | 동일 | 통과 |
| 의도 정확도 | 169/169 | 169/169 | 동일 | 동일 | 통과 |
| 라이브 E2E / dry-run | 정상 | 3/3, 100/100 | 정상 | 정상 | 통과 |

- **원시 결과/분포:** baseline action start `[5268.1, 5255.9, 5268.9, 5297.6, 5296.7]ms`; candidate `[2.2, 2.9, 2.1, 1.7, 1.7]ms`; deployed recheck `[2.4, 1.8, 2.1, 1.6, 1.7]ms`.
- **소음 및 재현성:** baseline/candidate 각각 별도 process에서 5회 측정했고, 배포 후 동일 harness로 재현했다.
- **결정:** **채택**.
- **근거:** 사용자가 기다리는 실제 명령 시작이 5.27초에서 약 2ms로 줄었고, 전체 완료 시간과 정확도에는 회귀가 없었다.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| 실행 가능한 명령을 ACK TTS보다 먼저 시작 | action-start p50 5,268.9ms → 1.8ms; total p50 7,269.4ms → 7,225.9ms | ACK가 실행 뒤에 출력되는 순서, dry-run 무음, failure apology, explicit volume 유지 검증 | 302 OK(skip 3), 의도 169/169, E2E 3/3, live dry-run 100/100 | `70c627f` | main push 및 `./scripts/deploy.sh pocobox` 완료 | `git revert 70c627f` 후 redeploy |

- **채택 후 실기기 건강 상태와 로그:** `/ready` 200, `/health` `ok:true`, UI 231, continuous listener `waiting`, local STT available, failed unit 0, STT container running, daemon source/remote SHA-256 일치.
- **남은 회귀 또는 운영 위험:** ACK가 명령보다 나중에 들릴 수 있어 의도적으로 "실행 후 확인" UX가 된다. 실제 사용자 음성 end-to-end p95 표본은 아직 **미검증**이다. YouTube resolve 지연은 별도 **보류** 항목이다.
- **채택 후 실패 시 복구한 내용:** 별도 런타임 실패 없음. C01 임시 module은 삭제했고 rejected 코드는 production에 반영하지 않았다.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | rejected | 전체 완료 p50 14.4% 단축으로 25% 임계치 미달, CPU 경합·race 위험 | ACK와 실행 중첩 | 동일 조건 반복 및 race-free volume 설계 | 별도 신선한 paired 표본 |
| C02 | adopted | action-start p50 -99.97%, total p50 -0.6%, 전체 회귀 통과 | 체감 응답 즉시 시작 | 실제 사용자 음성 p95 표본 축적 | 다음 실제 wake 사용 로그 |
| C03 | deferred | YouTube URL 전체 완료 15–21초가 별도 지연으로 관측됨 | YouTube 명령 완료 지연 감소 | 동일 URL paired A/B, cache hit/miss, client별 resolve 시간, stream download 시간 분리 | YouTube 연결 안정성과 반복 실행 표본 |
| C04 | keep-current | STT 0.2–0.7초, 의도 parser 3.5–6.0ms로 이번 지연의 주원인 아님 | 추가 STT 최적화 | 별도 accuracy/privacy paired A/B | 별도 범위 승인 |
| C05 | keep-current | TTS 생성 자체 약 5.2초지만 엔진 품질 tradeoff가 별도 | spoken feedback 감소 | Supertonic steps=3 paired quality/latency 실험 | 음성 품질 판정 기준 |

- **기각:** C01은 전체 완료 지연 개선이 사전 기준을 넘지 못했고 thread/duck/volume race 가능성이 있어 채택하지 않았다.
- **보류:** C03은 YouTube stream resolve 지연의 상위 원인을 paired A/B로 분리해야 한다.
- **차단:** 없음.
- **현행 유지:** STT, wake, VAD, AEC, TTS engine, 오디오 경로, 퀴즈, 보안 설정은 이번 개선과 강하게 결합되지 않아 변경하지 않았다.

## 8. 재현 방법과 증거

```sh
# 기준 회귀
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py

# 배포
git push origin main
./scripts/deploy.sh pocobox

# 배포 후 검증
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s http://pocobox.local:8765/ready | python3 -m json.tool
POCOBOX_LIVE=1 POCOBOX_HOST=pocobox.local python3 -m unittest tests/test_live_pocobox_e2e.py -v
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100

# paired benchmark는 deployed `VoiceController`에 2초 mock executor와 실제 TTS를 사용하고,
# 내부 스피커를 0%로 설정한 채 warmup 1회 후 5회 action-start/total을 기록한다.
```

- **원시 로그/리포트의 지속 가능한 위치:** 이 리포트의 수치표와 재현 명령. 실기기 일일 journal은 `/var/log/journal`의 rotation 대상이므로 리포트에 요약만 보존했다.
- **임시 파일 및 실험 코드 정리 여부:** rejected C01 `/tmp/pocobox-ack-candidate`와 로컬 benchmark log를 삭제했다. production에는 rejected 코드가 없으며, 사용자가 요청한 대로 내부 스피커 테스트 음량은 0%로 유지했다.
- **시크릿·개인 음성·민감 로그 미포함 확인:** API key, 환경 파일 내용, 원본 음성, 사용자 transcript는 리포트에 포함하지 않았다.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| execute-first production 구현 | `https://github.com/dubble95/pocobox/blob/70c627f/services/voice_control/daemon.py` | `70c627f` | 2026-12-12 | 명령 실행 후 ACK TTS 순서 |
| ACK 문구 계약 | `https://github.com/dubble95/pocobox/blob/70c627f/services/voice_control/executor.py` | `70c627f` | 2026-12-12 | `format_command_ack`의 action별 문구와 DAC volume 예외 |
| 순서/dry-run/failure/volume 회귀 테스트 | `https://github.com/dubble95/pocobox/blob/70c627f/tests/test_voice_qa_and_tts.py` | `70c627f` | 2026-12-12 | execute-first 순서와 안내/실패 동작 |
| 아키텍처 문서 | `https://github.com/dubble95/pocobox/blob/70c627f/docs/02-project-architecture.md` | `70c627f` | 2026-12-12 | 실행 우선 UX와 dry-run 무음 계약 |
