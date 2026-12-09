# PocoBox 전체 파이프라인 리서치 — 2026-12-09

- 조사 범위: 하드웨어/OS, 네트워크, LMS/TIDAL, 재생, USB DAC, 마이크·스피커, AEC/DSP, VAD, wake word, 로컬 STT, ASR 교정, intent, executor, TTS, quiz, display, telemetry, 테스트·배포, 보안·프라이버시
- 기준 커밋: `ce8d3e9c14f9453ddf1ec2814fe72950ffad9be1` (`agents/pocobox-daily-automation-setup`, `origin/main`과 동일, 작업 트리 clean)
- 실기기: POCO F1, postmarketOS/Alpine 3.24.4, `7.1.0-rc1-sdm845`, aarch64, Python 3.14.10, uptime 2d13h
- 검증 범위: 오프라인 전체 테스트, 오프라인/라이브 dry-run 의도 벤치마크, 라이브 E2E, 기기 헬스·자원 지표, sentinel proxy A/B, WAV byte 동등성·권한 검증, 두 차례 배포. 재생을 바꾸는 음원 실험은 수행하지 않았다.
- 결정 요약: **채택 2건**(로컬 STT 프록시 차단, rolling WAV/JSON 권한 축소), 오늘 신규 기각 0건, 보류 3건, 차단 2건, 나머지 영역 현행 유지. Firefox ESR 153.9는 공식 v3.24 패키지 부재로 D10, TEN VAD는 shadow-only D11로 등록했다.
- 커밋·배포: `3d5160f`와 `1a2c038`을 각각 push·deploy하고 `/health`·`/ready`·라이브 E2E 3/3를 통과했다. 최종 UI 195, 실기기 rolling dir 0700·40개 파일 0600, 무효 프록시 환경에서 requests/urllib 로컬 STT 성공을 확인했다.

## 1. 기준선 (측정 완료)

