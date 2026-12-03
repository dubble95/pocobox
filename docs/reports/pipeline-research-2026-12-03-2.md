# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-03 (2차 실행)

> 1차 리포트(`pipeline-research-2026-12-03.md`, 커밋 `a4bf5bc`)의 후속 실행. 1차에서 보류·기각으로 남긴 후보의 실기기 검증과, 이번 실행에서 새로 관찰된 문제의 조사를 담당한다.

## 1. 요약

- **범위:** 전체 파이프라인(19개 영역). 1차 리포트에서 이미 전 영역 조사·측정을 완료했으므로 이번 실행은 (1) 보류 후보의 실기기 검증, (2) 새로 관찰된 문제의 조사·수정에 집중.
- **기준:** `20e4004` (`agents/pocobox-audio-pipeline-improvements-37d5fcc8`), 작업 트리 깨끗함. 최신 커밋은 `main`과 공유되는 히스토리(브랜치 = 커밋 118개, `main`과 동일 선상).
- **환경:** 로컬 macOS (Darwin 25.6.0), Python 3.15.2. 대상 기기 POCO F1 (postmarketOS v26.06, Alpine/musl, aarch64, SD845, 5.4GB RAM, 커널 시계 UTC), Docker 29.x + Compose v5.7.2, 컨테이너 내 sherpa-onnx **2.0.3**.
- **검증 범위:** 오프라인 단위 테스트 + 오프라인 의도 벤치마크 + 실기기 헬스/서비스/리소스 지표 + 실기기 TTS 지연 측정(기준선) + STT 컨테이너 빌드 재현.
- **결과:** 채택 1건(deploy.sh STT 컨테이너 재생성 보강), 배포 활성화 대기 1건(이미 커밋된 Supertonic-3 영어 TTS 공유 — 기기 부재로 미배포), 기각 1건(Qwen3.5-0.8B, 실기기 증거 확보), 차단 1건(C03 영어 TTS 검증·배포 — 기기 접속 두절), 현행 유지 나머지.
- **핵심 결론:**
  1. 오프라인 회귀 테스트 **215건 OK (skipped=3, 8.2초)**, 오프라인 의도 벤치마크 **169/169 (100.0%), 656ms, 3.88ms/명령** — 1차 기준선과 동일.
  2. 실기기 지표(접속 두절 전 수집, 측정 완료): 모든 서비스 active, 메모리 3,768/5,546MB, load 1.79, STT/LMS/llama 컨테이너 Up. **영어 TTS(Kokoro) 6,792–7,182ms** vs 한국어 TTS(Supertonic-3) 2,506–2,664ms — 1차 리포트의 영어 TTS 문제 재확인.
  3. **새 관찰(측정 완료):** 기기의 STT 컨테이너가 stale compose env로 구동 중 — 배포된 `/srv/pocobox/stt/docker-compose.yml`은 Supertonic-3 공유(커밋 `6948a9c`)로 갱신됐지만 실행 컨테이너 env는 이전값(`TTS_MODEL_DIR=/models/kokoro-int8-en-v0_19`). 원인: 직전 배포의 `docker compose up -d --build`가 **빌드 단계에서 실패**(이미지가 11-25 빌드로 정체)하고 WARN만 남긴 채 배포가 계속됨. 기기에서 `docker compose build` 수동 실행 → 성공 확인, `--dry-run`으로 재생성 동작 확인.
  4. **Qwen3.5-0.8B LLM(1차 보류 C04/C08) 기각 확정(측정 완료):** 기기 `pocobox-llama.service` 단위 파일에 실측 기록 — "Gated DeltaNet linear attention has severe ARMv8 CPU emulation bottleneck (0.5 t/s); NOT recommended on SD845". Qwen2.5-0.5B(18.7 t/s) 현행 유지.
  5. **sherpa-onnx 2.0.3(1차 보류 C07) 해소:** 실행 컨테이너에서 `pip show sherpa_onnx` = 2.0.3 확인(측정 완료). 상향 작업 불필요.
- **남은 최우선 기회:** 기기 복구 후 `./scripts/deploy.sh pocobox` 실행으로 영어 TTS를 Kokoro(≈6.8s) → Supertonic-3(예상 ≈2.5s 이하)로 전환·검증(사전 임계치: 중앙값 ≤ 3.4s, guardrail ≤ 5s). 그 다음은 음악 재생 중 웨이크워드 재현율 개선(1차 C02, 실기기 음악 환경 필요).

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 실행하지 않은 실험은 성공 또는 실패로 집계하지 않습니다.

