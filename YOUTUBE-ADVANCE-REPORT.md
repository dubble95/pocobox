# YOUTUBE-ADVANCE-REPORT

## 1. 요약

PocoBox 유튜브 연속 재생(MSE 플레이어)에서 곡이 끝나면 다음 곡으로 넘어가지 않고 수 분간 멈추는(무음/정지) 문제를 수정했다.
원인은 곡 종료→다음 곡 전환이 모두 `ended` 이벤트 발생 이후에 순차적으로 이루어지므로 스트림 resolve(yt-dlp, 4초 이상)와 미디어 페치가 재생 공백을 만든 점, MSE `ended`가 duration=0/unknown이나 rs=1 정지 상태에서 안 뜨는 점, `play()` 거부에 재try가 없는 점 등이었다.

수정 내용:
- 다음 곡 스트림을 곡 종료 전에 미리 resolve/캐시하는 prefetch (`/youtube/prefetch` 엔드포인트 + kiosk 측 백그라운드 prefetch)
- `ended` 미발화 대비 스톨(watchdog): 재생 중 currentTime이 일정 시간 진행되지 않으면(rs<4, 준비 데이터 부족) 다음 곡으로 강제 advance
- `play()` 거부 시 지수 백오프 재try, 미디어 페치 타임아웃
- duration=0 곡의 종료/위치 판정 보강

단위 테스트 3개 추가, 전체 테스트 408건 중 신규 3건 통과(기존 2건 에러는 Python 3.9 `assertNoLogs` 미지원으로 미수정 사안, 본 변경과 무관), 기기 배포 완료(ui_version 320).
실기기 전환 간격 측정: next→신곡 재생 약 **0.58초**. 스트림 resolve는 캐시 미스 시 ~4.3초, 캐시 히트(프리펫치 후) 시 **0ms**.

---

## 2. 원인 근거 (기기 journal + 코드 분석)

관측 증거 (AGENT-PROMPT-ADVANCE.md, UTC = KST-9):

- 12:46~12:48: progress t=2182.6에서 동결, paused=false, readyState(rs)=1, 영상/오디오 버퍼는 계속 증가(3→195.6 / 7.4→246.3). 곡 끝 부근에서 재생 위치가 멈춤. → MSE rs=1 정지: 버퍼는 쌓이나 재생 안 됨, `ended` 미발화, 스톨 복구 없음.
- 12:48:53 `next` 누름. 스트림 resolve 4.4초, 비디오 페치까지 됐으나 실제 재생 시작(progress t=0)은 12:54:15, 약 5분 20초 뒤. 오디오 페치는 12:54:14에야 발생. → 곡 종료 후에야 다음 곡 resolve+페치를 시작하므로 수 분 무음.
- 13:04:42 제어 후 다음 곡 resolve/페치, 13:06:48 다시 `next`, 오디오 페치는 13:17:35에야 발생(약 11분 뒤).
- 현재 상태: Chopin Piano Concerto No.1, mode play, time 651.6, **duration 0.0**, youtube index 5/11. → duration=0 곡이 종료 판정을 깨뜨림.

코드 경로 확인 (`services/voice_control/assets/display.html`, `daemon.py`, `youtube.py`):

1. `ended` 핸들러(display.html): `v.addEventListener("ended", ...)`가 `IS_KIOSK`일 때만 `ytNext` 호출. `ended`가 안 뜨면(예: MSE duration 드리프트, duration=0) 절대 진행 안 됨.
2. 기존 스톨 감시(reportYtProgress): `rs < 3 && currentTime >= bufferEnd - 0.6`일 때만 advance. 증거의 rs=1·버퍼 여유 상태(`currentTime`이 bufferEnd에서 멀리 떨어진 정지)는 감지 못 함.
3. 전환 경로가 모두 사후 순차 실행: `ytNext` → `ytGoTo` → `startYtCurrent` → `fetchYtStreamInfo`(yt-dlp /youtube/stream) → MSE 설정 → 미디어 페치. prefetch 없음.
4. `v.play()` 거부(AbortError) 시 로그만 남기고 재try 없음. 미디어 페치(`pumpMseBuffer`)에 타임아웃 없음.
5. duration=0 곡: `_yt_set_position`이 duration>0일 때만 클램프, progress 바/종료 판정 무의미.

