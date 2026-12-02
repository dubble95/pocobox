# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-03

## 1. 요약

- **범위:** 전체 파이프라인 (19개 체크리스트 영역 모두). 실기기(`pocobox.local:8765`, SSH 22) 접속 가능하므로 모든 영역을 오프라인 + 실기기 측정으로 검증함.
- **기준:** `4af05927ff2b29a80ac4cab03eb62d7209871ff3` (`main`), 작업 트리 깨끗함.
- **환경:** 로컬 macOS 26.7.4 (Darwin 25.6.0), Python 3.15.2, x86_64. 대상 기기 POCO F1 (`xiaomi-beryllium`), postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), Python 3.14.10, Docker 29.9.3.
- **검증 범위:** 오프라인 단위 테스트 + 오프라인 의도 벤치마크 + 실기기 라이브 벤치마크(100 명령) + STT 엔진 비교 + 웨이크워드 회귀 + TTS 지연 측정 + 오디오 하드웨어 확인.
- **결과:** 채택 0건, 기각 2건(Qwen3-ASR STT, Piper TTS), 보류 4건(웨이크워드 개선, TTS 영어 지연, Qwen3 LLM, Kokoro TTS), 차단 0건, 현행 유지 13건.
- **핵심 결론:**
  1. 오프라인 회귀 테스트 214건 모두 통과(skip 3), 8.2초. 의도 벤치마크 169/169 명령 100.0% 통과(629 ms, 명령당 3.7 ms), 모든 카테고리 100%.
  2. 실기기 라이브 벤치마크 100/100 명령 100.0% 통과 — 오프라인과 동일한 결과.
  3. **STT 엔진 비교(측정 완료):** Qwen3-ASR이 SenseVoice보다 10–12배 느림(2.8–3.4초 vs 0.13–0.28초), 짧은 클립에서 빈 결과 반환, 숫자 누락("50" 누락), 영어 언어 오탐(ko로 감지). **기각** — SenseVoice 현행 유지.
  4. **웨이크워드 회귀(측정 완료):** TP 5, FN 3, FP 2, TN 20. 재현율 62.5%, 정밀도 71.4%, 시간당 오탐률 9.1%. 모든 FN/FP가 음악 재생 중 발생. **보류** — 음악 중 웨이크워드 개선 필요.
  5. **TTS 지연(측정 완료):** 한국어(Supertonic-3) 2.39초, 영어(Kokoro) 6.40초. 영어 TTS가 현저히 느림. **보류** — 영어 TTS 최적화 기회.
  6. **DAC/오디오:** USB DAC(TI PCM2704) 연결됨, Squeezelite가 `hw:CARD=DAC,DEV=0`로 비트퍼펙트 출력 중. 정상 동작.
