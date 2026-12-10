# TODO

## 2026-12-08 후속 실험

- TODO-2026-12-08 (D04): Gemini 3.1 Flash-Lite structured outputs를 **로컬 스키마·허용 intent 검증과 텍스트 전용 fallback을 유지한 상태**로 A/B. 현재 rule fast-path를 우회하는 비율, 스키마 위반률, `answer_qa`/`unknown` 오분류, 일일 호출 수와 RPM 제한 변화를 측정하고 오분류 증가나 불필요한 클라우드 호출 증가가 있으면 롤백. — 2026-12-08 실기기에서 rule fast-path 163/169(96.45%)와 잔여 meaningful cloud 후보 2건을 확인했고, 현행 2회 재시도 정책으로 baseline/candidate 각 6쌍을 호출했으나 양쪽 모두 성공 0/6(503 high demand 및 12초 read timeout)였다. 성공 응답이 없어 스키마 위반·오분류·지연을 비교할 수 없으므로 **blocked**로 보류했고 운영 코드·한도·인증은 변경하지 않았다. Gemini 3.1 Flash-Lite의 정상 응답이 복구된 뒤 동일 paired 실험을 재개해야 한다.
- TODO-2026-12-08 (V15): Kiwi/kiwipiepy 0.25 fuzzy 교정을 기존 Jamo·2회 확인 learner 대비 **shadow-only**로 평가. 공식적으로 분석 속도가 2배 이상 느려질 수 있으므로 추가 p95·RSS와 confirmed corrections, 정상 문장 false-rewrite, 카테고리별 성공률을 측정. Python 3.14/aarch64/musl 소스 빌드 확인 전 도입 금지, blind quiz에는 어떤 경우에도 적용 금지. — 2026-12-08 PyPI에서 0.25.0이 `critical bug` 사유로 yanked된 것을 확인했다. 실기기 소스 빌드는 `-j3`에서 `CoNgramModel.cpp` 컴파일러 SIGKILL로 실패했고, `-j1` 재시도는 약 36분 빌드 후 Python 확장 링크 전 `PyUtils.h:30:10: fatal error: Python.h: No such file or directory`로 실패했다. **blocked**: 호환 개발 헤더와 안전한 빌드 방법 및 yanked 해제 버전 검토 전에는 fuzzy 성능 측정·운영 도입을 하지 않는다. 기존 Jamo learner·blind quiz·배포는 변경하지 않았다.

## 2026-12-09 후속 실험

- TODO-2026-12-09 (D10): Firefox ESR 153.9.0 보안 패치를 **Alpine v3.24/aarch64 공식 패키지로만** 업데이트. Mozilla `mfsa2026-138`은 high impact 수정 다수를 포함하지만, 2026-12-09 기준 공식 v3.24 패키지와 기기 `apk policy` 모두 153.8.0-r0만 제공해 **blocked**다. v3.25 저장소 혼용·수동 tarball 설치·OS 전체 업그레이드는 금지한다. 공식 v3.24에 153.9.0-r0 이상이 배포되면 동일 ESR 패키지만 업데이트하고 kiosk 자동 기동, `/display` Now Playing·SSE, `/dashboard`, 터치/회전, Firefox/cage 자동 복구를 검증한다.

## 2026-12-10 후속 실험

- TODO-2026-12-10 (V19): PulseAudio 17.0-r7의 `pa_memexport_put()` assertion ABRT 원인 조사. 2026-12-10 00:23:18 UTC에 `memblock.c:1504`에서 크래시했고, 직후 클라이언트 autospawn 경합은 별도 수정(`634a83d`)으로 제거했지만 크래시 자체는 미해결이다. kiosk/Firefox·Squeezelite 재시작과의 연관성을 coredump 백트레이스와 재현으로 확인하고, upstream/Alpine의 기존 수정 여부를 먼저 조사한다. 임의 major 업그레이드나 PipeWire 전환은 하지 말고, 반복 재시작·내장 mic/speaker·USB DAC·YouTube/PA 경로 회귀와 전체 테스트를 통과하는 최소 수정만 채택한다.
- TODO-2026-12-10 (V20): sherpa-onnx 2.0.4를 2.0.3 운영 컨테이너와 **격리 paired A/B**. 2026-12-09 정식 릴리스에 Supertonic NFKD 전처리와 reference-compatible chunking이 포함됐다. SenseVoice 2024-07-17 INT8 모델·`lang=ko`는 고정하고, STT 전사/CER·의도·p50/p95가 회귀하지 않는지 먼저 확인한다. TTS는 full-width `！？`, emoji, `www.example.com`, `3.14`, `U.S.`, `e.g.`, 인용부호와 한국어/영어 문장에서 텍스트 전처리·첫 오디오 p50/p95·성공률·RSS를 비교한다. warmup 후 각 5쌍, 명확한 정확도 이득과 허용 가능한 지연/자원 결과가 없으면 2.0.3 유지. 운영 모델 교체·주요 의존성 업그레이드 금지, 실험 이미지/임시 모델은 종료 시 정리한다.
