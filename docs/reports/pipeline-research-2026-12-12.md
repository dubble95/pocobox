# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-12

## 1. 요약

- **범위:** wake-word, VAD, AEC3/RNNoise, SenseVoice STT, 한국어 ASR 교정, 의도 파싱, cloud fallback, TTS, LMS/TIDAL, Squeezelite/ALSA, USB DAC, 디스플레이·관측성까지 전체 파이프라인. POCO F1/postmarketOS·Alpine·musl·aarch64·Docker host networking·SenseVoice 2024-07-17 고정 등 `AGENTS.md` 제약과 충돌하는 변경은 제외했다.
- **기준:** `bf823159725ec5782f7f16110d884b305a054fc6` (`agents/pocobox-daily-automation-setup`, `origin/main`과 동기화), 작업 트리 clean.
- **환경:** 로컬 macOS / Python 3.15.2. 실기기는 Alpine 3.24.4, Linux `7.1.0-rc1-sdm845`, aarch64, Python 3.14.10, sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17, `lang=ko`, `cpuset=4-7`, LMS stable 9.1.2, native Squeezelite 2.0.0-1612.
- **검증 범위:** 오프라인 전체 테스트·의도 benchmark, 실기기 read-only 상태·24시간 로그, 200회 진단 API 합성 실험, 배포 후 health/ready·라이브 E2E·dry-run 100건. 오디오 주변기기와 TIDAL 계정 상세는 변경하지 않았다.
- **결과:** 채택 1건, 기각 1건, 보류 2건, 차단 3건, 현행 유지 16개 영역.
- **핵심 결론:**
  1. 보조 디스플레이의 동일 MSE 미지원 진단이 24시간 10,095건으로 반복되어 journal이 659MiB까지 늘었다. **측정 완료**.
  2. 성공한 `/youtube/debug` access log 생략 + 두 반복 경고의 60초 요약은 동일 200건 경고를 **200 → 2건(-99%)**으로 줄였고, 다른 경고는 즉시 남겼다. **측정 완료**.
  3. 배포 후 실기기에서도 200회 요청이 HTTP 200 200/200, 경고 2건, 성공 access log 0건이었고 전체 304건 OK(skip 3), 라이브 E2E 3/3, dry-run 100/100이었다. **측정 완료**.
  4. sherpa-onnx의 Supertonic 가드·FireRedVAD는 여전히 master에만 있고 PyPI 안정 릴리스는 2.0.4다. **미출시·차단**.
  5. Firefox ESR 153.9의 high impact 수정은 Alpine v3.24 공식 패키지에 없어 운영 업데이트를 적용할 수 없다. **차단**.
- **남은 최우선 기회:** sherpa-onnx 다음 안정 릴리스의 Supertonic 가드 단독 평가(V22). YouTube V23은 후속 실기기 검증에서 원인을 수정하고 실제 403 복구를 확인했다(아래 후속 기록 참조).

## 후속 기록: TODO V23 완료

