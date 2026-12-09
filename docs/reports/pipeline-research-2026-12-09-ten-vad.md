# PocoBox TEN VAD shadow 연구 리포트 — 2026-12-09

## 1. 요약

- **범위:** TODO D11의 TEN VAD `v1.0-ONNX` shadow-only 평가로 제한했다. 운영 dynamic post-duck `wake_cmd_floor`, wake word, STT 모델·의존성, LMS/TIDAL, 오디오 라우팅은 변경 대상이 아니다.
- **기준:** `234c71d037979b684c3ee78200c118913a42fdb4` (`main`, `origin/main`과 동일), 실험 전 작업 트리 clean.
- **환경:** POCO F1, postmarketOS/Alpine 3.24.4, aarch64, Python 3.14.10, `7.1.0-rc1-sdm845`; sherpa-onnx 2.0.3, `ten-vad.int8.onnx` SHA-256 `880c072f188efa169ea028b2159d1b3a438e153d080b87eac31b74ecad511e61`.
- **검증 범위:** 오프라인 전체 회귀 264건 OK(skip 3), 실마이크 paired shadow 16개 표본×5회, blind local SenseVoice STT, command action 대조, CPU/RSS 측정. 실기기는 18% ducked music에서 동작했고 `/ready` 200을 확인했다.
- **결과:** **채택 0건, 기각 1건, 나머지 keep-current/not tested.** TEN VAD candidate는 음악-only false activation을 3→0으로 줄였지만 명령 5건 중 4건을 활성화하지 못했고, control의 올바른 `next`/`다음 곡`/`일시정지` action이 candidate `unknown`으로 회귀했다. 사전 guardrail에 따라 **기각**했다.
- **핵심 결론:** TEN의 기본 임계치·설정은 음악 잔향을 잘 제거했지만 짧은 명령을 speech로 확정하지 못했다. candidate 종료 p50/p95는 4,800/4,800ms→3,500/3,500ms로 보이지만, 4/5건이 no-speech timeout이므로 유효한 명령 지연 개선이 아니다.
- **남은 최우선 기회:** 운영 경로는 dynamic RMS `wake_cmd_floor`를 유지한다. TEN을 다시 고려하려면 sherpa pitch feature 0 제약을 우회할 수 있는 검증된 구현과, `next`/`다음 곡`/`일시정지`를 speech로 보존하는 임계치·최소 speech duration을 사전 등록한 후 별도 paired 실험이 필요하다.

> 이 실험은 `기각`으로 완료했다. TEN FP32 모델, 다른 임계치, 다른 `min_silence_duration`, pitch feature 1 구현은 실행하지 않았으므로 성공·실패로 집계하지 않는다.

## 2. 범위별 커버리지

| 영역 | 현재 구현/버전 | 관찰·측정 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- |
| VAD/recording | dynamic post-duck RMS floor, `wake_cmd_floor`, wake silence 0.7s, timeout 3.5s/max 4.8s | 동일 16개 실마이크 표본을 control/candidate에 paired 적용 | rejected (candidate) | TEN의 command 미활성화가 guardrail 위반. 운영 VAD·모델·의존성은 그대로다. |
| Local STT | SenseVoice 2024-07-17 INT8, sherpa-onnx 2.0.3 | blind 전사 후 로컬 rule parser로 action 대조 | keep-current | control `next`·`다음 곡`·`일시정지`가 정확했고 candidate는 3건이 `unknown`으로 회귀했다. |
| Wake word | Vosk 0.3.50 + SenseVoice wake verifier | wake word는 shadow 평가 범위 밖 | not tested | 운영 wake gate를 바꾸지 않았고 이 실험의 직접 대상도 아니다. |
| AEC/DSP | AEC3 150ms, 150–6000Hz bandpass | rolling recorder의 동일 raw/AEC 표본을 사용 | keep-current | AEC·bandpass 파라미터를 변경하지 않았다. |
| Audio routing | Squeezelite direct USB DAC ALSA, 내장 스피커 TTS | 실험은 DAC music 18%와 내장 스피커 합성 음성을 함께 사용 | keep-current | 경로 변경과 배포 변경이 없다. |
| Testing/deployment | unittest, live E2E, deploy script | 264건 OK(skip 3), `/ready` 200, failed unit 0 | keep-current | shadow-only 결과로 운영 배포 대상이 없다. |
| 나머지 파이프라인 | OS/network/LMS/USB DAC/ASR learner/intent/TTS/quiz/display/telemetry/security | 2026-12-09 전체 파이프라인 리포트의 기준선과 현행 결정을 유지 | keep-current / not tested | D11 범위 밖이며 변경·재실험하지 않았다. |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 |
| --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | macOS 개발 호스트 | 전체 suite | 264 tests, 11.455s, OK (skip 3) |
| TEN shadow paired simulation | POCO F1 sherpa-stt container, cores 4–7 | 16 표본×5 paired runs | 결과 §5 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음. 기준선 전체 테스트는 통과했다.
- 이번 작업에서 변경하지 않은 문제: Silero VAD 6.3의 기존 `next`→`unknown` 회귀, Kiwi/kiwipiepy 빌드 차단, Gemini structured output 503, Firefox ESR 153.9 공식 Alpine v3.24 패키지 부재(D10 blocked)는 별도 상태를 유지한다.
- 측정을 제한한 조건: TV 표본은 실제 방송이 아니라 내장 스피커로 재생한 로컬 합성 TV-like 한국어·영어 대사다. 실제 TV 세트를 대표하지 않는다. 후보는 INT8·기본 임계치 0.5·pitch feature 0·sherpa-onnx 2.0.3 조합 1개만 실행했다.