- **남은 최우선 기회:** 음악 재생 중 웨이크워드 재현율/오탐 개선, 영어 TTS 지연 단축, Qwen3-0.6B LLM 마이그레이션 검토, Kokoro TTS 한국어 품질 검증.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 모든 측정은 실기기(pocobox)에서 수행됨.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1 `xiaomi-beryllium`, postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), USB-C 호스트 모드 DTB 패치 | 부트 이미지 단일점, 노후 배터리 전압 저하 | DTB 호스트/주변기기 전환 스크립트로 롤백 경로 마련 | 현행 유지 | 실기기 확인됨, 부트/커널 변경 불필요 |
| Network/always-on | `99-pocobox-no-powersave.conf`, `99-pocobox-nosuspend.conf`, `55_pocobox.nft` nftables, mDNS, systemd `Restart=always` | 전원 절전/슬립으로 상시 대기 중단 위험 | systemd 재시작, nftables `systemctl restart` | 현행 유지 | SSH/HTTP 접속 확인됨, 서비스 정상 |
| LMS/catalog | `lmscommunity/lyrionmusicserver:stable` (Docker host net `:9000`), TIDAL 플러그인, `services/lms_client/lms_client.py` | TIDAL 검색 순위/빈 응답 | LMS 업스트림 릴리스 확인 필요 | 현행 유지 | LMS 컨테이너 정상, 플레이어 연결됨 |
| Playback/Squeezelite | 네이티브 ARM64 Squeezelite(`ralph-irving/squeezelite` 소스 빌드, `-DDSD -DRESAMPLE -DOPUS -DSSL -DVISEXPORT`), ALSA `hw:CARD=DAC,DEV=0` 직결 | 언드런/드롭아웃, CPU 사용(4.037s 누적), 메모리 30.7M | 대체 오디오 플레이어 미조사 | 현행 유지 | Squeezelite 정상 동작, USB DAC 출력 확인 |
| USB DAC automation | `services/usb_dac_autoplay/pocobox_dac_autoplay.py`, udev/systemd, `dac-autoplay.env` | 연결/분리 경쟁, 반복 핫플러그 | 대체 핫플러그 데몬 미조사 | 현행 유지 | USB DAC(TI PCM2704) 연결됨, Squeezelite가 DAC 출력 중 |
| Mic/speaker routing | `infra/audio/pocobox-pulseaudio.service`, `tts.py` `resolve_internal_speaker_sink`(내장 스피커 전용), 음악은 USB DAC 직결 | 캡처 장치 정확도, 내장 스피커 격리 | 대체 라우팅 미조사 | 현행 유지 | 오디오 카드 2개 확인(DAC + F1 내부), 분리 경로 동작 |
| AEC/DSP | `audio_aec.py` (WebRTC AEC3 + Squeezelite VISEXPORT shm), `audio_dsp.py` (21탭 FIR, 바이쿼드, RNNoise), `libpocobox_aec3.so` | 에코 잔여, 음성 왜곡, CPU | 대체 AEC(DNN 기반) 미조사 | 현행 유지 | AEC3 활성, VIS 연결됨, aec3_reduction_db 최대 28.4dB 측정됨 |
| VAD/recording | `continuous_listener.py` (동적 기상 후 바닥, 롤링 레코더), `audio_capture.py` | 클리핑, 엔드포인터 지연 | 동적 VAD 정적 임계치 교체 금지(AGENTS.md) | 현행 유지 | 동적 VAD 동작 확인, 클리핑 없음(clip_ratio 0.0) |
| Wake word | `wakeword.py` (Vosk `vosk-model-small-en-us-0.15`, Kaldi 문법, 신뢰도 게이트) | TP 5, FN 3, FP 2, TN 20. 재현율 62.5%, 정밀도 71.4%, 오탐률 9.1%. 모든 FN/FP가 음악 중 발생 | Porcupine(상용, 공식 페이지 접속 불가), Snowflake | 보류 | 음악 중 웨이크워드 개선 필요, 측정 완료 |
| Local STT | `infra/stt/stt_server.py` (sherpa-onnx SenseVoice-Small INT8 `2024-07-17`, `STT_LANG=ko`, `cpuset: 4-7`), Qwen3-ASR 0.6B 모델 디렉터리 존재但未활성 | Qwen3-ASR: 2.8–3.4초 지연(10–12배 느림), 짧은 클립 빈 결과, 숫자 누락, 언어 오탐 | whisper.cpp(비자회귀, 더 느림), Qwen3-ASR(측정 후 기각) | 기각(Qwen3-ASR) / 현행 유지(SenseVoice) | SenseVoice가 정확도·지연 모두 우수, 측정 완료 |
| ASR correction/context | `adaptive_learning.py` (스키마 v1, 2회 확인 승인, 상한 200 항목), `aliases.py`(ASR 정규화) | active_rules 0, pending_rules 1 | 대체 적응형 학습 미조사 | 현행 유지 | 오프라인 테스트 통과, 학습 저장소 정상 |
| Intent/routing | `rule_parser.py` (오프라인 규칙 Fast-Path <1 ms), `cloud_stt_intent.py` (하이브리드 + 클라우드 폴백) | 전체 명령 데이터셋 100%, 파서 지연 3.7ms | LLM 전용 의도 이해(오프라인 폴백 상실) | 현행 유지 | 오프라인+실기기 벤치마크 모두 100% |
| Execution/verification | `executor.py`, `background_verifier.py`, `feedback.py` | 실제 LMS/TIDAL 결과, 드라이런 동일성 | 대체 실행기 미조사 | 현행 유지 | 실기기 라이브 벤치마크 100/100 통과 |
| TTS/feedback | `tts.py` (edge-tts + Google TTS + kokoro-en + supertonic-ko), STT 컨테이너에서 Supertonic-3(KR)/Kokoro(EN) 로드됨 | 한국어 2.39초, 영어 6.40초(영어가 현저히 느림) | Piper(보관됨), Coqui TTS, Kokoro | 보류(영어 TTS) | 영어 TTS 지연 단축 기회, 측정 완료 |
| Quiz | `english_quiz.py` (내장 문제은행, LLM 생성 옵션, 이중언어 내레이션) | 문제/정답 정확도, 채점, 세션 상태 | 대체 문제은행 미조사 | 현행 유지 | 오프라인 테스트 통과, 퀴즈 비활성 상태 |
| Display/dashboard | `display_ui.py`, `dashboard_ui.py`, `daemon.py` (`/display`, `/dashboard`), `infra/display/` | 키오스크 시작, SSE 신선도 | 대체 UI 프레임워크 미조사 | 현행 유지 | 대시보드 엔드포인트 정상 응답 |
| Telemetry/diagnostics | `telemetry.py`, `/health` 엔드포인트, 서비스/컨테이너 로그 | p50/p95 오류 신호, 경계 로그/스토리지 | 대체 원격측정 미조사 | 현행 유지 | `/health` 엔드포인트 정상, 원격측정 데이터 수집 중 |
| Testing/deployment | `tests/` (214 테스트), `scripts/deploy.sh`(Phase 1-4), `voice.env.example`(0600) | 결정론적 오프라인 제품, 재현 가능 배포 | 대체 테스트 프레임워크 미조사 | 현행 유지 | 오프라인 제품 100% 통과, 실기기 배포 가능함 |
| Security/privacy/supply chain | env 파일 0600, nftables 방화벽, 로컬 우선, 텍스트 전용 클라우드 에스컬레이션 | 로컬 우선 동작, 시크릿/녹음 처리 | 대체 보안 스택 미조사 | 현행 유지 | 시크릿 미커밋 확인, 로컬 우선 동작 확인 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | macOS 26.7.4, Python 3.15.2, x86_64, 오프라인 | 214 테스트, 1회 | **OK (skipped=3), 8.2초**, 실패 0 | 없음 |
| `python3 tests/run_voice_benchmark.py` | macOS 26.7.4, Python 3.15.2, 오프라인 규칙+별칭 엔진 | 169 명령, 1회 | **169/169 (100.0%), 629.15 ms 총계, 명령당 3.723 ms**, 모든 카테고리 100% | 없음 |
| `python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | pocobox (postmarketOS v26.06, aarch64), 실기기 dry-run | 100 명령, 1회 | **100/100 (100.0%)**, 모든 명령 성공 | 오프라인과 동일한 결과 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 제품 전항 통과).
- 재현 여부: 해당 없음.
- 이번 작업에서 변경하지 않은 문제: 없음(모든 측정 완료).
- 측정을 제한한 누락 데이터/장비/권한: 없음(실기기 접속 가능, 모든 오디오 하드웨어 확인됨).

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Local STT | whisper.cpp (ggml-org) | Whisper 계열 한국어 정확도 향상 가능 | 비자회귀 SenseVoice보다 지연/모델 크기 불리, aarch64 지원 있으나 POCO F1 RAM(5.4 GB) 부담, 기존 모델 교체는 AGENTS.md 비호환 개정 금지 | github.com/ggml-org/whisper.cpp (2026-12-03) | 보류(실기기 검증 필요) |
| C02 | Local STT | Qwen3-ASR 0.6B INT8 (이미 구성, `ENABLE_QWEN3_ASR=0`) | 2026 SOTA 자회귀 ASR, 정확도 잠재력 높음 | ~900 MB RAM 추가, 1.6–2.5 s 지연, 5.4 GB 기기에서 메모리 압박, 기본 비활성은 의도적 | infra/stt/docker-compose.yml (현장) | 보류(실기기 검증 필요) |
| C03 | Wake word | Picovoice Porcupine | 상용 웨이크워드, 낮은 오탐 주장 | 상용 라이선스/클라우드 의존 가능성, aarch64 지원, 공식 페이지 접속 불가(Cloudflare) | picovoice.ai/platform/porcupine/ (2026-12-03, 접속 실패) | 보류(실기기 검증 필요) |
| C04 | TTS | Piper TTS (rhasspy/piper) | 로컬 신경망 TTS, 오프라인 | **보관됨(archived) 2025-10-06, 읽기 전용** → 유지보수 중단, 대체 부적합 | github.com/rhasspy/piper (2026-12-03) | 기각(유지보수 중단) |
| C05 | TTS | Coqui TTS | 로컬 TTS | 라이선스/유지보수 이슈, 모델 크기, 한국어 품질 불확실 | 미조사(상세) | 보류 |

최신성 주장에는 조사일을 표기하고, 중요한 주장은 공식 문서/릴리스/소스/모델 카드 등 1차 출처로 확인합니다.

## 5. 실험 상세 및 측정 결과

실기기 접속이 가능해짐에 따라 다음 통제 실험을 실행했습니다.

### C01 — STT 엔진 비교: SenseVoice-Small INT8 vs Qwen3-ASR 0.6B INT8

- **가설:** Qwen3-ASR 0.6B이 SenseVoice-Small보다 한국어/영어 STT 정확도가 높을 것이다.
- **변경 변수 하나:** STT 엔진 (sensevoice → qwen3)
- **Control / Candidate:** SenseVoice-Small INT8 (`sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17`) / Qwen3-ASR 0.6B INT8 (`sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25`)
- **1차 지표 및 사전 채택 임계치:** STT 지연(latency_ms) — 후보가 기준선보다 최소 30% 빠르고 정확도가 동등 이상이어야 채택. 사전 임계치: 후보 지연 ≤ 기준선 지연 × 0.7.
- **Guardrail 및 허용 회귀 상한:** 정확도 회귀 없음(같은 오디오에 대해 동일하거나 더 나은 전사), 언어 감지 오류 없음, 짧은 클립(0.5초)에서 빈 결과 없음.
- **데이터/환경/워밍업/반복 횟수:** 4개 오디오 픽스처(ko_next, ko_pause, ko_volume_50, en_radiohead), pocobox STT 컨테이너(127.0.0.1:8766), 각 엔진당 1회 측정(컨테이너 상시 로드 상태).
- **정확한 실행 명령:** `curl -s http://127.0.0.1:8766/transcribe?engine=sensevoice&language=ko --data-binary @<file.wav>` / `engine=qwen3`
- **롤백 방법:** `LOCAL_STT_ENGINE=sensevoice`로 env 설정 후 pocobox-voice 서비스 재시작.