YouTube 신선 스트림 재시도의 paired track 오류 경합을 수정하고, 실제 403에서 `android_sdkless` → `ios_producer` 전환 후 video/audio 206과 kiosk 연속 재생, 34.3초 위치 재개, 보조 viewer 무간섭을 확인했다. client별 5회 paired 측정에서 resolve p50/p95는 3,718.4/4,026.6ms, googlevideo fetch는 60/60 206이었다. 커밋 `6eaea6b`, 상세 결과는 `pipeline-research-2026-12-12-youtube-retry.md`에 기록한다.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다. 실행하지 않은 실험은 성공으로 세지 않았다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1, Alpine 3.24.4, kernel 7.1.0-rc1-sdm845 | 5일 uptime, 메모리 2.8/5.5GiB 사용, swap 294MiB | 부팅·커널 변경은 범위 밖 | keep-current | 검증 가능한 후보 없음 |
| Network/always-on | systemd, Wi-Fi no-powersave, mDNS, nftables | `/health`·`/ready` 정상, failed unit 0 | 시스템 설정 변경 없음 | keep-current | 현행 유지 |
| LMS/catalog | Docker `stable` digest `260891cf…`, LMS 9.1.2, TIDAL 1.11.1 | 24h 로그 폭탄·LMS 오류 없음 | LMS 9.2.0 이미지와 stable tag 확인 | keep-current | stable이 2026-12-04 빌드로 그대로이고 사용자 stable-only 정책 |
| Playback/Squeezelite | native ARM64 2.0.0-1612, direct ALSA, VISEXPORT | underrun/xrun 0건 | 새 안정 release 없음 | keep-current | 오디오 경로 변경 없음 |
| USB DAC automation | udev/systemd watcher, ALSA card 0 | active, DAC 정상 | 새 후보 없음 | keep-current | 핫플러그 경로 변경 없음 |
| Mic/speaker routing | PulseAudio 17, internal mic RUNNING, internal speaker sinks | DAC는 PulseAudio 경로 밖, TTS는 내장 스피커 | PipeWire 전환은 대규모 변경 | keep-current | 경로 격리 검증됨 |
| AEC/DSP | WebRTC AEC3 + bandpass + RNNoise | AEC3 active, VISEXPORT connected, FIFO underrun 670·overflow 0 | webrtc-audio-processing 2.0/2.1 | keep-current | 2.x는 API breaking이고 1.x 대비 이득 미측정 |
| VAD/recording | dynamic `wake_cmd_floor`, 0.7초 후행 무음, rolling 10분 | clip ratio 0, 동적 floor 유지 | Silero v6.3, TEN v1.0-ONNX, FireRedVAD | keep-current + deferred | Silero는 새 모델이지만 현행 paired 증거가 없고 FireRedVAD는 미출시 |
| Wake word | Vosk 0.3.50 grammar + local verifier | wake false reject 0, last phrase null | Vosk 최신 release 확인 | keep-current | 공식 최신 release가 동일 |
| Local STT | SenseVoice INT8 2024-07-17, sherpa-onnx 2.0.4 | STT 오류 0, 약 0.2–0.7초 | sherpa master PR #4258/#4467, PyPI 2.0.4 | keep-current + **deferred V22** | 다음 안정 릴리스에 가드 포함 여부 대기 |
| ASR correction/context | adaptive learner + Jamo/alias/context | pending 2, active 0, applications 0, write ok | Kiwi 0.25 | **blocked V15** | yanked·musl/Python 3.14 빌드 실패, 기존 TODO 유지 |
| Intent/routing | rule fast-path + local SLM + text-only cloud | 오프라인 169/169, 평균 5.7–7.2ms | Gemini 4/Transcribe 1/Live 1 | keep-current | 로컬 우선·텍스트 전용·비용/프라이버시 제약 유지 |
| Execution/verification | LMS/TIDAL/YouTube executor, dry-run 100/100 | YouTube 403/502 2건, retry 후 206 미확인 | client rotation·캐시 폐기·paired 재현 | **deferred V23** | 단발 장애 원인은 미검증, 큰 추출기 변경은 금지 |
| TTS/feedback | local Supertonic + edge-tts fallback | ACK TTS 자체 약 5.2초는 별도 과제 | edge-tts 7.4.2의 connector/WebSocket 수정 | keep-current | custom connector를 쓰지 않아 당장 이득이 없고 의존성 업그레이드는 별도 근거 필요 |
| Quiz | bilingual listening quiz, blind STT | quiz inactive, 오류 없음 | 새 후보 없음 | keep-current | blind answer 격리 유지 |
| Display/dashboard | kiosk UI 233, SSE, dashboard | 보조 viewer가 동일 MSE 경고 반복 | 진단 로그 60초 요약 | **adopted** | 재생 동작 변경 없이 경고 99% 감소 |
| Telemetry/diagnostics | voice journal, health/readiness | voice journal 659MiB, 반복 경고 10,095건 | 성공 access log 생략 + reason별 throttle | **adopted** | 진단 정보 보존·다른 경고 즉시 기록 |
| Testing/deployment | unittest, live E2E, dry-run benchmark | baseline/final 302→304 OK | 신규 회귀 2건 | **adopted** | 전체·의도·라이브 검증 통과 |
| Security/privacy/supply chain | local-first STT, text-only cloud, rolling 0600 | dbus/Firefox 보안 백포트 미해소 | Firefox ESR 153.9, Alpine 패키지 | **blocked D10** | v3.24 공식 패키지는 153.8.0-r0만 제공 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | ---: | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | 로컬 macOS | 302 tests | OK (skip 3), 13.717s | 실패 없음 |
| `python3 tests/run_voice_benchmark.py` | 로컬 macOS | 169 commands | 169/169, 5.692ms/cmd | 실패 없음 |
| `curl /health`, `curl /ready` | 실기기 | 1 | `ok:true`, ready 200, UI 231→233 | STT/LMS 정상 |
| voice journal 24h 집계 | 실기기 | 1 | `mse-unsupported-mime` 5,051, `viewer-media-error` 5,044, 총 journal 659MiB | 동일 보조 viewer UA 반복 |
| YouTube media 24h 집계 | 실기기 | 1 | 206 92건, 502 2건, 403 2건 | 1회 장애 후 복구 미확인 |
| 서비스·자원 | 실기기 | 1 | voice 353.5MiB→266.4MiB, LMS 260.6MiB, STT 703.2MiB, failed unit 0 | NRestarts 0 |

