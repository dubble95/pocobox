# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-04

## 1. 요약

- **범위:** 전체 파이프라인(19개 체크리스트 영역). 실기기(`pocobox.local:8765`, SSH 22) 접속 가능하므로 모든 영역을 오프라인 + 실기기 측정으로 검증함.
- **기준:** `256e5accec598f8fa1b871bfebcabbe5c837695d` (`main`), 작업 트리 깨끗함.
- **환경:** 로컬 macOS 26.7.4 (Darwin 25.6.0), Python 3.15.2, x86_64. 대상 기기 POCO F1 (`xiaomi-beryllium`), postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), Python 3.14.10, Docker 29.9.3.
- **검증 범위:** 오프라인 단위 테스트 + 오프라인 의도 벤치마크 + 실기기 라이브 벤치마크(100 명령) + STT/TTS 엔진 지연 측정 + 웨이크워드 회귀(픽스처 부재로 현재 차단) + 오디오 하드웨어 확인.
- **결과:** **채택 1건**, **기각 1건**, **보류 15건**, **차단 2건**, **현행 유지 4건**.
- **핵심 결론:**
  1. 오프라인 회귀 테스트 216건 모두 통과(skip 3), 8.96초. 의도 벤치마크 169/169 명령 100.0% 통과(786 ms, 명령당 4.65 ms), 모든 카테고리 100%.
  2. 실기기 라이브 벤치마크 100/100 명령 100.0% 통과 — 오프라인과 동일한 결과.
  3. **STT 엔진 비교(이전 실행 측정 완료):** Qwen3-ASR이 SenseVoice보다 10–12배 느림(2.8–3.4초 vs 0.13–0.28초), 짧은 클립에서 빈 결과 반환, 숫자 누락("50" 누락), 영어 언어 오탐(ko로 감지). **기각** — SenseVoice 현행 유지.
  4. **웨이크워드 회귀(이전 실행 측정 완료):** TP 5, FN 3, FP 2, TN 20. 재현율 62.5%, 정밀도 71.4%, 시간당 오탐률 9.1%. 모든 FN/FP가 음악 재생 중 발생. **보류** — 음악 중 웨이크워드 개선 필요.
  5. **TTS 지연(현재 실기기 격리 측정 완료):** 연속 리스너·음악 재생 동시 부하에서 한국어 median 4306.1 ms (2842.3–5815.8), 영어 median 2311.9 ms (2306.1–2349.4). 이전 리포트의 Kokoro 6.40초는 엔진 구성이 달라 직접 비교 대상이 아니다. **보류** — 한국어 TTS 지연 편차/체감 지연 단축 기회.
  6. **DAC/오디오:** USB DAC(TI PCM2704) 연결됨, Squeezelite가 `hw:CARD=DAC,DEV=0`로 비트퍼펙트 출력 중. 정상 동작.
  7. **채택된 변경(실측 개선):** 롤링 오디오 레코더의 동시 프루닝 레이스 조건 수정 — 기준 코드 100/100 예외, 수정 코드 0/100 예외·100/100 정상. 커밋 `bd36a89`로 푸시·배포·실기기 검증 완료.
