# TODO

## 2026-12-18 LLM 기술 리서치 후속

- TODO-2026-12-18 (L02): llama.cpp v1.2.0(2026-12-16 안정 릴리스, ggml v1.3.0) 업그레이드 평가. 실기기 b9564 대비 대폭 최신으로, `pocobox-llama.service` 주석대로 LFM3(arch=lfm3) 등 신규 아키텍처 활성화의 전제 조건이다. Alpine aarch64 네이티브 빌드·SHA256 고정·회귀 검증(의도 파싱 paired A/B + 지연/RSS)이 필요하므로 별도 실험 단위로 진행한다. 출처: https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 (2026-12-18 확인). 관련 측정: Qwen3-0.6B 교체는 정확도 +12%p이나 p50 4.27s로 timeout(3.5s) 초과 기각(`docs/reports/pipeline-research-2026-12-18-llm.md` §4), 모델 파일은 `/srv/pocobox/models/qwen3-0.6b-q4_k_m.gguf`에 보존됨. — 2026-12-19 시도: v1.2.0 릴리스 존재 재확인했으나 실기기 미접속(mDNS 해석 실패, SSH 172.30.1.17:22 타임아웃)으로 빌드·paired A/B 재시도 불가 — **blocked 유지**, 기기 복구 후 진행.

## 2026-12-17 후속 실험

- TODO-2026-12-17 (M01): pocobox-stt 컨테이너 메모리 증가 조사. 2026-12-17 실기기에서 컨테이너 가동 8시간 시점 RSS 1.30GB 확인(AGENTS.md 문서 기준 ~385MB, 12-17 D20 재빌드 직후 측정치 672MB 대비 증가). SenseVoice 2024-07-17 INT8·sherpa-onnx 2.0.4·`lang=ko`·`cpuset=4-7`은 고정 제약을 유지한 채, 24시간 RSS/CPU 추이 측정과 재시작 주기·sherpa-onnx 에디터 할당 관련 업스트림 이슈 조사를 먼저 수행한다. 컨테이너 재생성 같은 운영 조치는 원인 확인 후에만 진행한다. — 2026-12-17 심야 조사 결과(`docs/reports/pipeline-research-2026-12-17-3.md`): 1.30GB는 단조 증가가 아니라 activity 피크로 재측정됨(무재시작 상태에서 895MB까지 하락 후 안정). 업스트림 k2-fsa/sherpa-onnx#4138(ORT arena retention)은 격리 실험 3종(STT 24clip·200 unique shape, Supertonic TTS 120합성)에서 재현되지 않아 `EnableCpuMemArena=0` workaround 기각(latency도 악화). thread-per-request 파편화만 방향성 증거(`MALLOC_ARENA_MAX=2`에서 증가 +12.7→+3.8MB, live 증가량의 ~1/10)라 원인 미확정 — 컨테이너 설정·재생성 변경 없음. 15분 주기 RSS/CPU 샘플러(`pocobox-stt-rss-sampler.timer`→`/srv/pocobox/logs/stt_rss_samples.csv`, 기기 로컬 measurement-only) 설치 완료. — 2026-12-18 중간 측정(샘플러 가동 ~10.3h, 12-17 13:43→12-18 00:00 UTC, 42샘플): 14:13~22:44 UTC 약 8.5시간 동안 STT 요청이 유입되는 상태에서 RSS 882MB(903,556KB) ±4KB로 완전 평탄, 22:59 UTC에 ~779MB로 ~100MB 하락 후 안정 — 단조 증가 없음, '활동 연동 변동' 결론 재확인. 사전 등록 임계(24시간+ 데이터)는 아직 미달(10.3h)이므로 다음 실행(12-18 14:00 UTC 이후)에서 24시간+ 데이터로 증가율·변동 범위 확정 후 종결. — 2026-12-19 시도: 기기 오프라인으로 샘플러 CSV(`/srv/pocobox/logs/stt_rss_samples.csv`) 접근 불가 — 24시간+ 확정 측정 재시도 필요. 무한 증가가 확인된 경우에만 `MALLOC_ARENA_MAX=2` 또는 주기 재시작 타이머를 paired 검증 후 검토한다.

## 2026-12-15 후속 실험 (2차)

- TODO-2026-12-15 (D16): Gemini 3.5 Flash-Lite 전환 재평가. 실기기에서 접근 가능함을 확인했고 synthetic 10건 paired 1차에서 정확도 7/10 동일·성공 응답 p50 1671ms vs 5622ms로 더 빨랐지만, 추가 2라운드에서 HTTP 503 오류가 6/22 vs 1/22로 더 잦았다. 운영 `_http_json`의 1회 재시도를 포함한 동일 조건 paired 반복(각 30건 이상)에서 정확도·오류율·p50/p95를 측정해 오류율 가드레일을 통과할 때만 `GEMINI_MODEL` 기본값과 `/etc/pocobox/voice.env`를 전환한다. 전환 시 `gemini-3.1-flash-lite` 폐지 일정(2027-05-07)과 비용·quota를 함께 확인하고 로컬 우선·텍스트 전용 fallback·구조화 JSON 검증을 유지한다.
- TODO-2026-12-15 (V26): 호출부호 확인 청크/게이트 튜닝 재평가. 실기기 wake clip replay에서 `confirm_chunks=1`은 중앙값 지연 이득이 없고(1800ms 동일) FP가 증가(14→19)해 기각했으며, 녹음 클립은 트리거 직전 2초 링 버퍼만 포함해 격리 재생 recall이 낮고 Vosk 상태 순서 의존성이 커 절대 지표로 부적합했다. 라이브 리스너와 동일한 연속 스트림 replay(긴 배경음 포함)와 24시간 telemetry의 quiet TV 오탐(7건)을 기준으로 confirm/gate 후보를 재실험한다. 그 전까지 운영 `VOICE_WAKE_CONFIRM_CHUNKS=2`·동적 게이트를 유지한다.

