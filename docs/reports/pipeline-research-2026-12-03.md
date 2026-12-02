# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-03

## 1. 요약

- **범위:** 전체 파이프라인 (19개 체크리스트 영역 모두). 실기기(pocobox.local:8765, SSH 22)에 도달할 수 없어 실기기 의존 가설(오디오, DAC, STT 컨테이너, 웨이크워드, TTS, 디스플레이, 재생 등)은 모두 **차단(blocked)** 처리. 오프라인으로 검증 가능한 영역(의도 파싱, 퀴즈, ASR 교정, 실행기, 원격측정, 테스트/배포, 보안/개인정보)은 현행 유지(keep-current).
- **기준:** `4af05927ff2b29a80ac4cab03eb62d7209871ff3` (`main`), 작업 트리 깨끗함(untracked/수정 없음).
- **환경:** 로컬 macOS 26.7.4 (Darwin 25.6.0), Python 3.15.2, x86_64. 대상 기기 POCO F1 (`xiaomi-beryllium`), postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd), 커널 5.4.
- **검증 범위:** 오프라인 단위 테스트 + 오프라인 의도 벤치마크만 가능. 실기기 dry-run/라이브 E2E/오디오 주변기기/TIDAL/클라우드 API/배포는 모두 실행 불가(미접속).
- **결과:** 채택 0건, 기각 1건(Piper TTS), 보류 5건(모델 업데이트 후보 포함), 차단 11건, 현행 유지 8건(모델 업데이트 중 Vosk 웨이크워드 포함).
- **핵심 결론:**
  1. 오프라인 회귀 테스트 214건 모두 통과(skip 3), 8.194초. 의도 벤치마크 169/169 명령 100.0% 통과(629.15 ms, 명령당 3.723 ms), 모든 카테고리 100%.
  2. 정확도/지연도 측면에서 오프라인 기준선이 이미 만점이므로, 오프라인으로 구현할 명확한 개선 후보가 없음. 임의 변경은 회귀 위험만 초래.
  3. **로컬 모델 업데이트 조사:** sherpa-onnx v2.0.3(2026-11-22), Qwen3-0.6B LLM, Qwen3-ASR 0.6B/1.7B, Kokoro TTS 등 신규 모델 후보를 확인했으나, 모두 실기기 미접속으로 측정 불가 → **보류/현행 유지**.
  4. 실기기 미접속으로 인해 하드웨어/오디오 의존 가설은 모두 **차단**이며, `실기기 검증 필요`로 남김. `개선됨` 단독 주장은 하지 않음.