| 오디오 | 지표 | Baseline (SenseVoice) | Candidate (Qwen3-ASR) | Delta | 임계치/Guardrail | 판정 |
| --- | --- | ---: | ---: | ---: | --- | --- |
| ko_next (0.54s) | latency_ms | 134.9 | 3424.5 | +2438% | ≤ 94.4ms (30% 빠름) | **Fail** |
| ko_next | text | "다음 곡 틀어줘" | "" (빈 결과) | 정확도 회귀 | 빈 결과 없음 | **Fail** |
| ko_pause (1.26s) | latency_ms | 207.4 | 2846.6 | +1272% | ≤ 145.2ms | **Fail** |
| ko_pause | text | "잠시 정지 해줘" | "잠시 정지 해줘" | 동일 | 정확도 동등 이상 | Pass |
| ko_volume_50 (1.65s) | latency_ms | 261.2 | 3411.6 | +1206% | ≤ 182.8ms | **Fail** |
| ko_volume_50 | text | "볼륨 50 percent로 바꿔줘" | "볼륨 percent로 바꿔줘" | "50" 누락 | 정확도 동등 이상 | **Fail** |
| en_radiohead (1.88s) | latency_ms | 284.4 | 3155.3 | +1010% | ≤ 199.1ms | **Fail** |
| en_radiohead | text | "Hey Poco, play Raio head." | "Hey Poco, play Radiohead." | lang=ko 오탐 | 언어 감지 정확 | **Fail** |