## 2. 전체 파이프라인 커버리지

1차 리포트(같은 날, 커밋 `a4bf5bc`)가 19개 영역 전체를 조사·측정했으므로, 이번 실행에서는 **변화가 있었거나 1차 보류 항목과 연관된 영역**만 재검증했다. 나머지 영역은 1차 리포트의 결정을 그대로 인용한다(재조사하지 않은 사실은 새 측정으로 표기하지 않음).

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | 1차 리포트 참조 | 기기 접속 두절(16:05 KST경, mDNS 해석 실패 + USB 테더 IP 무응답) — 노후 배터리 전압 저하/전원 오프 가능성 | 해당 없음 | blocked | 재접속 시 복구 경로: 배터리/전원 확인 후 재부팅 |
| Network/always-on | 1차 참조 | mDNS(`pocobox.local`) 해석 실패로 SSH/HTTP 동시 두절 | 해당 없음 | blocked | 30분 감시 중 미복구 |
| LMS/catalog | `lmscommunity/lyrionmusicserver:stable` (rolling tag) | 없음 — 16:03까지 플레이어 connected, `last_result` 정상 | slimserver는 GitHub releases 미사용, 최신 tag 확인(`ueml/10.0.4`, 2026-12-03) | keep-current | rolling `stable` tag로 갱신 추적, 즉시 변경 이득 없음 |
| Playback/Squeezelite | 1차 참조 (native ARM64, `hw:CARD=DAC,DEV=0`) | 없음 | 해당 없음 | keep-current | 1차 측정 유지 |
| USB DAC automation | 1차 참조 | 없음 | 해당 없음 | keep-current | 1차 측정 유지 |
| Mic/speaker routing | 1차 참조 | 없음 | 해당 없음 | keep-current | 1차 측정 유지 |
| AEC/DSP | 1차 참조 (AEC3 + VISEXPORT) | 없음 — `/health`에서 aec3_enabled=true, vis_connected=true | 해당 없음 | keep-current | 1차 측정 유지 |
| VAD/recording | 1차 참조 (동적 wake 후 floor) | 없음 — ambient RMS 55.4, clip_ratio 0.0 | 해당 없음 | keep-current | 1차 측정 유지 |
| Wake word | Vosk small-en-0.15 + 신뢰도 게이트 | 1차 C02: 음악 중 recall 62.5% / FAR 9.1% | openWakeWord 존재 확인(2026-12-03) — 그러나 교체는 대규모 변경 + 한국어 커스텀 프레이즈 학습 필요 | deferred | 게이트 튜닝은 음악 재생 환경 실기기 측정이 전제 → 보류 유지 |
| Local STT | SenseVoice INT8 2024-07-17, sherpa-onnx 2.0.3, STT 컨테이너 **stale env로 구동 중** | 컨테이너 env가 compose와 불일치(빌드 실패 후 미재생성) | 컨테이너 재생성으로 해소(재배포 필요) | deferred→blocked | 빌드 재현 성공(측정 완료), 재생성은 기기 복구 후 |
| ASR correction/context | 1차 참조 (adaptive_learning v1) | 없음 — pending_rules 1, 저장 정상 | 해당 없음 | keep-current | 1차 측정 유지 |
| Intent/routing | 1차 참조 (rule fast-path) | 없음 — 오프라인 169/169 100% 재확인 | 해당 없음 | keep-current | 이번 실행 재측정(100%) |
| Execution/verification | executor + `ef3ce6d` LMS 재생 결과 확인 | 없음 | 해당 없음 | keep-current | 09:08 KST 배포에 `ef3ce6d` 포함 확인(파일 타임스탬프) |
| TTS/feedback | KO Supertonic-3 / EN Kokoro (stale env) / edge fallback | **영어 TTS 6.8s** (guardrail 5s 초과, 측정 완료) | 커밋 `6948a9c`의 Supertonic-3 공유가 이미 병합됨 — 배포만 남음 | blocked (배포+검증) | 사전 임계치·guardrail 선언 완료(§5 C03) |
| Quiz | 1차 참조 | 없음 | 해당 없음 | keep-current | 1차 측정 유지 |
| Display/dashboard | 1차 참조, UI_VERSION 118 | 없음 — `/health` ui_version=118 = HEAD 커밋 수 | 해당 없음 | keep-current | 배포 UI 버전 체계 정상 |
| Telemetry/diagnostics | `/health`, rolling recorder | 없음 | 해당 없음 | keep-current | 1차 측정 유지 |
| Testing/deployment | tests/ 215건, deploy.sh Phase 1-4 | **빌드 실패 시 stale 컨테이너 무음 유지** (이번 실행 관찰) | 빌드 실패 시 기존 이미지로 `up -d` 재시도 → env 변경이라도 반영 | **adopted** | 커밋 `bbeed8f`, bash -n 검증, 오프라인 스위트 통과 |
| Security/privacy/supply chain | env 0600, nftables, 로컬 우선 | 없음 — 비밀값 미출력 확인 | 해당 없음 | keep-current | 측정 전반에서 비밀값 필터링 유지 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | macOS, Python 3.15.2, 오프라인 | 215 테스트, 2회(시작/커밋 전) | **OK (skipped=3), 7.9/8.2초**, 실패 0 | 없음 |
| `python3 tests/run_voice_benchmark.py` | macOS, 오프라인 규칙+별칭 엔진 | 169 명령, 2회 | **169/169 (100.0%), 629/656ms, 3.72/3.88ms/명령** | 없음 |
| `curl -s http://pocobox.local:8765/health` | pocobox (16:03 KST) | 1회 | ok=true, 모든 서비스 정상(§1 참조) | 없음 |
| 영어 TTS 지연 (Kokoro, stale 컨테이너) | pocobox 127.0.0.1:8766 `/tts` | 3회 | **7,182 / 6,834 / 6,792ms** (중앙값 6,834ms) | guardrail 5s 초과 — 1차 C03 재확인 |
| 한국어 TTS 지연 (Supertonic-3) | pocobox 127.0.0.1:8766 `/tts` | 3회 | 2,506 / 2,664 / 2,537ms (중앙값 2,537ms) | guardrail 3s 이내 통과 |
| `docker exec pocobox-stt pip show sherpa_onnx` | pocobox 컨테이너 | 1회 | **2.0.3** | C07 해소 |
| `docker compose build` (수동, /srv/pocobox/stt) | pocobox | 1회 | **성공** (21.6s, 새 이미지 생성) | 직전 배포 빌드 실패 재현 아님 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 오프라인 스위트·벤치마크 실패 없음.
- 재현 여부: 영어 TTS 지연 초과(1차 C03)를 실기기에서 재확인(측정 완료).
- 이번 작업에서 변경하지 않은 문제: 웨이크워드 음악 중 재현율(1차 C02) — 실기기 음악 환경 필요, 보류 유지.
- 측정을 제한한 누락 데이터/장비/권한: **16:05 KST경 기기 접속 두절**(mDNS 해석 실패, USB 테더 IP 무응답) → 이후의 재배포·라이브 E2E·배포 후 TTS 검증은 수행하지 못함(차단).

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C03R | TTS | Supertonic-3 공유 EN (커밋 `6948a9c` 배포 활성화) | 영어 TTS 6.8s → ≤3.4s (guardrail 5s) | compose env 변경만, KO 엔진 불변, ~250MB RAM 절감 | infra/stt/docker-compose.yml 현장 + k2-fsa/sherpa-onnx (2026-12-03) | **선정** (배포+검증만 남음) |
| C07R | Local STT | sherpa-onnx 2.0.3 유지 | 1차 보류 해소 | 실행 컨테이너에서 이미 2.0.3 확인 | k2-fsa/sherpa-onnx releases API (2026-12-03) | 해소(측정 완료) |
| C04R | Local LLM | Qwen3.5-0.8B (1차 C04/C08 후속) | 1차 보류의 실기기 측정 | **기기 단위 파일에 실측 기록: ARMv8 Gated DeltaNet 에뮬레이션 병목 0.5 t/s** → SD845 부적합 | pocobox-llama.service 단위 파일 현장 (2026-12-03) | **기각 확정** |
| C09 | Testing/deployment | deploy.sh 빌드 실패 시 stale 컨테이너 보강 | 배포가 WARN만 남기고 stale env 컨테이너를 남기는 관찰된 실패 제거 | 기존 이미지로 `up -d` 재시도 — 이미지 부재 시에도 WARN | 본 리포트 §3 관찰 | **채택** |
| C02R | Wake word | (1차 C02 후속) 음악 중 게이트 튜닝 | recall 62.5% 개선 | 음악 재생 환경 + FP guardrail 필요, openWakeWord 교체는 대규모 변경 | dscripka/openWakeWord (2026-12-03) | 보류 유지 |
| C10 | LMS | `stable` rolling tag 유지 | 즉시 이득 없음 | 업스트림 최신 tag `ueml/10.0.4` 확인 | LMS-Community/slimserver tags API (2026-12-03) | 현행 유지 |