## 4. 후보 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | VAD | TEN VAD `v1.0-ONNX` / sherpa-onnx 2.0.3 / INT8 | 음악 잔향 false activation을 줄이면서 명령은 보존 | pitch feature 0, 상업 라이선스 추가 조건, ARM CPU/RSS 증가, 짧은 명령 speech 확정 실패 위험 | TEN v1.0-ONNX release, sherpa TEN VAD 문서, 공식 LICENSE (2026-12-09) | 선정·paired shadow 실행 |

## 5. 실험 상세

### C01 — TEN VAD INT8 shadow

- **가설:** dynamic RMS floor를 유지한 채 TEN speech gate를 AND 조건으로 추가하면 ducked music false activation은 줄이고 명령 action과 목표 문구는 그대로 보존할 수 있다.
- **변경 변수 하나:** 동일 RMS energy判定에 TEN `is_speech_detected()` shadow gate만 추가했다. RMS floor 갱신식, silence 0.7s, timeout 3.5s, max 4.8s, STT·wake·의존성은 그대로였다.
- **Control / Candidate:** control=현행 dynamic RMS `wake_cmd_floor`; candidate=control AND TEN VAD (`threshold=0.5`, `min_silence_duration=0.5`, `min_speech_duration=0.25`, `window_size=256`, `num_threads=1`, 16kHz).
- **1차 지표 및 사전 채택 임계치:** 5개 명령의 action 동일성 5/5 및 목표 문구 보존 감소 0건.
- **Guardrail 및 허용 회귀 상한:** 명령 action 회귀 0건, STT 목표 문구 손실 0건, TV/음악 false activation 증가 0건, 무음 activation 0건. `next`→`unknown` 회귀 1건이라도 있으면 즉시 기각.
- **데이터/환경/워밍업/반복 횟수:** 실마이크 표본 16개(명령 5, TV-like 음성 5, 음악-only 3, 무음 3), 각 6초. 로컬 Supertonic TTS를 내장 스피커로 재생하고 LMS music은 18%로 낮췄다. 첫 iteration warmup 후 5회 paired 반복.
- **정확한 실행 명령:** 기기 `/tmp/pocobox-ten-vad-shadow/capture.py`로 표본·시간축을 수집하고, `pocobox-stt` container의 `/tmp/ten-shadow-input/shadow_eval.py`로 control/candidate를 paired 실행했다. raw 결과는 세션 산출물 `ten_vad_shadow_results.json`에 보존했다.
- **롤백 방법:** 운영 파일·모델·의존성·설정을 변경하지 않았으므로 container/host 임시 파일 삭제만 필요하다.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 명령 action 동일성 | 5/5 | 2/5 | -3/5 | 5/5, 회귀 0 | 실패 |
| STT 목표 문구 보존 | 4/5 | 1/5 | -3/5 | 감소 0 | 실패 |
| 명령 활성화 | 5/5 | 1/5 | -4/5 | 회귀 0 | 실패 |
| TV-like false activation | 5/5 | 5/5 | 0 | 증가 0 | 통과 |
| 음악-only false activation | 3/3 | 0/3 | -3 | 증가 0 | 통과 |
| 무음 false activation | 0/3 | 0/3 | 0 | 0 | 통과 |
| 명령 종료 p50 | 4,800ms | 3,500ms | -1,300ms | 유효 명령 기준 | 무효(4/5 no-speech timeout) |
| 명령 종료 p95 | 4,800ms | 3,500ms | -1,300ms | 유효 명령 기준 | 무효(4/5 no-speech timeout) |
| shadow CPU 중앙값 | 134.13ms/6s | 190.74ms/6s | +56.58ms/6s | 리소스 회귀 기록 | 후보 비용 증가 |
| TEN 추가 CPU p95 | - | 57.38ms/6s | +57.38ms/6s | 리소스 회귀 기록 | 후보 비용 증가 |
| shadow process peak RSS | 47,256KiB 기준 | 68,636KiB | +21,380KiB | 모델 load +16,128KiB | 후보 비용 증가 |