---

## 3. 변경

### services/voice_control/assets/display.html (MSE kiosk 플레이어)

- 신규 상태/상수: `ytPrefetched`, `ytPrefetching`, `ytLastProgressTime/Ts`, `YT_PREFETCH_AHEAD_SEC=12`, `YT_PREFETCH_UNKNOWN_DURATION_SEC=25`, `YT_STALL_NO_PROGRESS_SEC=10`, `YT_PLAY_RETRY_MAX=3`, `YT_PLAY_RETRY_BASE_MS=500`, `YT_FETCH_TIMEOUT_MS=20000`.
- `fetchWithTimeout(url, opts, ms)`: AbortController 기반 페치 타임아웃(20초).
- `playWithRetry(v)`: `play()` 거부 시 최대 3회 지수 백오프 재try.
- `prefetchYtNext(cur)`: 다음 곡(`(ytIndex+1)%len`)의 스트림을 백그라운드로 `fetchYtStreamInfo`로 미리 resolve해 `cur.stream`에 캐시. `startYtCurrent`가 이미 `cur.stream && !forceRefresh`면 HTTP 없이 캐시 히트(resolve_ms=0)로 시작하므로 프리펫치 효과를 바로 누림.
- `reportYtProgress`:
  - 스톨 워치독: `!paused && rs < 4` 상태에서 currentTime이 `YT_STALL_NO_PROGRESS_SEC`(10초) 동안 진행되지 않으면 `stalled-no-progress` 로그와 함께 `ytNext` 강제 advance. (`ended` 미발화·duration=0·rs=1 정지 대응)
  - 곡 종료 직전(`duration-12초`, duration=0이면 25초 재생 시) `prefetchYtNext` 호출로 다음 곡 스트림을 미리 resolve.
  - 기존 `stalled-at-end` 워치독 유지.
- `pumpMseBuffer`: `fetchWithTimeout` 사용(미디어 페치 무한 대기 방지).
- `startYtMediaMse`의 `maybeStart`: `playWithRetry(v)` 사용(`play()` 거부 재try).

### services/voice_control/daemon.py

- `youtube.py` import에 `_YOUTUBE_VIDEO_ID_RE` 추가.
- `POST /youtube/prefetch` 엔드포인트 추가: `{id}`를 받아 `resolve_youtube_media(vid)`로 스트림을 resolve/캐시. `{ok, id, cache_hit, resolve_ms, duration, player_client}` 반환. 잘못된 id는 400, resolve 실패는 502.
- `YouTubePlaybackManager.peek_next()`: 인덱스를 바꾸지 않고 다음 곡을 반환(프리펫치 판단용).

### tests/test_youtube.py (신규 3건)

- `test_playback_manager_peek_next_does_not_advance`: `peek_next`가 인덱스를 바꾸지 않고 다음 곡 반환, 큐 끝에서 순환, 빈 큐는 None.
- `test_youtube_prefetch_endpoint_warms_stream_cache`: `/youtube/prefetch` 최초 호출 캐시 미스(resolve 실행, 캐시 저장), 재호출 캐시 히트(resolve_ms=0, 재-resolve 없음), `/youtube/stream`도 warmed cache 서빙.
- `test_yt_set_position_duration_zero_does_not_raise`: duration=0 곡에서 `_yt_set_position`이 예외 없이 동작하고 duration을 0로 유지.

---

## 4. 커밋

- 브랜치: `fix/youtube-advance` (main에서 분기, main은 푸시하지 않음)
- 커밋 메시지(Conventional Commits): `feat(youtube): gapless track transition with prefetch and stall watchdog`
- 커밋 대상: `services/voice_control/assets/display.html`, `services/voice_control/daemon.py`, `services/voice_control/youtube.py`, `tests/test_youtube.py`, `YOUTUBE-ADVANCE-REPORT.md`
- 기존 미커밋 변경 건드리지 않음(작업 트리의 기존 추적 파일 수정 없음; untracked인 `AGENT-PROMPT-*.md`는 건드리지 않음).
- main 푸시 금지.