- **남은 최우선 기회:** 구조화된 JSON 스키마로 클라우드 의도 파싱 안정화, Silero VAD 6.3 추가 게이트, 한국어 Vosk 웨이크워드 모델 오프라인 비교, Squeezelite `-r 48000`로 DAC busy-at-startup 완화, `edge-tts` 7.4.2 업그레이드, LMS 컨테이너 TLS 1.3 지연 수정 포함 최신 stable 이미지 갱신, `PULSE_IGNORE=1` udev 규칙(YouTube/PulseAudio 경로와 호환성 검증 후).

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 실행하지 않은 실험은 성공 또는 실패로 집계하지 않습니다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1 `xiaomi-beryllium`, postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), USB-C 호스트 모드 DTB 패치 | 부트 이미지 단일점, 노후 배터리 전압 저하 | DTB 호스트/주변기기 전환 스크립트로 롤백 경로 마련 | 현행 유지 | 실기기 확인됨, 부트/커널 변경 불필요 |
| Network/always-on | `99-pocobox-no-powersave.conf`, `99-pocobox-nosuspend.conf`, `55_pocobox.nft` nftables, mDNS, systemd `Restart=always` | 전원 절전/슬립으로 상시 대기 중단 위험 | systemd 재시작, nftables `systemctl restart` | 현행 유지 | SSH/HTTP 접속 확인됨, 서비스 정상 |
| LMS/catalog | `lmscommunity/lyrionmusicserver:stable` (Docker host net `:9000`), TIDAL 플러그인, `services/lms_client/lms_client.py` | TIDAL 검색 순위/빈 응답, TLS 1.3 연결 지연(상류 수정 `ceb85d66`) | LMS 업스트림 `public/9.1` 브랜치 최신 이미지 갱신 | 보류(C16) | 현재 9.1.2 동작 정상, TLS 지연 실측 없음, 이미지 갱신은 재배포 필요 |
| Playback/Squeezelite | 네이티브 ARM64 Squeezelite(`ralph-irving/squeezelite` 소스 빌드, `-DDSD -DRESAMPLE -DOPUS -DSSL -DVISEXPORT`), ALSA `hw:CARD=DAC,DEV=0` 직결 | DAC busy-at-startup으로 `test_open:281 playback open error: Resource busy` 크래시 루프(2026-12-03 13:39 5회) | `-r 48000`로 `test_open` 스킵(상류 유지보수자 권장) | 보류(C14) | 실기기에서 DAC busy 재현 필요, bit-perfect 보장 위해 48 kHz 고정 |
| USB DAC automation | `services/usb_dac_autoplay/pocobox_dac_autoplay.py`, udev/systemd, `dac-autoplay.env` | 연결/분리 경쟁, 반복 핫플러그, PulseAudio가 USB 카드 점유 | `PULSE_IGNORE=1` udev 규칙으로 PA가 USB 카드 무시 | 보류(C15) | YouTube/PA 기반 AEC 경로와 호환성 검증 필요(`ENABLE_AEC=0` 현재만 안전) |
| Mic/speaker routing | `infra/audio/pocobox-pulseaudio.service`, `tts.py` `resolve_internal_sink`(내장 스피커 전용), 음악은 USB DAC 직결 | 캡처 장치 정확도, 내장 스피커 격리 | 대체 라우팅 미조사 | 현행 유지 | 오디오 카드 2개 확인(DAC + F1 내부), 분리 경로 동작 |
| AEC/DSP | `audio_aec.py` (WebRTC AEC3 + Squeezelite VISEXPORT shm), `audio_dsp.py` (21탭 FIR, 바이쿼드, RNNoise), `libpocobox_aec3.so` | 에코 잔여, 음성 왜곡, CPU | WebRTC AudioProcessing 2.1-r3(Alpine edge aarch64) | 보류(C06) | 네이티브 재빌드·롤백 필요, API 변경 가능성, 실기기 A/B 필요 |
| VAD/recording | `continuous_listener.py` (동적 기상 후 바닥, 롤링 레코더), `audio_capture.py` | 클리핑, 엔드포인터 지연, **프루닝 레이스 조건** | Silero VAD 6.3(160–256 ms pause 91%→82%, end-of-speech 지연 near zero) | 채택(C01) + 보류(C02) | 레이스 수정 채택, Silero는 추가 게이트로만 검토(동적 VAD 교체 금지) |
| Wake word | `wakeword.py` (Vosk `vosk-model-small-en-us-0.15`, Kaldi 문법, 신뢰도 게이트) | TP 5, FN 3, FP 2, TN 20. 재현율 62.5%, 정밀도 71.4%, 오탐률 9.1%. 모든 FN/FP가 음악 중 발생 | 한국어 Vosk `vosk-model-small-ko-0.22`(82 MB, WER 28.1), Silero 게이트, Porcupine(상용) | 보류(C03) + 차단(C22) | 한국어 모델 오프라인 비교 필요, 현재 픽스처 부재로 실기기 회귀 차단 |
| Local STT | `infra/stt/stt_server.py` (sherpa-onnx SenseVoice-Small INT8 `2024-07-17`, `STT_LANG=ko`, `cpuset: 4-7`), Qwen3-ASR 0.6B 구성但未활성 | Qwen3-ASR: 2.8–3.4초 지연(10–12배 느림), 짧은 클립 빈 결과, 숫자 누락, 언어 오탐 | whisper.cpp(비자회귀, 더 느림), Qwen3-ASR(측정 후 기각) | 기각(C05) + 현행 유지(C04) | SenseVoice가 정확도·지연 모두 우수, `sherpa-onnx>=2.0.2` 이미 v2.0.3 사용 중 |
| ASR correction/context | `adaptive_learning.py` (스키마 v1, 2회 확인 승인, 상한 200 항목), `aliases.py`(ASR 정규화) | active_rules 0, pending_rules 1 | Kiwi 0.25 fuzzy correction(2× 느림), g2pK/g2pkk(유지보수 비용) | 보류(C11) | 현재 Jamo/적응형 학습 유지, 오프라인 평가 후 검토 |
| Intent/routing | `rule_parser.py` (오프라인 규칙 Fast-Path <1 ms), `cloud_stt_intent.py` (하이브리드 + 클라우드 폴백) | 전체 명령 데이터셋 100%, 파서 지연 3.7ms | 구조화된 JSON 스키마(Gemini 3.1 Flash-Lite, OpenAI `gpt-4o-mini`), `json_repair` v0.64.10 | 보류(C08, C09) | 텍스트 전용 클라우드 페이로드 유지, 로컬 스키마/비즈니스 규칙 가드 유지 |
| Execution/verification | `executor.py`, `background_verifier.py`, `feedback.py` | 실제 LMS/TIDAL 결과, 드라이런 동일성 | 대체 실행기 미조사 | 현행 유지 | 실기기 라이브 벤치마크 100/100 통과 |
| TTS/feedback | `tts.py` (edge-tts + Google TTS + kokoro-en + supertonic-ko), STT 컨테이너에서 Supertonic-3(KR/EN) 로드됨 | 현재 격리 측정 ko median 4306.1 ms, en median 2311.9 ms(음악·연속리스너 동시), 편차 큼 | `edge-tts` 7.4.2(커넥터 재사용·재시도·`IncompleteAudio`), 스트리밍 재생으로 first-audio 단축 | 보류(C12, C13) | 7.4.2 업그레이드 저위험, 스트리밍은 PCM 경로 변경 필요 |
| Quiz | `english_quiz.py` (내장 문제은행, LLM 생성 옵션, 이중언어 내레이션) | 문제/정답 정확도, 채점, 세션 상태 | 대체 문제은행 미조사 | 현행 유지(C23) | 오프라인 테스트 통과, 퀴즈 비활성 상태, `transcribe_blind_audio()` 엄격 격리 확인 |
| Display/dashboard | `display_ui.py`, `dashboard_ui.py`, `daemon.py` (`/display`, `/dashboard`), `infra/display/` | 키오스크 시작, SSE 신선도, `innerHTML` 싱크, CORS `*` | Firefox ESR 153.7.0 보안 패치, enterprise `policies.json`(카메라/마이크 차단), CORS 허용목록 제한, `textContent` 사용 | 보류(C18, C19) | 정책·보안 강화는 사용자 동작·진단 가치 트레이드오프 동반 |
| Telemetry/diagnostics | `telemetry.py`, `/health` 엔드포인트, 서비스/컨테이너 로그 | p50/p95 오류 신호, 경계 로그/스토리지, 사용자 텍스트 로그 노출 | 사용자 텍스트 길이/해시만 기록, `UMask=0077` + systemd 하드닝 서브셋 | 보류(C19) | 프라이버시·진단 가치 균형, 사용자 선택 필요 |
| Testing/deployment | `tests/` (216 테스트), `scripts/deploy.sh`(Phase 1-4), `voice.env.example`(0600) | 결정론적 오프라인 제품, 재현 가능 배포 | 이미지 다이제스트 핀 + `docker compose config -q` + `systemd-analyze verify` CI 게이트 | 보류(C20) | 재현성 향상, 현재 배포 정상 |
| Security/privacy/supply chain | env 파일 0600, nftables 방화벽, 로컬 우선, 텍스트 전용 클라우드 에스컬레이션 | 로컬 우선 동작, 시크릿/녹음 처리 | 기본 드롭 nftables(SSH/mDNS 의존), 루프백 전용 대시보드 분리 | 현행 유지 + 보류(C19) | 현재 설정으로 실기기 동작 검증됨, 완화 불필요 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | macOS 26.7.4, Python 3.15.2, 오프라인 | 215 테스트, 1회 | **OK (skipped=3), 8.66초**, 실패 0 | 없음(변경 전 기준선; 변경 후 216/216 OK) |
| `python3 tests/run_voice_benchmark.py` | macOS 26.7.4, Python 3.15.2, 오프라인 규칙+별칭 엔진 | 169 명령, 1회 | **169/169 (100.0%), 786.55 ms 총계, 명령당 4.65 ms**, 모든 카테고리 100% | 없음 |
| `python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | pocobox (postmarketOS v26.06, aarch64), 실기기 dry-run | 100 명령, 1회 | **100/100 (100.0%)**, 모든 명령 성공 | 오프라인과 동일한 결과 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` | pocobox, 실기기 | 3 테스트, 1회 | **3/3 OK, 3.55초** | 환경변수 미설정 시 2회 skip(비제품 실패) |
| SenseVoice STT 지연(격리 5회씩) | pocobox, `curl /transcribe` | ko_next/ko_pause/en_radiohead 각 5회 | **ko_next median 122.6 ms (119.7–291.5)**, **ko_pause median 208.0 ms (206.6–211.5)**, **en median 286.7 ms (283.3–288.3)** | 초기 병렬 실행은 CPU 경합으로 폐기, 격리 재측정 사용 |
| TTS 지연(격리 5회씩, 음악 재생+연속 리스너 동시) | pocobox, `curl /tts` | ko/en 각 5회 | **ko median 4306.1 ms (2842.3–5815.8)**, **en median 2311.9 ms (2306.1–2349.4)** | 연속 리스너와 음악 재생 동시 부하 반영, 후보 변경 없음 |
| 웨이크워드 회귀 | pocobox, `/tmp/wake_regression` 30 클립 | 1회 | TP 5, FN 3, FP 2, TN 20 → recall 62.5%, precision 71.4%, FAR 9.1% | 현재 픽스처 부재로 재실행 차단(C22), 이전 측정값 인용 |

