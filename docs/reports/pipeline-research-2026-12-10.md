# PocoBox 전체 파이프라인 리서치 리포트 — 2026-12-10

## 1. 요약

- **범위:** 전체 음성·오디오 파이프라인(19개 영역). 재생을 바꾸는 음원/핫플러그 실험은 수행하지 않음.
- **기준:** `0b8288f` (`agents/pocobox-daily-automation-setup-c0a84d79`, `origin/main`과 동일), 작업 트리 clean.
- **환경:** 로컬 macOS 26.7.4 / Python 3.15.2. 실기기 Alpine 3.24.4, kernel `7.1.0-rc1-sdm845`, Python 3.14.10, PulseAudio 17.0-r7, sherpa-onnx 2.0.3, SenseVoice INT8 2024-07-17.
- **검증 범위:** 오프라인 전체 테스트, 오프라인/라이브 dry-run 의도 벤치마크, 라이브 E2E, `/health`·`/ready`, PulseAudio/오디오 상태, 배포.
- **결과:** 채택 1건, 신규 보류 2건, 기존 보류·차단 3건, 나머지 현행 유지. 기각 0건.
- **핵심 결론:** PulseAudio 클라이언트 autospawn이 systemd 데몬 재시작과 경합해 관리 데몬이 62회 재시작 후 `start-limit-hit`이 됐다. 공식 `client.conf.d` drop-in으로 autospawn을 차단한 결과 음성 시험에서 새 데몬 자동 실행 0건, systemd 관리 데몬 1개·`active`·NRestarts 0을 확인했고 `634a83d`으로 배포했다.
- **남은 최우선 기회:** ① PulseAudio 17.0 `pa_memexport_put` assertion 크래시 원인, ② sherpa-onnx 2.0.4의 Supertonic NFKD/chunk 수정 paired A/B. 둘 다 실기기 증거가 부족해 TODO로 위임한다.