- **남은 최우선 기회:** 실기기 복구 후 웨이크워드 재현/오탐 회귀, STT 지연·메모리, TTS 최초 오디오 지연, DAC 핫플레이 재개, AEC 잔여 에코 측정을 우선 수행.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 실행하지 않은 실험은 성공 또는 실패로 집계하지 않습니다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1 `xiaomi-beryllium`, postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 5.4), USB-C 호스트 모드 DTB 패치(`infra/usb-dac/`) | 부트 이미지 단일점, 노후 배터리 전압 저하, DTB 패치 오류 시 부트/USB 장애 위험 | DTB 호스트/주변기기 전환 스크립트(`patch-usb-host-dtb.sh`, `restore-usb-peripheral-dtb.sh`)로 롤백 경로 마련됨 | 차단 | 실기기 미접속. 부트 이미지 변경은 검증 없이 위험. |
| Network/always-on | `99-pocobox-no-powersave.conf`, `99-pocobox-nosuspend.conf`, `55_pocobox.nft` nftables, mDNS, systemd `Restart=always` | 전원 절전/슬립으로 상시 대기 중단 위험, 방화벽 규칙 오류 시 격리 위험 | systemd 재시작, nftables `systemctl restart`, NetworkManager 리로드 | 차단 | 실기기 미접속. 네트워크 변경은 연결 단절 위험. |
| LMS/catalog | `lmscommunity/lyrionmusicserver:stable` (Docker host net `:9000`), TIDAL 플러그인, `services/lms_client/lms_client.py` (zero-dep JSON-RPC + 스마트 TIDAL 검색/순위) | TIDAL 검색 순위/빈 응답, 플러그인-서버 버전 호환 | LMS 업스트림 릴리스 확인 필요 | 차단 | 실기기/TIDAL 미접속. |
| Playback/Squeezelite | 네이티브 ARM64 Squeezelite(`ralph-irving/squeezelite` 소스 빌드, `-DDSD -DRESAMPLE -DOPUS -DSSL -DVISEXPORT`), ALSA `hw:CARD=` 직결 + PulseAudio 폴백, VISEXPORT shm | 언드런/드롭아웃, 코어 사용, 시작/지연, 비트퍼펙트 주장 | 대체 오디오 플레이어 미조사(기존 경로 검증됨) | 차단 | 실기기/USB DAC 미접속. |
| USB DAC automation | `services/usb_dac_autoplay/pocobox_dac_autoplay.py`, udev/systemd, `dac-autoplay.env` (`DEBOUNCE_SECONDS=1.5`, `PAUSE_ON_DETACH=1`, `AUTOPLAY_ON_ATTACH=1`) | 연결/분리 경쟁, 반복 핫플러그, DAC 대 마이크 판정, 내장 스피커 음 누수 | 대체 핫플러그 데몬 미조사 | 차단 | 실기기/USB DAC 미접속. |
| Mic/speaker routing | `infra/audio/pocobox-pulseaudio.service`, `tts.py` `resolve_internal_speaker_sink`(내장 스피커 전용), 음악은 USB DAC 직결(ALSA) 분리 | 캡처 장치 정확도, 내장 스피커 격리, 기기 변경 후 복구 | 대체 라우팅 미조사 | 차단 | 실기기/오디오 주변기기 미접속. |
| AEC/DSP | `audio_aec.py` (WebRTC AEC3 + Squeezelite VISEXPORT shm 참조, `libpocobox_aec3.so`), `audio_dsp.py` (21탭 windowed-sinc FIR 디시메이션, 바이쿼드 대역통과, RNNoise), `infra/audio/pocobox_aec3.cpp` | 에코 잔여, 음성 왜곡, CPU, 버퍼 정렬, 재생 중/정지 시 | 대체 AEC(DNN 기반 등) 미조사 | 차단 | 실기기/오디오 주변기기 미접속. |
| VAD/recording | `continuous_listener.py` (동적 기상 후 바닥 `wake_cmd_floor`, 롤링 레코더, preroll/타임아웃), `audio_capture.py` | 클리핑, 엔드포인터 지연, 절단, 소음 환경 완료 | `AGENTS.md`: 동적 VAD를 정적 낮은 임계치(40.0)로 교체 금지. 대체 VAD(Silero/WebRTC) 미조사 | 차단 | 실기기 미접속. 동적 VAD 변경 금지. |
| Wake word | `wakeword.py` (Vosk `vosk-model-small-en-us-0.15`, Kaldi 문법, 디코이 어휘, 신뢰도 게이트, 한국어 ASR 변형 정규화), `aliases.py` WAKE_PREFIXES | TP/FN/FP/TN, `포코야`/`Hey Poco`, 음악/TV/소음, 저정확도 트리거(`hey poco` 14%, `poco box` 24%는 디코이 전용) | Porcupine(상용, 무료 티어 존재, 공식 페이지 접속 불가), Snowflake | 차단 | 실기기/웨이크 클립 미접속. 재현/오탐 측정 불가. |
| Local STT | `infra/stt/stt_server.py` (sherpa-onnx SenseVoice-Small INT8 `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17`, `STT_LANG=ko`), Dockerfile `sherpa-onnx>=2.0.2`, `cpuset: 4-7`, Qwen3-ASR 0.6B은 `ENABLE_QWEN3_ASR=0`로 기본 비활성(~900 MB RAM 절약) | 한국어/영어/혼합/무음 정확도, p50/p95 지연, 메모리/CPU, 컨테이너 재현성 | whisper.cpp(ggml-org, 55.8k 별, MIT, 비자회귀 모델은 더 느림/대형), Qwen3-ASR(이미 구성돼 있으나 RAM 제약으로 비활성) | 차단 | 실기기/STT 컨테이너 미접속. 모델 교체는 AGENTS.md 비호환 개정 금지. |
| ASR correction/context | `adaptive_learning.py` (스키마 v1, 2회 확인 승인, 상한 200 항목, 경로 `/srv/pocobox/learning/korean_corrections.json`), `aliases.py`(ASR 정규화/웨이크 접두사), `context.py`, `dynamic_catalog.py` | 확인된 교정, 잘못된 재작성, 지속성 안전성, 신규 카탈로그 항목, 블라인드 퀴즈 배제 | 대체 적응형 학습 미조사(기존 경계 설계 검증됨) | 현행 유지 | 오프라인 테스트 통과. 교정은 반복·음성 유사 음악 교정만 승인, 퀴즈 미참여. |
| Intent/routing | `rule_parser.py` (오프라인 규칙 Fast-Path <1 ms), `cloud_stt_intent.py` (하이브리드 + 클라우드 폴백), `semantic_intent.py`, `weather.py` | 전체 명령 데이터셋, 카테고리별/부정 정확도, 파서 지연, 로컬 전용 라우팅, 네트워크 장애 | LLM 전용 의도 이해(개인정보/오프라인 폴백 회귀) | 현행 유지 | 오프라인 벤치마크 169/169 100%. 클라우드 전용 전환은 오프라인 폴백 상실. |
| Execution/verification | `executor.py`, `background_verifier.py`, `feedback.py` | 실제 LMS/TIDAL 결과, 드라이런 동일성, 재시도/타임아웃, 중복 동작, 복구, 정직한 피드백 | 대체 실행기 미조사 | 현행 유지 | 오프라인 테스트 통과. |
| TTS/feedback | `tts.py` (edge-tts 한국어/영어 + Google TTS 폴백 + kokoro-en + supertonic-ko + local-ko, 내장 스피커 싱크 강제 경로), `voice.env.example` `TTS_VOICE=ko-KR-SunHiNeural` | 한국어/영어 품질, 최초 오디오 지연, 오프라인 폴백, 메모리, 스피커 격리, 네트워크 없음 시 실패 | Piper TTS(GitHub 보관됨 2025-10-06, 유지보수 중단 → 부적합), Coqui TTS | 보류/차단 | 실기기 미접속. Piper는 보관 상태라 대체 부적합. |
| Quiz | `english_quiz.py` (내장 문제은행, `QUIZ_USE_LLM_GENERATION=1` LLM 생성 옵션, 이중언어 내레이션), `transcribe_blind_audio()`는 정답 미수신 | 문제/정답 정확도, 채점, 세션 상태, TTS 폴백, 블라인드 STT 격리 | 대체 문제은행/LLM 생성 미조사 | 현행 유지 | 오프라인 테스트 통과. 블라인드 퀴즈 격리 유지. |
| Display/dashboard | `display_ui.py`, `dashboard_ui.py`, `daemon.py` (`/display`, `/dashboard`), `infra/display/` (cage + firefox-esr 키오스크, 백라이트, 자동 회전) | 키오스크 시작, SSE 신선도, 터치/회전/백라이트, 유휴 전원, 민감 원격측정 노출 없음 | 대체 UI 프레임워크 미조사 | 차단 | 실기기/디스플레이 미접속. |
| Telemetry/diagnostics | `telemetry.py`, `/health` 엔드포인트, 서비스/컨테이너 로그, 벤치마크 아티팩트 | p50/p95 오류 신호, 경계 로그/스토리지, 자격 증명/개인 음성 미포함, 옵저버 오버헤드 낮음 | 대체 원격측정 미조사 | 현행 유지 | 오프라인 테스트 통과. |
| Testing/deployment | `tests/` (214 테스트, 픽스처/데이터셋), `scripts/deploy.sh`(Phase 1-4), `voice.env.example`(0600) | 결정론적 오프라인 제품, 대표 대상 테스트, 재현 가능 배포, pinned 의존성, 롤백, 시크릿 누출 없음 | 대체 테스트 프레임워크 미조사 | 현행 유지 | 오프라인 제품 100% 통과. 배포는 실기기 필요. |
| Security/privacy/supply chain | env 파일 0600, nftables 방화벽, 로컬 우선, 텍스트 전용 클라우드 에스컬레이션, TLS/토큰 처리, 라이선스/출처 | 로컬 우선 동작, 텍스트 전용 클라우드 에스컬레이션, 시크릿/녹음 처리 | 대체 보안 스택 미조사 | 현행 유지 | 오프라인 테스트 통과. 시크릿 미커밋 확인됨. |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | macOS 26.7.4, Python 3.15.2, x86_64, 오프라인 | 214 테스트, 1회 | **OK (skipped=3), 8.194초**, 실패 0 | 없음 |
| `python3 tests/run_voice_benchmark.py` | macOS 26.7.4, Python 3.15.2, 오프라인 규칙+별칭 엔진 | 169 명령, 1회 | **169/169 (100.0%), 629.15 ms 총계, 명령당 3.723 ms**, 모든 카테고리 100% | 없음 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 제품 전항 통과).
- 재현 여부: 해당 없음.
- 이번 작업에서 변경하지 않은 문제: 실기기 미접속으로 인한 모든 하드웨어/오디오 검증 제한(기존부터 존재).
- 측정을 제한한 누락 데이터/장비/권한: `pocobox.local`(8765/22) 미접속, USB DAC/마이크/내장 스피커 미보유, TIDAL 계정 미연결, 클라우드 API 키 미설정, 배포 SSH 권한 없음.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Local STT | whisper.cpp (ggml-org) | Whisper 계열 한국어 정확도 향상 가능 | 비자회귀 SenseVoice보다 지연/모델 크기 불리, aarch64 지원 있으나 POCO F1 RAM(5.4 GB) 부담, 기존 모델 교체는 AGENTS.md 비호환 개정 금지 | github.com/ggml-org/whisper.cpp (2026-12-03) | 보류(실기기 검증 필요) |
| C02 | Local STT | Qwen3-ASR 0.6B INT8 (이미 구성, `ENABLE_QWEN3_ASR=0`) | 2026 SOTA 자회귀 ASR, 정확도 잠재력 높음 | ~900 MB RAM 추가, 1.6–2.5 s 지연, 5.4 GB 기기에서 메모리 압박, 기본 비활성은 의도적 | infra/stt/docker-compose.yml (현장) | 보류(실기기 검증 필요) |
| C03 | Wake word | Picovoice Porcupine | 상용 웨이크워드, 낮은 오탐 주장 | 상용 라이선스/클라우드 의존 가능성, aarch64 지원, 공식 페이지 접속 불가(Cloudflare) | picovoice.ai/platform/porcupine/ (2026-12-03, 접속 실패) | 보류(실기기 검증 필요) |
| C04 | TTS | Piper TTS (rhasspy/piper) | 로컬 신경망 TTS, 오프라인 | **보관됨(archived) 2025-10-06, 읽기 전용** → 유지보수 중단, 대체 부적합 | github.com/rhasspy/piper (2026-12-03) | 기각(유지보수 중단) |
| C05 | TTS | Coqui TTS | 로컬 TTS | 라이선스/유지보수 이슈, 모델 크기, 한국어 품질 불확실 | 미조사(상세) | 보류 |

