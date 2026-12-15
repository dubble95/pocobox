# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-15 (2차)

## 1. 요약

- **범위:** 전체 파이프라인 중 이번 실행은 사용자가 강조한 **호출부호 반응속도, 문맥 이해(후속 명령), 곡 매칭(OST/사운드트랙)**을 실험 가능한 후보로 좁혀 paired 측정했다. `AGENTS.md` 제약(SenseVoice 2024-07-17 고정, Docker host networking, direct ALSA/USB DAC, dynamic `wake_cmd_floor`, blind quiz STT, 시크릿 비노출)은 변경하지 않았다.
- **기준:** `33e485f` (`main`, `origin/main` 동기화), 작업 트리 clean. 실험 후 채택 커밋 `2941447`.
- **환경:** 로컬 macOS / Python 3.15.3. 실기기 postmarketOS v26.06 (Alpine 3.24.4), kernel `7.1.0-rc1-sdm845`, aarch64, Python 3.14.11, UI 258(배포 후 259), sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17 `lang=ko` `cpuset=4-7`, Vosk `vosk-model-small-en-us-0.15`, llama-server `qwen2.5-0.5b-instruct-q4_k_m` (b9564), LMS `stable`, native Squeezelite 2.0.0-1612, provider `gemini` (`gemini-3.1-flash-lite`).
- **검증 범위:** 오프라인 전체 테스트·의도 benchmark, 실기기 read-only wake clip replay, 실기기 paired TIDAL dry-run, Gemini synthetic paired 호출(개인 음성/로그 미전송), 배포 후 health/ready·live E2E 3/3·live dry-run 100/100.
- **결과:** 채택 2건, 기각 1건, 보류 2건, 현행 유지 다수.
- **핵심 결론:**
  1. **문맥 후속 명령:** `context.py`의 날씨·곡 재시작·"이 가수 다른 노래"·"조금만 더" 후속 해석을 확장해 사전 등록 20건에서 **11/20 → 20/20**, 파싱 p50 0.118ms를 달성했다. **측정 완료**.
  2. **곡 매칭:** 별칭 부분 문자열 오치환("겨울왕국"→"Winter 왕국", "알라딘"→"DEAN 알라")을 토큰 경계 매칭으로 제거하고 "오에스티"→"OST" 정규화·한국어 OST 별칭 14개를 추가해 실기기 paired dry-run 13개 질의에서 **정상 매칭 0/13 → 13/13**을 확인했다. **측정 완료·실기기 검증 완료**.
  3. **호출부호 반응속도:** `confirm_chunks=1`은 replay 중앙값 지연 이득이 없고(1800ms 동일) FP가 14→19로 증가해 기각했다. 녹음 클립은 트리거 직전 2초 버퍼만 담겨 격리 replay recall이 낮아(quiet TP 0/4) confirm/gate 튜닝은 V26으로 보류한다. **측정 완료(기각)·실기기 검증 필요**.
  4. **LLM:** `gemini-3.5-flash-lite`는 접근 가능하고 성공 시 p50이 5622→1671ms로 빨랐으나 정확도는 7/10 동일했고 HTTP 503 오류가 6/22 vs 1/22로 더 잦아 현행 `gemini-3.1-flash-lite`를 유지하고 D16으로 보류했다. **측정 완료·미채택**.
  5. 배포 후 UI 259, `/health` ok, `/ready` 200, live E2E 3/3, live dry-run 100/100, 주요 서비스 active, failed unit 0, 최근 ERROR 0건이다. **측정 완료**.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다. 실행하지 않았거나 표본이 부족한 항목은 개선으로 집계하지 않았다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1, postmarketOS v26.06, Alpine 3.24.4, kernel 7.1.0-rc1-sdm845 | 없음(서비스 정상) | OS/커널 변경은 범위 밖 | keep-current | 검증 가능한 후보 없음 |
