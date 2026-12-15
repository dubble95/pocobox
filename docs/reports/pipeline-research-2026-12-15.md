# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-15

## 1. 요약

- **범위:** wake-word, VAD, AEC3/RNNoise, SenseVoice STT, 한국어 ASR 교정, 의도 파싱, cloud fallback, TTS, LMS/TIDAL, Squeezelite/ALSA, USB DAC, 디스플레이·관측성까지 전체 파이프라인. POCO F1/postmarketOS·Alpine·musl·aarch64·Docker host networking·SenseVoice 2024-07-17 고정 등 `AGENTS.md` 제약과 충돌하는 변경은 제외했다.
- **기준:** `3b1fe9b` (`agents/pocobox-audio-pipeline-improvements-2b163c85`, `origin/main`과 동기화), 작업 트리 clean.
- **환경:** 로컬 macOS / Python 3.15.3. 실기기는 postmarketOS v26.06 (Alpine 3.24.4), Linux `7.1.0-rc1-sdm845`, aarch64, Python 3.14.11, sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17, `lang=ko`, `cpuset=4-7`, LMS stable 9.1.2, native Squeezelite 2.0.0-1612.
- **검증 범위:** 오프라인 전체 테스트·의도 benchmark, 실기기 read-only 상태·24시간 로그·telemetry 집계, 200회 진단 API 합성 실험, 배포 후 health/ready·라이브 E2E·dry-run 100건. 오디오 주변기기와 TIDAL 계정 상세는 변경하지 않았다.
- **결과:** 채택 1건, 기각 3건, 보류 5건, 차단 4건, 현행 유지 15개 영역.
- **핵심 결론:**
  1. YouTube 보조 viewer의 `progress` 진단이 24시간 801건으로 반복되어 journal이 650.8MiB까지 늘었다. **측정 완료**.
  2. `progress` 로그를 60초 요약으로 바꾸면 동일 200건 요청의 journal 라인이 **200 → 1건(-99.5%)**으로 줄고, HTTP 200은 200/200 유지된다. **측정 완료**.
  3. 배포 후 실기기 200회 요청이 HTTP 200 200/200, 경고 0건, progress 로그 1건(+`suppressed_repeats`)이었고 전체 317건 OK(skip 3), 의도 180/180, 라이브 E2E 3/3, dry-run 100/100이었다. **측정 완료**.
  4. sherpa-onnx Supertonic 가드·FireRedVAD는 여전히 master에만 있고 PyPI 안정 릴리스는 2.0.4다. **미출시·차단**.
  5. Firefox ESR 153.9의 high impact 수정은 Alpine v3.24 **와 v3.25 모두** 153.8.0-r0만 제공해 운영 업데이트를 적용할 수 없다. **차단**.
  6. OpenAI `gpt-4o-mini` 2027-01-14 폐지 예정 → `gpt-6-luna`, `gpt-4o-mini-transcribe` 2027-02-26 폐지 예정 → `gpt-transcribe`/`gpt-live-transcribe` 마이그레이션이 필요하다. **확인 완료**.
  7. Gemini 3.1 Flash-Lite의 earliest shutdown은 2027-05-07이다. **확인 완료**.
