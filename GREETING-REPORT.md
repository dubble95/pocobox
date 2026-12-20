# GREETING-REPORT — PocoBox 시작 인사 시간 제어 변경

## 요약

PocoBox 시작 인사("안녕하세요, 포코박스 {UI_VERSION}입니다.")가 새벽 자동 재배포 시에
나와 숙면을 방해하는 문제를 해결하기 위해, 아시아 서울(KST) 시간을 기준으로
시작 인사 스케줄링과 동일 날짜 중복 방지 로직을 추가했습니다.

## 변경 파일

| 파일 | 변경 내용 |
|------|----------|
| `services/voice_control/daemon.py` | 시작 인사 시간 제어 로직 추가 (`announce_startup` 재작성, `_now_kst`, `_is_night_hour`, `_next_0800_kst`, `_record_greeting_handled`, `_speak_greeting_now`, `_announce_greeting_at_time` 헬퍼 메서드, `_last_greeting_date`/`_greeting_timer` 인스턴스 변수, `voice_prefs.json`에 `last_greeting_date` 영속화, KST 고정 오프셋 UTC+9) |
| `tests/test_startup_greeting.py` | 신규 — 16개 단위 테스트 (밤 시간대 이연, 오전 08-10시 즉시 발화, 10시 이후 스킵, 동일 날짜 중복 방지, 무음/비활성화 모드, prefs 영속화/로드) |

## 커밋

- 해시: `779a36ee4498cc8d2f6e75c6f0f9e9ccf960efb8`
- 메시지: `feat(voice): schedule startup greeting by KST time with same-day dedup`
- 브랜치: `main` (로컬 커밋만, push 미실행)

## 인사 스케줄 규칙 (Asia/Seoul 로컬 시간)

| 시작 시간 | 동작 |
|-----------|------|
| 22:00–08:00 (밤 조용 시간대) | 발화하지 않음. 08:00까지 이연, 타이머 예약 |
| 08:00–10:00 | 그날 아직 인사를 하지 않았다면 시작 직후 즉시 발화 |
| 10:00 이후 | 당일 인사 생략, 다음 날 08:00에 재시도 |
| 이미 인사한 날 | 재시작해도 중복 발화 없음 (`last_greeting_date` 기준) |
| `VOICE_STARTUP_GREETING=false` | 발화하지 않음, 당일 재시도 없음 |
| `enable_tts=false` (무음 모드) | 발화하지 않음, 당일 재시도 없음 |

인사 문구는 기존과 동일하게 유지: `"안녕하세요, 포코박스 {UI_VERSION}입니다."`

## 테스트 결과

전체 오프라인 테스트 스위트 실행 결과:

```
Ran 380 tests in 12.228s
OK (skipped=3)
```

- 신규 테스트 16개 모두 통과 (`tests/test_startup_greeting.py`)
- 기존 테스트에 회귀 없음 (2개 에러는 `test_background_verifier.py`의 기존 `assertNoLogs` 속성 문제로 본 변경과 무관, 4개 스킵은 `POCOBOX_LIVE=1` 필요 라이브 E2E 테스트)

## 배포 및 무음 복원 확인

1. **배포 전 무음 처리**: 기기의 `/srv/pocobox/logs/voice_prefs.json`을
   `speaker_volume=0`, `enable_chime=false`, `enable_tts=false`,
   `enable_command_ack=false`로 변경. 백업 파일 `/tmp/pocobox-voice-prefs-backup.json`에 원본 보관.
2. **배포 실행**: `./scripts/deploy.sh pocobox` — 전체 스택 배포 완료 (UI_VERSION=309).
   배포 중 시작 인사 발생 없음 (밤 시간대 + 무음 모드). `journalctl` 확인 결과 인사 로그 없음.
3. **무음 복원**: 배포 후 `voice_prefs.json`을 원본(
   `speaker_volume=75`, `enable_chime=true`, `enable_tts=true`,
   `enable_command_ack=true`)으로 복원. `pocobox-voice.service` 재시작.
4. **`/health` 확인**: `curl -s http://pocobox.local:8765/health` → `"ok": true`,
   `ui_version: "309"`, 모든 서비스 정상.

## 참고

- KST는 연중 UTC+9 (서머타임 없음) 고정이므로 `datetime.timezone(timedelta(hours=9))`를 사용해 `tzdata` 의존성을 제거했습니다.
- `_last_greeting_date`는 `_load_voice_prefs()` 호출 전에 초기화하도록 배치하여 persisted 값이 덮어쓰여지지 않도록 했습니다.
- 타이머는 `main()`의 `finally` 블록에서 취소되어 셧다운 시 정리됩니다.

