# PocoBox LLM 기술 리서치 — 2026-12-18 (사용자 요청: 새로 나오는 LLM 기술 조사)

## 1. 요약

- **요청 범위:** "LLM 관련해서 새로 나오는 기술들을 리서치해서 시야를 넓혀 달라"는 사용자 요청. 전체 파이프라인 정례 조사(`pipeline-research-2026-12-18.md`)의 LLM 심화판.
- **기준:** `21c8c6a` (clean worktree, `origin/main`과 동일). 오프라인 359건 OK(skip 3) 기준선 유지.
- **현재 LLM 스택(3-tier):** ① `rule_parser`+`semantic_intent` 서브ms 오프라인 → ② 로컬 SLM `qwen2.5-0.5b-instruct-q4_k_m` (llama-server b9564, `:8767`, GBNF 문법 강제 JSON, temp 0, timeout 3.5s) → ③ 클라우드 text-only fallback `gemini-3.1-flash-lite` (OpenAI 미설정).
- **결과:** 채택 0건, **기각 1건(측정 완료)** — Qwen3-0.6B 로컬 SLM 교체 후보는 정확도 +12%p(34/50→40/50)이지만 p50 지연 2,775→4,269ms(+54%)로 운영 timeout(3.5s)을 초과해 기각. 차단 2건(OpenAI 키 부재 D13, Gemini 3.5 전환 paired 미실행 D16), 현행 유지/미검증 다수.
- **핵심 결론:** SD845(ARMv8.0, 5.4GB RAM)에서 0.5B급 이하 dense 모델의 지연 예산(3.5s)은 이미 타이트하며, 파라미터를 키우는 방향(Qwen3-0.6B, LFM2.5-1.2B, EXAONE-4.0-1.2B)은 측정 결과 지연 가드레일을 위반한다. 향후 LLM 개선의 유력 경로는 ① llama.cpp 업그레이드(v1.2.0 안정 릴리스, 2026-12-16) 후 신규 아키텍처(LFM3 등) 재평가, ② 클라우드 모델 전환(D16: `gemini-3.1-flash-lite` → `gemini-3.5-flash-lite`, shutdown 2027-05-07 확정), ③ SLM을 command 의도가 아닌 `answer_qa` 전용 라우팅으로 쓰는 방향이다.

## 2. 조사 대상와 현재 상태

| 영역 | 현재 구현 | 관찰 |
| --- | --- | --- |
| 로컬 SLM 의도 파싱 | Qwen2.5-0.5B-Instruct Q4_K_M (llama-server b9564, `--reasoning off`, GBNF+json_object, `-c 1024 -t 4`, MemoryMax=800M) | p50 ~2.8s(간섭 하), 단위 파일 프로파일 1~6 기록됨 |
| 클라우드 text fallback | `gemini-3.1-flash-lite` (GeminiQuotaTracker, 1회 재시도, 503 처리) | **shutdown 2027-05-07 예정**, 공식 대체 모델 `gemini-3.5-flash-lite` |
| OpenAI fallback | 미설정 (`OPENAI_API_KEY` 빈 값) | D13 blocked 유지 |
| 구조화 출력 | GBNF 문법(`_LOCAL_SLM_GBNF`) + `response_format: json_object` + 파싱 폴백 | 현행 방식이 이미 최신 관행(스키마 강제 디코딩)과 동일 |

## 3. 리서치 후보 및 판정