- **남은 최우선 기회:** RNNoise `vad_prob` shadow 비교(V25), AEC3 delay sweep(A15), OpenAI fallback 모델 마이그레이션(D13), postmarketOS v26.12·Firefox ESR 갱신 경로(D14), kiosk `policies.json` 하드닝(D15).

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다. 실행하지 않은 실험은 성공으로 세지 않았다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1, Alpine 3.24.4, kernel 7.1.0-rc1-sdm845 | 메모리 2,380/5,546MiB 사용, avail 2,214MiB | 부팅·커널 변경은 범위 밖 | keep-current | 검증 가능한 후보 없음 |
| Network/always-on | systemd, Wi-Fi no-powersave, mDNS, nftables | `/health`·`/ready` 정상, failed unit 0 | 시스템 설정 변경 없음 | keep-current | 현행 유지 |
| LMS/catalog | Docker `stable` digest `260891cf…`, LMS 9.1.2, TIDAL 1.11.1 | 24h 로그 폭탄·LMS 오류 없음 | LMS 9.2.0 이미지와 stable tag 확인 | keep-current | stable이 2026-12-04 빌드로 그대로이고 사용자 stable-only 정책 |
| Playback/Squeezelite | native ARM64 2.0.0-1612, direct ALSA, VISEXPORT | underrun/xrun 0건 | 새 안정 release 없음 | keep-current | 오디오 경로 변경 없음 |
| USB DAC automation | udev/systemd watcher, ALSA card 0 | active, DAC 정상 | 새 후보 없음 | keep-current | 핫플러그 경로 변경 없음 |
| Mic/speaker routing | PulseAudio 17, internal mic RUNNING, internal speaker sinks | DAC는 PulseAudio 경로 밖, TTS는 내장 스피커 | PipeWire 전환은 대규모 변경 | keep-current | 경로 격리 검증됨 |
| AEC/DSP | WebRTC AEC3 + bandpass + RNNoise | AEC3 active, VISEXPORT connected | webrtc-audio-processing 2.0/2.1, AEC3 delay sweep | keep-current + **deferred A15** | 2.x는 API breaking이고 delay sweep은 실측 후 판단 |
| VAD/recording | dynamic `wake_cmd_floor`, 0.7초 후행 무음, rolling 10분 | clip ratio 0, 동적 floor 유지 | Silero v6.3, TEN v1.0-ONNX, FireRedVAD, RNNoise `vad_prob` | keep-current + **deferred V25** | Silero/TEN은 병행 세션 paired 결과로 현행 유지, RNNoise shadow는 미실시 |
| Wake word | Vosk 0.3.50 grammar + local verifier | wake false reject 0, last phrase null | Vosk 최신 release 확인 | keep-current | 공식 최신 release가 동일 |
| Local STT | SenseVoice INT8 2024-07-17, sherpa-onnx 2.0.4 | STT 오류 0, p50 243.9ms / p95 281.3ms (n=586) | sherpa master PR #4258/#4467, PyPI 2.0.4 | keep-current + **blocked V22** | 다음 안정 릴리스에 가드 포함 여부 대기 |
| ASR correction/context | adaptive learner + Jamo/alias/context | pending 2, active 0, applications 0, write ok | Kiwi 0.25 | **blocked V15** | yanked·musl/Python 3.14 빌드 실패, 기존 TODO 유지 |
| Intent/routing | rule fast-path + local SLM + text-only cloud | 오프라인 180/180, 1.372ms/cmd | Gemini 4/Transcribe 1/Live 1 | keep-current | 로컬 우선·텍스트 전용·비용/프라이버시 제약 유지 |
| Execution/verification | LMS/TIDAL/YouTube executor, dry-run 100/100 | YouTube 403/502 2건, retry 후 206 미확인 | client rotation·캐시 폐기·paired 재현 | **deferred V23** | 단발 장애 원인은 미검증, 큰 추출기 변경은 금지 |
| TTS/feedback | local Supertonic + edge-tts fallback | ACK TTS 자체 약 5.2초는 별도 과제 | edge-tts 7.4.2의 connector/WebSocket 수정 | keep-current | custom connector를 쓰지 않아 당장 이득이 없고 의존성 업그레이드는 별도 근거 필요 |
| Quiz | bilingual listening quiz, blind STT | quiz inactive, 오류 없음 | 새 후보 없음 | keep-current | blind answer 격리 유지 |
| Display/dashboard | kiosk UI 243, SSE, dashboard | 보조 viewer가 동일 `progress` 진단 반복 | progress 로그 60초 요약 | **adopted** | 재생 동작 변경 없이 journal 라인 99.5% 감소 |
| Telemetry/diagnostics | voice journal, health/readiness | voice journal 650.8MiB, 반복 progress 801건 | reason별 60초 throttle | **adopted** | 진단 정보 보존·다른 경고 즉시 기록 |
| Testing/deployment | unittest, live E2E, dry-run benchmark | baseline/final 315→317 OK | 신규 회귀 2건 | **adopted** | 전체·의도·라이브 검증 통과 |
| Security/privacy/supply chain | local-first STT, text-only cloud, rolling 0600 | dbus/Firefox 보안 백포트 미해소 | Firefox ESR 153.9, Alpine v3.24/v3.25 | **blocked D10** | 두 저장소 모두 153.8.0-r0만 제공 |
| Cloud model lifecycle | Gemini 3.1 Flash-Lite, OpenAI gpt-4o-mini / gpt-4o-mini-transcribe | 폐지 예정일 존재 | `gpt-6-luna`, `gpt-transcribe`, `gpt-live-transcribe` | **deferred D13** | 마감 전 계획적으로 마이그레이션 필요 |
| OS/kiosk lifecycle | postmarketOS v26.06 (Alpine 3.24), firefox-esr 153.8.0-r0, cage 0.3.0-r0 | ESR 백포트 지연 | postmarketOS v26.12 경로, `policies.json` 하드닝 | **deferred D14/D15** | 운영 OS/kiosk 변경은 별도 검증 필요 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | ---: | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | 로컬 macOS (Python 3.15.3) | 315 tests | OK (skip 3) | `requests` 미설치 환경에서는 1건 ModuleNotFoundError → 임시 venv에 `requests` 설치 후 317건 OK(skip 3) |
| `python3 tests/run_voice_benchmark.py` | 로컬 macOS | 180 commands | 180/180, 1.372ms/cmd | 실패 없음 |
| `python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | 실기기 | 100 commands | 100/100 | 실패 없음 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` | 실기기 | 3 tests | 3/3 OK, 24.741s | 실패 없음 |
| `curl /health`, `curl /ready` | 실기기 | 1 | `ok:true`, ready 200, UI 243 | STT/LMS 모두 `true` |
| voice journal 24h 집계 | 실기기 | 1 | voice 3,277 lines; YouTube 855; progress 801; Local STT candidate 458; wake 7; HTTP 574; ERROR 0; WARNING 24. 전체 journal 650.8MiB | 동일 보조 viewer UA 반복 |
| YouTube media 24h 집계 | 실기기 | 1 | 206 92건, 502 2건, 403 2건 | 1회 장애 후 복구 미확인 |
| Telemetry 24h 집계 | 실기기 | 758 events | `rms_ignored_music` 329, `command_verification_mismatch` 255, `wake_near_miss` 71, `gemini_skipped_ambient` 68, `gemini_api_call` 19, `command_result` 11, `wake_command_empty` 3, `wake_command_ok` 1, `wake_triggered` 1 | 확인 필요, 별도 과제 |
| STT latency stats | 실기기 | n=586 | min 202.0ms, p50 243.9ms, p95 281.3ms, max 421.9ms | journal 기반 측정 |
| 서비스·자원 | 실기기 | 1 | voice MemoryCurrent 410,210,304B(~391MiB, 기준선 307,384,320B~293MiB); stt 687MiB CPU 0.03%; lms 181.9MiB CPU 8.02%; mem total 5,546MiB used 2,380MiB avail 2,214MiB | NRestarts 0 (pulseaudio 1 historic) |
| 배포 | 실기기 | 1 | UI 243, `/health` ok, `/ready` ok, 주요 서비스 active | 배포 스크립트 정상 종료 |