### 3.2 기존 문제와 실험 회귀의 구분

- **기존 문제:** ① 보조 viewer의 반복 MSE 진단이 journal을 크게 채움, ② YouTube 단발 403/502 후 신선 스트림 복구 미확인, ③ dbus/Firefox 보안 백포트 부재, ④ sherpa 안정 릴리스 미출시.
- **재현 여부:** journal 집계와 동일 UA detail로 재현했고, 반복 경고는 합성 200건으로 동일하게 재현했다.
- **이번 작업에서 변경하지 않은 문제:** YouTube 403 원인과 복구, dbus/Firefox 패키지, STT/VAD/AEC/TTS/LMS 핀, YouTube 추출기.
- **측정 제한:** wake TP/FP, AEC 잔향, DAC 열거 성능, TIDAL 실계정 오류율은 당일 새 표본이 없어 기존 표본과 서비스 상태로만 판단했다.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Telemetry/display | 성공 debug access 생략 + 두 반복 경고 60초 요약 | 동일 장애의 journal flood 감소, 원인 정보 유지 | 다른 경고·비정상 응답 숨길 위험 | 저장소 실기기 journal, 2026-12-12 | 1순위, **채택** |
| C02 | VAD | Silero v6.3 | 짧은 pause/긴 audio/endpointer 개선 | 현행 dynamic VAD와 paired 정확도 증거 부족, threshold 변화 | silero-vad v6.3 release, 2026-12-12 | keep-current |
| C03 | Local STT/TTS | sherpa-onnx master Supertonic 가드·FireRedVAD | 비유한 duration 방어, VAD 후보 | PyPI 2.0.4에 미포함, master 빌드 금지 | sherpa PR #4258/#4467, 2026-12-12 | **deferred V22** |
| C04 | TTS | edge-tts 7.4.2 | WebSocket 조기 종료 재시도, connector 유지 | 현행 custom connector 미사용, 버전 업그레이드 이득 미측정 | edge-tts 7.4.2 release, 2026-12-12 | keep-current |
| C05 | LMS | LMS 9.2.0 / stable tag | CUESHEET 로그 폭탄 수정 가능 | stable tag 그대로, stable-only 정책 | Docker Hub tags API, LMS upstream, 2026-12-12 | keep-current |
| C06 | Intent/cloud STT | Gemini 4/Transcribe 1/Live 1 | 최신 cloud 정확도 | 오디오 클라우드 전송·비용·로컬 우선 위반 | Gemini API changelog, 2026-12-12 | rejected |
| C07 | Display/security | Firefox ESR 153.9 | high impact 수정 | Alpine v3.24 공식 패키지 부재 | MFSA 2026-138, Alpine packages, 2026-12-12 | **blocked D10** |
| C08 | Wake/DSP | Vosk 0.3.50, RNNoise 0.2, SpeexDSP 1.2.1 | 최신 안정 버전 확인 | 현행과 동일, 새 이득 없음 | 각 upstream release, 2026-12-12 | keep-current |
| C09 | AEC | webrtc-audio-processing 2.1 | AEC 개선 | API breaking, 네이티브 대규모 변경 | upstream NEWS, 2026-12-12 | keep-current |
| C10 | YouTube | client rotation·신선 URL 재시도 paired A/B | 403 복구·resolve 지연 분리 | 외부 상태 변동, 추출기 변경 위험 | 실기기 journal + 저장소 구현, 2026-12-12 | **deferred V23** |