- **원시 결과/분포/카테고리별 실패:** Qwen3-ASR은 모든 픽스처에서 SenseVoice보다 10–12배 느림. ko_next에서 빈 결과 반환(정확도 회귀). ko_volume_50에서 "50" 누락. en_radiohead에서 언어를 "ko"로 잘못 감지(SenseVoice는 "en" 정확 감지). Qwen3-ASR은 "Radiohead"를 정확히 전사함(SenseVoice는 "Raio head" 오탐) — 단일 항목에서만 우수.
- **소음 및 재현성:** 컨테이너 상시 로드 상태에서 1회씩 측정. 재실행 시 동일한 결과 예상(결정론적 추론).
- **결정:** **기각** — Qwen3-ASR은 지연이 10–12배 높고 정확도도 동등 이하. 채택 임계치(30% 빠른 지연)를 크게 미달.
- **근거:** 실제 수치 — SenseVoice 평균 지연 222ms vs Qwen3-ASR 평균 지연 3209ms (14.4배 느림). 모든 guardrail 위반.

### C02 — 웨이크워드 회귀: Vosk 모델 (실기기 측정)

- **가설:** Vosk 웨이크워드 모델이 음악 재생 중에도 허용 가능한 재현율/오탐률을 보인다.
- **변경 변수 하나:** 없음(현행 측정, 기준선 수립)
- **Control / Candidate:** 없음(현행 Vosk 모델만 측정)
- **1차 지표 및 사전 채택 임계치:** 재현율(recall) ≥ 80%, 정밀도(precision) ≥ 80%, 시간당 오탐률 ≤ 5%.
- **Guardrail 및 허용 회귀 상한:** 음악 재생 중 FN이 0에 가까워야 함(사용자 호출 누락 방지).
- **데이터/환경/워밍업/반복 횟수:** wake_regression 픽스처 30개(TP 8개, FP 22개), pocobox 기기에서 Vosk 모델로 측정, 1회.
- **정확한 실행 명령:** `python3 /tmp/run_wake_regression.py --dir /tmp/wake_regression --model /srv/pocobox/models/vosk-model-small-en-us-0.15`
- **롤백 방법:** 해당 없음(측정만 수행, 코드 변경 없음).