| 항목 | 명령 | 결과 |
|---|---|---|
| 오프라인 회귀 | `python3 -m unittest discover -s tests -p "test_*.py" -v` | 260건, 10.484s, OK (skip 3) |
| 오프라인 의도 | `python3 tests/run_voice_benchmark.py` | 169/169 (100.0%), 1,072.49ms, 6.346ms/cmd |
| 라이브 dry-run | `python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | 100/100 (100.0%) |
| 라이브 E2E | `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` | 3/3 OK, 2.995s |

## 2. 실기기 스냅샷 (측정 완료)

| 지표 | 값 |
|---|---|
| `/health` | `ok:true`, UI 192, STT available, LMS connected, continuous listen on, wake engine vosk |
| `/ready` | 200, `lms:true`, `stt:true` |
| 서비스 | voice/squeezelite/dac-autoplay/pulseaudio active, voice·squeezelite·dac-autoplay NRestarts 0, failed unit 0 |
| PulseAudio NRestarts | 1 (2026-12-08 09:16 ABRT 이력, 현재 active; 새 결함 아님) |
| 컨테이너 | `pocobox-lms` Up 12h, `pocobox-stt` Up 21h, cpuset 4-7 |
| 컨테이너 자원 | LMS 157.8MiB / CPU 36.36%, STT 578.6MiB / CPU 0.02% |
| 프로세스 RSS | voice 262,100KiB, Squeezelite 34,324KiB, dac-autoplay 25,600KiB, PulseAudio 8,268KiB |
| 메모리 | used 2,663MiB, available 2,234MiB, swap used 946MiB |
| 온도 | 클러스터 35.1–42.0°C, battery 31.0°C |
| 오디오 | USB DAC card0, 내장 F1 card1, 내장 mic RUNNING, chime/TTS용 내장 스피커 sink SUSPENDED |
| RMS/게이트 | ambient 55.7, wake ambient 54.8, current 59.4, active 167.1, duck 18%, clip 0 |
| AEC/VIS | AEC3 enabled(현재 무음), VIS connected, 44.1kHz, FIFO underrun/overflow/dropped remainder 0 |
| 24시간 경고 | voice 0, dac-autoplay 0, squeezelite 7(2026-12-08 실험 재시작 이력), pulseaudio 2(같은 ABRT 이력) |
| STT 24시간 | `/transcribe` 0건, error 0 → p50/p95 산출 불가 |
| Gemini | daily 8/150, RPM 0/10, 최근 응답 이벤트 latency 783–2,666ms(1건 9,249ms); structured output 성공률은 미측정 |
| 24시간 명령 | 3건 중 2건 성공(quiet), music unknown 1건, wake TP 0/FP 1 |
| 검증기 | 15 scan, 100 clip verified, mismatch 100, correction 0, error 0; 최근 200건 중 mismatch 146은 모두 `ignored_speech` vs `unknown`/확인된 action 재분류 |

> `ignored_speech` 재분류 이벤트는 기존 설계에서 학습 후보 관찰용으로 유지되며, 100% mismatch라도 138건은 양쪽 실패로 수정 불가다. 이번 실행에서는 운영 경로를 바꾸지 않았다.

## 3. 전체 영역 판정

| 영역 | 현재 구현/버전 | 오늘 조사 결과 | 결정 |
|---|---|---|---|
| Hardware/OS | Alpine 3.24.4, kernel 7.1.0-rc1-sdm845 | Alpine 3.25.0은 2026-12-03 공식 릴리스. 기기는 SDM845 generic 경로 부담 유지 | keep-current |
| Network | NetworkManager, powersave off, SSH/mDNS 정상 | Alpine 3.24.4 보안 유지선이므로 시스템 이동 없음 | keep-current |
| LMS | `stable@sha256:260891cf…`, Up 12h | Docker Hub stable digest가 동일함을 재확인 | keep-current |
| TIDAL | 1.11.1 | 공식 최신 release가 1.11.1(2026-12-03) | keep-current |
| Playback | Squeezelite 2.0.0-1612, direct ALSA | 1612 이후 `b02a9ac7`은 Windows PortAudio 모니터 수정 | keep-current |
| USB DAC | card0 DAC, autoplay active, 실패 0 | 새 핫플러그 결함 없음 | keep-current |
| Mic/speaker | PulseAudio 17, 내장 mic RUNNING, 스피커 sink SUSPENDED | 현재 라우팅과 서비스 상태가 정상이며 전환 근거 없음 | keep-current |
| AEC/DSP | AEC3 150ms, 상태형 리샘플러, VIS 44.1k | 24시간 reduction p50 3.2dB, 현재 FIFO underrun/overflow/dropped remainder 0 | keep-current |
| VAD | dynamic post-duck floor, RMS 55.7, clip 0 | Silero 6.3은 기존 명령 회귀로 기각. TEN VAD v1.0-ONNX는 기존 sherpa 2.0.3으로 shadow 평가 가능 | keep-current + deferred (D11) |
| Rolling recording | 16kHz stereo raw/clean, 30초 segment, 10분 tmpfs | 디렉터리 0700, 신규·기존 WAV/JSON 0600으로 축소하고 WAV byte 동등성 확인 | **adopted `1a2c038`** |
| Wake word | Vosk 0.3.50 + 문법, TP 0/FP 1 | 공식 최신 release는 0.3.50(2024-04-22) | keep-current |
| Local STT | SenseVoice 2024-07-17 INT8, sherpa-onnx 2.0.3 | 모델·버전은 유지. requests/urllib의 환경 프록시를 로컬 STT에서만 차단하고 cloud proxy 동작은 보존 | keep-current + **adopted `3d5160f`** |
| ASR correction | Jamo + confirmed learner, pending 2 | Kiwi는 0.25.0이 최신이며 yanked/빌드 차단 상태 유지 | blocked (기존 V15) |
| Intent/routing | rule fast-path 169/169, text-only fallback | 공식 structured output은 지원. 2026-12-08 실험은 503 차단, 오늘은 Gemini 응답 이벤트만 관찰 | deferred (기존 D04) |
| Executor | LMS 검색/재생 정상, E2E 3/3 | 새 결함 없음 | keep-current |
| TTS | edge-tts 7.3.1 + Supertonic-3 local | edge-tts 7.4.2 connector 수정이 있으나 2026-12-08 실측 지연 악화로 기각. sherpa-onnx main의 Supertonic NFKD/chunk 수정은 미릴리스 | keep-current + deferred (미릴리스) |
| Quiz | blind STT 격리, E2E/오프라인 통과 | 새 결함 없음 | keep-current |
| Display/security | Firefox ESR 153.8, cage 0.3.0, kiosk 정상 | Firefox ESR 153.9(2026-12-08)은 high 보안 수정 다수. 공식 Alpine v3.24/aarch64는 153.8.0-r0만 존재 | **blocked → TODO D10** |
| Display/rotation | greetd/backlight/autorotate active | 새 결함 없음 | keep-current |
| Telemetry | JSONL 통계, 2664 events/24h | `ignored_speech` mismatch 이벤트가 다수이나 학습 후보 관찰용이며 새 결함 아님 | keep-current |
| Testing/deploy | baseline 260 OK → final 264 OK, 169/169, live 100/100, E2E 3/3 | 신규 proxy 2건·권한 2건 회귀 테스트 추가, 두 변경 각각 배포·검증 | **adopted** |

## 4. 후보 조사 결과

| ID | 영역 | 후보 | 결정 | 근거 |
|---|---|---|---|---|
| C01 | wake | Vosk 0.3.50 | keep-current | 공식 최신 release가 현재 버전과 동일 |
| C02 | VAD | Silero VAD 6.3 | keep-current | 전일 paired shadow에서 STT 명령 1/5 회귀, dynamic floor 보호 원칙 |
| C03 | DSP | RNNoise 0.2 little | keep-current | 전일 FP 1건 증가와 잡음 억제 저하로 기각 |
| C04 | DSP | SpeexDSP 1.2.1 | keep-current | 전일 핵심 44.1k/96k CPU 악화와 실제 AEC 이득 0 |
| C05 | AEC | AEC3 delay 조정 | keep-current | 전일 최고 후보차 0.041dB로 1dB 임계 미달 |
| C06 | STT | sherpa-onnx 2.0.3 | keep-current | 공식 최신 release와 현재 pin 동일 |
| C07 | TTS | main의 Supertonic NFKD/chunk 수정 | deferred | 미릴리스 네이티브 변경; 운영 pin 유지, 정식 release 후 paired 평가 필요 |
| C08 | STT | SenseVoice 2024-07-17 | keep-current | AGENTS.md 한국어 모델 고정 제약, 2025-09-09은 금지 |
| C09 | ASR correction | Kiwi 0.25.0 | blocked | yanked/`Python.h` 빌드 실패 이력 유지 |
| C10 | intent | Gemini structured output | deferred | 오늘 Gemini 응답 이벤트는 관찰했으나 paired A/B는 별도 세션 작업(D04) |
| C11 | TTS | edge-tts 7.4.2 | keep-current | 전일 한국어/영어 첫 음성 평균 +11.4/+13.5%로 기각 |
| C12 | LMS | stable digest 갱신 | keep-current | Docker Hub stable digest가 운영 digest와 동일 |
| C13 | TIDAL | 1.11.1 | keep-current | 공식 최신 release 확인 |
| C14 | playback | Squeezelite 1613 | keep-current | 1612 이후 변경은 Windows PortAudio 전용 |
| C15 | display/security | Firefox ESR 153.9 | **blocked** | mfsa2026-138 high 수정 다수, Alpine v3.24 공식 패키지는 153.8.0-r0만 존재 |
| C16 | OS | Alpine 3.25.0 | keep-current | 커널/DTB/서비스 이동은 검증된 롤백 없이 적용 불가 |
| C17 | kiosk | cage 0.3.1 | keep-current | 현재 장애 미재현, Alpine 3.24에는 0.3.0만 존재 |
| C18 | STT/privacy | loopback STT 환경 프록시 차단 | **adopted** | requests/urllib control은 sentinel proxy 1건·502, candidate는 direct 1건·proxy 0건·동일 전사 |
| C19 | recording/privacy | rolling dir 0700·WAV/JSON 0600 | **adopted** | umask 0 control 0777/0666, candidate 0700/0600, WAV byte-for-byte 동일 |
| C20 | VAD | TEN VAD v1.0-ONNX | deferred (D11) | 기존 sherpa 2.0.3의 shadow-only paired 평가 필요, 운영 dynamic floor 직접 교체 금지 |

## 5. Firefox ESR 153.9 조사 (측정 완료, 적용 차단)

- 공식 release: 2026-12-08, "Various security fixes"이며 [mfsa2026-138](https://www.mozilla.org/security/advisories/mfsa2026-138/)이 high impact 다수를 나열한다.
- 기기 현재: `firefox-esr-153.8.0-r0`, `apk policy` 결과도 동일.
- Alpine v3.24 community/aarch64 package 페이지는 2026-12-03 기준 153.8.0-r0만 표시하며, 기기 mirror에도 153.9가 아직 없다.
- Alpine v3.25만 단독 사용, 수동 tarball 설치, 전체 OS 이동은 AGENTS.md의 안정성 제약 위반이므로 하지 않았다.
- 결과: `todos.md`에 새 항목 TODO-2026-12-09 (D10)을 등록하고, 공식 패키지 배포 시 kiosk 회귀 검증과 함께 업데이트하도록 위임한다.

## 6. 채택·검증 결과

### A01 — 로컬 STT 음성 요청의 환경 프록시 차단 (`3d5160f`)

- **가설:** loopback STT 전용 requests session의 `trust_env=False`와 urllib의 빈 `ProxyHandler`가 환경 프록시로 WAV가 새는 경로를 제거하면서 전사와 cloud fallback을 유지한다.
- **변경 변수 하나:** 로컬 STT HTTP 경로만 프록시 없는 전용 session/opener로 분리했다. Gemini용 기존 session의 `trust_env=True`는 그대로다.
- **사전 채택 기준:** `HTTP(S)_PROXY`와 빈 `NO_PROXY` 조건에서 sentinel proxy 수신 0건, direct STT 성공 1건, 전사 응답 동일, cloud session 동작 불변, 전체 테스트 통과.
- **Control:** requests와 urllib 모두 sentinel proxy 1건, direct 0건, HTTP 502.
- **Candidate:** requests와 urllib 모두 sentinel proxy 0건, direct 1건, `{"text":"포코야"}` 응답 동일. 신규 회귀 테스트 2건 추가.
- **실기기:** 무효 프록시 `127.0.0.1:9`와 빈 `NO_PROXY`에서 requests 68.3ms, urllib 64.6ms로 SenseVoice `ok:true`. 실제 외부 유출이 있었다는 증거는 아니며, 사전 차단 hardening이다.
- **검증:** 전체 262건 OK(skip 3), 배포 후 UI 194, `/health`·`/ready` 200, 라이브 E2E 3/3.
- **롤백:** `git revert 3d5160f` 후 재배포.

### A02 — rolling WAV/JSON 권한 축소 (`1a2c038`)

- **가설:** 디렉터리 0700과 파일 0600을 생성 시점과 시작 시 기존 파일에 적용해도 캡처 내용과 읽기 경로는 변하지 않는다.
- **변경 변수 하나:** tmpfs rolling buffer의 POSIX 권한만 강화했다. segment 길이·보존 시간·채널·writer 구조는 유지했다.
- **사전 채택 기준:** umask 0에서도 dir 0700·WAV/JSON 0600, 기존 파일 일괄 교정, WAV byte-for-byte 동일, 전체 테스트와 실기기 history/readiness 통과.
- **Control:** 기존 기본 생성 방식은 umask 0에서 dir 0777, WAV/JSON 0666.
- **Candidate:** dir 0700, WAV/JSON 0600. 신규 테스트 2건에서 umask 0·기존 0644 파일·WAV byte 동등성을 확인했다.
- **실기기:** 배포 후 buffer dir 0700, 20 WAV+20 JSON 총 40개 파일 모두 0600, rolling `ok:true`, segments 20/609.3초.
- **검증:** 전체 264건 OK(skip 3), 배포 후 UI 195, `/health`·`/ready` 200, 라이브 E2E 3/3.
- **롤백:** `git revert 1a2c038` 후 재배포.

### 기록 및 보존

- 문서: 본 리포트와 `changelog.md` 갱신. TODO는 blocked D10과 deferred D11만 새로 남겼다.
- 기존 사용자 메모와 기존 TODO(D04, V15)는 삭제하지 않았다. 완료한 A01/A02는 TODO에 남기지 않았다.

## 7. 재현 방법

```sh
git -C /Users/jayoung/work/pocobox.worktrees/pocobox-daily-automation-setup status --short
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100
python3 -m unittest tests.test_voice_executor_and_cloud.TestGeminiOptimizationAndTelemetry.test_local_stt_requests_session_bypasses_environment_proxy tests.test_voice_executor_and_cloud.TestGeminiOptimizationAndTelemetry.test_local_stt_urllib_fallback_bypasses_environment_proxy tests.test_rolling_recorder.TestRollingAudioRecorder.test_segment_files_are_private_without_changing_wav_bytes tests.test_rolling_recorder.TestRollingAudioRecorder.test_existing_rolling_files_are_secured_on_startup -v
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s http://pocobox.local:8765/ready
ssh pocobox 'apk policy firefox-esr; systemctl --failed --no-pager; docker stats --no-stream'
ssh pocobox 'stat -c "%a" /tmp/pocobox_audio_history; for f in /tmp/pocobox_audio_history/*; do stat -c "%a" "$f"; done | sort | uniq -c'
```

- 임시 sentinel 서버·권한 실험 파일은 종료 시 정리했고, 채택한 두 변경만 커밋·배포했다.
- 시크릿·`voice.env`·개인 음성 원본·전사 텍스트는 저장·출력하지 않았다.

## 8. 출처 (모두 2026-12-09 접속)

| 주제 | 출처 | 확인 내용 |
|---|---|---|
| Firefox ESR 153.9 release | <https://www.mozilla.org/en-US/firefox/153.9.0/releasenotes/> | 2026-12-08, security fixes |
| Firefox mfsa2026-138 | <https://www.mozilla.org/security/advisories/mfsa2026-138/> | high impact 다수 |
| Alpine v3.24 Firefox 패키지 | <https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr> | 153.8.0-r0만 존재 |
| Firefox ESR 최신 | <https://product-details.mozilla.org/1.0/firefox_versions.json> | `FIREFOX_ESR=153.9.0esr` |
| Alpine 3.25.0 | <https://alpinelinux.org/posts/alpine-3.25.0-released/> | 2026-12-03 공식 릴리스 |
| POCO F1 기기 문서 | <https://wiki.postmarketos.org/wiki/Xiaomi_Poco_F1_(xiaomi-beryllium)> | generic SDM845/기기 포트 특성 |
| Vosk 0.3.50 | <https://github.com/alphacep/vosk-api/releases/tag/v0.3.50> | 공식 최신 release |
| Silero VAD 6.3 | <https://github.com/snakers4/silero-vad/releases/tag/v6.3> | 2026-11-23 최신 release |
| RNNoise 0.2 | <https://github.com/xiph/rnnoise/releases/tag/v0.2> | 공식 최신 release |
| SpeexDSP 1.2.1 | <https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1> | 공식 최신 release |
| sherpa-onnx 2.0.3 | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3> | 공식 최신 release, 운영 pin |
| sherpa-onnx Supertonic NFKD fix | <https://github.com/k2-fsa/sherpa-onnx/commit/b7b461c2b1ec393943417c54124c83f0ca44f757> | 미릴리스 CJK/emoji 전처리 수정 |
| sherpa-onnx Supertonic chunk fix | <https://github.com/k2-fsa/sherpa-onnx/commit/cd4904f5558b2950f3830fd1f35c93415f3bf0f7> | 미릴리스 문장 분할 수정 |
| SenseVoice 모델 | <https://huggingface.co/FunAudioLLM/SenseVoiceSmall> | 2024-07-17 사용 중, 카드 갱신 확인 |
| Gemini structured output | <https://aistudio.google.com/docs/structured-output> | JSON Schema 지원 공식 문서 |
| edge-tts 7.4.2 | <https://github.com/rany2/edge-tts/releases/tag/7.4.2> | connector 유지 behavior change |
| edge-tts 7.4.2 release body | <https://api.github.com/repos/rany2/edge-tts/releases/tags/7.4.2> | custom connector/session 수정 확인 |
| TIDAL 1.11.1 | <https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1> | 공식 최신 |
| LMS stable digest | <https://registry.hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable> | 운영 digest 동일 |
| Squeezelite 1612/1613 | <https://github.com/ralph-irving/squeezelite/commit/b02a9ac77794c9914fa2b70caa98010e9f23cc2d> | 1613은 Windows PortAudio 변경 |
| cage 0.3.1 | <https://github.com/cage-kiosk/cage/releases/tag/v0.3.1> | 최신 release, Alpine 3.24 미수용 |
| Kiwi 0.25.0 | <https://github.com/bab2min/Kiwi/releases/tag/v0.25.0> | 최신 release이며 기존 blocked 유지 |
| TEN VAD v1.0-ONNX | <https://github.com/TEN-framework/ten-vad/releases/tag/v1.0-ONNX>, <https://k2-fsa.github.io/sherpa/onnx/vad/ten-vad.html> | FP32/INT8 모델과 기존 sherpa 2.0.3 shadow 경로 |
| Requests 환경 프록시 | <https://raw.githubusercontent.com/psf/requests/main/src/requests/sessions.py> | `trust_env` 기본값과 환경 설정 병합 |
| urllib ProxyHandler | <https://docs.python.org/3.14/library/urllib.request.html#urllib.request.ProxyHandler> | 빈 proxy dict와 기본 환경 proxy 동작 |
| pathlib 권한 | <https://docs.python.org/3.14/library/pathlib.html#pathlib.Path.mkdir> | 디렉터리 mode와 umask 동작 |
| openWakeWord 0.6.0 | <https://github.com/dscripka/openWakeWord/releases/tag/v0.6.0> | 영어 사전학습 중심, 한국어 wake 교체 미검증 |
| DeepFilterNet 0.5.6 | <https://github.com/Rikorose/DeepFilterNet/releases/tag/v0.5.6> | 48kHz 대안이나 musl 직접 호환성 제한 |
| libsamplerate 0.2.2 | <https://github.com/libsndfile/libsamplerate/releases/tag/0.2.2> | 최신 release 확인, 새 실험 제안 없음 |