| Network/always-on | systemd, mDNS, nftables | `/health`·`/ready` 정상, failed unit 0 | 변경 없음 | keep-current | 현행 유지 |
| LMS/catalog | Docker `stable`, LMS 9.1.2, TIDAL 1.11.1 | TIDAL dry-run 13회 정상 | LMS latest/stable tags 확인(2026-12-15) | keep-current | 사용자 stable-only 정책 |
| Playback/Squeezelite | native ARM64 2.0.0-1612, direct ALSA, VISEXPORT | 변경 없음 | 신규 안정 release 없음 | keep-current | 오디오 경로 변경 없음 |
| USB DAC automation | udev/systemd watcher, ALSA card 0 | active | 후보 없음 | keep-current | 핫플러그 경로 변경 없음 |
| Mic/speaker routing | PulseAudio 17, 내장 마이크/스피커 격리 | active | PipeWire 전환은 대규모 | keep-current | 경로 격리 검증됨 |
| AEC/DSP | WebRTC AEC3 + bandpass + RNNoise | AEC3 active | 이전 A15 sweep 기각(150ms 유지) | keep-current | 재실험 불필요 |
| VAD/recording | dynamic `wake_cmd_floor`, 0.7초 후행 무음 | 이전 V24/V25 기각 | Silero/TEN/RNNoise shadow | keep-current | paired 결과 개선 없음·CPU 증가 |
| Wake word | Vosk 0.3.50 grammar + local verifier | 24h `wake_triggered` 12, `wake_command_empty` 10; 12/15 quiet TV 오탐 4건 | Vosk 0.3.50 최신, openWakeWord v0.6.0(한국어 미지원), `confirm_chunks=1` paired replay | **rejected C03 + deferred V26** | 지연 이득 없음·FP 증가, replay 표본 한계 |
| Local STT | SenseVoice INT8 2024-07-17, sherpa-onnx 2.0.4 | 변경 없음 | sherpa-onnx 최신 안정 2.0.4 | keep-current | AGENTS 고정·신규 안정 릴리스 없음 |
| ASR correction/context | adaptive learner + Jamo/alias/context | 문맥 후속 9/20 실패 확인 | 후속 패턴 확장(`context.py`) | **adopted C01** | 11/20→20/20, 파싱 p50 0.118ms |
| Intent/routing | rule fast-path + local SLM + text-only cloud | OST 질의 TIDAL 매칭 실패·오치환 | 토큰 경계 별칭 + OST 별칭(`aliases.py`) | **adopted C02** | 실기기 13/13 정상 매칭 |
| Cloud LLM | Gemini 3.1 Flash-Lite (`GEMINI_MODEL`) | 문맥 후속 2건 오분류(`play_mix`, `next`), 503 간헐 | Gemini 3.5 Flash-Lite paired synthetic 3라운드 | **deferred D16** | 정확도 동일·503 6/22 vs 1/22 |
| Execution/verification | LMS/TIDAL/YouTube executor | dry-run 100/100 | 변경 없음 | keep-current | 회귀 없음 |
| TTS/feedback | Supertonic + edge-tts fallback | 변경 없음 | 신규 후보 없음 | keep-current | 현행 유지 |
| Quiz | bilingual listening quiz, blind STT | 변경 없음 | 후보 없음 | keep-current | blind 격리 유지 |
| Display/dashboard | kiosk UI 259, SSE, dashboard | 변경 없음 | 후보 없음 | keep-current | 배포 후 정상 |
| Telemetry/diagnostics | voice journal, telemetry JSONL | wake 오탐 4건(quiet ambient), `music_match_failed` 6건 | 오탐/매칭 실패 분석에 활용 | keep-current | 수정 없음 |
| Testing/deployment | unittest 329 OK(skip 3), live E2E 3/3, dry-run 100/100 | 신규 회귀 5건 | - | adopted | 전체 통과·배포 완료 |
| Security/privacy/supply chain | 로컬 우선, 텍스트 전용 cloud, synthetic만 전송 | 키/개인 음성 미전송 | - | keep-current | 내부망 전용·시크릿 비노출 확인 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | ---: | --- |
| `python3 -m unittest discover -s tests -p "test_*.py"` (`.venv/bin/python`) | 로컬 macOS (Python 3.15.3) | 324 tests | OK (skip 3) | 실패 없음 |
| `python3 tests/run_voice_benchmark.py` | 로컬 macOS | 180 commands | 180/180 (100.0%) | 실패 없음 |
| `run_wake_regression.py --dir /srv/pocobox/logs/wake_clips` | 실기기 | 42 tp / 112 neg(108 fp + 4 rejected) | TP 14/42, FP 14/112, p50 1800ms | replay 한계: 격리 클립 recall 낮음 |
| 24h voice telemetry 집계 | 실기기 | `voice_telemetry.jsonl` | `wake_triggered` 12, `wake_command_ok` 6, `wake_command_empty` 10, `wake_timeout_false_alarm` 2, `music_match_failed` 6, `command_result` 70 | 12/15 20:05–20:38 quiet TV 오탐 4건 |
| 문맥 후속 20건 baseline | 로컬(HEAD `33e485f` archive) | 20 cases | 11/20, p50 0.25ms | 실패 9건 |
| OST 질의 13건 baseline | 실기기 paired dry-run | 13 queries | 정상 매칭 0/13 (ok=True 2건은 오매칭) | `Winter 왕국`, `DEAN 알라` |
| Gemini synthetic paired | 실기기 → Google API | 10 cases × 2 models | 3.1: 7/10, p50 5622ms, 오류 1 | 3.5: 7/10, p50 1671ms, 오류 1 |
| Gemini 추가 2라운드 | 실기기 → Google API | 6 cases × 2 models × 2 rounds | 3.1: 10/12, 오류 0; 3.5: 6/12, 오류 5 | 3.5 503 빈발 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 324 OK, 의도 180/180).
- 재현 여부: 별칭 토큰 경계 매칭 초안에서 기존 benchmark 2건(`콜드 플레이느 옐로우`, `에드 시런느 셰이프 오브 유`)이 회귀해, 3자 이상 별칭에 한해 단일 한글 접미사 ASR 잡음 허용으로 복구 후 180/180 확인.
- 이번 작업에서 변경하지 않은 문제: quiet TV 오탐(호출부호), wake 클립 replay 표본 한계, Gemini 503 간헐 오류.
- 측정을 제한한 누락 데이터/장비/권한: wake 클립은 트리거 직전 2초 링 버퍼만 저장되어 연속 스트림 조건을 재현하지 못함. TIDAL 검색은 실기기 dry-run으로만 측정(실제 재생/음향 품질 미측정).

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | 문맥 이해 | `context.py` 후속 패턴 확장 | 날씨/재시작/아티스트/볼륨 후속 해석 정확도 향상 | 표준 라이브러리만, 파싱 <1ms | 저장소 코드·실기기 telemetry | **선정·채택** |
| C02 | 곡 매칭 | `aliases.py` 토큰 경계 + OST 별칭 | OST/영화 질의 TIDAL 매칭 성공·오치환 제거 | 순수 Python, TIDAL 질의만 변경 | 실기기 dry-run·telemetry `music_match_failed` | **선정·채택** |
| C03 | 호출부호 반응속도 | `confirm_chunks=1` | 트리거 지연 -100ms 기대 | 오탐 증가 위험 | 실기기 wake clip replay | 선정·기각 |
| C04 | 호출부호 반응속도/오탐 | `quiet_confirm_chunks=3` 등 gate 튜닝 | quiet TV 오탐 감소 | 클립 표본·replay 한계 | 실기기 wake clip replay | 보류 V26 |
| C05 | 문맥 이해(LLM) | `gemini-3.5-flash-lite` | 클라우드 fallback 정확도·지연 개선 | 503 오류율·비용·환경변수 변경 | Google Gemini API models(2026-12-15) | 선정·보류 D16 |
| C06 | 호출부호 반응속도 | chime을 duck보다 먼저 시작 | 응답 체감 지연 감소 | LMS resolve+status p50 28ms로 이득 작음 | 실기기 LMS RPC 실측 | 미채택(keep-current) |
| C07 | Wake 엔진 | Vosk 0.3.50 / openWakeWord v0.6.0 | 최신 엔진 이점 | Vosk 최신 동일, openWakeWord 한국어 미지원 | Vosk releases, openWakeWord GitHub(2026-12-15) | keep-current |
| C08 | Local STT | sherpa-onnx 2.0.4 | 최신 안정판 | 2.0.5 미출시·SenseVoice 고정 | PyPI sherpa-onnx(2026-12-15) | keep-current |
| C09 | Local SLM | llama.cpp b13331 | 최신 빌드 | 실기기 b9564 안정 동작, 교체 근거 없음 | llama.cpp releases(2026-12-15) | keep-current |