## 5. 실험 상세

### C03R — 영어 TTS 엔진 전환 활성화: Kokoro → Supertonic-3 공유

- **가설:** 커밋 `6948a9c`가 이미 병합된 Supertonic-3 공유 EN TTS로 컨테이너를 재생성하면 영어 TTS 생성 지연이 Kokoro 대비 50% 이상 감소한다.
- **변경 변수 하나:** STT 컨테이너 env `TTS_MODEL_DIR` (kokoro-int8-en-v0_19 → supertonic-3 공유) — 코드 변경 없음, 재생성만.
- **Control / Candidate:** Kokoro INT8 v0.19 (현재 기기, 측정 완료) / Supertonic-3 INT8 (컨테이너 내 이미 로드된 KO 엔진과 동일 구현).
- **1차 지표 및 사전 채택 임계치:** 영어 TTS 생성 지연(`X-Latency-Ms`, 동일 문장 "Okay, playing Radiohead for you.") 중앙값 — **≤ 3,400ms (기준 6,834ms 대비 ≥50% 개선)** 이고 guardrail **≤ 5,000ms**.
- **Guardrail 및 허용 회귀 상한:** 한국어 TTS 중앙값 ±10% (2,537ms 기준), 동일 오디오 STT 전사 불변, `/health` ok, 라이브 E2E 스위트 통과, 컨테이너 RSS 감소( Kokoro 제거 시 ~250MB 절감 예상).
- **데이터/환경/워밍업/반복 횟수:** pocobox 127.0.0.1:8766, 각 3회 연속 호출(컨테이너 상시 로드), 동일 텍스트.
- **정확한 실행 명령:** `curl -s -o /dev/null -D - -X POST http://127.0.0.1:8766/tts -H "Content-Type: application/json" -d '{"text":"Okay, playing Radiohead for you.","lang":"en"}'`
- **롤백 방법:** `infra/stt/docker-compose.yml`의 `TTS_MODEL_DIR`을 `/models/kokoro-int8-en-v0_19`로 되돌린 뒤 `./scripts/deploy.sh pocobox`.