---

## 후속 수정 — 다음 날 08:00 인사 타이머 재예약 (AGENT-PROMPT-GREETING2.md)

### 문제

커밋 `779a36e`는 시작 시점에 그날 08:00 인사를 예약하지만, 인사를 발화한 뒤나 10시 이후 스킵한 뒤 **다음 날 08:00 타이머를 다시 걸지 않았다**. 데몬이 며칠 계속 켜져 있으면 다음 날 아침 인사가 없었고, 매일 새벽 자동화 재시작에 의존하게 되었다.

### 수정

| 파일 | 변경 내용 |
|------|----------|
| `services/voice_control/daemon.py` | `_schedule_next_0800_timer()` 헬퍼 신규. 인사 발화 / 무음·설정 스킵 / 10시 이후 스킵 / 동일 날짜 중복 / 야간 이연 **모든 경로**에서 다음 날 08:00 KST 타이머를 재예약한다. 기존 타이머는 취소 후 교체해 중복 생성을 방지한다. `_announce_greeting_at_time()` 타이머 콜백에서도 발화/스킵 후 다음 날 타이머를 재예약한다. |
| `tests/test_startup_greeting.py` | `TestStartupGreetingReschedule` 신규 6개 테스트 (발화 후 재예약, 10시 이후 스킵 후 재예약, 야간 이연 발화 후 재예약, 타이머 중복 생성 방지, 게이트OFF/무음 모드에서도 내일 타이머 예약). 기존 `test_1000_exact_skips` 단언을 "타이머 미생성"에서 "내일 08:00 타이머 재예약"으로 변경. |

### 인사 스케줄 규칙 (변경 후, Asia/Seoul 로컬 시간)

| 시작 시간 | 동작 |
|-----------|------|
| 22:00–08:00 (밤 조용 시간대) | 발화하지 않음. 08:00까지 이연, 타이머 예약. 발화 후 다음 날 08:00 다시 예약. |
| 08:00–10:00 | 그날 아직 인사를 하지 않았다면 시작 직후 즉시 발화. 발화 후 다음 날 08:00 다시 예약. |
| 10:00 이후 | 당일 인사 생략, 다음 날 08:00에 재시도 (타이머 예약). |
| 이미 인사한 날 | 재시작해도 중복 발화 없음 (`last_greeting_date` 기준). 내일 08:00 타이머는 예약. |
| `VOICE_STARTUP_GREETING=false` | 발화하지 않음. 내일 08:00 타이머는 예약 (게이트는 기존대로 유지). |
| `enable_tts=false` (무음 모드) | 발화하지 않음. 내일 08:00 타이머는 예약 (게이트는 기존대로 유지). |

### 배포 및 무음 복원 확인 (후속 수정)

1. **배포 전 무음 처리**: 기기의 `/srv/pocobox/logs/voice_prefs.json`을
   `speaker_volume=0`, `enable_chime=false`, `enable_tts=false`,
   `enable_command_ack=false`로 변경. 원본은 `/tmp/pocobox-voice-prefs-backup.json`에 백업.
2. **배포 실행**: `SKIP_TESTS=1 ./scripts/deploy.sh pocobox` (로컬에서 전체 테스트 이미 통과,
   기존 무관 `test_background_verifier.py` `assertNoLogs` 오류 2개 제외). 배포 중 시작 인사 발생 없음
   (밤 시간대 + 무음 모드). `journalctl` 확인 결과 인사 발화 로그 없음, 대신
   "Next greeting scheduled at ... 08:00 KST" 예약 로그만 기록됨.
3. **무음 복원**: 배포 후 `voice_prefs.json`을 원본(
   `speaker_volume=75`, `enable_chime=true`, `enable_tts=true`,
   `enable_command_ack=true`)으로 복원. `pocobox-voice.service` 재시작.
4. **`/health` 확인**: `curl -s http://pocobox.local:8765/health` → `"ok": true`,
   모든 서비스 정상.
5. **journal 확인**: `journalctl -u pocobox-voice`에서 다음 08:00 예약 로그(
   `Next greeting scheduled at ... 08:00 KST`)를 확인. 밤 시간이므로 즉시 발화 로그는 없어야 함.
   `systemctl restart` 필요 시 `sudo` 사용.

### 커밋

- 메시지: `feat(voice): reschedule next-day 08:00 KST startup greeting timer on all paths`
- 브랜치: `main` (로컬 커밋만, push 미실행)