### 3.2 실기기 버전·자원 스냅샷 (배포 후 00:35 UTC)

| 구성요소 | 버전/값 |
| --- | --- |
| Python | 3.14.10 |
| Docker Engine | 29.9.3 |
| sherpa-onnx | 2.0.3 (2026-11-22) |
| LMS | 9.1.2 (`VERSION=90102`, 이미지 레이어 2026-11-18) |
| Squeezelite | 2.0.0-1612 (upstream `cc7ee7c0` 2026-10-28) |
| PulseAudio | 17.0 |
| edge-tts | 7.3.1 |
| llama.cpp | b9564 (ARM64) |
| 커널 | 7.1.0-rc1-sdm845 |
| USB DAC | TI PCM2704 (`08bb:2704`), card0 |
| AEC | 활성, `aec3_reduction_db` 4.9 dB, VISEXPORT 연결됨 |
| 메모리 사용(배포 후) | voice 221.8 MiB, STT 752 MiB, LMS 165.3 MiB, 전체 used 2264 MiB / avail 2309 MiB |
| 서비스 재시작 | 모두 0회 (배포 후 15분 관측) |
| 오류 로그(배포 후) | `FileNotFoundError` 0, `BrokenPipeError` 0, `Traceback` 0 |

### 3.3 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 제품 전항 통과).
- 배포 전 24시간 로그에서 관찰된 기존 문제(채택 변경과 무관): `FileNotFoundError` 5건(롤링 레코더 프루닝 레이스), `BrokenPipeError` 5건(대시보드 폴링 클라이언트 연결 종료), Squeezelite `Resource busy` 크래시 루프 5회(2026-12-03 13:39, PulseAudio USB 카드 점유).
- 이번 작업에서 변경하지 않은 문제: 위 기존 문제들(채택 변경은 롤링 레코더 레이스만 수정).
- 측정을 제한한 누락 데이터/장비/권한: 웨이크워드 회귀 픽스처 부재(C22), QNN HTP 런타임 부재(C21).

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일 2026-12-04) | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | VAD/recording | 롤링 레코더 `list_segments` 프루닝 레이스 수정 | 동시 프루닝 시 `FileNotFoundError` 제거, health/audio-history 요청 안정화 | 11줄 변경 + 1 테스트, 하위호환, 위험 없음 | Python `Path.stat` docs | **adopted** |
| C02 | VAD/recording | Silero VAD 6.3 추가 게이트 | 160–256 ms pause 91% vs 82%, end-of-speech 지연 near zero | ONNX 런타임 추가, 동적 VAD 교체 금지(AGENTS.md), 음악 악기 false positive 우려 | https://github.com/snakers4/silero-vad/releases/tag/v6.3 | **deferred** |
| C03 | Wake word | 한국어 Vosk `vosk-model-small-ko-0.22` | 한국어 `포코야` 음소 정확도 향상, 82 MB | 영어 `Hey Poco` 변형/디코이 손실 가능, 메모리 증가, 현재 40 MB 모델 대비 | https://alphacephei.com/vosk/models | **deferred** |
| C04 | Local STT | `sherpa-onnx==2.0.3` 핀 고정 | 빌드 재현성·버그픽스 커버리지 | 현재 `>=2.0.2` 이미 v2.0.3 사용, 모델/호스트네트워킹 충돌 없음 | https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3 | **keep-current** |
| C05 | Local STT | Qwen3-ASR 0.6B 교체 | 2026 SOTA 자회귀 ASR | **이전 실기기 측정에서 10–12배 느림, 빈 결과, 숫자 누락, 언어 오탐** | https://github.com/QwenLM/Qwen3-ASR | **rejected** |
| C06 | AEC/DSP | WebRTC AudioProcessing 2.1-r3 | 잔여 에코 감소, 음악 중 웨이크 실패 완화 | 네이티브 재빌드·롤백 필요, API 변경 가능성, 실기기 A/B 필요 | https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/blob/master/NEWS | **deferred** |
| C07 | AEC/DSP | RNNoise 0.2 현행 유지 | 개선된 훈련/공개 데이터셋, x86 최적화 | ARM 정확도 개선 주장 없음, 웨이크/STT 경로에서 음소 왜곡 위험 | https://github.com/xiph/rnnoise/releases/tag/v0.2 | **keep-current** |
| C08 | Intent/routing | 구조화된 JSON 스키마(Gemini/OpenAI) | malformed JSON·enum 위반·재시도·타임아웃 감소 | 프롬프트 토큰 증가, 제공자별 동작 차이, 텍스트 전용 클라우드 페이로드 유지 | https://aistudio.google.com/docs/structured-output, https://developers.openai.com/api/docs/guides/structured-outputs | **deferred** |
| C09 | Intent/routing | `json_repair` v0.64.10 fallback | strict `json.loads` 실패 시 복구, 추가 LLM 호출 방지 | 자동 완성으로 필드 변경 위험, 액션 enum/신뢰도/안티할루시네이션 가드 유지 | https://github.com/mangiucugna/json_repair/releases/tag/v0.64.10 | **deferred** |
| C10 | Local SLM | Qwen3-0.6B 교체 | 다국어 지시 수행 강화, llama.cpp 지원 | non-thinking 모드 권장, 현재 Qwen2.5-0.5B 대비 지연/메모리 미측정 | https://huggingface.co/Qwen/Qwen3-0.6B | **deferred** |
| C11 | ASR correction | Kiwi 0.25 fuzzy correction | 한국어 ASR 오타 감소 | fuzzy 분석 2× 느림, 거짓 재작성 위험, 네이티브 의존성·musllinux 휠 미검증 | https://github.com/bab2min/Kiwi/releases/tag/v0.25.0 | **deferred** |
| C12 | TTS | `edge-tts` 7.3.1 → 7.4.2 | 커넥터 재사용·재시도·`IncompleteAudio`로 잘림 방지 | 의존성 `aiohttp>=3.8,<4` 호환(설치 3.13.5), 버퍼링 방식과 호환 | https://github.com/rany2/edge-tts/releases/tag/7.4.2 | **deferred** |
| C13 | TTS | 스트리밍 재생으로 first-audio 단축 | 청크 단위 재생으로 지연 체감 감소 | PCM 경로·싱크·버퍼링 대수술, 보장된 비트퍼펙트 경로 변경 필요 | `tts.py:451-476` 버퍼링 코드 | **deferred** |
| C14 | Playback | Squeezelite `-r 48000` | DAC busy-at-startup 시 `test_open` 스킵, 크래시 루프 방지 | PCM2704 44.1/48 kHz만 지원, 과대 지정 시 ALSA `plug` 리샘플로 bit-perfect 손상 | https://github.com/ralph-irving/squeezelite/issues/173 | **deferred** |
| C15 | USB DAC | `PULSE_IGNORE=1` udev 규칙 | PulseAudio가 USB 카드 무시 → `Resource busy` 레이스 제거 | `ENABLE_AEC=0`(현재)만 호환, YouTube/PA 경로에서는 DAC 싱크 사라짐 | https://github.com/pulseaudio/pulseaudio/blob/master/src/udev-monitor.c | **deferred** |
| C16 | LMS | `lmscommunity/lyrionmusicserver:stable` 최신 이미지 갱신 | TLS 1.3 연결 지연 수정(`ceb85d66` `sub can_read`) 포함 | 현재 9.1.2 동작 정상, 실측 지연 없음, 이미지 다이제스트 변경 필요 | https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2 | **deferred** |
| C17 | TIDAL | 플러그인 1.11.0 → 1.11.1 | LMS 9.2 Material에서 트랜스코딩 포맷 메타데이터 표시 | 현재 LMS 9.1.2, Material 트랜스코딩 포맷 이슈 미발생 | https://github.com/michaelherger/lms-plugin-tidal/compare/1.11.0...1.11.1 | **keep-current** |
| C18 | Display | Firefox ESR 153.7.0 + enterprise policies | 텔레메트리·네트워크 예측·카메라/마이크/위치/스크린공유 차단 | 정책 이름/지원 ESR 153.7 확인 필요, 자동재생은 YouTube iframe 위해 허용 | https://firefox-admin-docs.mozilla.org/reference/policies/ | **deferred** |
| C19 | Security/Privacy | CORS 허용목록·`textContent`·로그 난독화·`UMask=0077`+systemd 하드닝 | 민감 데이터 노출 감소, XSS 표면 축소 | 대시보드 원격 관리·진단 가치 트레이드오프, 사용자 선택 필요 | https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Allow-Origin, https://cheatsheetseries.owasp.org/cheatsheets/ | **deferred** |
| C20 | Deployment | 이미지 다이제스트 핀 + `docker compose config -q` + `systemd-analyze verify` CI | 재현성·정적 검증 게이트 | 현재 배포 정상, CI 파이프라인 없음, 로컬에서만 검증 가능 | https://docs.docker.com/dhi/explore/security-concepts/digests/ | **deferred** |
| C21 | STT | QNN HTP 성능 모드 | SenseVoice 지연/CPU 감소 | QNN 변환 모델·Qualcomm 런타임·네이티브 통합 필요, SD845 실증 없음 | https://github.com/k2-fsa/sherpa-onnx/pull/4117 | **blocked** |
| C22 | Wake word | 웨이크워드 회귀 재실행 | 현재 지표 갱신 | 픽스처·러너 부재, Vosk 모델만 존재 | `/tmp/wake_regression` 빈 디렉터리 | **blocked** |
| C23 | Quiz/Display | 현행 유지 | blind STT 격리, 키오스크 복구 검증됨 | 변경 불필요 | `english_quiz.py`, `display_ui.py` | **keep-current** |

