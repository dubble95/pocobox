# TODO

## 2026-12-24 후속 실험

- TODO-2026-12-24 (V27): 한국어 ASR 66개 모델 재측정(HF blog xbuzz, Zeroth 457문장 CER, RTX 4090) 검토 결과, 상위권은 Whisper 한국어 파인튜닝(medium/large급)이라 POCO F1 실시간 명령 인식에는 부적합. 후보는 whisper 계열 소형 한국어 파인튜닝 모델의 sherpa-onnx 변환 가능 여부와 실기기 지연/RSS 확인으로 한정한다. 평가 시 in-domain(Zeroth 학습) 모델 점수 부풀림을 분리하는 방법론을 A/B에 적용한다. 출처: https://huggingface.co/blog/xbuzz/korean-asr-66-models-remeasured (2026-12-24 확인, 사용자 지시로 등록). SenseVoice 운영 구성은 변경하지 않는다.

## 2026-12-18 LLM 기술 리서치 후속

- TODO-2026-12-18 (L02): llama.cpp 업그레이드 — v1.2.0 paired A/B는 2026-12-23 **기각 확정**(정확도 동등·p95 +20%로 3.5s 타임아웃 초과·RSS +36%, changelog 2026-12-23 참조, 동일 실험 재시도 금지). 남은 범위: ① v1.2.0 이후 신규 안정 릴리스 감시(2026-12-26 확인: 안정 태그 신규 없음, nightly b13712–b13714만 존재), ② LFM3(arch=lfm3) 등 신규 아키텍처 활성화는 llama.cpp 업그레이드가 전제 조건이며 Alpine aarch64 네이티브 빌드·SHA256 고정·paired 회귀 검증(의도 파싱 A/B + 지연/RSS)이 필요하므로 별도 실험 단위로 진행한다. 빌드 산출물은 `/srv/pocobox/build/llama.cpp-v1.2.0/build-cpu/bin`에 보존됨. 참고 측정: Qwen3-0.6B 교체는 정확도 +12%p이나 p50 4.27s로 timeout(3.5s) 초과 기각(`docs/reports/pipeline-research-2026-12-18-llm.md` §4), 모델 파일은 `/srv/pocobox/models/qwen3-0.6b-q4_k_m.gguf`에 보존됨. — 등록 2026-12-18, 마지막 확인 2026-12-26, 재확인 조건: llama.cpp v1.2.0 이후 신규 안정 릴리스 출시.

## 2026-12-15 후속 실험 (2차)

- TODO-2026-12-15 (D16): Gemini 클라우드 텍스트 fallback 모델 전환 — `gemini-3.5-flash-lite`는 2026-12-26 paired A/B(32건×2모델, 운영 `_http_json` 1회 재시도 포함, 라운드·모델 순서 교대)로 **기각 확정**: 정확도 29/32 vs 현행 3.1 30/32(ctx 후속 1건 열위), HTTP/JSON 오류 0/0(12-15의 503 우세는 미재현), 성공 p50 861.6ms vs 752.8ms(+14.5% 느림, p95 1268.8ms vs 1086.5ms) — 12-15 관측 지연 우위(1671 vs 5622ms) 미재현, 사전 판정 기준(정확도 열위 없음 + 오류율 가드레일 + 지연 이득) 전부 미충족. 상세는 changelog 2026-12-26, 동일 실험 재시도 금지. 남은 과제: 현행 `gemini-3.1-flash-lite` 폐지(2027-05-07, 공식 deprecations) 전 대체 모델 선정·paired 검증(전환 시 로컬 우선·텍스트 전용 fallback·구조화 JSON 검증 유지). — 등록 2026-12-15, 마지막 확인 2026-12-26, 재확인 조건: 2027-04 이후 폐지 임박 또는 신규 후보 모델 출시.
- TODO-2026-12-15 (V26): 호출부호 확인 청크/게이트 튜닝 재평가. 실기기 wake clip replay에서 `confirm_chunks=1`은 중앙값 지연 이득이 없고(1800ms 동일) FP가 증가(14→19)해 기각했으며, 녹음 클립은 트리거 직전 2초 링 버퍼만 포함해 격리 재생 recall이 낮고 Vosk 상태 순서 의존성이 커 절대 지표로 부적합했다. 라이브 리스너와 동일한 연속 스트림 replay(긴 배경음 포함)와 24시간 telemetry의 quiet TV 오탐(7건)을 기준으로 confirm/gate 후보를 재실험한다. 그 전까지 운영 `VOICE_WAKE_CONFIRM_CHUNKS=2`·동적 게이트를 유지한다.

## 2026-12-15 후속 실험

