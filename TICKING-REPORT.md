# PocoBox 틱틱 소리 재발 방지 보고서 (TICKING-REPORT.md)

**작성일:** 2026-12-26 (KST)
**작성자:** Agent (Code Mode)
**관련 이슈:** 사용자 신고 "지금 포코박스 틱틱 거리는데 무슨 문제가 있어?" / "재발되지 않게 구조를 개선해줘"

---

## 1. 원인 확정 근거

실기기 관찰(evidence)과 코드 검토를 통해 두 가지 경로가 틱틱 소리의 주 원인으로 확정됨.

### 원인 A: AEC3 적응 지연(adaptive delay)의 수시 뒤집힘 (`jitter`)

`services/voice_control/audio_aec.py` `AdaptiveDelayEstimator`가 0ms↔10ms 사이를 수 초 간격으로 계속 뒤집힘.
관측 로그:
- `aec3_adaptive_delay`: current 10ms, source=pulse, confidence 0.7, prominence 0.13
- `source_delays {pulse:10, vis:321}`
- journal에서 Adaptive AEC3 delay가 0ms↔10ms로 수 초 간격 뒤집힘 (prominence 0.08~0.34, 낮음)

지연 변경 시 WebRTC AEC3 필터 상태가 리셋되며, 이 순간 오디오 파이프라인에 클릭/틱이 삽입됩니다. prominence/confidence가 낮은 상태에서의 지연 변경은 의미 있는 보정이 아닌 노이즈에 의한 진동이므로 억제 대상이 됩니다.

### 원인 B: PulseAudio 모니터 레퍼런스 FIFO 언더런/리부팅 폭주

관측 로그:
- `pulse_reference`: active, source=alsa_output.usb-Burr-Brown...analog-stereo.monitor
- `fifo_underruns=15635`, `zero_padding_frames=5003200`, `fifo_overflow_frames=3231416`, `restarts=986`

`PulseMonitorReferenceClient.pull_16k_stereo()`에서 FIFO에 데이터가 부족할 때 무음(zero-padding)을 채워 반환함. 무음 삽입 구간과 음성 구간 간의 경계에서 단계 불연속이 생겨 클릭/틱이 발생. `restarts=986`은 `parecord` 프로세스가 반복 중단/재시작됨을 의미하며, 재시작 시 FIFO가 초기화되어 추가 언더런이 발생하는 악순환.

### 배제된 후보
- **ducking / chime / TTS / 볼륨 변경**: 이벤트 기반으로 발생하며 주기적이지 않음. 관측된 "수 초 간격" 패턴과 불일치.
- **Firefox kiosk MSE 재생 버퍼 underrun**: health가 정상이고, kiosk 재생 버퍼 underrun 카운터가 음성 경로와 직접 연계되지 않음.
- **kernel arm-smmu context fault**: 관련성 미확인(관측 시점과 틱 발생 시점의 상관관계 불명확).

---

## 2. 변경 파일

### `services/voice_control/audio_aec.py`

#### 2.1 `AdaptiveDelayEstimator` — 지연 변경 히스테리시스
- 생성자 파라미터 추가: `min_hold_sec` (기본 3.0초), `min_delta_ms` (기본 10ms)
- 신규 상태: `_last_change_time`, `delay_change_count`, `delay_suppressed_count`
- `feed()`에서 신규 지연 적용 전 다음 조건을 모두 확인:
  1. confidence/prominence가 임계치 이상 (기존 로직, 유지)
  2. 변경 폭이 `min_delta_ms` 이상 (작은 지터는 억제)
  3. 이전 변경으로부터 `min_hold_sec` 이상 경과 (수 초 간격 뒤집힘 방지)
- 조건 불충족 시 `delay_suppressed_count` 증가 및 변경 보류
- `status_dict()`에 `delay_change_count`, `delay_suppressed_count`, `min_hold_sec`, `min_delta_ms` 노출
- `set_source()` / `set_manual_delay()`에서 `_last_change_time` 리셋(출처 전환/수동 지정은 즉시 적용)

#### 2.2 `PulseMonitorReferenceClient` — 재시작 백오프/상한 + degraded
- 생성자 파라미터 추가: `max_restarts` (기본 10), `restart_backoff_sec` (기본 5.0초)
- 신규 상태: `_last_restart_time`, `restart_give_up`
- `_start()`에서:
  - `restarts >= max_restarts`이면 재시작 포기(`restart_give_up=True`), 경고 로그 출력
  - 재시작 간 `restart_backoff_sec` 미경과 시 재시작 보류(타이트한 루프 방지)
- `status_dict()`에 `max_restarts`, `restart_backoff_sec`, `restart_give_up`, `degraded` 노출
  - `degraded` = `restart_give_up` OR `fifo_underruns > 1000` OR `zero_padding_frames > 500000`