## 5. 실험 상세

### C01 — 문맥 후속 명령 해석 확장

- **가설:** 최근 재생/날씨/볼륨 대화 직후의 자연스러운 후속 표현이 규칙·문맥 계층에서 먼저 해석되면 클라우드 호출 없이 정확도가 오른다.
- **변경 변수 하나:** `ConversationContext.resolve_contextual_followup`의 후속 패턴/해석 규칙.
- **Control / Candidate:** HEAD `33e485f` vs 작업 트리(후속 패턴 확장).
- **1차 지표 및 사전 채택 임계치:** 사전 등록 20건(재생 6, 날씨 10, 볼륨 4) 정확 해석률 +20%p 이상, 파싱 p50 ≤5ms.
- **Guardrail:** 기존 오프라인 테스트 전부 통과, 의도 benchmark 180/180 유지.
- **데이터/환경/반복:** 합성 후속 문장 20건, 로컬 Python 3.15.3, HEAD archive와 작업 트리 동일 스크립트 1회(결정적 파서).
- **실행 명령:** 리포트 8절 스크립트 참조.
- **롤백:** `git revert 2941447` 또는 `context.py` 이전 커밋 복원.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 후속 20건 정확도 | 11/20 (55%) | **20/20 (100%)** | **+45%p** | ≥+20%p | 충족 |
| 파싱 p50 | 0.25ms | 0.118ms | -0.13ms | ≤5ms | 충족 |
| 오프라인 테스트 | 324 OK | 329 OK (신규 5) | 회귀 0 | 전부 통과 | 충족 |
| 의도 benchmark | 180/180 | 180/180 | 0 | 180/180 | 충족 |