## 2026-12-15 후속 실험

- TODO-2026-12-15 (D13): OpenAI fallback 모델 마이그레이션. `gpt-4o-mini`는 2027-01-14, `gpt-4o-mini-transcribe`는 2027-02-26 폐지 예정이므로 `gpt-6-luna` 및 `gpt-transcribe`/`gpt-live-transcribe`로 사전 전환을 계획·검증한다. 공식 deprecations 문서: https://developers.openai.com/api/docs/deprecations (2026-12-15 확인). 로컬 우선·텍스트 전용 cloud fallback 정책은 유지하고, 전환 후 음성 명령 회귀와 `/health`·`/ready`·dry-run을 재검증한다. — 2026-12-15 공식 transcription 가이드에서 `gpt-transcribe`/`gpt-live-transcribe`는 기존 단수 `language` 대신 복수 `languages`를 사용하고, 모델 ID만 바꿔도 기능이 보존되지 않는다는 점을 확인했다. 실기기 `OPENAI_API_KEY`는 비어 있어 후보 모델 접근성·응답 스키마·한/영 명령 품질·지연·비용 paired 검증이 불가능하므로 **blocked**로 보류한다. API 자격 증명 확보 후 `gpt-6-luna` Chat Completions JSON 모드와 `gpt-transcribe` 파일 업로드 파라미터를 코드에서 대응하고 대표 명령 A/B를 통과하기 전까지 현행 모델 기본값과 로컬 우선 정책을 변경하지 않는다.
- TODO-2026-12-15 (D14): postmarketOS v26.12(Alpine 3.25) 경로 및 Firefox ESR 백포트 갱신 계획. Alpine v3.24·v3.25 모두 firefox-esr 153.8.0-r0만 제공해 ESR 153.9(high impact)가 차단된 상태이므로, pmOS v26.12 마이그레이션 시 ESR 153.9 이상 확보 여부·kiosk 호환성·자동 복구를 함께 검증한다. — 2026-12-15 공식 Alpine 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24·v3.25 모두 153.8.0-r0이므로 **blocked/deferred**다. v26.06→v26.12 전체 OS 업그레이드는 이번 실행의 대규모 변경 금지 범위에 해당하고 ESR 보안 패치도 해결하지 못하므로 저장소·OS·패키지를 변경하지 않는다. 공식 v3.25에 ESR 153.9 이상이 들어오고 별도 검증된 부팅 복원 경로가 확보된 뒤 kiosk `/display`·`/dashboard`·SSE·터치/회전·Firefox/cage 자동 복구와 서비스 회귀를 함께 검증한다.

## 2026-12-14 후속 실험


## 2026-12-08 후속 실험


## 2026-12-11 후속 실험

- TODO-2026-12-11 (V22): sherpa-onnx **다음 릴리스(2.0.5 이상)**가 나오면 ① Supertonic 비유한 duration/파형 길이 가드(PR #4258)와 ② FireRedVAD(PR #4467)를 격리 컨테이너로 paired A/B한다. 현재 운영 2.0.4에는 미포함이며, STT/TTS 회귀·지연·RSS를 측정해 Supertonic 가드만 효과가 있으면 그것만, FireRedVAD는 별도 VAD 실험으로 분리한다. SenseVoice 모델·언어·cpuset은 고정 유지. — 2026-12-11 GitHub Releases와 PyPI의 최신 버전이 모두 2.0.4임을 재확인했다. PR #4258·#4467과 후속 FireRedVAD C++ runtime(PR #4476)은 master에만 있고 2.0.5 이상 안정 릴리스가 없으므로 **blocked**: 미출시 master를 대신 빌드하지 않고 격리 paired A/B도 실행하지 않았다. 실기기 운영 컨테이너는 sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`을 그대로 유지하며, 다음 안정 릴리스가 나오면 원래 실험을 재개한다. — 2026-12-15 PyPI 최신 2.0.4와 GitHub v2.0.4(2026-12-09)를 재확인했고 PR #4258/#4467/#4476은 병합됐지만 v2.0.5+ 안정 릴리스는 여전히 없다. **blocked 유지**: master 빌드·미검증 모델 교체 없이 현행 컨테이너를 유지한다.

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다. — 2026-12-15 공식 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24/aarch64는 여전히 153.8.0-r0만 제공해 **blocked**다. v3.25도 동일 버전이라 대체 경로가 없으며 저장소 혼합·수동 설치·OS 업그레이드는 적용하지 않았다.