## 5. 실험 상세

### C01 — 반복 YouTube 진단 로그 요약

- **가설:** 보조 viewer의 동일 capability 실패는 같은 원인이 반복될 뿐이며, 60초 요약과 성공 access log 생략으로 진단 가치를 잃지 않고 journal 부하를 크게 줄일 수 있다.
- **변경 변수 하나:** `/youtube/debug` 진단 로그 정책만 변경했다. 재생·MSE·fallback 코드는 변경하지 않았다.
- **Control / Candidate:** deployed UI 231의 매 요청 access log + 매 경고 / 성공 access 생략 + `mse-unsupported-mime`·`viewer-media-error` reason별 60초 throttle.
- **1차 지표 및 사전 채택 임계치:** 동일 200개 경고에서 가시 경고 **≤4개(≥98% 감소)**.
- **Guardrail 및 허용 회귀 상한:** 다른 경고 즉시 기록, 첫 경고 보존, 60초 후 `suppressed_repeats` 요약, 비정상 HTTP access log 보존, API 응답·재생 불변, 전체/의도/라이브 테스트 통과.
- **데이터/환경/워밍업/반복:** 실기기 24시간 관측 + 로컬 결정론적 200건 + 배포 후 실기기 합성 200건. 재생·오디오 변경 없음.
- **정확한 실행 명령:** `python3 -m unittest tests/test_daemon_http.py -v`, 전체 unittest, `run_voice_benchmark.py`, 실기기 100×2 POST `/youtube/debug`, `journalctl` 집계.
- **롤백 방법:** `git revert b025bab` 후 `./scripts/deploy.sh pocobox`.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 동일 경고 200건 중 가시 경고 | 200 | 2 | -198 (-99.0%) | ≤4 | **통과** |
| 배포 후 debug HTTP 응답 | - | 200/200 | - | 전부 200 | **통과** |
| 성공 debug access log | 200/200 요청 | 0 | -200 | - | **통과** |
| 전체 오프라인 회귀 | 302 OK | 304 OK | +2 회귀 | 전부 통과 | **통과** |
| 의도 정확도 | 169/169 | 169/169 | 동일 | 동일 | **통과** |
| 라이브 E2E / dry-run | 정상 | 3/3, 100/100 | 정상 | 정상 | **통과** |