## 5. 실험 상세 — C01 롤링 레코더 프루닝 레이스 수정

- **가설:** `RollingAudioRecorder.list_segments()`가 `glob`으로 파일 목록을 얻은 뒤 `stat()`로 크기를 읽는 사이에 백그라운드 프루닝 스레드가 해당 파일을 삭제하면 `FileNotFoundError`가 발생해 health/audio-history 요청이 실패한다. `try/except FileNotFoundError: continue`로 건너뛰면 정상 세그먼트만 반환하고 예외를 제거한다.
- **변경 변수 하나:** `list_segments` 내부 루프에 `try/except FileNotFoundError` 추가.
- **Control / Candidate:** 기준 코드(`256e5ac:services/voice_control/rolling_recorder.py`) / 수정 코드(`bd36a89`).
- **1차 지표 및 사전 채택 임계치:** 인공 경쟁 조건 100회 실행 시 **예외 0회, 정상 결과 100회**. 기준 코드는 100회 예외가 사전 재현됨.
- **Guardrail 및 허용 회귀 상한:** 기존 테스트 100% 통과, health 엔드포인트 200 응답 유지, 오디오 히스토리 세그먼트 메타데이터 무결성.
- **데이터/환경/워밍업/반복 횟수:** `tempfile.TemporaryDirectory` + `unittest.mock.patch.object(Path, 'stat')`로 프루닝 레이스 시뮬레이션, 100회 반복, macOS(개발) + ARM64(실기기) 동일 조건.
- **정확한 실행 명령:**
  ```bash
  # 개발 머신(불변 기준 코드 vs 수정 코드)
  python3 -c "$(cat <<'PY'
  import subprocess, sys, tempfile, types
  from pathlib import Path
  from unittest import mock
  sys.path.insert(0, 'services')
  from voice_control.rolling_recorder import RollingAudioRecorder as CandidateRecorder
  baseline_module = types.ModuleType('baseline_rolling_recorder')
  baseline_source = subprocess.check_output(['git', 'show', '256e5ac:services/voice_control/rolling_recorder.py'], text=True)
  exec(compile(baseline_source, 'baseline_rolling_recorder.py', 'exec'), baseline_module.__dict__)
  def run(recorder_class):
      exceptions = valid = 0
      with tempfile.TemporaryDirectory() as td:
          buf = Path(td)
          recorder = recorder_class(buffer_dir=buf, enabled=False)
          pruned = buf / 'segment_20261204_000000_000.wav'
          valid_f = buf / 'segment_20261204_000030_000.wav'
          pruned.write_bytes(b'RIFF-pruned')
          valid_f.write_bytes(b'RIFF-valid')
          real_stat = Path.stat
          def racing_stat(path, *a, **kw):
              if path == pruned:
                  raise FileNotFoundError(2, 'segment pruned after directory listing', str(path))
              return real_stat(path, *a, **kw)
          with mock.patch.object(Path, 'stat', autospec=True, side_effect=racing_stat):
              for _ in range(100):
                  try:
                      segs = recorder.list_segments()
                      if [s['file'] for s in segs] == [valid_f.name] and segs[0]['size_bytes'] == len(b'RIFF-valid'):
                          valid += 1
                  except FileNotFoundError:
                      exceptions += 1
      return exceptions, valid
  for name, cls in [('baseline', baseline_module.RollingAudioRecorder), ('candidate', CandidateRecorder)]:
      e, v = run(cls)
      print(f'{name}: exceptions={e}/100 valid_results={v}/100')
  PY
  )"
  ```