- **원시 결과/카테고리별 실패(control):** `처음부터 틀어줘`(오검색 `IU 처음부터`), `처음부터`(unknown), `이 가수 다른 노래`(unknown), `그럼 내일은?`/`그러면 내일은?`/`내일은 어때?`/`그럼 주말은?`(unknown), `우산 챙겨야 돼?`(지역 미상속), `조금만 더`(unknown). Candidate는 모두 의도·슬롯 일치.
- **소음 및 재현성:** 결정적 규칙 기반 파서로 재현성 높음. 실제 사용자 발화 표본은 아니므로 실기기 음성 E2E에서 추가 확인 필요.
- **결정:** **adopted**.
- **근거:** 사전 임계치와 모든 guardrail 충족.

### C02 — 사운드트랙/OST 곡 매칭 토큰 경계 별칭

- **가설:** 별칭을 토큰 경계에서만 매칭하고 `오에스티`→`OST` 정규화와 한국어 영화/OST 별칭을 추가하면 한국어 OST 질의의 TIDAL 매칭이 성공하고 부분 문자열 오치환이 사라진다.
- **변경 변수 하나:** `aliases.py`의 별칭 매칭/확장 로직 및 OST 별칭 테이블.
- **Control / Candidate:** 배포 전 `/srv/pocobox/bin/voice_control/aliases.py` vs 후보 파일을 `/tmp`에서 import해 동일 `LMSClient.tidal_search_and_play(dry_run=True)`로 paired 실행.
- **1차 지표 및 사전 채택 임계치:** 사전 등록 13개 OST 질의 정상 매칭 12/13 이상(≥92%), 기존 180건 의도 benchmark 180/180 유지.
- **Guardrail:** 오프라인 전체 테스트 통과, 기존 ASR 접미사 내성 유지, 잘못된 오치환 0건, 실제 재생 없음(dry-run).
- **데이터/환경/반복:** 실기기 postmarketOS, LMS/TIDAL 실제 검색, 각 질의 control→candidate 1쌍(총 26회 검색), dry-run.
- **실행 명령:** 리포트 8절 스크립트 참조.
- **롤백:** `git revert 2941447` 또는 `aliases.py` 이전 커밋 복원 후 배포.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| OST 13건 정상 매칭 | 0/13 | **13/13** | **+100%p** | ≥12/13 | 충족 |
| 잘못된 오치환 | 2건(`Winter 왕국`, `DEAN 알라`) | 0건 | -2 | 0건 | 충족 |
| 의도 benchmark | 180/180 | 180/180 | 0 | 180/180 | 충족 |
| 오프라인 테스트 | 324 OK | 329 OK | 회귀 0 | 전부 통과 | 충족 |