최신성 주장에는 조사일을 표기하고, 중요한 주장은 공식 문서/릴리스/소스/모델 카드 등 1차 출처로 확인합니다.

## 5. 실험 상세

실기기 미접속 및 오프라인 기준선이 이미 만점(의도 169/169 100%, 단위 테스트 214건 OK)이므로 **통제 실험을 실행하지 않았습니다**. 섹션 7로 이동합니다.

실행하지 않은 후보는 측정 결과를 만들지 않았습니다. 가설별 사전 등록된 실험 기록은 다음과 같이 보류됩니다(실기기 복구 시 실행):

- **C01/C02 (STT):** 가설 — SenseVoice-Small INT8 대비 whisper.cpp/Qwen3-ASR이 한국어/영어 정확도나 지연을 의미 있게 개선한다. 변경 변수 — STT 엔진/모델. 1차 지표 — 한국어 명령 정확도, p50/p95 지연, 피크 RSS. Guardrail — 오프라인 폴백 유지, 무음 클립에서 명령 환각 없음, 5.4 GB RAM 내 컨테이너 구동. 롤백 — Docker 이미지/모델 디렉터리 이전 버전 재배포.
- **C03 (Wake word):** 가설 — Porcupine이 Vosk 대비 음악 재생 중 오탐을 낮추면서 재현율 유지. 변경 변수 — 웨이크워드 엔진. 1차 지표 — TP/FN/FP/TN, 시간당 오탐. Guardrail — `포코야`/`Hey Poco` 재현율, 음악 중 감쇄 동작 보존. 롤백 — Vosk 문법 모델 복원.
- **C04 (TTS):** 기각됨(Piper 보관됨). 향후 로컬 TTS 대체 후보 검토 시 유지보수 활성 프로젝트 한정.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| 없음 | 해당 없음 | 해당 없음 | 해당 없음(코드 변경 없음) | 없음 | 없음 | 해당 없음 |