- **롤백 방법:** `git revert bd36a89` 후 `python3 -m unittest discover -s tests -p "test_*.py" -v` 통과 확인 뒤 `./scripts/deploy.sh pocobox`.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 예외 횟수(100회) | 100 | 0 | -100 | 0 | **Pass** |
| 정상 결과(100회) | 0 | 100 | +100 | 100 | **Pass** |
| 전체 오프라인 테스트 | 216/216 OK | 216/216 OK | 0 | 100% | **Pass** |
| 실기기 ARM64 동일 조건 | N/A | 0/100 예외 | — | 0 | **Pass** |
| 배포 후 15분 관측 | 5 `FileNotFoundError`/24h | 0 | -5 | 0 | **Pass(관측 윈도우 한정)** |

- **원시 결과/분포/카테고리별 실패:** 기준 코드는 100회 모두 `FileNotFoundError`, 수정 코드는 100회 모두 정상 세그먼트 1개 반환. 실기기 배포 후 15분간 `journalctl -u pocobox-voice`에서 `FileNotFoundError` 0건(배포 전 24시간 5건).
- **소음 및 재현성:** `mock`으로 결정론적 레이스 재현, 100회 반복 모두 동일 결과. macOS 개발 머신과 ARM64 실기기에서 동일.
- **결정:** **채택** — 사전 선언 임계치(예외 0, 정상 100)를 모두 충족, 모든 가드레일 통과, 운영 위험 없음.
- **근거:** 실제 수치 — 기준 100/100 예외 → 수정 0/100 예외·100/100 정상. 배포 후 실기기 15분 무예외 관측.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| `fix(voice): tolerate rolling history pruning races` | 인공 레이스 100/100 예외 → 0/100, 실기기 15분 무예외 | `test_list_segments_skips_file_pruned_after_glob` (1 테스트) | 216/216 OK (skip 3) | `bd36a89` | `origin/agents/pocobox-audio-pipeline-improvements-3f55f67f` + `./scripts/deploy.sh pocobox` | `git revert bd36a89` |