- **원시 결과:** `라라랜드/아라랜드 오에스티`→`City Of Stars (La La Land OST)`, `인터스텔라`→`Interstellar Main Theme`, `위플래쉬`→`Whiplash`, `겨울왕국`→`Frozen Heart`, `스타워즈`→`Star Wars (Main Theme)`, `탑건 매버릭`→`Top Gun: Maverick Main Titles`, `해리포터`→`Harry Potter Hedwig's Theme`, `미녀와 야수`→`Beauty and the Beast`, `알라딘`→`A Whole New World (Aladdin's Theme)`, `모아나`→`How Far I'll Go (Moana OST)`, `주토피아`→`Zootopia (Original Motion Picture Soundtrack)`, `코코`→`Coco Remember Me`. `해리포터`는 Heavy Metal 편곡 버전이 1순위로 선택되어 곡 품질 개선 여지가 남음.
- **소음 및 재현성:** TIDAL 검색 결과는 실시간 카탈로그에 의존하므로 동일 제목이 항상 1순위로 고정된다고 단정하지 않는다. 동일 조건 paired 실행에서 control은 실패/오매칭, candidate는 13/13 정상 매칭을 재현했다.
- **결정:** **adopted**.
- **근거:** 사전 임계치·guardrail 충족, 실기기 배포 후 대표 3건 live dry-run 정상.

### C03 — 호출부호 확인 청크 수 감소(`confirm_chunks=1`)

- **가설:** partial 안정 청크 요구를 2→1로 줄이면 호출부호 트리거가 약 100ms 빨라진다.
- **변경 변수 하나:** `music_confirm_chunks`/`quiet_confirm_chunks`.
- **Control / Candidate:** (2,2) vs (1,1), (2,1), (1,2).
- **1차 지표 및 사전 채택 임계치:** TP 트리거 지연 중앙값 ≥100ms 단축.
- **Guardrail:** FP 증가 0건, TP 감소 0건, 에너지 게이트 동일.
- **데이터/환경/반복:** 실기기 `/srv/pocobox/logs/wake_clips` 42 tp + 112 neg(108 fp + 4 rejected), 100ms 청크 replay, 동일 Vosk 모델.
- **실행 명령:** 실기기 `python3 - <<'PY' ...` replay(리포트 8절).
- **롤백:** 코드 변경 없음(실험만 수행).

| 설정 | TP(42) | FP(112) | 지연 p50 | 지연 p90 | 판정 |
| --- | ---: | ---: | ---: | ---: | --- |
| control (2,2) | 14 | 14 | 1800ms | 2000ms | 기준 |
| both1 (1,1) | 18 | 19 | 1800ms | 1900ms | 지연 이득 없음·FP +5 |
| quiet1 (2,1) | 19 | 11 | 1900ms | 2000ms | 지연 악화(실행 순서 소음 포함) |
| music1 (1,2) | 17 | 17 | 1900ms | 2000ms | 지연 이득 없음·FP +3 |