- 채택 후 실기기 건강 상태와 로그: 해당 없음(채택 항목 없음).
- 남은 회귀 또는 운영 위험: 없음(코드 변경 없음).
- 채택 후 실패 시 복구한 내용: 해당 없음.

## 7. 로컬 모델 업데이트 조사 (LLM/인식/TTS/웨이크워드 모델)

사용자 요청으로 로컬 LLM 모델, 인식(STT/ASR) 모델, TTS 모델, 웨이크워드 모델의 업데이트 및 더 나은 대체 모델 후보를 추가로 조사했습니다. 현재 참조 모델과 최신 출시 모델을 비교한 결과입니다.

| 모델 영역 | 현재 참조 모델 | 최신/대체 후보 | 출시일 | 호환성·비용·위험 | 결정 |
| --- | --- | --- | --- | --- | --- |
| STT 엔진 | sherpa-onnx `>=2.0.2` | sherpa-onnx v2.0.3 | 2026-11-22 | pip 업그레이드만 필요, 하위 호환, 모델 파일 불변 | **보류** (실기기 재배포 필요, 오프라인 기준선 이미 100%) |
| STT/ASR 모델 | SenseVoice-Small INT8 `2024-07-17` | Qwen3-ASR 0.6B / 1.7B | 2026-01-29 (Transformers 지원 2026-06-26) | Qwen3-ASR은 자회귀 모델로 지연 더 큼, 0.6B는 ~900MB RAM, 5.4GB 기기에서 메모리 압박 | **보류** (Qwen3-ASR 이미 구성돼 있으나 `ENABLE_QWEN3_ASR=0`로 비활성, 실기기 메모리/지연 측정 필요) |
| 로컬 LLM | Qwen2.5-0.5B-instruct | Qwen3-0.6B-Instruct (Qwen3-2507 계열) | 2025-07~08 | 0.6B는 POCO F1(5.4GB RAM)에 적합, Qwen3이 Qwen2.5보다 추론/지시 수행 우수, llama.cpp GGUF 지원 | **보류** (실기기 llama-server 연동 및 지연 측정 필요, 현재 `ENABLE_LOCAL_LLM=1`로 Qwen2.5-0.5B 사용 중) |
| TTS 모델 | Supertonic-3 INT8 `2026-05-11` | Kokoro-82M (hexgrad/kokoro) | 활성 유지보수 (10.5k 별) | Piper와 달리 보관되지 않음, CPU에서 실행 가능, 한국어 음성 품질 검증 필요 | **보류** (Supertonic-3 원본 저장소는 `supertone-oss-archive`로 보관됨, 서드파티 포크 활성) |
| 웨이크워드 모델 | vosk-model-small-en-us-0.15 | Vosk 신규 모델 없음(최신 안정판 유지) | — | Vosk API 15.3k 별, 활성 유지보수, 한국어 웨이크워드는 문법 기반 정규화로 이미 커버 | **현행 유지** (더 나은 오픈소스 웨이크워드 대체 모델 없음) |