### 3.2 제약

- SenseVoice 모델은 `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17` + `STT_LANG=ko` + `cpuset=4-7`로 고정.
- Docker `network_mode: host` + `build.network: host` 고정(Alpine nftables bridge DNS 차단).
- Squeezelite USB DAC 출력은 PulseAudio 경로를 우회하며, TTS/치임은 내장 스피커 sink로 격리.
- `wake_cmd_floor` 동적 임계값 유지(정적 40.0 임계 금지).
- `transcribe_blind_audio()`는 예상 답을 참조하지 않는 blind 유지.
- 실기기 시크릿은 `/etc/pocobox/voice.env`(0600)에서만 읽고 로그에 남기지 않는다.

## 4. 후보 목록과 평가 결과

| ID | 후보 | 대안 | 근거 | 결과 |
| --- | --- | --- | --- | --- |
| C01 | YouTube `progress` 진단 로그 | 60초 요약 + `suppressed_repeats` | 24h journal progress 801건, 전체 650.8MiB | **채택** (200→1, -99.5%) |
| C02 | VAD 교체 (Silero v6.3 / TEN v1.0.6.10) | 현행 dynamic VAD 대비 paired A/B | 50회×3조건 paired 결과: Silero 감지 실패, TEN은 명령 p50 1.920s 동등 | **기각** (병행 세션 paired 결과 기준, 현행 유지) |
| C03 | FireRedVAD 도입 | sherpa-onnx master PR #4467 | 안정 릴리스 2.0.4에 미포함, master-only | **차단** |
| C04 | sherpa-onnx Supertonic 가드 | master PR #4258 | 2.0.5+ 미출시 | **차단** (V22 유지) |
| C05 | Kiwi/kiwipiepy 0.25 fuzzy 교정 | shadow-only Jamo learner 대비 | PyPI yanked(critical bug), musl/Python 3.14 빌드 실패 | **차단** (V15 유지) |
| C06 | Gemini 3.1 Flash-Lite structured outputs | local schema 검증 유지 + A/B | baseline/candidate 각 6쌍 모두 성공 0/6(503, read timeout) | **차단** (D04 유지) |
| C07 | Firefox ESR 153.9 업데이트 | Alpine 공식 패키지 | v3.24·v3.25 모두 153.8.0-r0 | **차단** (D10 유지) |
| C08 | RNNoise `vad_prob` 기반 shadow VAD | 현행 dynamic floor 대비 shadow 지표만 수집 | RNNoise가 이미 DSP 경로에 존재해 추가 의존성 없음 | **보류** (V25) |
| C09 | AEC3 capture/render delay 튜닝 | `VOICE_AEC3_DELAY_MS` sweep | AEC3 active 상태에서 지연 sweep으로 잔향 억제 이득 가능 | **보류** (A15) |
| C10 | OpenAI fallback 모델 마이그레이션 | `gpt-4o-mini`→`gpt-6-luna`, `gpt-4o-mini-transcribe`→`gpt-transcribe`/`gpt-live-transcribe` | gpt-4o-mini 2027-01-14, transcribe 2027-02-26 폐지 예정 | **보류** (D13) |
| C11 | postmarketOS v26.12 / Firefox ESR 갱신 경로 | OS 마이그레이션 계획 + ESR 백포트 | ESR 153.9가 Alpine에 미제공, pmOS v26.12는 Alpine 3.25 기반 | **보류** (D14) |
| C12 | kiosk `policies.json` 하드닝 | web安全 정책 최소화 | Firefox ESR 153.9 대비 보안 하드닝 여지 | **보류** (D15) |