| 지표 | Baseline (Kokoro, 측정 완료) | Candidate (Supertonic-3) | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 영어 TTS 중앙값 | 6,834ms | **미측정(기기 두절)** | — | ≤3,400ms & ≤5,000ms | **차단** |
| 한국어 TTS 중앙값 | 2,537ms | 미측정 | — | ±10% | 차단 |
| 컨테이너 RSS | 미측정 | 미측정 | — | 감소 예상(~250MB) | 차단 |

- **결정:** **차단** — 16:05 KST경 기기 접속 두절로 재생성·측정을 실행하지 못함. 기기 복구 후 §8 명령으로 재개.
- **근거:** 사전 임계치 선언 후 측정 시도 전 접속 두절. 기준선(6,834ms)은 측정 완료.

### C09 — deploy.sh 빌드 실패 시 STT 컨테이너 재생성 보강

- **가설:** `docker compose up -d --build` 실패(일시적 pip/네트워크 오류 등)가 발생해도 compose env 변경(모델 핀, 스레드 수 등)이 기존 이미지로 재생성되어 반영되어야 한다.
- **변경 변수 하나:** deploy.sh의 STT 컨테이너 기동 블록만 수정.
- **Control / Candidate:** 기존 `up -d --build || WARN` / 실패 시 `up -d`(무 `--build`) 재시도 후 WARN.
- **1차 지표:** 빌드 실패 시나리오에서 실행 컨테이너 env가 compose와 일치하는지(논리 검증 + 재배포 시 정상 경로 동일성).
- **Guardrail:** 정상 경로(빌드 성공) 동작 불변. 오프라인 테스트 스위트 전량 통과(스크립트는 Python 스위트와 무관하나 회귀 방지 차원에서 재실행).
- **검증:** `bash -n scripts/deploy.sh` 통과, `python3 -m unittest discover -s tests -p "test_*.py"` 215건 OK 재확인. 실기기 재배포는 기기 복구 후 수행 예정(그때 정상 경로가 그대로임을 확인).
- **결정:** **채택** — 커밋 `bbeed8f` (`fix(deploy): recreate STT container from existing image when build fails`), 원격 브랜치에 push 완료. 관찰 근거: 2026-12-03 09:08 KST 배포에서 빌드 실패(이미지 11-25 정체)로 컨테이너가 stale env(Kokoro)로 남은 사실을 헬스·`docker inspect`로 확인(측정 완료).

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| deploy.sh 빌드 실패 시 `up -d` 재시도 | 관찰된 stale 컨테이너 실패 모드 제거(논리 검증; 실기기 재현은 복구 후) | bash -n 문법 검증 | 215건 OK (skipped=3) | `bbeed8f` | push 완료, 기기 배포는 접속 두절로 보류 | `git revert bbeed8f` |