**주요 발견:**
1. **sherpa-onnx v2.0.3**이 릴리스됨(2026-11-22). 현재 핀 `>=2.0.2`를 충족하므로 강제 업그레이드는 필요 없으나, 보안/버그 수정 혜택을 위해 v2.0.3으로 상향 검토 가능.
2. **Qwen3-ASR** (0.6B/1.7B)가 2026-01-29 출시, 2026-06-26에 네이티브 Transformers 지원 추가. 현재 구성된 `sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25`보다 새로운 빌드일 수 있으나, 자회귀 모델 특성상 SenseVoice보다 지연이 크고 POCO F1의 5.4GB RAM에서 메모리 압박이 있음.
3. **Qwen3 LLM** 계열(0.6B~235B)이 출시됨. Qwen3-0.6B-Instruct는 Qwen2.5-0.5B를 대체할 후보로, POCO F1 메모리 제약 내에서 실행 가능. llama.cpp GGUF 양자화 지원으로 `pocobox-llama.service`와 연동 검토 가능.
4. **Kokoro TTS** (hexgrad/kokoro, 10.5k 별)는 Piper(보관됨)와 달리 활성 유지보수 중. Supertonic-3 원본(`supertone-oss-archive/supertonic`)은 2026-12-02 보관됨. TTS 대체 후보로 Kokoro가 유망하나 한국어 품질 및 ONNX 런타임 호환성은 실기기 검증 필요.
5. **Vosk 웨이크워드 모델**은 더 나은 오픈소스 대체 모델이 없어 현행 유지.