- **소음 및 재현성:** 공유 recognizer 재사용 시 클립 순서에 따른 상태 차이가 관측되어(동일 설정의 music TP가 실행마다 변동) 절대 수치는 신뢰하기 어렵다. 다만 중앙값 지연 단축이 사전 임계치를 충족하지 못했고 FP 증가 방향이 일관되어 채택 근거가 없다.
- **결정:** **rejected / keep-current** (`VOICE_WAKE_CONFIRM_CHUNKS=2` 유지).

### C04 — 호출부호 quiet 오탐 게이트/확인 청크 (보류)

- **가설:** quiet 환경의 TV/주변 발화 오탐(2026-12-15 20:05–20:38 4건, 모두 `is_final=false streak=2`, `music_playing=false`)을 `quiet_confirm_chunks=3` 등으로 줄일 수 있다.
- **측정:** 클립별 fresh Vosk recognizer로 quiet 4 tp + 47 neg replay. control confirm=2: TP 0/4, FP 1/47; confirm=3: TP 0/4, FP 0/47.
- **해석:** 격리 클립 replay는 실제 연속 스트림보다 recall을 크게 과소평가하고(TP 0/4), 표본도 작아 채택/기각 결론을 낼 수 없다.
- **결정:** **deferred (V26)**. 라이브 리스너와 동일한 연속 스트림 replay 및 24h telemetry로 재실험.

### C05 — Gemini 3.5 Flash-Lite 전환

- **가설:** `gemini-3.5-flash-lite`가 동일 프롬프트/JSON 스키마에서 문맥 이해 정확도를 유지하면서 지연을 줄인다.
- **변경 변수 하나:** 모델 ID만 변경(시스템 프롬프트·generationConfig·로컬 검증 동일).
- **Control / Candidate:** `gemini-3.1-flash-lite` vs `gemini-3.5-flash-lite`.
- **1차 지표 및 사전 채택 임계치:** synthetic 문맥/QA/ambient 10건 정확도 동일 이상, 성공 응답 p50 ≥30% 단축.
- **Guardrail:** HTTP/JSON 오류율 증가 0, 로컬 우선·텍스트 전용 fallback 불변.
- **데이터/환경/반복:** 실기기에서 실제 `_build_system_prompt`·`_intent_from_llm_payload` 사용, 합성 발화만 전송. 라운드1 10건×2모델, 라운드2·3 6건×2모델(모델 순서 교대), 호출 간 0.8–1.0초.
- **실행 명령:** 실기기 Python 스크립트(리포트 8절), 키는 `/etc/pocobox/voice.env`에서 읽고 출력하지 않음.
- **롤백:** 운영 코드/환경 변경 없음(실험만 수행).

| 지표 | 3.1 Flash-Lite | 3.5 Flash-Lite | 판정 |
| --- | ---: | ---: | --- |
| 라운드1 정확도 | 7/10 | 7/10 | 동일(오분류 2건 동일) |
| 라운드1 성공 p50 | 5622ms | 1671ms | 빠름 |
| 라운드2+3 정확도 | 10/12 | 6/12(오류 5 제외 시) | 동일 수준 |
| 라운드1–3 HTTP 오류 | 1/22 | 6/22 | 3.5 열위 |
| 문맥 오분류 | `그거 말고 다른 노래 틀어줘`→`play_mix`, `다른 노래로 바꿔줘`→`next` | 동일 | 모델 교체로 미해결 |

- **결정:** **deferred (D16) / keep-current**. 성공 시 지연 이점은 크지만 오류율 guardrail 위반과 정확도 이득 부재로 현행 유지. 운영 `_http_json`의 1회 재시도를 포함한 더 큰 paired 반복이 필요하다.

### C06 — chime/duck 순서 (미채택)