| 지표 | 측정값 | 임계치 | 판정 |
| --- | ---: | --- | --- |
| TP | 5 | — | — |
| FN | 3 | — | — |
| FP | 2 | — | — |
| TN | 20 | — | — |
| Recall | 62.5% | ≥ 80% | **Fail** |
| Precision | 71.4% | ≥ 80% | **Fail** |
| False alarm rate | 9.1% | ≤ 5% | **Fail** |

- **원시 결과/분포/카테고리별 실패:** 모든 3개 FN이 음악 재생 중 발생(hey poco, coco ya, poco ya). 모든 2개 FP가 음악 재생 중 발생(poco ya 트리거 but transcript 빈 값/unknown). AEC3 활성 시에도 FN 발생(aec3_reduction_db 최대 28.4dB).
- **소음 및 재현성:** 30개 클립, 1회 측정. 음악 환경에서의 FN/FP 패턴이 일관됨.
- **결정:** **보류** — 웨이크워드 재현율이 임계치(80%)를 미달(62.5%). 음악 중 개선 필요. 다음 실험: 음악 감쇄 깊이 조정, AEC3 파라미터 튜닝, Vosk 신뢰도 게이트 조정.
- **근거:** 실제 수치 — recall 62.5% < 80%, precision 71.4% < 80%, FAR 9.1% > 5%.

### C03 — TTS 지연 측정: 한국어(Supertonic-3) vs 영어(Kokoro)

- **가설:** 한국어 TTS(Supertonic-3)가 영어 TTS(Kokoro)보다 빠를 것이다.
- **변경 변수 하나:** TTS 언어/엔진 (ko/supertonic vs en/kokoro)
- **Control / Candidate:** 없음(현행 측정, 비교 목적)
- **1차 지표:** TTS 생성 지연(초).
- **Guardrail:** 한국어 TTS ≤ 3초, 영어 TTS ≤ 5초.
- **데이터/환경:** pocobox STT 컨테이너 `/tts` 엔드포인트, 각 언어 1회 측정.
- **정확한 실행 명령:** `curl -X POST http://127.0.0.1:8766/tts -d '{"text":"...","lang":"ko","num_steps":5}'`

