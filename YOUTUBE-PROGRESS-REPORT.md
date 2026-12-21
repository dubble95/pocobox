# YOUTUBE-PROGRESS-REPORT

## 1. 원인 (Cause)

유튜브 재생 중 대시보드/키오스크 progress bar가 제때 올라오지 않는 문제.

- `services/voice_control/daemon.py`의 `VoiceController._youtube_now_playing()`이
  `"time": 0.0`을 하드코딩하고 있어, `/display/state`의 `now_playing.time`이
  재생 중에도 계속 `0.0`이었다. `duration`은 정상(예: 1309초)이었으므로
  진행률 표시만 0%에 멈춰 있었다.
- 키오스크(`display.html`) 측은 이미 `refresh()`/`tickLocalProgress()`로
  서버의 `time`/`duration`을 받아 폴링 간 보간(interpolation)을 하고 있었으나,
  서버가 `time=0.0`만 내려주니 클라이언트 보간도 계속 0에서 시작했다.

## 2. 변경 파일 (Changed files)

| 파일 | 변경 내용 |
|------|-----------|
| `services/voice_control/daemon.py` | YouTube 재생 위치(초) 추적 로직 추가. 키오스크가 보고하는 `currentTime`을 우선 사용하고, 없으면 재생 시작 시각 기준 경과 시간을 계산하며 일시정지 구간은 제외. 곡 변경·한 곡 반복 재시작 시 0으로 리셋. `/youtube/control` `sync` 핸들러를 `VoiceController.apply_youtube_sync()`로 추출해 `currentTime`을 반영. |
| `services/voice_control/assets/display.html` | `notifyYtControl("sync", …)` 페이로드에 `currentTime`(미디어 재생 위치)을 추가해 보고(재생/일시정지/로드/시크/볼륨 변경 시). `ytSyncCurrentTime()` 헬퍼 추가. |
| `tests/test_youtube.py` | 재생/일시정지/이어재생 위치 추적, 곡 변경 리셋, 한 곡 반복 리셋, 키오스크 `currentTime` 우선 적용, `display_state` 반영 테스트 4개 추가. |

## 3. 커밋 (Commit)

- 브랜치: `feat/youtube-progress-bar` (main에 푸시하지 않음)
- 커밋: `15284a9 fix(voice): track YouTube playback position for now_playing progress bar`
- Push: 금지됨 (main 푸시 금지)

## 4. 테스트 (Tests)

전체 유닛 테스트 실행 결과:

```
Ran 398 tests in 7.789s
FAILED (errors=2, skipped=4)
```

- 새로 추가된 YouTube progress 테스트 4개 모두 통과.
- 기존 2개 에러(`test_background_verifier.TestBackgroundVerifierMismatchLogging`,
  `assertNoLogs` 미지원)은 본 변경과 무관한 사전 기준선(baseline) 결함으로,
  변경 전후 동일하게 발생함(변경 전 394 tests / errors=2 / skipped=4 →
  변경 후 398 tests / errors=2 / skipped=4).
- `tests/test_youtube.py`, `tests/test_display_ui.py` (JS 구문 검사 포함),
  `tests/test_daemon_http.py` 전체 통과.

## 5. 배포 및 time 증가 증거 (Deploy & time-increase evidence)

**이 호스트(macOS 개발 머신)에서 pocobox 실기기에 SSH/배포할 수 없어,
실기기 배포와 `/display/state` time 증가 증거 수집을 수행하지 못함.**

실기기(`pocobox`)에서 아래 절차로 검증할 것:

1. 배포 전 현재 재생 상태 기록:
   ```sh
   curl -s http://pocobox.local:8765/display/state | python3 -m json.tool
   ```
   (재생 중인 곡, `now_playing.time`, `now_playing.duration` 기록)

2. `./scripts/deploy.sh pocobox`로 배포 (테스트 게이트 포함). 내장 스피커
   설정은 건드리지 않음(AGENTS.md 제약 준수).

3. 배포 후 같은 곡 이어재생, puis 5초 간격으로 `/display/state` 2회 조회해
   `now_playing.time`이 증가하는지 확인(증거 남기기):
   ```sh
   curl -s http://pocobox.local:8765/display/state | python3 -c "import json,sys; s=json.load(sys.stdin); np=s['now_playing']; print(np.get('title'), np.get('time'), '/', np.get('duration'), np.get('mode'))"
   sleep 5
   curl -s http://pocobox.local:8765/display/state | python3 -c "import json,sys; s=json.load(sys.stdin); np=s['now_playing']; print(np.get('title'), np.get('time'), '/', np.get('duration'), np.get('mode'))"
   ```
   예상: 두 번째 조회의 `time`이 첫 번째보다 증가(재생 중)하거나,
   일시정지 시 동일하게 고정되어야 함.

실기기 검증 결과(조회 출력본)는 본 보고서에 별도로 추가할 것.

## 6. 동작 요약

- 키오스크가 `currentTime`을 보고하면(`/youtube/control` sync), 데몬이 이를
  관측 위치로 저장하고 `now_playing.time`에 반영.
- 키오스크 보고가 없으면 재생 시작 시각 기준 경과 시간을 산출하며,
  일시정지 구간은 `_yt_flush_position()`로 고정돼 제외.
- 곡이 바뀌거나(`_youtube_now_playing`의 `vid` 변경 감지) 한 곡 반복이
  켜지면(`REPEAT_ONE`/`_yt_reset_position`) 위치를 0으로 리셋.
- 대시보드(`/dashboard`)와 키오스크(`/display`) progress bar는 기존
  `time`/`duration` 기반 방식(`updateNowPlayingProgress`, `tickLocalProgress`)
  를 그대로 재사용하므로 별도 클라이언트 수정 없이 정상 표시.