- 채택 후 실기기 건강 상태와 로그: 배포 미수행(차단) — 기기 복구 후 `./scripts/deploy.sh pocobox` + `/health` 재확인 예정.
- 남은 회귀 또는 운영 위험: 없음(정상 경로 코드 동일).
- 채택 후 실패 시 복구한 내용: 해당 없음.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C03R (영어 TTS 전환) | **blocked** | 기기 접속 두절로 재생성·측정 미수행. 사전 임계치 선언 완료 | 영어 TTS 6.8s → ≤3.4s 예상, ~250MB RAM 절감 | 배포 후 §5 표의 3회 측정 + 라이브 E2E | 기기 복구 + `./scripts/deploy.sh pocobox` |
| C04R (Qwen3.5-0.8B) | **rejected (측정 완료)** | 기기 단위 파일 실측: Gated DeltaNet ARMv8 에뮬레이션 0.5 t/s → SD845 부적합. Qwen2.5-0.5B 18.7 t/s 현행 | 없음 | 대안은 EXAONE-4.0-1.2B / LFM3-1.7B / Qwen2.5-1.5B 프로파일(단위 파일 주석, 미측정) | llama-server 프로파일 교체 측정 |
| C02R (음악 중 웨이크워드) | deferred | 실기기 음악 재생 환경 측정 필요(1차 C02 recall 62.5% 유지) | recall/FAR 개선 | duck 깊이·AEC3 파라미터·신뢰도 게이트 튜닝 A/B | 음악 재생 동의 + 회귀 클립 |
| C07R (sherpa-onnx 2.0.3) | 해소 | 실행 컨테이너 이미 2.0.3 (pip show, 측정 완료) | 해당 없음 | 해당 없음 | 해당 없음 |
| C10 (LMS stable tag) | keep-current | rolling `stable` tag로 갱신 추적, 즉시 이득 없음 | 해당 없음 | LMS 메이저 업그레이드는 별도 검증 | 해당 없음 |
| 그 외 13개 영역 | keep-current | 1차 리포트(2026-12-03) 측정·결정 인용 | 해당 없음 | 해당 없음 | 해당 없음 |

- **기각:** C04R Qwen3.5-0.8B — 실기기 실측 근거(0.5 t/s).
- **보류:** C02R 웨이크워드 — 음악 환경 실측 전까지 변경 금지(false-wake guardrail).
- **차단:** C03R — 기기 접속 두절(16:05 KST경, mDNS+USB 무응답, 30분 감시 미복구).
- **현행 유지:** §2 표의 keep-current 영역.

## 8. 재현 방법과 증거