> 표기: `측정 완료`, `미검증`, `실기기 검증 필요`. 실행하지 않은 실험은 성공으로 세지 않는다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | Alpine 3.24.4, kernel `7.1.0-rc1-sdm845`, uptime 3d13h | 클러스터 41.3°C, battery 32.5°C, 부하 1.13/1.99/3.71로 정상 범위 | postmarketOS 기기 문서에서 generic SDM845 포트 특성 재확인 | keep-current | 커널/DTB 이동은 검증된 롤백 없이 적용 불가 |
| Network/always-on | NetworkManager no-powersave, mDNS·SSH 정상 | 새 연결 오류 없음 | Alpine 3.24 유지선 확인 | keep-current | 안정성 회귀 가능성 대비 이득 미확인 |
| LMS/catalog | `stable@sha256:260891cf…`, Up 36h | 24h 오류 없음 | 공식 stable digest가 운영 digest와 동일 | keep-current | 별도 Hi-Res/업그레이드 이득 미측정 |
| Playback/Squeezelite | Squeezelite 1612, direct ALSA `hw:CARD=DAC` | 새 underrun 없음 | upstream 1613은 Windows PortAudio 전용 | keep-current | aarch64 재생 경로에 불필요한 변경 |
| USB DAC automation | card0 USB DAC, autoplay active NRestarts 0 | 새 핫플러그 결함 없음 | 실제 탈착 실험 미수행 | keep-current + not tested | 재생을 바꾸는 탈착 시험은 이번 범위에서 제외 |
| Mic/speaker routing | PulseAudio 17.0-r7, mic RUNNING, speaker sinks SUSPENDED | **관리 데몬 외 비systemd 데몬 생성 → 62회 재시작 후 failed** | 공식 `client.conf.d` + `autospawn=no` | **adopted** | C01 참고, 실기기 A/B 통과 |
| AEC/DSP | AEC3 150ms, VISEXPORT 44.1kHz, RNNoise | 오늘 무음이라 reduction 0.0dB, FIFO 오류 0 | webrtc-audio-processing 2.1은 API breaking | keep-current | 2.x 전환은 대규모 네이티브 변경이며 이득 미측정 |
| VAD/recording | dynamic post-duck floor, rolling 20×30s/10분 | ambient 52–55, clip 0 | Silero 6.3, TEN 1.0-ONNX는 전일 실측에서 기각/보류 | keep-current | 기존 회귀 증거를 뒤집을 새 근거 없음 |
| Wake word | Vosk 0.3.50 + 한국어 문법 | 오늘 wake 이벤트 없음 | 공식 최신 release 동일 | keep-current | 새 후보 없음 |
| Local STT | SenseVoice 2024-07-17 INT8, sherpa-onnx 2.0.3 | 24h `/transcribe` 0건(트래픽 없음) | sherpa-onnx 2.0.4(2026-12-09) 릴리스 | deferred | C02: 실기기 paired A/B 없이 pin 변경 금지 |
| ASR correction | Jamo + confirmed learner, pending 2 | 새 결함 없음 | Kiwi 0.25.0 yanked/blocked 유지 | blocked (기존 V15) | 빌드·버전 문제 해결 전 미적용 |
| Intent/routing | rule 169/169, 4.914ms/cmd | cloud 호출 0 | Gemini 4 Live/Interactions 등 신규 API | keep-current | 로컬 우선·텍스트 전용 fallback 제약과 충돌 |
| Execution/verification | LMS 연결, dry-run 100/100, E2E 3/3 | 새 결함 없음 | — | keep-current | 추가 변경 근거 없음 |
| TTS/feedback | edge-tts 7.3.1 + local Supertonic | 새 실패 없음 | sherpa 2.0.4의 Supertonic NFKD/chunk 수정 | deferred | C02와 동일 실험으로 평가 |
| Quiz | blind STT 격리 유지 | 새 결함 없음 | — | keep-current | blind 경로 변경 금지 |
| Display/dashboard | Firefox ESR 153.8, cage 0.3.0, kiosk 정상 | 새 결함 없음 | Firefox 153.9는 Alpine v3.24에 부재 | blocked (기존 D10) | 공식 패키지 배포 후만 업데이트 |
| Telemetry/diagnostics | `/health`, rolling JSONL, 24h STT 오류 0 | 노이즈 이벤트 없음 | — | keep-current | 관찰 경로 변경 불필요 |
| Testing/deploy | 294건 OK(skip 3), compileall 게이트 | deploy에 client.conf.d 설치가 없었음 | `autospawn=no` drop-in 추가 | **adopted** | `634a83d`, 배포 후 UI 213 |
| Security/privacy | local-first, text-only cloud, rolling 0600 | 새 위험 없음 | autospawn 차단으로 데몬 소유 명확화 | keep-current | 시크릿·voice.env 미출력 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 비고 |
| --- | --- | ---: | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | 변경 전 | 294 | 12.586s, OK (skip 3) | 기준 통과 |
| `python3 tests/run_voice_benchmark.py` | 변경 전 | 169 | 169/169, 830.39ms, 4.914ms/cmd | rule parser 변동 없음 |
| `curl /health`, `curl /ready` | 변경 전 | 1 | `ok:true`, UI 212, ready 200 | STT/LMS 정상 |
| 서비스/컨테이너/자원 | 변경 전 | 1 | voice 258.6MB, LMS 226.9MiB, STT 584.4MiB | **PulseAudio failed, NRestarts 62** |

### 3.2 기존 문제와 실험 회귀의 구분

- **기존 문제:** 2026-12-10 00:23:18에 PulseAudio `pa_memexport_put` assertion(`memblock.c:1504`) ABRT. 같은 시각 greetd/kiosk 재시작과 Squeezelite 중지가 있었고, ABRT 후 클라이언트 autospawn이 비systemd 데몬을 만들어 systemd 재시작을 방해했다. 결과는 **관리 서비스 재시작 루프**였고, 클라이언트 연결 자체는 비systemd 데몬으로 계속 동작했다.
- **재현 여부:** ABRT 자체는 오늘 1회 관찰, 재시작 루프는 로그로 재현 확인. 근본 원인은 미해결이므로 TODO V19로 등록.
- **이번에 고치지 않은 것:** ABRT 원인 자체, Firefox/cage 재시작 경로, 재생·핫플러그 동작.
- **측정 제한:** 오늘 음악 재생·STT 트래픽·wake 이벤트가 없어 AEC reduction, STT 지연, wake TP/FP 실측 불가. 유효 샘플 부족을 0으로 취급하지 않았다.