#### 2.3 `SqueezeliteVisClient` — degraded 상태
- `reference_status()`에 `degraded` 필드 추가
  - `fifo_underruns > 1000` OR `zero_padding_frames > 500000` OR `fifo_overflow_frames > 1000000`

### `services/voice_control/continuous_listener.py`

- `AdaptiveDelayEstimator` 생성 시 `VOICE_AEC3_MIN_HOLD_SEC` (기본 3.0), `VOICE_AEC3_MIN_DELTA_MS` (기본 10) 환경 변수 전달
- `status_dict()`에 `audio_degraded` 필드 추가
  - `pulse_reference.degraded` 또는 `vis_reference.degraded` 중 하나라도 참이면 참
- `/health` 엔드포인트를 통해 `audio_degraded`가 노출되어 운영 시 감시 가능

### `tests/test_voice_dsp_and_ducking.py`

신규 테스트 6개:
1. `test_adaptive_delay_hysteresis_suppresses_small_flips` — min_delta_ms 이하 변경 억제
2. `test_adaptive_delay_hysteresis_applies_large_change` — 의미 있는 변경은 적용
3. `test_adaptive_delay_hysteresis_enforces_min_hold_sec` — min_hold_sec 내 재변경 억제
4. `test_adaptive_delay_hysteresis_status_dict` — 상태 사전에 신규 카운터 노출 확인
5. `test_pulse_monitor_reference_restart_backoff` — 재시작 백오프/상한 동작 확인
6. `test_pulse_monitor_reference_degraded_status` — degraded 플래그 확인
7. `test_continuous_listener_status_audio_degraded` — audio_degraded 통합 판정 확인

---

## 3. 테스트 결과

전체 오프라인 테스트 스위트 실행:

```
Ran 405 tests
Failures: 0
Errors: 2 (사전 존재, Python 3.9 assertNoLogs 미지원 — test_background_verifier 관련, 본 변경과 무관)
Skipped: 4 (POCOBOX_LIVE=1 미설정으로 인한 라이브 E2E)
```

- 기존 실패와 구분: 본 변경으로 인해 **신규 실패/에러 없음**.
- `test_background_verifier`의 2개 에러는 Python 3.9에서 `unittest.TestCase.assertNoLogs`를 지원하지 않아 발생하는 사전 존재 문제로, 본 변경 파일과 무관함(변경 전에도 동일하게 실패함).

---

## 4. 배포 (실기기)

**현재 환경:** macOS 개발 호스트. `./scripts/deploy.sh pocobox` 실행 및 실기기 관찰은 이 환경에서 수행할 수 없음.

**배포 시 수행할 단계 (실기기에서):**
1. 배포 전 현재 재생 상태 기록 (현재 재생 중인 곡, kiosk 큐 인덱스, 볼륨)
2. `./scripts/deploy.sh pocobox` 실행 (배포 스크립트가 테스트 게이트를 자동 실행)
3. 배포 후 같은 곡 이어재생 시도
4. 내장 스피커 설정은 건드리지 않음 (제약 준수)
5. 배포 후 5분 이상 관찰:
   - 배포 전: `fifo_underruns=15635`, `restarts=986`, AEC delay flip 0ms↔10ms (수 초 간격)
   - 배포 후: `fifo_underruns` 증가율, `restarts` 증가율, AEC delay flip 빈도를 배포 전과 비교
   - `/health` 응답의 `audio_degraded`가 `false` 유지 여부 확인

**환경 변수 권장 설정 (실기기 `/etc/pocobox/voice.env`):**
```
VOICE_AEC3_MIN_HOLD_SEC=3.0
VOICE_AEC3_MIN_DELTA_MS=10
```

---

## 5. 커밋

- 커밋 메시지: `fix(aec3): suppress ticking from delay jitter and reference underrun storms`
- 푸시 금지(지침 준수): `main` 브랜치로 푸시하지 않음
- 기존 미커밋 변경(`todos.md` 등)은 건드리지 않음

---

## 6. 남은 위험

| 위험 | 설명 | 완화책 |
|------|------|--------|
| PulseAudio 모니터 소스 변경 시 `restarts` 재계산 | `VOICE_PULSE_MONITOR_SOURCE` 변경 또는 sink 상태 변경 시 `_start()`가 호출되어 `restarts`가 증가함 | `max_restarts`(기본 10) 초과 시 `restart_give_up`로 degraded 처리 |
| AEC 지연이 진정으로 최적값에서 멈춤 | `min_hold_sec=3.0` 동안 실제 지연 변화가 있어도 반영 지연 가능 | `min_delta_ms=10`으로 의미 있는 변화만 반영; 필요시 환경 변수로 조정 |
| `fifo_underruns` 임계값(1000) 기준의 적절성 | 관측값 15635 대비 보수적 기준 | 운영 중 `/health` 모니터링으로 임계값 조정 검토 |
| kernel arm-smmu context fault | 관련성 미확인. 재발 시 별도 조사 필요 | 본 변경과 무관, 별도 이슈로 추적 |