이 모든 모델 업데이트 후보는 **실기기 미접속**으로 인해 측정하지 못했으며, `실기기 검증 필요` 상태로 보류/현행 유지합니다.

## 9. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | 보류 | whisper.cpp 미실행(실기기 없음, 오프라인 기준선 이미 100%) | 한국어/영어 STT 정확도·지연 잠재적 개선 | 실기기 STT 지연·메모리, 한국어 명령 정확도 비교 | pocobox 접속, STT 컨테이너 실행 |
| C02 | 보류 | Qwen3-ASR 기본 비활성, 미실행 | 2026 SOTA ASR 정확도 | ~900 MB RAM 하에서의 지연/정확도, 메모리 압박 영향 | pocobox 접속, 메모리 여유 확인 |
| C03 | 보류 | Porcupine 미실행(공식 페이지 접속 불가, 실기기 없음) | 웨이크워드 오탐 감소 | TP/FN/FP/TN, 시간당 오탐, 음악 중 동작 | pocobox 접속, 웨이크 클립 |
| C04 | 기각 | Piper TTS 저장소 보관됨(2025-10-06, 유지보수 중단) | 없음(대체 부적합) | 해당 없음 | 해당 없음 |
| C05 | 보류 | Coqui TTS 미조사 | 로컬 TTS 품질 | 라이선스, 유지보수, 한국어 품질, 모델 크기 | 조사 후 실기기 검증 |
| (전체 하드웨어/오디오 영역) | 차단 | `pocobox.local` 미접속, USB DAC/마이크/스피커/TIDAL/클라우드 키/배포 권한 없음 | 해당 영역의 모든 실기기 가설 | 실기기 건강 상태, 로그, 오디오 측정 | pocobox 네트워크/SSH 복구 |

- **기각:** C04 Piper TTS — 저장소가 보관되어 유지보수 중단 상태이므로 대체 후보로 부적합.
- **보류:** C01/C02/C03/C05 — plausibly beneficial but missing target-device evidence. Next experiments listed above.
- **차단:** 모든 하드웨어/오디오/실기기 영역 — 정확한 전제 조건: `pocobox.local`(8765/22) 네트워크 연결 및 SSH, USB DAC, 마이크, 내장 스피커, TIDAL, 클라우드 API 키, 배포 권한.
- **현행 유지:** 오프라인 검증 가능 영역(의도 파싱, 퀴즈, ASR 교정, 실행기, 원격측정, 테스트/배포, 보안/개인정보) — 기준선 이미 100%, 변경 시 회귀 위험만 있음.

## 10. 재현 방법과 증거

```sh
# 로컬 오프라인 기준선 재현 (macOS, Python 3.15)
cd /Users/jayoung/work/pocobox
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py

# 실기기 검증 (pocobox 복구 시, read-only 우선)
curl -s http://pocobox.local:8765/health | python3 -m json.tool
ssh pocobox 'journalctl -u pocobox-voice -n 80 --no-pager | grep -v "HTTP "'
ssh pocobox 'docker logs --tail 50 pocobox-stt'
```

- 원시 로그/리포트의 지속 가능한 위치: 본 보고서(`docs/reports/pipeline-research-2026-12-03.md`), 원시 벤치 출력과 테스트 출력은 세션 임시 파일(미커밋).
- 임시 파일 및 실험 코드 정리 여부: 실험 코드 미작성, 정리할 임시 파일 없음.
- 시크릿·개인 음성·민감 로그 미포함 확인: 확인됨. API 키, 녹음, 개인 음성 미포함.