## 4. 리서치 후보 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 결정 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | mic/speaker routing | PulseAudio `client.conf.d` `autospawn=no` | systemd가 데몬 수명을 단독 소유해 크래시 복구 경합 제거 | 설정 1줄, 공식 지원 기능, 롤백 쉬움 | [pulse-client.conf(5) v17.0](https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/raw/v17.0/man/pulse-client.conf.5.xml.in), 2026-12-10 | **adopted** |
| C02 | STT/TTS | sherpa-onnx 2.0.4 | Supertonic NFKD/chunk 수정, VAD API 정비 | 컨테이너 pin 변경, STT/TTS 동시 영향, paired 증거 없음 | [v2.0.4](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.4), [NFKD](https://github.com/k2-fsa/sherpa-onnx/commit/b7b461c2b1ec393943417c54124c83f0ca44f757), [chunk](https://github.com/k2-fsa/sherpa-onnx/commit/cd4904f5558b2950f3830fd1f35c93415f3bf0f7), 2026-12-10 | deferred |
| C03 | mic/speaker reliability | PulseAudio ABRT 원인 규명 | 크래시 자체 제거 | coredump·재현 필요, major upgrade 금지 | [PulseAudio tags](https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/tags), [Alpine 패키지](https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/pulseaudio), 2026-12-10 | deferred |
| C04 | wake | Vosk 0.3.50 | 최신 확인 | 현행과 동일 | [release](https://github.com/alphacep/vosk-api/releases/tag/v0.3.50), 2026-12-10 | keep-current |
| C05 | VAD | Silero 6.3 | 최신 확인 | 전일 명령 회귀 이력 | [release](https://github.com/snakers4/silero-vad/releases/tag/v6.3), 2026-12-10 | keep-current |
| C06 | VAD | TEN VAD 1.0-ONNX | 최신 확인 | 전일 shadow 평가 보류(D11) | [release](https://github.com/TEN-framework/ten-vad/releases/tag/v1.0-ONNX), 2026-12-10 | keep-current |
| C07 | DSP | RNNoise 0.2 / SpeexDSP 1.2.1 | 최신 확인 | 전일 실측 기각 | [RNNoise](https://github.com/xiph/rnnoise/releases/tag/v0.2), [SpeexDSP](https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1), 2026-12-10 | keep-current |
| C08 | AEC | webrtc-audio-processing 2.1 | upstream AEC 개선 | API breaking, 네이티브 재빌드·회귀 큼 | [NEWS](https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS), 2026-12-10 | keep-current |
| C09 | STT model | SenseVoice 2024-07-17 | 한국어+영어 최적 확인 | 2025-09-09 yue fine-tune은 금지 | [model card](https://huggingface.co/FunAudioLLM/SenseVoiceSmall), 2026-12-10 | keep-current |
| C10 | ASR correction | Kiwi 0.25.0 | fuzzy 교정 | yanked·musl 빌드 실패 이력 | [release](https://github.com/bab2min/Kiwi/releases/tag/v0.25.0), 2026-12-10 | blocked (V15) |
| C11 | intent | Gemini structured output | 스키마 검증 | 전일 503으로 paired 실험 불가 | [docs](https://aistudio.google.com/docs/structured-output), 2026-12-10 | blocked/deferred (D04) |
| C12 | intent | Gemini 4 Live | 실시간 음성 통합 | cloud audio fallback·local-first 위반, 대규모 변경 | [changelog](https://aistudio.google.com/docs/changelog), 2026-12-10 | keep-current |
| C13 | TTS | edge-tts 7.4.2 | connector 수정 | 전일 지연 악화 실측 | [release](https://github.com/rany2/edge-tts/releases/tag/7.4.2), 2026-12-10 | keep-current |
| C14 | LMS/TIDAL | stable digest / TIDAL 1.11.1 | 최신 확인 | digest 동일, plugin 최신 | [LMS stable](https://registry.hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable), [TIDAL](https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1), 2026-12-10 | keep-current |
| C15 | playback | Squeezelite 1613 | 최신 확인 | Windows-only 변경 | [commit](https://github.com/ralph-irving/squeezelite/commit/b02a9ac77794c9914fa2b70caa98010e9f23cc2d), 2026-12-10 | keep-current |
| C16 | display | Firefox ESR 153.9 / cage 0.3.1 | 보안·kiosk 최신 | Alpine v3.24 패키지 부재 | [Mozilla](https://product-details.mozilla.org/1.0/firefox_versions.json), [Alpine](https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr), [cage](https://github.com/cage-kiosk/cage/releases/tag/v0.3.1), 2026-12-10 | blocked (D10) / keep-current |

## 5. 실험 상세

### C01 — PulseAudio autospawn 차단

- **가설:** systemd 관리 데몬이 죽은 직후 클라이언트 autospawn이 다른 PulseAudio를 만들면 `pa_pid_file_create()`가 실패하고 systemd 재시작 루프가 발생한다. 클라이언트 autospawn을 끄면 비systemd 데몬 생성이 0이 되고 systemd만 데몬을 복구한다.
- **변경 변수 하나:** `/etc/pulse/client.conf.d/99-pocobox-no-autospawn.conf`의 `autospawn = no` 한 줄(배포 설치 포함).
- **Control:** 기존 설정. ABRT 직후 비systemd PID 1150255가 pid 파일을 점유, systemd는 62회 재시작 후 `start-limit-hit`, `/run/user/10000/pulse/pid`는 비systemd 데몬과 일치.
- **Candidate:** 공식 drop-in 적용. 검증된 PID 1150255만 종료한 뒤 `systemctl reset-failed` → `start`로 관리 데몬 복구.
- **1차 지표/사전 기준:** 자동 실행 테스트에서 PulseAudio 프로세스 0건, 복구 후 프로세스 1개, unit `active`, pid 파일과 `MainPID` 일치, NRestarts 0.
- **Guardrail:** mic RUNNING, 내장 speaker sinks 유지, USB DAC card0 유지, `/health`·`/ready` 200, dry-run 100/100, E2E 3/3, 전체 테스트 통과.
- **음성 시험:** 서비스 정지 상태에서 `env -u PULSE_SERVER pactl info` 실행 → `rc=1`, 2초 후 프로세스 0. 이후 systemd 시작 → 1개 프로세스, `MainPID=1157457`, mic RUNNING.
- **롤백:** `git revert 634a83d` 후 `/etc/pulse/client.conf.d/99-pocobox-no-autospawn.conf` 삭제 및 daemon-reload. 이 경우 기존 경합 위험이 돌아온다.

| 지표 | Baseline | Candidate | 판정 |
| --- | ---: | ---: | --- |
| 재시작 카운터 | 62회 후 `start-limit-hit` | 0회, `active/running` | 통과 |
| PulseAudio 프로세스 | 비systemd 1 + systemd 실패 반복 | 1개(systemd 소유) | 통과 |
| 자동 실행 음성 시험 | 비systemd 데몬 생성 | 0건 생성 | 통과 |
| mic/speaker/DAC | mic RUNNING, DAC card0 | 동일 유지 | 통과 |
| `/ready` | 200 | 200 | 통과 |

- **결정:** 채택. 커밋 `634a83d` push + 배포 완료.
- **근거:** 공식 문서는 autospawn이 "systems without systemd"용이며 systemd 사용 시 stop/mask 경로를 권고한다. 본 기기는 시스템 단위 소유 모델이므로 `no`가 유일한 명확한 방향이고, 위 음성 시험에서 직접 확인했다.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| PulseAudio autospawn 차단 | 재시작 62회→0회, 비systemd 데몬→0건, unit failed→active | 배포 스크립트 설치·문서 | 294건 OK(skip 3) | `634a83d` | main push + `./scripts/deploy.sh pocobox`, UI 213 | revert + drop-in 삭제 |

- 배포 후 `/health` `ok:true`, `/ready` 200, LMS/STT 정상, voice NRestarts 0, failed unit 0.
- dry-run 100/100, 라이브 E2E 3/3(9.617s). 최종 오프라인 294건 OK(skip 3).
- 리소스 변화(voice RSS 등)는 서비스 재시작과 시점 차이가 커서 개선으로 주장하지 않는다.
- 남은 위험: PulseAudio ABRT 원인 자체는 미해결(V19). autospawn 차단은 재시작 루프만 제거한다.

## 7. 기각·보류·차단·현행 유지

| ID | 상태 | 이유 | 다음 실험 |
| --- | --- | --- | --- |
| C02 sherpa 2.0.4 | deferred | Supertonic 수정은 유망하지만 실기기 paired 증거 없음 | TODO V20: 격리 컨테이너 A/B 후 STT/TTS 회귀 확인 |
| C03 PulseAudio ABRT | deferred | 원인 규명 전 major 변경 불가 | TODO V19: coredump/재현/상류 patch 조사 |
| D04 Gemini structured output | blocked/deferred | 2026-12-08 503으로 성공 응답 없음 | 정상 복구 후 paired A/B |
| V15 Kiwi | blocked | yanked·musl 빌드 실패 | 안전한 빌드/yank 해제 확인 |
| D10 Firefox 153.9 | blocked | Alpine v3.24 aarch64 153.8.0-r0만 존재 | 공식 패키지 배포 후 kiosk 회귀 검증 |
| C04–C16 나머지 | keep-current | 최신 확인 결과 현행이 이미 최신이거나, 변경 이득 대비 위험/제약이 큼 | 새 근거 발생 시 별도 실험 |

## 8. 재현 방법

```sh
git -C /Users/jayoung/work/pocobox.worktrees/pocobox-daily-automation-setup-c0a84d79 status --short
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
./scripts/deploy.sh pocobox
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s http://pocobox.local:8765/ready
ssh pocobox 'systemctl show pocobox-pulseaudio.service -p ActiveState -p SubState -p NRestarts -p MainPID; cat /run/user/10000/pulse/pid; ps -eo args | grep -c "[/]usr/bin/pulseaudio"'
```

- 시크릿, `voice.env`, 개인 음성 원본, 사용자 대화 원문은 저장·출력하지 않았다.
- 임시 실험 파일 없음. 채택된 설정 파일만 커밋·배포했다.

## 9. 출처 (모두 2026-12-10 접속)

| 주장/후보 | 1차 출처 | 확인 내용 |
| --- | --- | --- |
| PulseAudio client autospawn | <https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/raw/v17.0/man/pulse-client.conf.5.xml.in> | `client.conf.d/*.conf` 지원, autospawn 기본 yes, systemd 환경에서 autospawn 미권장 |
| PulseAudio 버전/태그 | <https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/tags>, <https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/pulseaudio> | v17.0 latest tag, Alpine v3.24 17.0-r7 |
| PulseAudio memblock 코드 | <https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/raw/v17.0/src/pulsecore/memblock.c> | `pa_memexport_put` assertion 위치 |
| WebRTC AEC3 | <https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS> | 2.1은 빌드 정리, 2.0은 API breaking |
| sherpa-onnx 2.0.4 | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.4>, [NFKD](https://github.com/k2-fsa/sherpa-onnx/commit/b7b461c2b1ec393943417c54124c83f0ca44f757), [chunk](https://github.com/k2-fsa/sherpa-onnx/commit/cd4904f5558b2950f3830fd1f35c93415f3bf0f7) | Supertonic 전처리·분할 수정 포함 |
| Vosk 0.3.50 | <https://github.com/alphacep/vosk-api/releases/tag/v0.3.50> | 공식 최신 release |
| Silero VAD 6.3 | <https://github.com/snakers4/silero-vad/releases/tag/v6.3> | 공식 최신 release |
| TEN VAD 1.0-ONNX | <https://github.com/TEN-framework/ten-vad/releases/tag/v1.0-ONNX> | 공식 최신 release |
| RNNoise 0.2 | <https://github.com/xiph/rnnoise/releases/tag/v0.2> | 공식 최신 release |
| SpeexDSP 1.2.1 | <https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1> | 공식 최신 release |
| SenseVoice | <https://huggingface.co/FunAudioLLM/SenseVoiceSmall> | 2024-07-17 사용 모델 확인 |
| Kiwi 0.25.0 | <https://github.com/bab2min/Kiwi/releases/tag/v0.25.0> | 최신 release, 기존 blocked 유지 |
| Gemini changelog / structured output | <https://aistudio.google.com/docs/changelog>, <https://aistudio.google.com/docs/structured-output> | 2026-12-08 이후 신규 API, JSON Schema 지원 |
| edge-tts 7.4.2 | <https://github.com/rany2/edge-tts/releases/tag/7.4.2> | 공식 최신 release |
| LMS stable / TIDAL | <https://registry.hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable>, <https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1> | digest/plugin 최신 확인 |
| Squeezelite 1613 | <https://github.com/ralph-irving/squeezelite/commit/b02a9ac77794c9914fa2b70caa98010e9f23cc2d> | Windows PortAudio 전용 변경 |
| Firefox / cage / Alpine | <https://product-details.mozilla.org/1.0/firefox_versions.json>, <https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr>, <https://github.com/cage-kiosk/cage/releases/tag/v0.3.1> | ESR 153.9는 Alpine v3.24 미수용, cage 0.3.1 확인 |
| postmarketOS 기기 | <https://wiki.postmarketos.org/wiki/Xiaomi_Poco_F1_(xiaomi-beryllium)> | generic SDM845 포트 특성 |