## 5. C01 상세 — YouTube `progress` 로그 60초 요약

- **문제:** 보조 viewer가 재생 위치 진행 상황을 알리는 `progress` 진단이 매 요청마다 기록되어 24시간 801건이 journal을 650.8MiB까지 끌어올렸다.
- **변경:** `services/voice_control/daemon.py`의 `RepeatedYouTubeIssueLog`가 `progress` reason도 throttle 대상으로 포함하고, 최초 1건은 상세 로그로 남기고 이후는 60초 주기로 `suppressed_repeats` 건수를 붙여 기록한다. `mse-unsupported-mime`·`viewer-media-error` 경고 정책은 그대로 유지했고, 응답 본문(`{"ok": true}`)과 재생 동작은 변경하지 않았다.
- **실험:** 동일 조건 200건 진단 요청을 control(기존 코드)과 candidate(변경 코드)로 각각 실행해 journal 라인 수와 HTTP 상태를 비교했다.

| 지표 | control | candidate | 변화 |
| --- | ---: | ---: | --- |
| progress journal 라인 | 200 | 1 | **-99.5%** |
| HTTP 200 | 200/200 | 200/200 | 유지 |
| 응답 본문 | `{"ok": true}` | `{"ok": true}` | 유지 |

- **사전 임계치:** 로그 라인 감소율 ≥98%, HTTP 200 비율 100% 유지, 응답 스키마 불변 → **충족**.
- **회귀 테스트:** `tests/test_daemon_http.py`에 progress 첫 기록·요약·타 reason 즉시 기록 2건을 추가했다.

## 6. 채택 및 검증

| 항목 | 결과 |
| --- | --- |
| 채택 커밋 | `ede58fc` (`perf(display): summarize repeated YouTube progress logs`) |
| 변경 파일 | `services/voice_control/daemon.py`, `tests/test_daemon_http.py` |
| 오프라인 전체 테스트 | 317건 OK (skip 3) |
| 의도 benchmark | 180/180, 1.372ms/cmd |
| 실기기 dry-run | 100/100 |
| 라이브 E2E | 3/3 OK |
| 배포 | UI 243, `/health` ok, `/ready` ok, 주요 서비스 active, NRestarts 0 |

## 7. 기각·보류·차단

### 7.1 기각
- **C02 VAD 교체:** 병행 세션이 실기기에서 50회×3조건 paired A/B를 마쳤다. Silero VAD v6.3은 감지 확률 최대 ~0.08로 임계 0.5에 미달(0/50 실패)했고, TEN VAD는 명령 p50 1.920s로 현행과 동일(개선 없음)했다. 현행 dynamic `wake_cmd_floor` 유지.

### 7.2 보류(신규 TODO 등록)
- **V25** RNNoise `vad_prob` shadow 지표 수집 후 현행 동적 floor와 paired 비교.
- **A15** AEC3 capture/render delay sweep으로 잔향 억제 이득 측정.
- **D13** OpenAI fallback 모델 마이그레이션(2027-01-14 / 2027-02-26 마감).
- **D14** postmarketOS v26.12(Alpine 3.25) 경로 및 Firefox ESR 백포트 갱신 계획.
- **D15** kiosk `policies.json` 보안 하드닝.

### 7.3 차단(기존 TODO 유지)
- **V22** sherpa-onnx 2.0.5+ 안정 릴리스 대기(Supertonic 가드·FireRedVAD).
- **V15** Kiwi 0.25 yanked + musl/Python 3.14 빌드 실패.
- **D04** Gemini 응답 503/timeout으로 paired 비교 불가.
- **D10** Firefox ESR 153.9 미제공(Alpine v3.24·v3.25 모두 153.8.0-r0).

### 7.4 현행 유지
- SenseVoice 2024-07-17 INT8 / `lang=ko` / `cpuset=4-7`, LMS `stable` 고정, Squeezelite direct ALSA + VISEXPORT, PulseAudio 내장 스피커 격리, Vosk grammar wake-word, blind quiz STT, 로컬 우선 + 텍스트 전용 cloud fallback.

## 8. 병행 세션 기록 (참고)

- V24(Silero/TEN VAD paired A/B)는 병행 세션이 주 체크아웃에서 완료했다. 실기기 SSH 복구 후 TEN VAD 1.0.6.10을 aarch64에서 빌드하고 50회×3조건 paired 측정을 마쳤으며, 결과는 현행 dynamic VAD 유지 결정이다. 본 세션은 해당 미커밋 변경을 수정·삭제하지 않았다.

## 9. 재현 방법

