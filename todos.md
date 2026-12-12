# TODO

## 2026-12-12 후속 실험

- TODO-2026-12-12 (V23): YouTube 신선 스트림 1회 재시도의 실제 복구와 403/지연을 분리 검증. 2026-12-12 관측 24시간 로그에서 `/youtube/media` 206은 92건이었지만 `1F7c8zIhBGg`에서 403/502가 2건 발생했고, `retry-fresh-stream` 이후 해당 영상의 206은 확인되지 않은 채 LMS 오디오 폴백으로 이어졌다. 동일 영상·재생 위치에서 resolve cache hit/miss와 `android_sdkless`/`ios_producer`/default client별 googlevideo fetch 결과를 구분하고, 신선 스트림 재시도 후 video/audio 206·현재 위치 재개·kiosk 계속 재생·보조 viewer 무간섭을 확인한다. resolve p50/p95도 함께 측정하되, yt-dlp/추출기 대규모 교체나 IFrame 복귀는 하지 않는다. 현재는 단발 403과 재시도 후 복구 실패 여부만 관측했을 뿐 원인·재현성은 **미검증**이다.

## 2026-12-08 후속 실험

- TODO-2026-12-08 (D04): Gemini 3.1 Flash-Lite structured outputs를 **로컬 스키마·허용 intent 검증과 텍스트 전용 fallback을 유지한 상태**로 A/B. 현재 rule fast-path를 우회하는 비율, 스키마 위반률, `answer_qa`/`unknown` 오분류, 일일 호출 수와 RPM 제한 변화를 측정하고 오분류 증가나 불필요한 클라우드 호출 증가가 있으면 롤백. — 2026-12-08 실기기에서 rule fast-path 163/169(96.45%)와 잔여 meaningful cloud 후보 2건을 확인했고, 현행 2회 재시도 정책으로 baseline/candidate 각 6쌍을 호출했으나 양쪽 모두 성공 0/6(503 high demand 및 12초 read timeout)였다. 성공 응답이 없어 스키마 위반·오분류·지연을 비교할 수 없으므로 **blocked**로 보류했고 운영 코드·한도·인증은 변경하지 않았다. Gemini 3.1 Flash-Lite의 정상 응답이 복구된 뒤 동일 paired 실험을 재개해야 한다.
- TODO-2026-12-08 (V15): Kiwi/kiwipiepy 0.25 fuzzy 교정을 기존 Jamo·2회 확인 learner 대비 **shadow-only**로 평가. 공식적으로 분석 속도가 2배 이상 느려질 수 있으므로 추가 p95·RSS와 confirmed corrections, 정상 문장 false-rewrite, 카테고리별 성공률을 측정. Python 3.14/aarch64/musl 소스 빌드 확인 전 도입 금지, blind quiz에는 어떤 경우에도 적용 금지. — 2026-12-08 PyPI에서 0.25.0이 `critical bug` 사유로 yanked된 것을 확인했다. 실기기 소스 빌드는 `-j3`에서 `CoNgramModel.cpp` 컴파일러 SIGKILL로 실패했고, `-j1` 재시도는 약 36분 빌드 후 Python 확장 링크 전 `PyUtils.h:30:10: fatal error: Python.h: No such file or directory`로 실패했다. **blocked**: 호환 개발 헤더와 안전한 빌드 방법 및 yanked 해제 버전 검토 전에는 fuzzy 성능 측정·운영 도입을 하지 않는다. 기존 Jamo learner·blind quiz·배포는 변경하지 않았다.

## 2026-12-11 후속 실험

- TODO-2026-12-11 (V22): sherpa-onnx **다음 릴리스(2.0.5 이상)**가 나오면 ① Supertonic 비유한 duration/파형 길이 가드(PR #4258)와 ② FireRedVAD(PR #4467)를 격리 컨테이너로 paired A/B한다. 현재 운영 2.0.4에는 미포함이며, STT/TTS 회귀·지연·RSS를 측정해 Supertonic 가드만 효과가 있으면 그것만, FireRedVAD는 별도 VAD 실험으로 분리한다. SenseVoice 모델·언어·cpuset은 고정 유지. — 2026-12-11 GitHub Releases와 PyPI의 최신 버전이 모두 2.0.4임을 재확인했다. PR #4258·#4467과 후속 FireRedVAD C++ runtime(PR #4476)은 master에만 있고 2.0.5 이상 안정 릴리스가 없으므로 **blocked**: 미출시 master를 대신 빌드하지 않고 격리 paired A/B도 실행하지 않았다. 실기기 운영 컨테이너는 sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`을 그대로 유지하며, 다음 안정 릴리스가 나오면 원래 실험을 재개한다.

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다.