- `handle_wake_detected`는 `_begin_duck()` 후 chime 스레드를 시작한다. 실기기 LMS `resolve_player_id` p50 13.51ms, `player_status` p50 14.67ms로 합계 약 28ms 수준이라 순서 변경 이득이 사전 기대(≥100ms)에 크게 미달하고, duck 없이 chime이 먼저 나는 동작 변화 위험만 있어 **keep-current**.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 문맥 후속 명령 확장 | 11/20→20/20, p50 0.118ms | `test_jamo_and_context_inheritance.py` 4건 | 329 OK(skip 3), 의도 180/180 | `2941447` | push·배포(UI 259) | `git revert 2941447` |
| C02 OST/토큰 경계 곡 매칭 | 실기기 0/13→13/13 정상 매칭 | 동 파일 1건(복수 단언) | 329 OK(skip 3), 의도 180/180 | `2941447` | push·배포(UI 259) | `git revert 2941447` |

- **채택 후 실기기 건강 상태와 로그:** `/health` `ok=true` UI 259, provider gemini, local_stt available, lms_connected true; `/ready` 200; 대표 OST 3건 live dry-run 모두 정상(`City Of Stars (La La Land OST)`, `Frozen Heart`, `A Whole New World (Aladdin's Theme)`); live E2E 3/3 (19.954s); live dry-run 100/100; `pocobox-voice`·`pocobox-squeezelite`·`pocobox-dac-autoplay`·`pocobox-pulseaudio` 모두 active; failed unit 0; 최근 5분 voice journal ERROR/Traceback 0.
- **남은 회귀 또는 운영 위험:** `해리포터 오에스티`가 Heavy Metal 편곡으로 매칭되는 품질 이슈, TIDAL 실시간 카탈로그 변동성, 문맥 후속 규칙의 실제 음성 표본 미검증.
- **채택 후 실패 시 복구한 내용:** 없음. 배포 후 모든 검증 통과.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C03 | rejected | confirm=1 중앙값 지연 이득 없음(1800ms 동일), FP 14→19 | -100ms | 연속 스트림 replay 필요 | V26 |
| C04 | deferred | 격리 replay quiet TP 0/4, 클립 표본 작음 | 오탐 감소 | 라이브 스트림 동등 replay + 24h telemetry | V26 |
| C05 | deferred | 정확도 7/10 동일, HTTP 오류 6/22 vs 1/22 | 성공 시 p50 3.4배 빠름 | 재시도 포함 30건+ paired 반복 | D16 |
| C06 | keep-current | LMS duck 준비 p50 ~28ms로 이득 작음 | ~30ms | 실기기 chime 시작 시각 계측 | - |
| C07 | keep-current | Vosk 0.3.50 최신, openWakeWord v0.6.0 한국어 미지원 | - | 한국어 전용 KWS 학습 데이터 | - |
| C08 | keep-current | sherpa-onnx 최신 안정 2.0.4, SenseVoice 고정 | - | 2.0.5+ 안정 릴리스 | V22 |
| C09 | keep-current | llama.cpp 최신 b13331, 실기기 b9564 정상 | - | 실기기 실측 이득 | - |

- **기각:** C03 — 지연 단축 미달·FP 증가.
- **보류:** C04(V26), C05(D16). `todos.md`에 등록.
- **차단:** 없음(이번 범위).
- **현행 유지:** SenseVoice 2024-07-17 INT8/`lang=ko`/`cpuset=4-7`, dynamic `wake_cmd_floor`, blind quiz STT, direct ALSA USB DAC, 로컬 우선·텍스트 전용 cloud fallback, Gemini 3.1 Flash-Lite.

## 8. 재현 방법과 증거