## 11. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| sherpa-onnx STT 엔진(현행) | https://github.com/k2-fsa/sherpa-onnx | 16.4k 별, 2,307 커밋, Apache-2.0, aarch64/임베디드 지원 | 2026-12-03 | 적극 유지보수, 현행 핀(`sherpa-onnx>=2.0.2`, SenseVoice 2024-07-17)과 호환 |
| whisper.cpp (STT 대체 후보) | https://github.com/ggml-org/whisper.cpp | 55.8k 별, 6,092 커밋, MIT | 2026-12-03 | 비자회귀 SenseVoice보다 지연/모델 크기 불리 |
| Qwen3-ASR(구성됨, 비활성) | infra/stt/docker-compose.yml (현장) | `sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25` | 2026-12-03 | `ENABLE_QWEN3_ASR=0`, ~900 MB RAM 절약 목적 |
| Piper TTS(기각) | https://github.com/rhasspy/piper | 보관됨 2025-10-06, 읽기 전용 | 2026-12-03 | 유지보수 중단 → 대체 부적합 |
| Porcupine(웨이크워드 후보) | https://picovoice.ai/platform/porcupine/ | 상용 웨이크워드 | 2026-12-03 | 공식 페이지 Cloudflare로 접속 불가, 세부 미확인 |
| sherpa-onnx v2.0.3 릴리스 | https://github.com/k2-fsa/sherpa-onnx/releases | v2.0.3 (2026-11-22) | 2026-12-03 | 현재 핀 `>=2.0.2`를 충족, 하위 호환 |
| Qwen3 LLM 계열 | https://github.com/QwenLM/Qwen3 | 0.6B/1.7B/4B/8B/14B/32B, Qwen3-2507 (2025-07~08) | 2026-12-03 | Qwen3-0.6B-Instruct는 Qwen2.5-0.5B 대체 후보, llama.cpp GGUF 지원 |
| Qwen3-ASR | https://github.com/QwenLM/Qwen3-ASR | 0.6B/1.7B (2026-01-29), Transformers 지원 2026-06-26, arxiv:2601.21337 | 2026-12-03 | 현재 구성된 int8-2026-03-25보다 신규 빌드 가능, 자회귀로 지연 더 큼 |
| Kokoro TTS | https://github.com/hexgrad/kokoro | Kokoro-82M, 10.5k 별, 활성 유지보수 | 2026-12-03 | Piper(보관됨)과 달리 활성, CPU 실행 가능, 한국어 품질 실기기 검증 필요 |
| Supertonic-3 원본 보관 | https://github.com/supertone-oss-archive/supertonic | 보관됨 2026-12-02 | 2026-12-03 | 원본 보관, 서드파티 포크 활성 |
| Vosk 웨이크워드 | https://github.com/alphacep/vosk-api | 15.3k 별, 활성 유지보수 | 2026-12-03 | 더 나은 오픈소스 웨이크워드 대체 모델 없음 |
| 기준선/제약 | AGENTS.md (현장) | 현장 | 2026-12-03 | 오프라인 우선, 모델/오디오 경로 제약, 배포 관례 |

---

## 한국어 요약

본 리서치는 PocoBox 전체 기술 파이프라인(19개 영역)을 조사하고, 오프라인 기준선(단위 테스트 214건 OK skip 3, 의도 벤치마크 169/169 100%)을 측정한 뒤 대안을 검토한 결과입니다.

- **보고서:** `docs/reports/pipeline-research-2026-12-03.md`
- **채택된 변경:** 없음. 오프라인 기준선이 이미 만점이므로 코드 변경 없이 **측정 완료**.
- **테스트/배포 상태:** 오프라인 제품 통과(214건 OK). 실기기(`pocobox.local`) 미접속으로 배포 및 실기기 검증은 수행하지 않음 → **실기기 검증 필요**.
- **최우선 보류 기회:** 실기기 복구 후 STT(whisper.cpp/Qwen3-ASR 비교), 웨이크워드(Porcupine vs Vosk 오탐/재현), TTS 최초 오디오 지연, DAC 핫플레이 재개, AEC 잔여 에코 측정, **로컬 모델 업데이트 검증(sherpa-onnx v2.0.3, Qwen3-0.6B LLM, Qwen3-ASR, Kokoro TTS)**.

`실기기 검증 필요` 항목이 해결되기 전까지 `개선됨`이라는 단독 주장은 하지 않습니다.