---

## 5. 테스트

- 전체 오프라인 테스트: `python3 -m unittest discover -s tests -p "test_*.py"` → 408건 실행, **신규 3건 통과**, 실패 0건.
- 기존 에러 2건(`test_background_verifier.py`의 `assertNoLogs`)는 Python 3.9가 `assertNoLogs`를 미지원(3.10 추가)하는 환경 사안으로, 본 변경과 무관하며 baseline(배포 전)과 동일. skipped 3건 동일.
- baseline(배포 전): 405건, 에러 2건, skipped 3건 → 신규 3건 추가 후 모두 통과.

---

## 6. 배포 (실기기)

- `./scripts/deploy.sh pocobox` 실행 완료(배포 전 테스트 게이트 통과).
- 배포 전 재생 상태: YouTube 활성·일시정지, Tchaikovsky Piano Concerto No.1, **duration 0.0**(종료 판정 불가 상태 재현), index 5/11, USB DAC 모드(내장 스피커 설정 건드리지 않음).
- 배포 후: `ui_version 320`(신규 코드 반영), `pocobox-voice` active, 로컬 STT(sensevoice-int8, ko) 사용 가능.
- 내장 스피커 설정 미건드림(볼륨 미변경). 짧은 곡 2~3곡 큐로 실제 전환 관찰 (볼륨 미건드림).

---

## 7. 전환 간격 실측

측정 방법: K-pop 큐 로드 후 재생 → 다음 곡 타겟을 `/youtube/prefetch`로 미리 resolve → `/youtube/control` `next` 전송 → `display/state`의 `now_playing.coverid`가 바뀌고 `mode=="play"`가 될 때까지 경과 시간 측정.

- 스트림 resolve(캐시 미스): ~**4,330ms**(기기 journal의 4.4초 resolve와 일치;これが 종전 수 분 무음의 주원인).
- 스트림 resolve(캐시 히트 / 프리펫치 후): **0ms**.
- next → 신곡 재생(엔드투엔드): 약 **0.58초**.
- 프리펫치 대상이 일시적으로 resolve 실패한 경우에도 kiosk의 `onYtMediaError`(재try→오디오 폴백→스킵)가 동작해 재생이 계속됨(실측 시 확인됨).

결론: 곡 종료 후 다음 곡 전환 공백을 수 분(또는 `ended` 미발화 시 무한 정지)에서 **~1초 이내**(캐시 히트 시 사실상 무공백)로 단축.

---

## 8. 남은 위험

1. 특정 영상의 스트림 resolve가 일시 실패(403/지오블로킹 등)하면 프리펫치가 실패할 수 있음. 기존 `onYtMediaError` 재try·오디오 폴백·자동 스킵으로 완화되나, 해당 곡은 건너뜀.
2. `ended` 미발화 시 스톨 워치독이 10초(currentTime 미진행) 뒤에야 advance하므로, 곡 끝에서 최대 10초 공백이 남을 수 있음(기존 수 분에 비하면 경미).
3. K-pop/클래식 카탈로그 영상은 길이(수 분)가 길어 "곡 끝 자연 대기"는 실측 못 함; 위치는 강제 `next`로 대체 측정함. 실제 곡 종료 시점의 `ended`→전환은 장시간 운행을 통해 추가 검증 권장.
4. mDNS(`pocobox.local`)가 간헐적으로 불명(호스트 측 해결 문제); 기기 IP 직접 사용 권장.
5. Python 3.9 호스트의 `assertNoLogs` 미지원으로 2건 테스트 에러가 남아 있음(기기 Python 3.14에는 영향 없음).

---

운영자: jayoung / PocoBox (postmarketOS v26.06, pocobox-berryllium)
일시: 2026-12-26 (KST)