```sh
# 1) 오프라인 전체 테스트 + 의도 benchmark
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
.venv/bin/python tests/run_voice_benchmark.py

# 2) C01 문맥 후속: HEAD archive와 작업 트리를 동일 20건으로 비교
.venv/bin/python - <<'PY'
# (섹션 5 C01의 20건 케이스; parse_command(text, context=ctx)의 action/query/delta 비교)
PY

# 3) C02 실기기 paired OST dry-run (후보 파일을 /tmp로 복사 후 control/candidate 각각 LMS 검색)
scp services/voice_control/aliases.py pocobox:/tmp/cand_aliases.py
ssh pocobox 'python3 - <<'"'"'PY'"'"'
import sys, importlib.util
sys.path.insert(0, "/srv/pocobox/bin")
from lms_client import LMSClient
from voice_control.aliases import expand_tidal_queries as ctrl
spec = importlib.util.spec_from_file_location("cand_aliases", "/tmp/cand_aliases.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
lms = LMSClient(host="127.0.0.1", port=9000); pid = lms.resolve_player_id("pocobox")
for q in ["라라랜드 오에스티","겨울왕국 오에스티","알라딘 오에스티"]:
    for name, fn in (("control", ctrl), ("candidate", mod.expand_tidal_queries)):
        r = lms.tidal_search_and_play(pid, queries=fn(q), search_type="track", dry_run=True)
        print(q, name, r.get("ok"), r.get("matched_query"), r.get("title"))
PY'
ssh pocobox 'rm -f /tmp/cand_aliases.py'

# 4) C03 wake clip replay (실기기, 읽기 전용)
ssh pocobox 'python3 /srv/pocobox/bin/run_wake_regression.py --dir /srv/pocobox/logs/wake_clips'

# 5) 배포 후 검증
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s -X POST "http://pocobox.local:8765/voice/text?dry_run=1&use_cloud=0" \
  -H 'Content-Type: application/json' -d '{"text":"라라랜드 오에스티 틀어줘"}'
POCOBOX_LIVE=1 .venv/bin/python -m unittest tests/test_live_pocobox_e2e.py -v
.venv/bin/python tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100
```

- **원시 로그/리포트의 지속 가능한 위치:** 실기기 `/srv/pocobox/logs/voice_telemetry.jsonl`, `/srv/pocobox/logs/wake_clips/`(기기 내부에만 유지, 저장소 미커밋). 실험 결과는 본 리포트에 요약.
- **임시 파일 및 실험 코드 정리 여부:** 실기기 `/tmp/cand_aliases.py` 삭제 완료, `/tmp/wake_baseline.json`·`/tmp/gemini_pair.jsonl`·`/tmp/ost_pair.jsonl`은 로컬/기기 임시 결과이며 저장소에 포함하지 않음. 후보 코드는 채택분만 커밋.
- **시크릿·개인 음성·민감 로그 미포함 확인:** Gemini 호출은 합성 문장만 사용했고 API 키는 기기 내부에서만 읽어 출력·전송 로그에 남기지 않았다. wake/command 오디오 클립은 외부로 전송하지 않았다.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| Vosk wake 엔진 최신성 | https://github.com/alphacep/vosk-api/releases | v0.3.50 (2024-04-22) | 2026-12-15 | 최신 일반 릴리스 동일, 신규 없음 |
| openWakeWord 대안 | https://github.com/dscripka/openWakeWord | v0.6.0 (2024-02-11) | 2026-12-15 | 한국어 사전학습 없음, 커스텀 학습 필요 |
| sherpa-onnx 안정 버전 | https://pypi.org/project/sherpa-onnx/ | 2.0.4 | 2026-12-15 | 2.0.5+ 미출시 |
| llama.cpp 빌드 | https://github.com/ggml-org/llama.cpp/releases | b13331 / b13327 | 2026-12-15 | 실기기 b9564 운용 중, 교체 실측 근거 없음 |
| Gemini 모델 목록/접근성 | https://ai.google.dev/gemini-api/docs/models | `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` | 2026-12-15 | 실기기 API `models` 목록에서 3.5-flash-lite 접근 확인 |
| LMS 이미지 태그 | https://hub.docker.com/r/lmscommunity/lyrionmusicserver/tags | `stable` | 2026-12-15 | stable-only 정책 유지 |
| Vosk 모델 | https://alphacephei.com/vosk/models | `vosk-model-small-en-us-0.15` | 2026-12-15 | 운영 모델 동일 |