```sh
# 오프라인 기준선 (macOS)
python3 -m unittest discover -s tests -p "test_*.py" -v          # 215 tests OK (skipped=3)
python3 tests/run_voice_benchmark.py                             # Total: 169/169 (100.0%)

# 실기기 기준선 (기기 복구 후, read-only)
curl -s http://pocobox.local:8765/health | python3 -m json.tool
ssh pocobox 'curl -s -o /dev/null -D - -X POST http://127.0.0.1:8766/tts \
  -H "Content-Type: application/json" \
  -d "{\"text\":\"Okay, playing Radiohead for you.\",\"lang\":\"en\"}" | grep -i x-latency-ms'

# C03R 재개: 배포(=STT 컨테이너 재생성) 후 동일 측정 + 라이브 E2E
./scripts/deploy.sh pocobox
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
```

- 원시 로그/리포트의 지속 가능한 위치: 본 보고서. 원시 측정 출력은 세션 임시 로그(/tmp/pocobox_reach.log 등, 미커밋).
- 임시 파일 및 실험 코드 정리 여부: 임시 파일 `/tmp` 하위만 사용, 저장소 내 실험 코드 없음.
- 시크릿·개인 음성·민감 로그 미포함 확인: 확인됨 — voice.env는 비밀 키/토큰/비밀번호 라인을 제외하고 조회, 출력물에 비밀값 없음.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| sherpa-onnx 최신 릴리스 | https://github.com/k2-fsa/sherpa-onnx/releases (REST API) | v2.0.3 (2026-11-22) | 2026-12-03 | 최신 안정 = 2.0.3, 실행 컨테이너와 일치 |
| LMS 업스트림 태그 | https://github.com/LMS-Community/slimserver/tags (REST API) | `ueml/10.0.4` | 2026-12-03 | GitHub releases 미사용 확인, 배포는 rolling `stable` image |
| openWakeWord | https://github.com/dscripka/openWakeWord | 저장소 메타 (2026-12-03) | 2026-12-03 | 존재 확인 — 교체는 대규모 변경이라 보류 |
| Qwen3.5-0.8B ARMv8 병목 | pocobox `/etc/systemd/system/pocobox-llama.service` 단위 파일 주석 (현장) | 실측 기록 | 2026-12-03 | 0.5 t/s, "NOT recommended on SD845" |
| Supertonic-3 EN 공유 | infra/stt/docker-compose.yml (현장) + 커밋 `6948a9c` | RTF 0.53–0.93 vs Kokoro RTF 4.39 (compose 주석) | 2026-12-03 | 컨테이너 재생성만 남음 |
| 배포 컨테이너 상태 | `docker inspect pocobox-stt`, `/health`, `pip show sherpa_onnx` (현장) | Compose v5.7.2, sherpa 2.0.3 | 2026-12-03 | stale env 원인 규명 |
| 기준선/제약 | AGENTS.md (현장) | 현장 | 2026-12-03 | 모델 핀·오디오 경로·테스트 관례 준수 |

---

## 한국어 요약

1차 리포트(같은 날)의 보류 항목을 후속 검증한 결과입니다.

- **보고서:** `docs/reports/pipeline-research-2026-12-03-2.md`
- **채택된 변경(1건):** deploy.sh — STT 컨테이너 빌드 실패 시 기존 이미지로 재생성하는 재시도 추가(커밋 `bbeed8f`, push 완료). 2026-12-03 09:08 배포에서 빌드 실패 후 컨테이너가 옛 env(Kokoro 영어 TTS)로 남은 것을 `docker inspect`/`/health`로 확인한 관찰에 근거. 오프라인 테스트 215건 통과.
- **측정 완료:** 영어 TTS(Kokoro) 중앙값 6,834ms — guardrail 5s 초과 재확인. 한국어 TTS(Supertonic-3) 중앙값 2,537ms 통과. 컨테이너 sherpa-onnx 2.0.3 확인(1차 C07 해소). Qwen3.5-0.8B는 기기 실측 기록(0.5 t/s)으로 **기각 확정**.
- **차단(실기기 검증 필요):** 16:05 KST경 기기 접속 두절(mDNS/SSH/USB 모두 무응답)로 이미 병합된 영어 TTS 개선(Supertonic-3 공유, 커밋 `6948a9c`)의 재배포·검증을 실행하지 못함. 기기 복구 후 `./scripts/deploy.sh pocobox` → `/tts` 3회 측정(사전 임계치: 중앙값 ≤3.4s) → 라이브 E2E로 재개.
- **이번 실행에서 커밋·배포하지 않은 코드 변경:** 없음(배포는 차단). 배포 후 보고 갱신 예정.