- TODO-2026-12-15 (D13): OpenAI fallback 모델 마이그레이션. `gpt-4o-mini`는 2027-01-14, `gpt-4o-mini-transcribe`는 2027-02-26 폐지 예정이므로 `gpt-6-luna` 및 `gpt-transcribe`/`gpt-live-transcribe`로 사전 전환을 계획·검증한다. 공식 deprecations 문서: https://developers.openai.com/api/docs/deprecations (2026-12-15 확인). 로컬 우선·텍스트 전용 cloud fallback 정책은 유지하고, 전환 후 음성 명령 회귀와 `/health`·`/ready`·dry-run을 재검증한다. — 2026-12-15 공식 transcription 가이드에서 `gpt-transcribe`/`gpt-live-transcribe`는 기존 단수 `language` 대신 복수 `languages`를 사용하고, 모델 ID만 바꿔도 기능이 보존되지 않는다는 점을 확인했다. 실기기 `OPENAI_API_KEY`는 비어 있어 후보 모델 접근성·응답 스키마·한/영 명령 품질·지연·비용 paired 검증이 불가능하므로 **blocked**로 보류한다. API 자격 증명 확보 후 `gpt-6-luna` Chat Completions JSON 모드와 `gpt-transcribe` 파일 업로드 파라미터를 코드에서 대응하고 대표 명령 A/B를 통과하기 전까지 현행 모델 기본값과 로컬 우선 정책을 변경하지 않는다.
- TODO-2026-12-15 (D14): postmarketOS v26.12(Alpine 3.25) 경로 및 Firefox ESR 백포트 갱신 계획. — 2026-12-15 공식 Alpine 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24·v3.25 모두 153.8.0-r0이므로 **blocked/deferred**다. — 2026-12-22 v3.24·v3.25 커뮤니티에 ESR 153.9.0-r0 배포를 확인했고, OS 업그레이드 없이 v3.24 패키지 업데이트만으로 ESR 부분을 해소함(changelog 2026-12-22). kiosk `/display`·`/health`·cage/Firefox 자동 복구까지 검증 완료. 남은 것은 v26.06→v26.12 전체 OS 마이그레이션 자체로, 별도 검증된 부팅 복원 경로가 확보된 뒤 대규모 변경 단위로만 진행한다. — 등록 2026-12-15, 마지막 확인 2026-12-22, 재확인 조건: 부팅 복원 경로 확보 또는 pmOS v26.12 정식 안정화.

## 2026-12-14 후속 실험


## 2026-12-08 후속 실험


## 2026-12-11 후속 실험

- TODO-2026-12-11 (V22): sherpa-onnx **다음 릴리스(2.0.5 이상)**가 나오면 ① Supertonic 비유한 duration/파형 길이 가드(PR #4258)와 ② FireRedVAD(PR #4467)를 격리 컨테이너로 paired A/B한다. 현재 운영 2.0.4에는 미포함이며, STT/TTS 회귀·지연·RSS를 측정해 Supertonic 가드만 효과가 있으면 그것만, FireRedVAD는 별도 VAD 실험으로 분리한다. SenseVoice 모델·언어·cpuset은 고정 유지. — 2026-12-11 GitHub Releases와 PyPI의 최신 버전이 모두 2.0.4임을 재확인했다. PR #4258·#4467과 후속 FireRedVAD C++ runtime(PR #4476)은 master에만 있고 2.0.5 이상 안정 릴리스가 없으므로 **blocked**: 미출시 master를 대신 빌드하지 않고 격리 paired A/B도 실행하지 않았다. 실기기 운영 컨테이너는 sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`을 그대로 유지하며, 다음 안정 릴리스가 나오면 원래 실험을 재개한다. — 2026-12-15 PyPI 최신 2.0.4와 GitHub v2.0.4(2026-12-09)를 재확인했고 PR #4258/#4467/#4476은 병합됐지만 v2.0.5+ 안정 릴리스는 여전히 없다. **blocked 유지**: master 빌드·미검증 모델 교체 없이 현행 컨테이너를 유지한다. — 2026-12-22 PyPI·GitHub 재확인: 최신 2.0.4(2026-12-09) 유지, blocked 유지(등록 2026-12-11, 마지막 확인 2026-12-22, 재확인 조건: sherpa-onnx 2.0.5+ 안정 릴리스). — 2026-12-26 부수 확인: GitHub Releases에 v2.0.4 이후 안정 릴리스 여전히 없음(nightly·모델 릴리스만 존재), blocked 유지(마지막 확인 2026-12-26로 갱신).

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다. — 2026-12-15 공식 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24/aarch64는 여전히 153.8.0-r0만 제공해 **blocked**다. v3.25도 동일 버전이라 대체 경로가 없으며 저장소 혼합·수동 설치·OS 업그레이드는 적용하지 않았다. — 2026-12-22 v3.24 커뮤니티에 153.9.0-r0 배포를 확인해 `sudo apk add --upgrade firefox-esr`로 업데이트하고 kiosk 재기동·`/display`·`/health`·failed unit 0까지 검증 완료. changelog 2026-12-22로 이관, TODO 해제.