```sh
# 오프라인 전체 테스트 (requests가 있는 환경)
python3 -m unittest discover -s tests -p "test_*.py" -v

# 의도 benchmark + 실기기 dry-run
python3 tests/run_voice_benchmark.py
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100

# 라이브 E2E
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v

# 실기기 상태/로그
ssh pocobox 'systemctl is-active pocobox-voice pocobox-squeezelite pocobox-dac-autoplay; journalctl -u pocobox-voice --since "24 hours ago" --no-pager | wc -l'
```

## 10. 참고 출처

- sherpa-onnx PyPI(최신 안정 2.0.4): https://pypi.org/project/sherpa-onnx/
- OpenAI 모델 폐지 일정: https://developers.openai.com/api/docs/deprecations
- Gemini 모델 폐지 일정: https://ai.google.dev/gemini-api/docs/deprecations
- Alpine v3.24 firefox-esr: https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr
- Alpine v3.25 firefox-esr: https://pkgs.alpinelinux.org/package/v3.25/community/aarch64/firefox-esr
- Mozilla ESR 보안 권고: https://www.mozilla.org/en-US/security/advisories/
- LMS Docker 이미지: https://hub.docker.com/r/lmscommunity/lyrionmusicserver/tags
- Squeezelite: https://github.com/logicspot/squeezelite/releases
- PulseAudio: https://gitlab.freedesktop.org/pulseaudio/pulseaudio
- postmarketOS 릴리스: https://postmarketos.org/releases/
- Piper TTS: https://github.com/OHF-Voice/piper1-gpl/releases
- Silero VAD: https://github.com/snakers4/silero-vad
- TEN VAD: https://github.com/TEN-framework/ten-vad
- RNNoise: https://github.com/xiph/rnnoise

## 11. 후속 TODO 실험 — V25 RNNoise `vad_prob` shadow VAD

- **사전 설계:** 한 변수만 RNNoise `vad_prob >= 0.5`로 바꾼 shadow-only 비교. command/music/noise 각 20쌍, 20ms chunk, 후행 무음 0.7초, no-speech 3.5초, 최대 4.8초. 명령 완료 p50 ≥10% 단축 또는 조기 종료율 ≥20% 감소 시에만 채택 검토. 거짓 트리거 증가, STT exact 일치 회귀, CPU/RSS 10% 초과 증가는 기각 조건.
- **측정 방법:** 실기기 `/usr/lib/librnnoise.so.0`의 10ms `rnnoise_process_frame`을 사용하고 동일 16kHz PCM을 48kHz로 확장해 2프레임씩 처리했다. control은 현행 dynamic `wake_cmd_floor` 알고리즘이다. STT는 운영 SenseVoice 2024-07-17 INT8 `/transcribe?language=ko`에 각 trimmed clip을 보내 원본 fixture 전사와 정규화 후 비교했다. 운영 VAD와 오디오 경로는 변경하지 않았다.

| 조건 | 지표 | dynamic control | RNNoise candidate | 판정 |
| --- | --- | ---: | ---: | --- |
| command (n=20) | 완료 p50 | 1.94s | 1.94s | 개선 없음 |
| music+command (n=20) | 완료 p50 | 1.94s | 1.96s | 1.0% 악화 |
| command+music (n=40) | 조기 종료 | 0/40 | 0/40 | 동등 |
| music-only (n=20) | 거짓 트리거 | 20/20 | 20/20 | 증가 없음, 미해결 |
| command (n=20) | STT exact | 3/20 | 3/20 | 회귀 없음 |
| music+command (n=20) | STT exact | 0/20 | 0/20 | 회귀 없음 |
| 전체 VAD 처리 | CPU time | 0.124s | 3.644s | 29.36배, 가드레일 위반 |

- **결정:** **rejected**. p50 단축과 조기 종료 감소가 없고 CPU가 크게 증가해 운영 dynamic VAD를 유지한다. 최대 RSS는 실험 프로세스 누적 peak 46,328KiB로, 이미 RNNoise를 적재한 운영 프로세스의 별도 RSS 증가를 입증하는 독립 측정은 아니므로 메모리 개선/회귀는 주장하지 않는다. CPU 기각만으로도 채택 조건을 충족하지 않는다.
- **제한:** command/music/noise 각 20쌍은 deterministic fixture 기반이며 50쌍 이상의 실제 living-room 장시간 표본은 아니다. 그러나 사전 임계치와 CPU 가드레일을 명확히 통과하지 못해 추가 운영 후보 실험은 진행하지 않았다.

## 12. 후속 TODO 실험 — A15 AEC3 delay sweep

- **사전 설계:** 한 변수만 `aec3_delay_ms`로 바꾸고 110/130/150/170/190ms를 비교. 150ms control 대비 잔향 억제 중앙값 ≥1dB 개선이어야 채택 검토하며, 명령 dry-run 회귀와 지연 증가를 가드레일로 둔다.
- **측정 방법:** 실기기에서 같은 TIDAL 곡을 18%로 재생해 `music_playing=true`, `aec3_active=true`를 확인했다. 각 후보 적용 후 6초 warmup, 0.4초 간격 health 20표본을 수집했다. 후보마다 `ko_next`, `ko_pause`, `ko_tidal_mix`, `ko_volume_50` 4개 WAV를 `/voice/audio?dry_run=1`로 전사·의도·dry-run 실행해 성공률과 HTTP 포함 지연을 측정했다. dry-run은 마이크/AEC 음향 경로를 통과하지 않으므로 음향 명령 인식률 자체의 개선은 주장하지 않는다.