- **원시 결과/분포:** 로컬 합성 경고 200 → 2, 각 reason의 다음 요약 `suppressed_repeats=99`. 실기기 01:07 UTC에 두 reason 첫 경고만 기록됐고 성공 access log는 0건이었다.
- **소음 및 재현성:** baseline은 24시간 journal의 10,095건 반복 경고와 단일 200건 합성으로 확인했다. candidate는 로컬과 실기기에서 같은 99% 감소를 재현했다.
- **결정:** **채택**.
- **근거:** 사전 임계치를 넘고, 다른 경로·재생 동작·API 응답을 건드리지 않으며 전체·의도·라이브 검증과 배포 후 재현을 통과했다.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| 성공 debug access 생략 + 반복 viewer 경고 60초 요약 | 동일 경고 200→2(-99%), 성공 access 200→0 | debug HTTP 필터, 반복 reason 요약/보존 count | 304 OK(skip 3), 의도 169/169, E2E 3/3, dry-run 100/100 | `b025bab` | main push 및 deploy 완료 | `git revert b025bab` 후 redeploy |

- **채택 후 실기기 건강 상태와 로그:** UI 233, `/health` `ok:true`, `/ready` `ok:true`, STT/LMS true, AEC3/VISEXPORT/RNNoise active, rolling recorder ok, failed unit 0, 주요 3개 service NRestarts 0.
- **남은 회귀 또는 운영 위험:** 60초 내 동일 경고 상세 원문은 요약 1건에만 남는다. 이는 의도한 절감이며 첫 경고와 suppressed count로 원인을 식별할 수 있다. YouTube 403 복구는 별도 미검증(V23).
- **채택 후 실패 시 복구한 내용:** 런타임 실패 없음.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C02 | keep-current | Silero v6.3은 짧은 pause와 endpointer가 개선됐지만 현행 dynamic floor 대비 paired 표본이 없다 | 명령 종료 지연·짧은 발화 보존 | 실기기 music/noise/command paired TP·문자열 보존·p95 | 동적 floor 사양과 음성 표본 |
| C03 | deferred | PyPI 2.0.4, PR #4258/#4467은 master만 | TTS abort 방어, VAD 후보 | 릴리스 후 격리 paired A/B, Supertonic 가드 단독 채택 | sherpa-onnx 2.0.5+ 안정 릴리스 |
| C06 | rejected | Gemini Transcribe/Live는 오디오 클라우드 의존 | cloud 정확도 | 없음—로컬 우선·텍스트 전용 제약과 충돌 | 없음 |
| C07 | blocked | Alpine v3.24/aarch64 공식 firefox-esr는 153.8.0-r0 | high impact 보안 수정 | 공식 백포트 확인 후 동일 ESR만 업데이트 | v3.24 패키지 153.9.0+ |
| C10 | deferred V23 | 403 2건과 retry 후 206 미확인 | YouTube 복구·지연 감소 | 동일 영상 cache hit/miss·client별 paired A/B, 206과 위치 재개 확인 | 안정적인 YouTube 연결·반복 표본 |
| D04 | blocked | Gemini flash-lite 응답 503·timeout으로 paired 비교 불가 | schema 위반·오분류 감소 | 정상 응답 복구 후 동일 paired 실험 | Gemini API 가용성 |
| V15 | blocked | kiwipiepy 0.25 yanked, musl/Python 3.14 빌드 실패 | fuzzy 교정 | 호환 빌드와 안전 버전 | 배포 가능한 유지보수 버전 |
| 나머지 | keep-current | 공식 최신 릴리스가 현행과 같거나 새 후보가 제약 위반·근거 부족 | — | 정기 재조사 | 별도 paired 증거 |

- **기각:** C06은 기능이 좋아도 로컬 우선·프라이버시·비용 제약과 충돌한다.
- **보류:** C03와 C10은 각각 안정 릴리스와 실기기 paired 표본이 필요하다.
- **차단:** C07, D04, V15는 공식 패키지·외부 API·호환 빌드라는 정확한 전제조건이 없다.
- **현행 유지:** STT 모델, wake, VAD, AEC, TTS 엔진, 오디오 경로, LMS 핀, 퀴즈, blind 격리, 보안 설정은 채택 변경과 결합되지 않아 유지했다.

## 8. 재현 방법과 증거

