# TODO

## 2026-12-15 후속 실험

- TODO-2026-12-15 (D13): OpenAI fallback 모델 마이그레이션. `gpt-4o-mini`는 2027-01-14, `gpt-4o-mini-transcribe`는 2027-02-26 폐지 예정이므로 `gpt-6-luna` 및 `gpt-transcribe`/`gpt-live-transcribe`로 사전 전환을 계획·검증한다. 공식 deprecations 문서: https://developers.openai.com/api/docs/deprecations (2026-12-15 확인). 로컬 우선·텍스트 전용 cloud fallback 정책은 유지하고, 전환 후 음성 명령 회귀와 `/health`·`/ready`·dry-run을 재검증한다. — 2026-12-15 공식 transcription 가이드에서 `gpt-transcribe`/`gpt-live-transcribe`는 기존 단수 `language` 대신 복수 `languages`를 사용하고, 모델 ID만 바꿔도 기능이 보존되지 않는다는 점을 확인했다. 실기기 `OPENAI_API_KEY`는 비어 있어 후보 모델 접근성·응답 스키마·한/영 명령 품질·지연·비용 paired 검증이 불가능하므로 **blocked**로 보류한다. API 자격 증명 확보 후 `gpt-6-luna` Chat Completions JSON 모드와 `gpt-transcribe` 파일 업로드 파라미터를 코드에서 대응하고 대표 명령 A/B를 통과하기 전까지 현행 모델 기본값과 로컬 우선 정책을 변경하지 않는다.
- TODO-2026-12-15 (D14): postmarketOS v26.12(Alpine 3.25) 경로 및 Firefox ESR 백포트 갱신 계획. Alpine v3.24·v3.25 모두 firefox-esr 153.8.0-r0만 제공해 ESR 153.9(high impact)가 차단된 상태이므로, pmOS v26.12 마이그레이션 시 ESR 153.9 이상 확보 여부·kiosk 호환성·자동 복구를 함께 검증한다. — 2026-12-15 공식 Alpine 패키지 페이지와 실기기 `apk policy`를 재확인했으나 v3.24·v3.25 모두 153.8.0-r0이므로 **blocked/deferred**다. v26.06→v26.12 전체 OS 업그레이드는 이번 실행의 대규모 변경 금지 범위에 해당하고 ESR 보안 패치도 해결하지 못하므로 저장소·OS·패키지를 변경하지 않는다. 공식 v3.25에 ESR 153.9 이상이 들어오고 별도 검증된 부팅 복원 경로가 확보된 뒤 kiosk `/display`·`/dashboard`·SSE·터치/회전·Firefox/cage 자동 복구와 서비스 회귀를 함께 검증한다.

## 2026-12-14 후속 실험


## 2026-12-08 후속 실험

- TODO-2026-12-08 (D04): Gemini 3.1 Flash-Lite structured outputs를 **로컬 스키마·허용 intent 검증과 텍스트 전용 fallback을 유지한 상태**로 A/B. 현재 rule fast-path를 우회하는 비율, 스키마 위반률, `answer_qa`/`unknown` 오분류, 일일 호출 수와 RPM 제한 변화를 측정하고 오분류 증가나 불필요한 클라우드 호출 증가가 있으면 롤백. — 2026-12-08 실기기에서 rule fast-path 163/169(96.45%)와 잔여 meaningful cloud 후보 2건을 확인했고, 현행 2회 재시도 정책으로 baseline/candidate 각 6쌍을 호출했으나 양쪽 모두 성공 0/6(503 high demand 및 12초 read timeout)였다. 성공 응답이 없어 스키마 위반·오분류·지연을 비교할 수 없으므로 **blocked**로 보류했고 운영 코드·한도·인증은 변경하지 않았다. Gemini 3.1 Flash-Lite의 정상 응답이 복구된 뒤 동일 paired 실험을 재개해야 한다.
- TODO-2026-12-08 (V15): Kiwi/kiwipiepy 0.25 fuzzy 교정을 기존 Jamo·2회 확인 learner 대비 **shadow-only**로 평가. 공식적으로 분석 속도가 2배 이상 느려질 수 있으므로 추가 p95·RSS와 confirmed corrections, 정상 문장 false-rewrite, 카테고리별 성공률을 측정. Python 3.14/aarch64/musl 소스 빌드 확인 전 도입 금지, blind quiz에는 어떤 경우에도 적용 금지. — 2026-12-08 PyPI에서 0.25.0이 `critical bug` 사유로 yanked된 것을 확인했다. 실기기 소스 빌드는 `-j3`에서 `CoNgramModel.cpp` 컴파일러 SIGKILL로 실패했고, `-j1` 재시도는 약 36분 빌드 후 Python 확장 링크 전 `PyUtils.h:30:10: fatal error: Python.h: No such file or directory`로 실패했다. **blocked**: 호환 개발 헤더와 안전한 빌드 방법 및 yanked 해제 버전 검토 전에는 fuzzy 성능 측정·운영 도입을 하지 않는다. 기존 Jamo learner·blind quiz·배포는 변경하지 않았다.

## 2026-12-11 후속 실험

- TODO-2026-12-11 (V22): sherpa-onnx **다음 릴리스(2.0.5 이상)**가 나오면 ① Supertonic 비유한 duration/파형 길이 가드(PR #4258)와 ② FireRedVAD(PR #4467)를 격리 컨테이너로 paired A/B한다. 현재 운영 2.0.4에는 미포함이며, STT/TTS 회귀·지연·RSS를 측정해 Supertonic 가드만 효과가 있으면 그것만, FireRedVAD는 별도 VAD 실험으로 분리한다. SenseVoice 모델·언어·cpuset은 고정 유지. — 2026-12-11 GitHub Releases와 PyPI의 최신 버전이 모두 2.0.4임을 재확인했다. PR #4258·#4467과 후속 FireRedVAD C++ runtime(PR #4476)은 master에만 있고 2.0.5 이상 안정 릴리스가 없으므로 **blocked**: 미출시 master를 대신 빌드하지 않고 격리 paired A/B도 실행하지 않았다. 실기기 운영 컨테이너는 sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`을 그대로 유지하며, 다음 안정 릴리스가 나오면 원래 실험을 재개한다.

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다.