| delay | AEC3 active 표본 | 잔향 억제 p50 | 평균 | dry-run | dry-run p50 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 110ms | 20/20 | 3.15dB | 3.86dB | 4/4 | 366.78ms |
| 130ms | 20/20 | 3.45dB | 3.61dB | 4/4 | 344.16ms |
| **150ms control** | 20/20 | **3.35dB** | **3.85dB** | **4/4** | **369.25ms** |
| 170ms | 20/20 | 3.15dB | 3.15dB | 4/4 | 367.83ms |
| 190ms | 20/20 | 3.40dB | 3.43dB | 4/4 | 335.99ms |

- **결정:** **rejected / keep-current**. 최고 후보 130ms도 control 대비 +0.10dB에 그쳐 사전 1dB 기준을 충족하지 못했다. dry-run 회귀는 없었으나 이것만으로 음향 이득을 입증할 수 없다. 운영 150ms를 유지한다.
- **복원:** 원래 playlist index 11, 위치 129.2747초, pause, volume 100을 최종 상태로 복원하고 delay 150ms와 `/ready` 200을 확인했다.

## 13. 후속 TODO 평가 — D13 OpenAI fallback 모델 마이그레이션

- **공식 일정(2026-12-15 확인):** `gpt-4o-mini`는 2027-01-14 폐지, 권장 대체는 `gpt-6-luna`. `gpt-4o-mini-transcribe`는 2027-02-26 폐지, 권장 대체는 파일 전사 `gpt-transcribe` 또는 실시간 `gpt-live-transcribe`다.
- **호환성 원인:** 현재 `_openai_text_intent`와 퀴즈 경로는 `/v1/chat/completions` + `response_format: json_object` + `temperature`를 사용한다. `_openai_transcribe`는 `/v1/audio/transcriptions` multipart에 단수 `language=ko`를 보낸다. 공식 transcription 가이드는 `gpt-transcribe`/`gpt-live-transcribe`가 복수 `languages`를 사용하며 **모델 ID만 변경해도 모든 기능이 보존되지 않는다**고 명시한다. 따라서 기본값 문자엘만 바꾸는 변경은 안전하지 않다.
- **검증 가능성:** 실기기 `/health`의 `openai_configured=false`이고 `/etc/pocobox/voice.env`의 `OPENAI_API_KEY`도 비어 있다. 후보 모델 목록/접근성, 실제 JSON 스키마, 한국어·영어 명령 정확도, 지연과 비용을 기존 모델과 paired 비교할 수 없다.
- **결정:** **blocked / 미검증 모델 교체 금지**. API 자격 증명 확보 후 ① `gpt-6-luna` Chat Completions JSON 모드와 reasoning 파라미터 호환성 확인, ② `gpt-transcribe` 파일 업로드의 `languages` 대응, ③ 동일 한/영·잡음·code-switching fixture로 정확도/CER/지연/비용 paired 비교, ④ `/health`·`/ready`·dry-run·로컬 우선 및 텍스트 전용 fallback 회귀 검증을 순서대로 수행한다. 현재 기본값과 운영 코드는 변경하지 않는다.
- **출처:** https://developers.openai.com/api/docs/deprecations , https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md#migration-quickstart , https://developers.openai.com/api/docs/guides/transcription.md (모두 2026-12-15 확인).

## 14. 후속 TODO 평가 — D14 postmarketOS v26.12 / Firefox ESR 경로

- **현재:** 실기기 postmarketOS v26.06, Alpine 3.24.4, 저장소는 pmOS v26.06 + Alpine v3.24 main/community, `firefox-esr-153.8.0-r0`이다.
- **2026-12-15 재확인:** 공식 Alpine v3.24와 v3.25 aarch64 패키지 페이지가 모두 `firefox-esr 153.8.0-r0`을 제공한다. 따라서 v26.12(Alpine 3.25) 경로로 이동해도 ESR 153.9 high impact 수정 확보 문제는 해결되지 않는다.
- **결정:** **blocked/deferred**. 전체 OS 업그레이드는 이번 실행의 대규모 변경 금지 범위이며, 검증된 부팅 복원 시험 없이 유일한 실기기를 마이그레이션하지 않는다. 저장소 혼합·tarball 설치·v3.25 핀 추가도 하지 않았다.
- **재개 조건:** 공식 v3.25에 ESR 153.9 이상이 배포되고 별도 부팅 복원 경로가 검증된 뒤, pmOS v26.12로 이동하면서 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구, voice/STT/LMS/Squeezelite/USB DAC 회귀를 함께 검증한다.
- **출처:** https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr , https://pkgs.alpinelinux.org/package/v3.25/community/aarch64/firefox-esr (2026-12-15 확인).