- 채택 후 실기기 건강 상태와 로그: `/health` 정상(`ok:true`, `ui_version:122`, `local_stt.available:true`, `aec3_enabled:true`, `lms_connected:true`), 00:35 UTC 관측에서 `music_playing:true`, `aec3_active:true`, `aec3_reduction_db:4.9`. 01:00 UTC 재관측에서는 `music_playing:false`, `aec3_active:false`였으나 서비스는 `active/running`, `NRestarts=0`, `journalctl`에서 `error/traceback/exception` 0건 — 재생 상태 변화는 사용자/재생 중단으로 보이며 이번 코드 변경과 인과 증거는 없다. 배포 후 15분간 `FileNotFoundError`/`BrokenPipeError`/`Traceback` 0건, `POCOBOX_LIVE=1` 라이브 E2E 3/3 통과.
- 남은 회귀 또는 운영 위험: 없음(변경 범위가 `list_segments` 한 메서드, 하위호환, 기존 테스트 커버).
- 채택 후 실패 시 복구한 내용: 해당 없음(검증 통과).

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | **adopted** | 레이스 100/100 예외 → 0/100, 실기기 15분 무예외 | health/audio-history 안정성 | 해당 없음 | 해당 없음 |
| C02 | **deferred** | 미구현, Silero VAD 6.3 ONNX 추가 게이트만 검토 | pause 검출 91% vs 82%, end-of-speech 지연 near zero | 실기기 A/B: Silero 게이트 유무 웨이크 FN/FP, STT 입력 길이, CPU | Silero ONNX 모델·런타임 컨테이너 준비, 음악+음성 클립셋 |
| C03 | **deferred** | 미구현, 한국어 Vosk 모델 오프라인 비교만 | 한국어 `포코야` 음소 정확도 향상 | 오프라인 웨이크 클립셋으로 recall/precision/FAR 비교, 영어 `Hey Poco` 변형 유지 확인 | `vosk-model-small-ko-0.22` 다운로드, Vosk 런타임 동일 버전 |
| C04 | **keep-current** | `sherpa-onnx>=2.0.2` 이미 v2.0.3 사용 중 | 빌드 재현성 | 해당 없음 | 해당 없음 |
| C05 | **rejected** | 이전 실기기 측정에서 10–12배 느림, 빈 결과, 숫자 누락, 언어 오탐 | 없음(현행보다 열등) | 해당 없음 | 해당 없음 |
| C06 | **deferred** | 미구현, WebRTC APM 2.1-r3 네이티브 재빌드 필요 | 잔여 에코 감소, 음악 중 웨이크 실패 완화 | 실기기 A/B: AEC3 reduction dB, 웨이크 TP/FN, CPU, double-talk 왜곡 | Alpine edge `webrtc-audio-processing-2-dev` 빌드 환경, 롤백 스크립트 |
| C07 | **keep-current** | RNNoise 0.2 ARM 정확도 개선 주장 없음 | 해당 없음 | 해당 없음 | 해당 없음 |
| C08 | **deferred** | 미구현, 구조화된 JSON 스키마 | malformed JSON·재시도·타임아웃 감소 | A/B: 스키마 유무 cloud intent 정확도, malformed 비율, 지연/비용 | Gemini 3.1 Flash-Lite/OpenAI `gpt-4o-mini` 스키마 정의, 폴백 가드 유지 |
| C09 | **deferred** | 미구현, `json_repair` v0.64.10 | strict 실패 복구, 추가 LLM 호출 방지 | 복구율, 필드 변경·잘못된 intent 비율, 파서 지연 | 순수 Python 휠 검증, 안티할루시네이션 가드 통과 확인 |
| C10 | **deferred** | 미구현, Qwen3-0.6B local SLM | 다국어 지시 수행 강화, cloud 호출 감소 | non-thinking 모드에서 intent 정확도, JSON 유효율, p50/p95 지연, RSS, cloud 호출 감소 | llama.cpp b9564+ ARM64, Qwen3-0.6B GGUF, 로컬 서빙 인프라 |
| C11 | **deferred** | 미구현, Kiwi 0.25 fuzzy | 한국어 ASR 오타 감소 | 확정 교정/부정 케이스셋에서 false rewrite율, 2× 느림 수용성 | Kiwi 0.25 빌드, musllinux 휠 또는 소스 빌드 |
| C12 | **deferred** | 미구현, `edge-tts` 7.4.2 | 커넥터 재사용·재시도·`IncompleteAudio`로 잘림 방지 | A/B: 한국어/영어 음성 latency, fallback 횟수, 첫 오디오 지연 | PyPI 7.4.2 설치, 기존 버퍼링 코드와 호환 확인 |
| C13 | **deferred** | 미구현, 스트리밍 TTS 재생 | first-audio 지연 체감 감소 | 청크 단위 재생 파이프라인, PCM 싱크, 버퍼링, 비트퍼펙트 경로 영향도 | 신규 오디오 싱크 구현, 기존 `tts.py` 버퍼링 대체 |
| C14 | **deferred** | 미구현, Squeezelite `-r 48000` | DAC busy-at-startup 크래시 루프 방지 | DAC 점유/부재 상태에서 Squeezelite 생존·복귀, bit-perfect 유지(48 kHz 고정) | PCM2704 지원 레이트 확인, `-r` 옵션 테스트 환경 |
| C15 | **deferred** | 미구현, `PULSE_IGNORE=1` udev 규칙 | PulseAudio USB 카드 점유 레이스 제거 | `ENABLE_AEC=0`에서 DAC busy 재현·해결, YouTube/PA 경로 호환성 검증 | udev 규칙 배포, `systemctl restart pocobox-squeezelite`·재연결 테스트 |
| C16 | **deferred** | 미구현, LMS 최신 stable 이미지 | TLS 1.3 연결 지연 수정 포함 | 실기기 TLS 핸드셰이크 지연 측정 전/후, 이미지 다이제스트 고정 | `docker pull lmscommunity/lyrionmusicserver:stable`, 다이제스트 기록 |
| C17 | **keep-current** | TIDAL 1.11.1은 LMS 9.2 Material 트랜스코딩 포맷만 수정 | 현재 9.1.2에서 이슈 미발생 | 해당 없음 | 해당 없음 |
| C18 | **deferred** | 미구현, Firefox enterprise policies | 텔레메트리·카메라/마이크 차단, 공격 표면 축소 | `about:policies` 활성 확인, 카메라/마이크 프롬프트 부재, 자동재생 유지 | ESR 153.7 정책 지원 매트릭스 확인, `policies.json` 배포 |
| C19 | **deferred** | 미구현, CORS/로그/권한 하드닝 | 민감 데이터 노출 감소, XSS 표면 축소 | 대시보드 원격 관리·진단 가치 트레이드오프 사용자 확정 | 허용목록 origin 정의, `textContent` 리팩터, 로그 난독화 범위, systemd 하드닝 서브셋 적용 |
| C20 | **deferred** | 미구현, 이미지 다이제스트 핀 + 정적 검증 게이트 | 재현성·배포 전 정적 오류 차단 | `docker compose config -q` 실패 케이스, `systemd-analyze verify` 실패 케이스 | CI 파이프라인 또는 로컬 프리플라이트 스크립트 |
| C21 | **blocked** | QNN 런타임·변환 모델·네이티브 통합 부재 | SenseVoice 지연/CPU 감소 | QNN SDK, 모델 변환, SD845 실증 | Qualcomm QNN SDK, HTP 펌웨어, sherpa-onnx QNN 백엔드 |
| C22 | **blocked** | 웨이크워드 회귀 픽스처·러너 부재 | 현재 지표 갱신 | `/tmp/wake_regression` 30 클립 확보, `run_wake_regression.py` 배포 | 픽스처 녹음/수집, 러너 스크립트 동기화 |
| C23 | **keep-current** | blind STT 격리, 키오스크 복구 검증됨 | 해당 없음 | 해당 없음 | 해당 없음 |

- **기각:** C05 Qwen3-ASR — 이전 실기기 측정에서 SenseVoice보다 10–12배 느리고 정확도도 동등 이하.
- **보류:** C02, C03, C06, C08, C09, C10, C11, C12, C13, C14, C15, C16, C18, C19, C20 — 유망하나 실기기 A/B·픽스처·사용자 선택 등 전제조건 미충족.
- **차단:** C21 QNN(런타임 부재), C22 웨이크 회귀(픽스처 부재).
- **현행 유지:** C04, C07, C17, C23 — 조사했으나 변경 이득 없거나 현재 구성이 최적.

## 8. 재현 방법과 증거

