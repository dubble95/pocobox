# TODO

## 2026-12-08 후속 실험

- TODO-2026-12-08 (D04): Gemini 3.1 Flash-Lite structured outputs를 **로컬 스키마·허용 intent 검증과 텍스트 전용 fallback을 유지한 상태**로 A/B. 현재 rule fast-path를 우회하는 비율, 스키마 위반률, `answer_qa`/`unknown` 오분류, 일일 호출 수와 RPM 제한 변화를 측정하고 오분류 증가나 불필요한 클라우드 호출 증가가 있으면 롤백.
- TODO-2026-12-08 (D05): `/health` liveness와 LMS/STT 필수 의존성 readiness를 분리하는 후보를 실기기에서 검증. 현재 `/health` 항상 200 동작의 호출자를 먼저 확인하고, 기존 `/health` 하위호환을 유지하면서 별도 readiness 경로를 추가할지 결정. 정상/의존성 장애 주입 시 상태 코드·복구·서비스 재시작 정책을 확인하기 전 systemd 자동 재시작에는 연결하지 말 것.
- TODO-2026-12-08 (D06): 대시보드 hidden 탭에서만 10초 telemetry/music 폴링을 멈추는 Page Visibility API 후보를 측정. SSE·화면 표시·재노출 즉시 갱신은 유지하고 kiosk/일반 브라우저에서 CPU·HTTP 요청 수·I/O 감소와 표시 신선도를 비교. 실측 이득이 없으면 적용하지 말 것.
- TODO-2026-12-08 (D08): 배포 전 staged Python `compileall` 게이트 후보를 대상 Python 3.14와 동일한 환경에서 검증. 정상 파일 통과와 의도적 구문 오류 거부, 실패 시 기존 서비스 무중단을 확인한 뒤에만 배포 스크립트에 추가하고 전체 오프라인 테스트를 유지.
- TODO-2026-12-08 (D09): Gemini API 키를 URL query에서 `x-goog-api-key` 헤더로 옮기는 보안 후보를 비밀값 비노출 상태로 검토. 현재 키 종류·제한/IAM 권한·live 로그를 확인하고 텍스트 전용 fallback·일일 한도·오류 처리 회귀를 측정하기 전 키를 회전하거나 인증 정책을 바꾸지 말 것.
- TODO-2026-12-08 (D07): 버전 변경 없는 공급망 재현성 개선으로 `pip` hash-checking·Docker digest·sherpa checksum 기록을 검토. 모든 요구·전이 의존성 exact pin과 hash가 확보된 경우에만 CI 단계를 추가하고, 기존 배포 digest와 이미지 바이너리는 변경하지 말 것.
- TODO-2026-12-08 (V09): 음악 중 `poco ya` 오탐을 줄이기 위해 Vosk `SetPartialWords`의 partial 단어 신뢰도를 **shadow 판정으로만** 평가. 현재 24시간 TP 2/FP 10이고 보존 표본은 TP 40/FP 98이다. SNR 4.5는 TP 22/40만 남겨 기각했으므로 재사용하지 말 것. 기존 Vosk 모델·문법·트리거와 최종 confidence 경로는 유지하고, 같은 클립에서 TP/FN/FP/TN·검출 p50/p95·CPU를 비교한 뒤 TP 재현율 회귀가 없고 FP가 명백히 감소할 때만 최소 적용. 근거: Vosk 0.3.50 공식 API, `docs/reports/pipeline-research-2026-12-08.md`.
- TODO-2026-12-08 (V10): WebRTC AEC3 고정 `stream_delay=150ms`를 실제 DAC→실내→마이크 지연과 비교하는 좁은 범위 paired A/B. 150ms control을 보존하고 음악-only 잔여 echo, AEC3 reduction, FIFO underrun/overflow/zero-padding, wake TP/FP, 한국어 명령 정확도를 측정. 10ms 프레임·direct ALSA·VISEXPORT 분리와 현재 상태형 리샘플러는 변경하지 말 것.
- TODO-2026-12-08 (V11): SenseVoice clean miss 후 raw bandpass를 순차 디코딩하는 wake 확인 경로에 `decode_streams()` 배치 후보를 실기기 A/B. 동일 2024-07-17 INT8 모델·`lang=ko`·ITN·sherpa-onnx 2.0.3 유지. clean-hit와 raw-hit의 전사 동등성, end-to-end p50/p95, SD845 CPU/RSS, false wake를 함께 보고 평균 부하 증가가 크거나 전사가 달라지면 롤백.
- TODO-2026-12-08 (V12): 44.1kHz VISEXPORT 선형보간을 SpeexDSP 1.2.1 상태형 대역제한 리샘플러와 비교하는 네이티브 실험. 이미 위상·잔여 프레임은 보존되므로 “상태 유지 추가”를 개선으로 주장하지 말 것. 44.1/48/96kHz impulse 연속성·프레임 수·필터 지연·underrun/overflow·AEC·wake/STT·CPU를 측정하고 기존 구현 롤백을 보존. USB DAC 재생 경로는 변경 금지.
- TODO-2026-12-08 (V13): Silero VAD 6.3을 dynamic post-duck VAD의 **shadow 신호**로만 평가. `wake_cmd_floor` 대체 금지. duck 18% 음악·무음·TV·잡음·짧은 한국어 명령에서 truncation, 4.8초 timeout, 종료 p50/p95, false activation, CPU/RSS를 비교하고 aarch64/musl/Python 3.14 실행 가능성을 먼저 확인. 미검증 모델을 운영 경로에 적용하지 말 것.
- TODO-2026-12-08 (V14): RNNoise 0.2 little 모델을 기본 모델과 shadow A/B. quiet/paused 경로 CPU 절감 가설만 평가하고 한국어 자음·명령 정확도·wake TP/FP·음성 왜곡·무음/잡음 억제·RSS를 측정. wake에 RNNoise를 새로 적용하거나 AEC 활성 STT 경로 원칙을 바꾸지 말고, 모델 로딩/해제 수명을 검증하기 전 운영 적용 금지.
- TODO-2026-12-08 (V15): Kiwi/kiwipiepy 0.25 fuzzy 교정을 기존 Jamo·2회 확인 learner 대비 **shadow-only**로 평가. 공식적으로 분석 속도가 2배 이상 느려질 수 있으므로 추가 p95·RSS와 confirmed corrections, 정상 문장 false-rewrite, 카테고리별 성공률을 측정. Python 3.14/aarch64/musl 소스 빌드 확인 전 도입 금지, blind quiz에는 어떤 경우에도 적용 금지.
- TODO-2026-12-08 (V17): LMS 9.2 native DASH/TIDAL Hi-Res는 안정 이미지와 통합 검증이 확보된 후 현재 9.1.2·TIDAL 1.11.1과 분리 A/B. 공식 PR도 병합 시 통합 검증 부족을 명시했으므로 무검증 업그레이드 금지. CD/Hi-Res 각 20곡의 인증·검색·seek·대기열·시작 지연·끊김·CPU·direct ALSA·VISEXPORT와 현재 digest 롤백을 검증.
- TODO-2026-12-08 (V18): Alpine 3.25·SDM845 7.3.x 커널/DTB는 주요 변경이므로 검증된 boot.img/DTB/모듈 백업과 fastboot 롤백 없이는 적용 금지. 공식 pmaports 커널과 기기 지원 상태를 먼저 확인하고 cold boot 20회, 패널, USB host/DAC, 내장 마이크/스피커, Wi-Fi 재연결, 백라이트를 모두 통과해야 함. OS·커널·LMS·PipeWire 변경을 한 번에 묶지 말 것.