## 15. 후속 TODO 실행 — D15 kiosk Firefox policy hardening

- **원인 확인:** 실기기 Firefox ESR 153.8.0은 `/usr/lib/firefox-esr/distribution/policies.json`에 telemetry/Pocket/기본 검색/uBlock 등 기본 보호가 있었지만 Firefox 계정, 폼 기록, 비밀번호 저장/공개, 프로필 import/refresh, private browsing, 기본 브라우저 확인, network prediction은 kiosk 용도에 맞게 제한되지 않았다. 카메라·마이크·위치·알림·screenshare 신규 권한 요청도 차단되지 않았다.
- **수정:** `infra/display/policies.json`에 PocoBox overlay 정책만 두고, deploy 시 배포판의 기존 global policy JSON을 읽어 동일 키는 PocoBox 값으로 덮고 나머지는 보존한 병합 파일을 `/etc/firefox/policies/policies.json`에 원자적으로 설치한다. 이렇게 해야 system-wide policy가 distribution policy를 가리지 않아 기존 uBlock·telemetry·검색 보호를 잃지 않는다. 정책 overlay는 계정·폼·비밀번호·프로필·기본 브라우저·network prediction을 제한하고 camera/microphone/location/notifications/screen-share의 신규 요청을 block+lock한다. 자동 업데이트는 Alpine 패키지 관리를 따르므로 `AppAutoUpdate`·`BackgroundAppUpdate`를 끈다.
- **브라우저 정책 확인:** headless ESR로 `about:policies`를 렌더링해 신규 overlay와 기존 `DisableTelemetry`·`DisablePocket`·`DisableFirefoxStudies`·`ExtensionSettings`·`SearchEngines`가 함께 Active임을 확인했고 정책 파싱 오류는 없었다.
- **실기기 회귀:** 배포 후 `/health`·`/ready`·`/display`·`/dashboard`가 모두 HTTP 200이고 `ready=true`, LMS/STT dependency가 모두 true였다. `/display/events`는 `: connected`, 실제 화면 screenshot은 Now Playing UI를 정상 렌더링했다. `/display/rotate`로 270°→normal→auto를 적용해 각각 `ok=true`를 받았고 autorotate service는 active였다. Firefox PID를 강제 종료한 뒤 8초 안에 새 PID가 시작되고 `/display`가 다시 200이 되었으며 touch shim `libpocobox_cage_touch`도 복구 프로세스에 재로드됐다.
- **자동화 회귀:** 오프라인 전체 317테스트(skipped=3), live E2E 3/3, 실기기 `dry_run` 명령 100/100 통과. dry-run은 HTTP·STT·의도 경로의 p50 1086.08ms, p95 2282.46ms였다.
- **결정:** **adopted**. kiosk 전용 Firefox의 계정·개인 데이터·권한 surface를 줄이면서 기존 배포판 보호를 보존했고, 표시·SSE·회전·터치 shim·자동 복구·음성 경로 회귀가 없다.

## 16. 후속 TODO 실험 — D04 Gemini structured outputs

- **사전 설계:** 한 변수만 `generationConfig.responseSchema` 추가. control은 현행 `responseMimeType: application/json`, candidate는 허용 intent enum과 `action/query/answer/fallback_queries/confidence` 필수 스키마다. 로컬 `_intent_from_llm_payload` 검증과 텍스트 전용 fallback은 유지한다. 성공률·스키마 유효율·`answer_qa`/`unknown` 정확도·지연을 비교하고 오분류 증가 시 기각한다.
- **샘플:** synthetic `answer_qa` 질문("서울에서 부산까지 KTX로 얼마나 걸려?")과 `unknown` ambient 문장("오늘 아침 식빵이 좀 눅눅했어") 각각 3쌍, 총 12회. 호출 간 6.1초 간격, 15초 timeout, 개인 음성·로그·사용자 데이터는 전송하지 않았다.

| 지표 | baseline | responseSchema candidate |
| --- | ---: | ---: |
| HTTP/API 성공 | 6/6 | 6/6 |
| JSON·스키마 유효 | 6/6 | 6/6 |
| 기대 action 일치 | **6/6** | **3/6** |
| 성공 응답 p50 | 2337.7ms | 2934.9ms |

- **원인:** 후보는 `answer`를 필수로 요구했기 때문에 ambient 문장 3/3도 `answer_qa`로 분류했다. control은 같은 문장을 3/3 `unknown`으로 유지했다. 이는 structured output 자체가 항상 나쁘다는 뜻이 아니라, 이번 필수 필드 설계가 의미 분류를 왜곡했다는 결과다.
- **결정:** **rejected**. 스키마 유효율 이득은 없고 의도 회귀와 지연 증가가 있어 현행 JSON MIME + 로컬 검증 경로를 유지한다. 운영 코드·모델·quota·로컬 우선·텍스트 전용 fallback은 변경하지 않았다.