| ID | 후보 | 출처(접속일 2026-12-18) | 판정 |
| --- | --- | --- | --- |
| L01 | **Qwen3-0.6B-Instruct Q4_K_M** (Apache-2.0, 397MB GGUF) 로컬 SLM 교체 | https://huggingface.co/Qwen/Qwen3-0.6B , https://huggingface.co/unsloth/Qwen3-0.6B-GGUF | **기각(측정 완료)** — §4 |
| L02 | **llama.cpp v1.2.0** 안정 릴리스 (기기 b9564 대비 대폭 최신, ggml v1.3.0, MoE 캐시 개선, server service mode) | https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 (2026-12-16) | **deferred** — Alpine aarch64 네이티브 빌드 재빌드는 주요 의존성 변경. 단위 파일 주석대로 LFM3(arch=lfm3) 활성화의 전제 조건 |
| L03 | **LFM2/LFM2.5** (Liquid AI, edge hybrid Conv+GQA, ko 포함 9개 언어, 공식 GGUF+QAD 양자화) | https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF | **미검증(낮은 우선순위)** — 단위 파일 프로파일 3에 등재된 미측정 항목. L01 결과(0.6B에서 이미 지연 초과)를 감안하면 1.2B는 지연 가드레일 위반 가능성이 높음 |
| L04 | **EXAONE 4.0 1.2B** (LG, 한국어 특화) | https://huggingface.co/LGAI-EXAONE/EXAONE-4.0-1.2B-GGUF | **미검증** — 프로파일 2 등재. 동일 지연 우려 |
| L05 | **Granite 4.0** (IBM, 350M/micro/tiny hybrid MoE, Apache-2.0, GGUF 제공) | https://huggingface.co/ibm-granite/granite-4.0-350m-GGUF | **미검증(관찰)** — 350M은 지연 예산 이내이나 영어 중심 학습, 한국어 의도 파싱 품질 근거 부족 |
| L06 | **Gemini API 갱신**: `gemini-3.1-flash-lite` shutdown 2027-05-07(확정), 대체 `gemini-3.5-flash-lite`; Gemini 4 carbon/neon/hydrogen, Gemini Transcribe 1/Live, 3.8 Flash TTS 신규 | https://aistudio.google.com/docs/deprecations , https://aistudio.google.com/docs/models | **deferred (D16 유지)** — 3.5-flash-lite 전환은 기존 TODO의 503 오류율 가드 통과 조건(30건+ paired) 필요. Transcribe/Live/TTS는 로컬 우선·SenseVoice 고정 정책과 충돌 |
| L07 | **OpenAI**: `gpt-6-luna`, `gpt-transcribe` 등 폐지 일정 대응 | 기존 D13 기록 | **blocked** — `OPENAI_API_KEY` 부재, 접근성 검증 불가 |
| L08 | 구조화 출력 신규 기술(스키마 강제 디코딩의 표준화 등) | llama.cpp GBNF/json_schema 지원 확인 | **keep-current** — 현행 GBNF 방식이 동일 목적을 이미 충족 |

## 4. L01 실험 상세 — Qwen3-0.6B paired A/B (측정 완료)

- **가설:** Qwen3-0.6B가 Qwen2.5-0.5B보다 한국어/영어 의도 파싱 정확도가 높고 지연 예산(3.5s) 내이다.
- **변경 변수 하나:** 모델 파일만 교체 (동일 llama-server b9564, 동일 플래그 `--device none --no-op-offload -c 1024 -t 4 --temp 0.0 --reasoning off`, 동일 CPU pin 4-7).
- **방법:** 운영 코드와 동일한 system prompt + GBNF 문법을 그대로 사용해 기기에서 25 케이스(한/영 명령·now_playing·볼륨·반복·날씨·QA·ambient 오탐 가드·gibberish 가드) × 2라운드 교대(interleaved) 실행, `temp 0`. 테스트 서버는 임시 포트 8768, 종료 후 정리.
- **사전 등록 임계치:** 채택 조건 = 정확도 개선 + p50 ≤ 3,500ms(운영 `LOCAL_LLM_TIMEOUT`) + JSON 유효율 동등 이상.

| 지표 | Qwen2.5-0.5B (현행) | Qwen3-0.6B (후보) | Delta |
| --- | ---: | ---: | ---: |
| 정확도 | 34/50 (68%) | **40/50 (80%)** | +12%p |
| JSON 유효 | 48/50 | 48/50 | 동일 |
| p50 지연 | **2,775ms** | 4,269ms | +54% |
| p95 지연 | **4,534ms** | 7,024ms | +55% |
| max 지연 | **6,091ms** | 26,308ms | +332% |