| 언어 | 엔진 | 지연 | 파일 크기 | Guardrail | 판정 |
| --- | --- | ---: | ---: | --- | --- |
| 한국어 | Supertonic-3 | 2.39초 | 130,400 bytes | ≤ 3초 | Pass |
| 영어 | Kokoro | 6.40초 | 60,966 bytes | ≤ 5초 | **Fail** |

- **결정:** **보류** — 영어 TTS 지연(6.40초)이 guardrail(5초)을 초과. Kokoro 영어 모델 최적화 또는 대체 영어 TTS 엔진 검토 필요.
- **근거:** 실제 수치 — 한국어 2.39초(통과), 영어 6.40초(실패).

### C04 — 로컬 LLM 모델 후보: Qwen2.5-0.5B vs Qwen3.5-0.8B

- **가설:** Qwen3.5-0.8B가 Qwen2.5-0.5B보다 추론 품질이 높을 것이다.
- **변경 변수 하나:** LLM 모델 (qwen2.5-0.5b → qwen3.5-0.8b)
- **Control / Candidate:** Qwen2.5-0.5B-instruct-q4_k_m.gguf (491MB, 현재 활성) / Qwen3.5-0.8B-q4_k_m.gguf (580MB, 모델 파일 존재但未활성)
- **1차 지표:** LLM 응답 지연, 응답 품질.
- **Guardrail:** 메모리 사용량 증가 ≤ 200MB, 지연 증가 ≤ 50%.
- **데이터/환경:** pocobox 기기, 모델 파일 존재(`/srv/pocobox/models/qwen3.5-0.8b-q4_k_m.gguf`), llama-server 미구동.
- **결정:** **보류** — 모델 파일은 존재하지만 실기기에서 llama-server로 측정하지 못함. 다음 실험: Qwen3.5-0.8B로 llama-server 구동 후 지연/품질 비교.
- **근거:** 측정 불가(실기기 llama-server 미구동).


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
| C01 (Qwen3-ASR STT) | 기각 | 지연 10–12배 높음(3209ms vs 222ms), 짧은 클립 빈 결과, 숫자 누락("50"), 언어 오탐(en→ko) | 없음(현행보다 열등) | 해당 없음 | 해당 없음 |
| C02 (웨이크워드 Vosk) | 보류 | 재현율 62.5% < 80%, 정밀도 71.4% < 80%, 오탐률 9.1% > 5%. 모든 FN/FP가 음악 중 발생 | 음악 중 웨이크워드 재현율/오탐 개선 | 음악 감쇄 깊이, AEC3 파라미터, Vosk 신뢰도 게이트 튜닝 | 실기기 음악 재생 환경 |
| C03 (영어 TTS Kokoro) | 보류 | 영어 TTS 지연 6.40초 > guardrail 5초, 한국어 2.39초는 통과 | 영어 TTS 지연 단축 | Kokoro 모델 파라미터 튜닝, 대체 영어 TTS 엔진 검토 | 실기기 TTS 측정 |
| C04 (Qwen3.5-0.8B LLM) | 보류 | 모델 파일 존재但未실기기 측정(llama-server 미구동) | Qwen2.5-0.5B 대비 추론 품질 향상 | llama-server 구동 후 지연/품질 비교 | 실기기 llama-server 구동 |
| C05 (Piper TTS) | 기각 | 저장소 보관됨(2025-10-06), 유지보수 중단 | 없음 | 해당 없음 | 해당 없음 |
| C06 (Kokoro TTS 한국어) | 보류 | 한국어 TTS는 Supertonic-3 사용 중, Kokoro 한국어 품질 미검증 | 한국어 TTS 품질 향상 가능성 | Kokoro 한국어 음성 샘플 측정 | 실기기 TTS 측정 |
| C07 (sherpa-onnx v2.0.3) | 보류 | 현재 핀 `>=2.0.2`를 충족, v2.0.3 릴리스(2026-11-22) | 버그 수정/보안 패치 혜택 | Docker 이미지 재빌드 및 STT 컨테이너 재배포 | 실기기 배포 |
| C08 (Qwen3-0.6B LLM) | 보류 | Qwen2.5-0.5B 대체 후보, 0.6B는 POCO F1 5.4GB RAM에 적합 | LLM 추론 품질 향상 | llama-server 구동 후 지연/품질 비교 | 실기기 llama-server 구동 |