- **원시 결과/분포/카테고리별 실패:** candidate는 `cmd_next`, `cmd_ko_next`, `cmd_pause`, `cmd_volume_up` 4건을 no-speech timeout(3,500ms)으로 끝냈다. control의 `Next.`→`next`, `다음 곡.`→`next`, `일시정지.`→`pause` action이 candidate에서는 `unknown`이 되었다. `cmd_play`만 양쪽 모두 `unknown`이었다(`재 생 해 줘.`/`재 생 해줘.`). TV-like 5건은 양쪽 모두 활성화됐고, 음악-only는 control 3건·candidate 0건, 무음은 양쪽 0건이었다.
- **소음 및 재현성:** 5회 control/candidate 결과는 출력 파일 경로를 제외하고 완전히 동일했다. paired CPU 차이는 55.85–57.41ms/6초 범위였다.
- **결정:** **기각.** 명령 action 회귀 3건과 목표 문구 손실 3건이 사전 guardrail을 위반했다.
- **근거:** 음악-only false activation 감소는 측정됐지만 유효 명령 4건을 잃은 비용을 보상하지 못한다. no-speech timeout을 종료 지연 개선으로 간주하지 않았다.

## 6. 채택 및 검증 결과

채택한 운영 변경은 없다. TEN 모델·의존성·운영 VAD·wake·STT는 변경하지 않았고 배포 대상 코드가 없다.

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| 없음(rejected candidate) | 해당 없음 | 해당 없음 | 264건 OK(skip 3) | 문서 커밋만 | main push, 기기 배포·라이브 검증 완료 | `git revert` 문서 커밋 |

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | rejected | 기본 TEN INT8 설정에서 명령 4/5 미활성화, action 3건 회귀 | 음악 잔향 false activation 감소 | 다른 임계치·최소 speech duration·pitch feature 지원 구현을 **사전 등록한** paired 실험 | sherpa pitch feature 제약 또는 검증된 대체 구현, 동일 실마이크 표본 |
| C02 | not tested | TEN FP32 모델 | INT8 대비 품질·CPU trade-off | 동일 guardrail paired 비교 | 별도 사전 실험 계획 |
| D10 | blocked | Alpine v3.24/aarch64 공식 `firefox-esr`와 기기 `apk policy`가 153.8.0-r0만 제공 | ESR 153.9 high 보안 수정 | 공식 v3.24 패키지 배포 후 동일 ESR만 업데이트·kiosk 검증 | Alpine v3.24 community에 153.9.0-r0 이상 |
| 나머지 파이프라인 | keep-current / not tested | D11 범위 밖 | - | 2026-12-09 전체 리포트 기준 | 별도 우선순위 결정 |

## 8. 재현 방법과 증거

```sh
# 기준 회귀
python3 -m unittest discover -s tests -p "test_*.py" -v

# TEN paired shadow (기기의 임시 파일은 보고서 작성 시 정리됨)
ssh pocobox 'python3 /tmp/pocobox-ten-vad-shadow/capture.py'
ssh pocobox 'docker exec pocobox-stt python /tmp/ten-shadow-input/shadow_eval.py'
ssh pocobox 'python3 /tmp/pocobox-ten-vad-shadow/stt_eval.py'

# 라이브 상태
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
curl -s http://pocobox.local:8765/ready
```

- 원시 로그/리포트의 지속 가능한 위치: 세션 산출물 `ten_vad_shadow_results.json`과 임시 capture/eval/STT 스크립트. repository에는 실마이크 오디오·transcript 원본·모델을 넣지 않았다.
- 임시 파일 및 실험 코드 정리 여부: 기기 `/tmp/pocobox-ten-vad-shadow`, container `/tmp/ten-shadow-input`, `/tmp/ten-vad.int8.onnx`는 최종 검증 뒤 삭제한다.
- 시크릿·개인 음성·민감 로그 미포함 확인: 표본은 로컬 합성 TTS로 생성했고 API 키·환경 파일·실사용자 음성을 읽거나 저장하지 않았다.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| TEN VAD ONNX release | <https://github.com/TEN-framework/ten-vad/releases/tag/v1.0-ONNX> | v1.0-ONNX | 2026-12-09 | ONNX 공개 release와 라이선스 변경 |
| TEN 모델 라이선스 | <https://github.com/TEN-framework/ten-vad/blob/v1.0-ONNX/LICENSE> | v1.0-ONNX | 2026-12-09 | Apache 2.0 기반이지만 Agora 경쟁 금지·직접 End User 대상 등 추가 조건이 있다. 순수 Apache 2.0이 아니다. |
| sherpa TEN VAD 지원 | <https://k2-fsa.github.io/sherpa/onnx/vad/ten-vad.html> | sherpa-onnx 문서 | 2026-12-09 | 16kHz 한정, metadata 포함 모델 사용, pitch feature 0으로 구현되어 성능이 저하될 수 있음 |
| TEN INT8 모델 | <https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/ten-vad.int8.onnx> | asr-models artifact | 2026-12-09 | 126KB INT8 모델, SHA-256 `880c072f…` |
| sherpa-onnx version | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3> | 2.0.3 | 2026-12-09 | 기기 container의 기존 pin과 일치 |