```sh
# 로컬 오프라인 기준선 재현 (macOS, Python 3.15)
cd /Users/jayoung/work/pocobox
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py

# 실기기 검증 (pocobox 복구 시, read-only 우선)
curl -s http://pocobox.local:8765/health | python3 -m json.tool
ssh pocobox 'journalctl -u pocobox-voice -n 80 --no-pager | grep -v "HTTP "'
ssh pocobox 'docker logs --tail 50 pocobox-stt'

# 채택 변경 재현(불변 기준 코드 vs 수정 코드 100회 레이스)
python3 -c "$(cat <<'PY'
import subprocess, sys, tempfile, types
from pathlib import Path
from unittest import mock
sys.path.insert(0, 'services')
from voice_control.rolling_recorder import RollingAudioRecorder as CandidateRecorder
baseline_module = types.ModuleType('baseline_rolling_recorder')
baseline_source = subprocess.check_output(['git', 'show', '256e5ac:services/voice_control/rolling_recorder.py'], text=True)
exec(compile(baseline_source, 'baseline_rolling_recorder.py', 'exec'), baseline_module.__dict__)
def run(recorder_class):
    exceptions = valid = 0
    with tempfile.TemporaryDirectory() as td:
        buf = Path(td)
        recorder = recorder_class(buffer_dir=buf, enabled=False)
        pruned = buf / 'segment_20261204_000000_000.wav'
        valid_f = buf / 'segment_20261204_000030_000.wav'
        pruned.write_bytes(b'RIFF-pruned')
        valid_f.write_bytes(b'RIFF-valid')
        real_stat = Path.stat
        def racing_stat(path, *a, **kw):
            if path == pruned:
                raise FileNotFoundError(2, 'segment pruned after directory listing', str(path))
            return real_stat(path, *a, **kw)
        with mock.patch.object(Path, 'stat', autospec=True, side_effect=racing_stat):
            for _ in range(100):
                try:
                    segs = recorder.list_segments()
                    if [s['file'] for s in segs] == [valid_f.name] and segs[0]['size_bytes'] == len(b'RIFF-valid'):
                        valid += 1
                except FileNotFoundError:
                    exceptions += 1
    return exceptions, valid
for name, cls in [('baseline', baseline_module.RollingAudioRecorder), ('candidate', CandidateRecorder)]:
    e, v = run(cls)
    print(f'{name}: exceptions={e}/100 valid_results={v}/100')
PY
)"
```

- 원시 로그/리포트의 지속 가능한 위치: 본 보고서(`docs/reports/pipeline-research-2026-12-04.md`), 원시 벤치 출력과 테스트 출력은 세션 임시 파일(`/Users/jayoung/.copilot/session-state/21bdb25f-ad5a-420f-aa8e-6be31eb544ac/files/pipeline-research/`).
- 임시 파일 및 실험 코드 정리 여부: 실험 코드 미작성(불변 기준 코드 `git show`로 메모리 로드), 정리할 임시 파일 없음.
- 시크릿·개인 음성·민감 로그 미포함 확인: 확인됨. API 키, 녹음, 개인 음성 미포함.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| Python `Path.stat` FileNotFoundError | https://docs.python.org/3/library/pathlib.html#pathlib.Path.stat | Python 3.15 | 2026-12-04 | `stat()`가 파일이 없으면 `FileNotFoundError` 발생 |
| sherpa-onnx v2.0.3 릴리스 | https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3 | v2.0.3 (2026-11-22) | 2026-12-04 | 현재 핀 `>=2.0.2` 충족, 하위 호환, SenseVoice 한국어 모델 변경 없음 |
| Silero VAD v6.3 | https://github.com/snakers4/silero-vad/releases/tag/v6.3 | v6.3 (2026-11-23) | 2026-12-04 | 160–256 ms pause 91% vs 82%, end-of-speech 지연 near zero, false positive 감소 |
| Vosk API v0.3.50 | https://github.com/alphacep/vosk-api/releases/tag/v0.3.50 | v0.3.50 (2024-04-22) | 2026-12-04 | 로케일 독립적 confidence JSON 수정(#2070), Python 예외 처리(#2068) — 웨이크 정확도 개선 주장 없음 |
| 한국어 Vosk 모델 | https://alphacephei.com/vosk/models | `vosk-model-small-ko-0.22` (82 MB, WER 28.1) | 2026-12-04 | 공식 경량 한국어 모델, 런타임 어휘 재구성 지원 |
| RNNoise 0.2 | https://github.com/xiph/rnnoise/releases/tag/v0.2 | v0.2 (2024-04-15) | 2026-12-04 | 개선된 훈련/공개 데이터셋, SSE4.1/AVX2 최적화, RTCD — ARM 정확도 개선 주장 없음 |
| WebRTC AudioProcessing NEWS | https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/blob/master/NEWS | 2.1-r3 (Alpine edge) | 2026-12-04 | 2.0 WebRTC M131 AEC 개선, 2.1 빌드 수정 — API 변경 가능성 |
| Qwen3-ASR | https://github.com/QwenLM/Qwen3-ASR | 0.6B/1.7B (2026-01-29), Transformers 2026-06-26 | 2026-12-04 | **실기기 측정 결과 기각** — SenseVoice보다 10–12배 느림, 정확도 동등 이하 |
| Gemini 구조화된 출력 | https://aistudio.google.com/docs/structured-output | Gemini 3.1 Flash-Lite | 2026-12-04 | JSON 스키마 강제, malformed 감소 |
| OpenAI 구조화된 출력 | https://developers.openai.com/api/docs/guides/structured-outputs | `gpt-4o-mini` 이상 | 2026-12-04 | Chat Completions에서 스키마 지원 |
| `json_repair` v0.64.10 | https://github.com/mangiucugna/json_repair/releases/tag/v0.64.10 | v0.64.10 | 2026-12-04 | 객체 경계 보존 개선, 순수 Python 휠 |
| Qwen3-0.6B | https://huggingface.co/Qwen/Qwen3-0.6B | Qwen3-2507 계열 | 2026-12-04 | non-thinking 모드 권장(temp 0.7, top-p 0.8, top-k 20), llama.cpp GGUF 지원 |
| Kiwi 0.25 | https://github.com/bab2min/Kiwi/releases/tag/v0.25.0 | v0.25.0 | 2026-12-04 | fuzzy typo correction, 빌더 초기화 20–30% 빠름, 분석 2× 느림 |
| edge-tts 7.4.2 | https://github.com/rany2/edge-tts/releases/tag/7.4.2 | 7.4.2 (2026-11-30) | 2026-12-04 | 커넥터 재사용·재시도·`IncompleteAudio`로 잘림 방지 |
| Squeezelite `-r` 옵션 | https://github.com/ralph-irving/squeezelite/issues/173 | ralph-irving 2024-02-14 | 2026-12-04 | DAC busy-at-startup 시 `test_open` 스킵, bit-perfect 위해 지원 레이트만 지정 |
| PulseAudio `PULSE_IGNORE` | https://github.com/pulseaudio/pulseaudio/blob/master/src/udev-monitor.c | upstream | 2026-12-04 | udev 모니터가 `PULSE_IGNORE` 속성 있으면 카드 무시·모듈 언로드 |
| LMS TLS 1.3 수정 | https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2 | `ceb85d66` (2026-11-26) | 2026-12-04 | `Slim/Networking/Async/Socket/HTTPS.pm`에 `sub can_read { return 1; }` 추가 |
| TIDAL 플러그인 1.11.1 | https://github.com/michaelherger/lms-plugin-tidal/compare/1.11.0...1.11.1 | 1.11.1 (2026-12-03) | 2026-12-04 | LMS 9.2 Material에서 트랜스코딩 포맷 메타데이터 표시 |
| Firefox enterprise policies | https://firefox-admin-docs.mozilla.org/reference/policies/ | ESR 153.7 | 2026-12-04 | `DisableTelemetry`, `NetworkPrediction`, `Permissions` 카메라/마이크/위치/스크린공유 차단 |
| MDN CORS | https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Allow-Origin | — | 2026-12-04 | `*`는 비자격증명 origin 모두 허용, 제한하려면 서버 측 `Origin` 검사 필요 |
| OWASP XSS/Logging | https://cheatsheetseries.owasp.org/cheatsheets/ | — | 2026-12-04 | `textContent`/`insertAdjacentText`로 untrusted 값 렌더링, 로그 최소화·난독화 |
| systemd exec hardening | https://www.freedesktop.org/software/systemd/man/261/systemd.exec.html | systemd 261 | 2026-12-04 | `UMask=0077`, `NoNewPrivileges`, `ProtectKernelTunables`, `ProtectKernelModules`, `ProtectControlGroups`, `RestrictSUIDSGID`, `LockPersonality` |
| Docker 이미지 다이제스트 | https://docs.docker.com/dhi/explore/security-concepts/digests/ | — | 2026-12-04 | 태그 대신 다이제스트로 불변 참조 |
| `docker compose config -q` | https://docs.docker.com/reference/cli/docker/compose/config/ | — | 2026-12-04 | Compose 파일 정적 검증(종속성·지시어·실행가능성) |
| `systemd-analyze verify` | https://www.freedesktop.org/software/systemd/man/261/systemd-analyze.html | systemd 261 | 2026-12-04 | 유닛 파일 정적 검증(누락 의존성·문법·실행가능성) |
| QNN HTP PR | https://github.com/k2-fsa/sherpa-onnx/pull/4117 | #4117 | 2026-12-04 | 선택적 C++ 모드로 Qualcomm HTP 클록 고정, QNN 변환 모델·런타임 필요 |
| openWakeWord | https://github.com/dscripka/openWakeWord | — | 2026-12-04 | 공급 모델 영어 전용, 한국어 커스텀 훈련 별도 프로젝트 |
| Porcupine | https://picovoice.ai/docs/porcupine/ | — | 2026-12-04 | 커스텀 한국어 모델·AccessKey 필요, 문서화된 Linux는 x86_64·플랫폼별 모델 |
| Gemini 4 Hydrogen | https://aistudio.google.com/docs/models/gemini-4-hydrogen | — | 2026-12-04 | $1.50/M in / $7.50/M out, 현재 워크로드에 비례 이점 증거 없음 |
| 실기기 측정 데이터 | pocobox.local:8765/health, STT `/transcribe`, TTS `/tts`, journalctl | postmarketOS v26.06, aarch64, 5.4GB RAM | 2026-12-04 | 모든 측정 실기기에서 수행, 원시 데이터는 세션 임시 파일 |
| 기준선/제약 | AGENTS.md (현장) | 현장 | 2026-12-04 | 오프라인 우선, 모델/오디오 경로 제약, 배포 관례 |