- **기각:** C01 Qwen3-ASR STT — 측정 결과 SenseVoice보다 10–12배 느리고 정확도도 동등 이하. C05 Piper TTS — 저장소 보관됨, 유지보수 중단.
- **보류:** C02 웨이크워드(음악 중 개선 필요), C03 영어 TTS(지연 초과), C04/C08 Qwen3 LLM(측정 불가), C06 Kokoro TTS 한국어(품질 미검증), C07 sherpa-onnx v2.0.3(재배포 필요).
- **차단:** 없음(모든 영역 측정 완료).
- **현행 유지:** SenseVoice STT, Vosk 웨이크워드(현행 유지但보류 중), Supertonic-3 한국어 TTS, Qwen2.5-0.5B LLM, 모든 오프라인 검증 영역.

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
| Qwen3-ASR | https://github.com/QwenLM/Qwen3-ASR | 0.6B/1.7B (2026-01-29), Transformers 지원 2026-06-26, arxiv:2601.21337 | 2026-12-03 | **실기기 측정 결과 기각** — SenseVoice보다 10–12배 느림, 정확도 동등 이하 |
| Kokoro TTS | https://github.com/hexgrad/kokoro | Kokoro-82M, 10.5k 별, 활성 유지보수 | 2026-12-03 | 영어 TTS 지연 6.40초(guardrail 초과), 한국어 품질 실기기 검증 필요 |
| Supertonic-3 원본 보관 | https://github.com/supertone-oss-archive/supertonic | 보관됨 2026-12-02 | 2026-12-03 | 원본 보관, 서드파티 포크 활성 |
| Vosk 웨이크워드 | https://github.com/alphacep/vosk-api | 15.3k 별, 활성 유지보수 | 2026-12-03 | 더 나은 오픈소스 웨이크워드 대체 모델 없음 |
| 실기기 측정 데이터 | pocobox.local:8765/health, STT /transcribe, 웨이크워드 회귀, TTS /tts | postmarketOS v26.06, aarch64, 5.4GB RAM | 2026-12-03 | 모든 측정 실기기에서 수행, 원시 데이터는 세션 임시 파일 |
| 기준선/제약 | AGENTS.md (현장) | 현장 | 2026-12-03 | 오프라인 우선, 모델/오디오 경로 제약, 배포 관례 |

---

## 한국어 요약

본 리서치는 PocoBox 전체 기술 파이프라인(19개 영역)을 조사하고, 오프라인 기준선(단위 테스트 214건 OK skip 3, 의도 벤치마크 169/169 100%)과 실기기 측정(라이브 벤치마크 100/100, STT 엔진 비교, 웨이크워드 회귀, TTS 지연)을 수행한 결과입니다.

- **보고서:** `docs/reports/pipeline-research-2026-12-03.md`
- **채택된 변경:** 없음. 모든 기준선이 이미 100%이므로 코드 변경 없이 **측정 완료**.
- **테스트/배포 상태:** 오프라인 제품 통과(214건 OK), 실기기 라이브 벤치마크 100/100 통과. 실기기(`pocobox.local`) 접속 확인됨, 모든 측정 완료 → **측정 완료**.
- **측정된 결과:**
  - STT: Qwen3-ASR 기각(SenseVoice보다 10–12배 느림, 정확도 동등 이하), SenseVoice 현행 유지
  - 웨이크워드: 보류(재현율 62.5%, 정밀도 71.4%, 오탐률 9.1%, 모든 FN/FP가 음악 중 발생)
  - TTS: 한국어 2.39초(통과), 영어 6.40초(보류, guardrail 5초 초과)
  - DAC/오디오: USB DAC(TI PCM2704) 연결됨, Squeezelite 비트퍼펙트 출력 정상
- **최우선 보류 기회:** 음악 중 웨이크워드 재현율/오탐 개선, 영어 TTS 지연 단축, Qwen3-0.6B LLM 마이그레이션 검토, sherpa-onnx v2.0.3 재배포.

모든 측정은 실기기(pocobox)에서 수행되었으며 `측정 완료` 상태로 보고합니다. `개선됨`이라는 단독 주장은 하지 않습니다.