- **정확도 세부:** Qwen3는 `소리 좀 줄여`(volume_down→play_search 오판), `반복 재생 꺼줘`, `어 그래 밥 먹었어`·`응 그거 맞지`(ambient 오탐) 등 현행의 대부분 오류를 해결하는 대신 `다시 재생해`(resume→pause), `다음 곡으로`(next→now_playing) 2건에서 새 오류를 보임(라운드당 순오류 8→5). 양쪽 모두 `해가 동쪽에서 뜨는 이유는?`에서 max_tokens 절단으로 JSON invalid 1건(동률).
- **판정: 기각.** 정확도 이득은 실재하지만 p50 4.27s가 운영 timeout 3.5s를 이미 초과해 프로덕션에서는 클라우드 fallback로 escalate되어 지연·비용이 오히려 악화된다. max 26.3s 아웃라이어는 간섭 하(운영 llama-server 동시 가동) 관측값이나 어느 경우든 가드레일 위반.
- **후속:** 모델 파일은 `/srv/pocobox/models/qwen3-0.6b-q4_k_m.gguf`(397MB, disk 21% 사용)에 보존 — timeout 완화 또는 `answer_qa` 전용 라우팅 실험 시 재사용 가능.
- **재현:** 테스트 스크립트는 세션 아카이브(`files/slm_ab_test.py`)에 보존, 기기 `/tmp` 산출물은 정리됨. 운영 `:8767` 헬스 정상 확인.

## 5. 채택/검증 결과

채택한 코드 변경이 없다(문서 커밋만). 기기 배포 불필요.

## 6. 남은 기회 (우선순위순)

1. **D16 (기존 TODO):** `gemini-3.5-flash-lite` 전환 paired 검증 — 3.1-flash-lite shutdown(2027-05-07)이 확정되어 기한이 명시적으로 생김. 503 오류율 가드 통과 시 전환.
2. **llama.cpp v1.2.0+ 업그레이드 평가 (L02):** 신규 아키텍처(LFM3)와 성능 개선의 전제. Alpine aarch64 네이티브 빌드·회귀 검증 필요 — 별도 실험 단위.
3. **SLM 라우팅 재설계:** L01 결과, 0.5B급 모델은 command 의도에 충분하고 더 큰 모델은 지연 초과. `answer_qa`/장문 응답 전용 경로에서만 상위 모델(또는 클라우드)를 쓰는 방향이 합리적.
4. **L03/L04/L05 (LFM2.5-1.2B, EXAONE-4.0-1.2B, Granite-4.0-350M):** 지연 가드레일 선(3.5s) 확인 전에는 채택 기대값 낮음. L02 업그레이드 후 재평가.

## 7. 출처

| 주장 | URL | 확인일 |
| --- | --- | --- |
| Qwen3-0.6B 모델 카드(Apache-2.0, 28 layers, thinking/non-thinking) | https://huggingface.co/Qwen/Qwen3-0.6B | 2026-12-18 |
| Qwen3-0.6B Q4_K_M GGUF (397MB) | https://huggingface.co/unsloth/Qwen3-0.6B-GGUF | 2026-12-18 |
| llama.cpp v1.2.0 릴리스 노트 | https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 | 2026-12-18 |
| LFM2.5-1.2B-Instruct GGUF (ko 포함, QAD 양자화) | https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF | 2026-12-18 |
| EXAONE-4.0-1.2B-GGUF | https://huggingface.co/LGAI-EXAONE/EXAONE-4.0-1.2B-GGUF | 2026-12-18 |
| Granite 4.0 350M GGUF | https://huggingface.co/ibm-granite/granite-4.0-350m-GGUF | 2026-12-18 |
| Gemini 모델 목록/폐지 일정 (3.1-flash-lite → 2027-05-07 shutdown, 대체 3.5-flash-lite) | https://aistudio.google.com/docs/deprecations , /docs/models | 2026-12-18 |