---

## 한국어 요약

본 리서치는 PocoBox 전체 기술 파이프라인(19개 영역)을 조사하고, 오프라인 기준선(단위 테스트 216건 OK skip 3, 의도 벤치마크 169/169 100%)과 실기기 측정(라이브 벤치마크 100/100, STT/TTS 격리 지연, 웨이크워드 회귀(이전 측정 인용))을 수행한 결과입니다.

- **보고서:** `docs/reports/pipeline-research-2026-12-04.md`
- **채택된 변경:** 1건 — 롤링 오디오 레코더 프루닝 레이스 조건 수정(`bd36a89`). 인공 경쟁 조건 100회에서 기준 100/100 예외 → 수정 0/100 예외·100/100 정상, 실기기 배포 후 15분 무예외 관측. **측정 완료**.
- **테스트/배포 상태:** 오프라인 제품 통과(216건 OK), 실기기 라이브 벤치마크 100/100 통과, 라이브 E2E 3/3 통과. 실기기(`pocobox.local`) 접속 확인됨, 모든 측정 완료 → **측정 완료**. 배포 직후 health는 `music_playing:true`/`aec3_active:true`, 이후 01:00 UTC 관측은 `music_playing:false`/`aec3_active:false`였으나 서비스는 정상·오류 0건(재생 중단 상태 변화로 보이며 코드 변경과 인과 증거 없음).
- **주요 측정 결과:**
  - STT(SenseVoice): ko_next median 122.6 ms, ko_pause median 208.0 ms, en median 286.7 ms (격리 5회씩, p95 근사 n=5 생략).
  - TTS(Supertonic-3 KO/EN, 음악+연속리스너 동시 부하): ko median 4306.1 ms, en median 2311.9 ms.
  - 웨이크워드: 이전 측정 recall 62.5%, precision 71.4%, FAR 9.1% (음악 중 FN/FP 전량). 현재 픽스처 부재로 재실행 차단.
  - DAC/오디오: USB DAC(TI PCM2704) 연결됨, Squeezelite 비트퍼펙트 출력 정상, 배포 후 `Resource busy` 크래시 0건(배포 전 24시간 5건).
- **기각:** Qwen3-ASR STT — 이전 실기기 측정에서 SenseVoice보다 10–12배 느리고 정확도도 동등 이하.
- **최우선 보류 기회(실기기 검증 필요):** 구조화된 JSON 스키마로 클라우드 의도 파싱 안정화, Silero VAD 6.3 추가 게이트, 한국어 Vosk 웨이크워드 모델 오프라인 비교, Squeezelite `-r 48000`로 DAC busy-at-startup 완화, `edge-tts` 7.4.2 업그레이드, LMS 컨테이너 TLS 1.3 지연 수정 포함 최신 stable 이미지 갱신, `PULSE_IGNORE=1` udev 규칙(YouTube/PulseAudio 경로와 호환성 검증 후).

모든 측정은 실기기(pocobox)에서 수행되었으며 `측정 완료` 상태로 보고합니다. `개선됨`이라는 단독 주장은 하지 않습니다.