```sh
# 기준 회귀
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py

# 집중 회귀
python3 -m unittest tests/test_daemon_http.py -v

# 배포
git push origin HEAD:main
./scripts/deploy.sh pocobox

# 배포 후 검증
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s http://pocobox.local:8765/ready | python3 -m json.tool
POCOBOX_LIVE=1 POCOBOX_HOST=pocobox.local python3 -m unittest tests/test_live_pocobox_e2e.py -v
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100
```

- **원시 로그/리포트의 지속 가능한 위치:** 실기기 `journalctl -u pocobox-voice`; 이 리포트는 반복 경고 집계와 합성 실험 결과를 보존한다.
- **임시 파일 및 실험 코드 정리 여부:** production에는 채택 로직과 회귀 테스트만 남겼다. 사전 실험 기록은 세션 artifact에 보존했고 기기에 임시 파일을 만들지 않았다.
- **시크릿·개인 음성·민감 로그 미포함 확인:** voice.env와 비밀값은 읽거나 출력하지 않았고, 음성 원본·개인 로그를 커밋하지 않았다.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| sherpa-onnx PyPI 핀 | https://pypi.org/pypi/sherpa-onnx/json | 2.0.4 | 2026-12-12 | 최신 안정 PyPI가 2.0.4 |
| Supertonic 가드 | https://github.com/k2-fsa/sherpa-onnx/pull/4258 | master merge 2026-12-10 | 2026-12-12 | 비유한/과대 duration 거부, 안정 릴리스 미포함 |
| FireRedVAD export | https://github.com/k2-fsa/sherpa-onnx/pull/4467 | master merge 2026-12-10 | 2026-12-12 | ONNX/INT8 export와 평가 도구 추가 |
| Silero VAD | https://github.com/snakers4/silero-vad/releases/tag/v6.3 | v6.3 | 2026-12-12 | 8/16kHz 모델, 짧은 pause·endpointer 개선 |
| Vosk | https://github.com/alphacep/vosk-api/releases/tag/v0.3.50 | v0.3.50 | 2026-12-12 | 공식 최신 release, endpointer config update |
| RNNoise | https://github.com/xiph/rnnoise/releases/tag/v0.2 | v0.2 | 2026-12-12 | 공식 최신 release |
| SpeexDSP | https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1 | 1.2.1 | 2026-12-12 | 공식 최신 release |
| edge-tts | https://github.com/rany2/edge-tts/releases/tag/7.4.2 | 7.4.2 | 2026-12-12 | connector 유지·WebSocket 조기 종료 재시도 수정 |
| TIDAL plugin | https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1 | 1.11.1 | 2026-12-12 | 공식 최신 release |
| LMS Docker stable | https://hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable | digest `260891cf…`, 2026-12-04 | 2026-12-12 | stable tag이 9.1.2 이미지 |
| LMS upstream tags | https://github.com/LMS-Community/slimserver/tags | 2026-12-12 조회 | 2026-12-12 | 새 9.x release tag 미확인 |
| WebRTC audio processing | https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS | 2.1 | 2026-12-12 | 2.x는 API breaking, 1.x 대비 AEC 개선 |
| Firefox 보안 | https://www.mozilla.org/en-US/security/advisories/mfsa2026-138/ | ESR 153.9 | 2026-12-12 | high impact 수정 목록 |
| Alpine Firefox 패키지 | https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr | 153.8.0-r0 | 2026-12-12 | v3.24 aarch64 공식 패키지 버전 |
| Gemini 릴리스 | https://aistudio.google.com/docs/changelog | 2026-12-10/11 | 2026-12-12 | Transcribe 1/Live 1, Gemini 4 caching/pricing 변경 |
| yt-dlp | https://pypi.org/pypi/yt-dlp/json | 2026.12.6 | 2026-12-12 | 최신 PyPI 버전 확인, 운영 extractor 교체는 미수행 |
