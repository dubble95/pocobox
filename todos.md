# TODO

## 2026-12-08 후속 실험

- TODO-2026-12-08 (D04): Gemini 3.1 Flash-Lite structured outputs를 **로컬 스키마·허용 intent 검증과 텍스트 전용 fallback을 유지한 상태**로 A/B. 현재 rule fast-path를 우회하는 비율, 스키마 위반률, `answer_qa`/`unknown` 오분류, 일일 호출 수와 RPM 제한 변화를 측정하고 오분류 증가나 불필요한 클라우드 호출 증가가 있으면 롤백. — 2026-12-08 실기기에서 rule fast-path 163/169(96.45%)와 잔여 meaningful cloud 후보 2건을 확인했고, 현행 2회 재시도 정책으로 baseline/candidate 각 6쌍을 호출했으나 양쪽 모두 성공 0/6(503 high demand 및 12초 read timeout)였다. 성공 응답이 없어 스키마 위반·오분류·지연을 비교할 수 없으므로 **blocked**로 보류했고 운영 코드·한도·인증은 변경하지 않았다. Gemini 3.1 Flash-Lite의 정상 응답이 복구된 뒤 동일 paired 실험을 재개해야 한다.
- TODO-2026-12-08 (V12): 44.1kHz VISEXPORT 선형보간을 SpeexDSP 1.2.1 상태형 대역제한 리샘플러와 비교하는 네이티브 실험. 이미 위상·잔여 프레임은 보존되므로 “상태 유지 추가”를 개선으로 주장하지 말 것. 44.1/48/96kHz impulse 연속성·프레임 수·필터 지연·underrun/overflow·AEC·wake/STT·CPU를 측정하고 기존 구현 롤백을 보존. USB DAC 재생 경로는 변경 금지.
- TODO-2026-12-08 (V13): Silero VAD 6.3을 dynamic post-duck VAD의 **shadow 신호**로만 평가. `wake_cmd_floor` 대체 금지. duck 18% 음악·무음·TV·잡음·짧은 한국어 명령에서 truncation, 4.8초 timeout, 종료 p50/p95, false activation, CPU/RSS를 비교하고 aarch64/musl/Python 3.14 실행 가능성을 먼저 확인. 미검증 모델을 운영 경로에 적용하지 말 것.
- TODO-2026-12-08 (V14): RNNoise 0.2 little 모델을 기본 모델과 shadow A/B. quiet/paused 경로 CPU 절감 가설만 평가하고 한국어 자음·명령 정확도·wake TP/FP·음성 왜곡·무음/잡음 억제·RSS를 측정. wake에 RNNoise를 새로 적용하거나 AEC 활성 STT 경로 원칙을 바꾸지 말고, 모델 로딩/해제 수명을 검증하기 전 운영 적용 금지.
- TODO-2026-12-08 (V15): Kiwi/kiwipiepy 0.25 fuzzy 교정을 기존 Jamo·2회 확인 learner 대비 **shadow-only**로 평가. 공식적으로 분석 속도가 2배 이상 느려질 수 있으므로 추가 p95·RSS와 confirmed corrections, 정상 문장 false-rewrite, 카테고리별 성공률을 측정. Python 3.14/aarch64/musl 소스 빌드 확인 전 도입 금지, blind quiz에는 어떤 경우에도 적용 금지.
- TODO-2026-12-08 (V17): LMS 9.2 native DASH/TIDAL Hi-Res는 안정 이미지와 통합 검증이 확보된 후 현재 9.1.2·TIDAL 1.11.1과 분리 A/B. 공식 PR도 병합 시 통합 검증 부족을 명시했으므로 무검증 업그레이드 금지. CD/Hi-Res 각 20곡의 인증·검색·seek·대기열·시작 지연·끊김·CPU·direct ALSA·VISEXPORT와 현재 digest 롤백을 검증.
- TODO-2026-12-08 (V18): Alpine 3.25·SDM845 7.3.x 커널/DTB는 주요 변경이므로 검증된 boot.img/DTB/모듈 백업과 fastboot 롤백 없이는 적용 금지. 공식 pmaports 커널과 기기 지원 상태를 먼저 확인하고 cold boot 20회, 패널, USB host/DAC, 내장 마이크/스피커, Wi-Fi 재연결, 백라이트를 모두 통과해야 함. OS·커널·LMS·PipeWire 변경을 한 번에 묶지 말 것.