## 17. 후속 TODO 실험 — V15 Kiwi fuzzy 교정

- **버전/빌드:** 0.25.0은 여전히 yanked지만 0.25.1은 yanked가 아니며 `Z_CODA` 크래시와 `raw_form` 수정을 포함한다. Python 3.14/aarch64/musl에 `kiwipiepy_model 0.25.0`과 `kiwipiepy 0.25.1`을 `/tmp` target으로만 설치했다. 기본 `-j3`는 `CoNgramModel.cpp`에서 OOM이 재현됐고, 임시 소스의 build parallel만 `-j1`로 낮춰 약 80분 빌드 후 wheel 생성과 import를 성공했다. 운영 패키지는 설치하지 않았다.
- **사전 설계:** `TypoTransformer([], fuzzy_typo_cost=2.5, fuzzy_real_word_errors=False, fuzzy_min_jamo=3)`를 shadow-only로 적용. `typo_cost > 0`인 토큰만 원문에서 교체해 형태소 lemma 변화가 일반 문장을 훼손하지 않게 했다. control은 현행 Jamo·2회 확인 learner + rule parser다. 일반 명령 180건·negative 6건·confirmed corrections 8건에서 의도·false rewrite를 비교하고 p50/p95/RSS를 측정했다. blind quiz에는 연결하지 않았다.

| 지표 | 현행 learner/rule | Kiwi shadow |
| --- | ---: | ---: |
| 일반 명령 의도 | 180/180 | 180/180 |
| negative non-command | 6/6 | 6/6 |
| confirmed correction 의도 | 8/8 | 6/8 |
| 정확한 target 문자열 교정 | 8/8 | 1/8 |
| 일반 명령 변경 | — | 1/180 (`핑느`→`핑크`, 의도 동일) |
| 분석 p50 / p95 | — | 0.633ms / 1.551ms |
| RSS | 36,996KiB | 420,568KiB (+383,572KiB) |

- **주의:** 후보의 correction 의도 6/8 중 5건은 Kiwi가 원문을 바꾸지 않았지만 기존 aliases가 이미 처리한 사례다. Kiwi가 실제로 고친 것은 `모차르느`→`모차르트` 1건이며, 이는 기존 learner도 2회 확인으로 처리한다. 따라서 confirmed correction 이득은 없다.
- **추가 확인:** `fuzzy_real_word_errors=True`로 같은 8건을 spot check해도 변경은 `모차르느` 1걸뿐이었고, 첫 분석 호출은 2,354.3ms였다. 더 느린 옵션으로도 정확도 이득이 확인되지 않았다.
- **결정:** **rejected**. 낮은 분석 지연에도 불구하고 정확도 이득이 없고 모델 RSS가 약 375MiB 증가한다. 운영 Jamo·2회 확인 learner, aliases, blind quiz 격리, SenseVoice와 배포를 유지한다. 임시 빌드·모델·pip cache는 삭제했다.

## 18. 후속 TODO 재확인 — V22 sherpa-onnx 다음 안정 릴리스

- 2026-12-15 PyPI 최신 버전은 **2.0.4**, GitHub의 최신 일반 버전 tag도 **v2.0.4(2026-12-09)**다. `js-vad`는 별도 자산 tag이며 Python 안정 버전 상승이 아니다.
- Supertonic 비유한 duration/파형 길이 가드 PR k2-fsa/sherpa-onnx#4258, FireRedVAD export #4467, C++ runtime #4476은 모두 2026-12-10~11에 master 병합됐지만 v2.0.5+ 안정 릴리스는 아직 없다.
- **결정:** **blocked 유지**. master를 임의 빌드해 paired 실험하는 것은 TODO의 안정 릴리스 전제와 미검증 모델 교체 금지에 맞지 않는다. 운영 sherpa-onnx 2.0.4·SenseVoice 2024-07-17 INT8·`lang=ko`·`cpuset=4-7`은 변경하지 않는다.

## 19. 후속 TODO 재확인 — D10 Firefox ESR 보안 패키지

- 2026-12-15 공식 Alpine v3.24/aarch64 패키지 페이지와 실기기 `apk policy firefox-esr`이 모두 **153.8.0-r0**을 나타낸다. v3.25/aarch64도 같은 버전이므로 D14 경로로도 해결되지 않는다.
- Mozilla `mfsa2026-138`의 ESR 153.9 high impact 수정은 여전히 **미해결**이다. 저장소 혼합·tarball 설치·OS 전체 업그레이드는 TODO와 이번 실행 제약에 위배되므로 적용하지 않았다.
- **결정:** **blocked 유지**. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 D15에서 채택한 policy 병합이 새 패키지의 distribution policy와도 유지되는지 함께 확인한다. 이어 kiosk `/display`·`/dashboard`·SSE·터치/회전·Firefox/cage 자동 복구를 재검증한다.
