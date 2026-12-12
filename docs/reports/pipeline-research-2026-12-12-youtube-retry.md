# YouTube 신선 스트림 재시도 복구 검증 — 2026-12-12

## 요약

- **범위:** TODO-2026-12-12 (V23), 동일 영상 `1F7c8zIhBGg`의 resolve cache hit/miss, `android_sdkless`/`ios_producer`/default client별 googlevideo fetch, 403 후 1회 신선 스트림 재시도, 재생 위치 재개, kiosk/보조 viewer 격리, resolve 지연.
- **원인:** googlevideo가 video와 audio URL을 함께 거부하면 두 MSE pump가 `onYtMediaError()`를 연속 호출했다. 첫 오류가 신선 스트림 재시도를 예약했지만 두 번째 오류는 이미 사용한 `ytMediaRetryId`를 보고 즉시 LMS 오디오 폴백을 실행했다. 2026-12-11 23:27:00 UTC 로그에서도 `retry-fresh-stream` 직후 `/youtube/play` 폴백이 실행됐고 fresh resolve는 그 뒤에 도착했다.
- **수정:** 재시도가 pending인 동안 같은 영상의 중복 오류는 `retry-duplicate-suppressed`로 기록하고 폴백하지 않는다. 신선 스트림 자체가 실패하면 기존 폴백 정책을 그대로 실행한다. 재시도 횟수·500ms 지연·위치 저장 로직은 유지했다.
- **관측성:** resolve cache hit/miss, client, `resolve_ms`, media kind, upstream/proxy HTTP status, `fetch_ms`, retry client/cache/resolve, 실제 `playing` 재개 위치를 기록한다. signed googlevideo URL은 로그에 남기지 않는다.
- **결과:** 실제 403 재현에서 `android_sdkless` 403/502 → `ios_producer` 신선 resolve → video/audio 206 → kiosk 연속 재생을 확인했다. 별도 mid-stream fault injection에서는 34.3초에서 복구 후 같은 34.3초부터 재생이 재개됐다. 보조 viewer는 자신의 MSE 오류만 보고하고 kiosk 백엔드·큐를 바꾸지 않았다.
- **커밋:** `6eaea6b fix(display): let fresh YouTube stream retries recover`.

## 1. 기존 실패 재현과 인과관계

2026-12-11 23:27 UTC의 순서는 다음과 같았다.

1. `/youtube/stream` 200 및 `flow cur=1F7c8zIhBGg ... info=true`.
2. video/audio upstream 403, 프록시 502.
3. `pump-video` 오류 → `retry-fresh-stream`.
4. `pump-audio` 오류 → 같은 영상의 두 번째 `media-error`.
5. 신선 스트림 resolve 전에 kiosk의 `/youtube/play` 오디오 폴백 200.

따라서 403 자체뿐 아니라 **paired track 오류가 단일 재시도를 취소하는 브라우저 상태 전이**가 복구 실패의 직접 원인이었다. client rotation과 cache eviction은 이미 존재했지만 실행 기회를 얻지 못했다.

## 2. Client별 paired 측정

- 환경: 실기기 PocoBox, 운영 yt-dlp 2026.12.06, 같은 영상·같은 네트워크.
- 반복: client당 5회 cold resolve, 총 15회.
- fetch: resolve마다 video/audio의 시작 위치와 42.5초에 해당하는 byte range를 각각 요청, 총 60회. 모두 64KiB Range 요청이다.
- 추출기·모델·의존성은 교체하지 않았다.

| Client | Resolve 성공 | Resolve p50 | Resolve p95 | googlevideo fetch |
| --- | ---: | ---: | ---: | --- |
| `android_sdkless` | 5/5 | 3,828.8ms | 4,144.1ms | 20/20 HTTP 206 |
| `ios_producer` | 5/5 | 3,575.2ms | 3,734.6ms | 20/20 HTTP 206 |
| default | 5/5 | 3,743.1ms | 3,802.7ms | 20/20 HTTP 206 |
| **전체** | **15/15** | **3,718.4ms** | **4,026.6ms** | **60/60 HTTP 206** |

- 전체 resolve 범위는 3,452.1–4,191.1ms였다.
- 206 fetch p50/p95는 각각 `android_sdkless` 44.4/108.8ms, `ios_producer` 41.5/53.3ms, default 44.5/46.2ms였다.
- 이 표본에서는 default도 성공했으므로 특정 client가 항상 403이라고 단정할 수 없다. 403은 간헐적이며 아래 실제 재현에서는 `android_sdkless`만 거부됐다.
- 운영 HTTP API에서 cold miss는 4,279.5ms, 즉시 cache hit는 resolve 0.0ms/HTTP 왕복 128.7ms였다. cache hit는 yt-dlp를 재실행하지 않는다.

## 3. 실제 403 후 복구

2026-12-12 05:30:37 UTC, 운영 배포 코드에서 실제 googlevideo 403이 재현됐다.

| 시각(UTC) | 관측 |
| --- | --- |
| 05:30:37.426–.432 | `android_sdkless` audio/video upstream 403, proxy 502 |
| 05:30:37.476 | `retry-fresh-stream`, 위치 0.0초 |
| 05:30:37.486 | 두 번째 track 오류는 `retry-duplicate-suppressed`, 조기 폴백 없음 |
| 05:30:41.789 | `ios_producer`, cache miss, resolve 3,804.2ms |
| 05:30:41.911–.913 | `ios_producer` audio/video upstream 206, fetch 48.5/52.2ms |
| 05:30:42.567 | `retry-playback-resumed` |
| 05:30:42–05:33 이후 | 위치 0.1 → 150.2초 이상으로 진행, `readyState=4`, `paused=false` |
| 이후 | 동일 영상 정상 종료, index 0 → 1 자동 진행 |

이 구간에서 신선 스트림 재시도로 인한 LMS 오디오 폴백 요청은 없었다. 보조 `/display` viewer는 `viewer-media-error`만 기록하고 닫혔으며 kiosk는 계속 재생했다. 보조 viewer의 `retry-fresh-stream`이나 전역 `/youtube/play` 폴백은 없었다.

## 4. 현재 위치 재개

403이 재생 시작 전에 발생하면 저장 위치는 0초이므로, 위치 재개는 mid-stream에서 별도로 검증했다.

- 실기기에 배포된 daemon의 media proxy에만 일시적인 1회 connection-drop fault를 주입했다. 저장소 코드에는 포함하지 않았고 검증 직후 원본으로 복원했다.
- 정상 재생 34.3초에서 video 연결을 끊자 `retry-fresh-stream ... at 34.3s`가 기록됐다.
- cache hit 신선 요청 후 video/audio 모두 206이었고, 새 MediaSource의 위치는 34.3초였다.
- `retry-playback-resumed ... at 34.3s` 후 34.9 → 39.9 → 44.9초로 계속 진행했다.
- 오프라인 JavaScriptCore 회귀도 42.5초 저장 위치가 fresh MediaSource 시작까지 유지되고 `v.currentTime = ytResumeAtSec`가 적용되는지 확인한다.
- 검증 후 기기 daemon SHA-256이 저장소 파일과 동일함을 확인하고 모든 임시 probe/marker를 삭제했다.

## 5. 수정 범위와 회귀 결과

- `ytMediaRetryPending`: 재시도 대기 중 같은 영상의 video/audio 중복 오류를 억제.
- `ytRetryAwaitingPlayback`: 실제 `playing`에서만 복구 성공으로 기록.
- 기존 한 영상당 1회 재시도, 현재 위치 저장, 500ms 지연, 재시도 실패 후 폴백, 보조 viewer 차단 정책 유지.
- resolve/media/retry 진단 필드·로그 추가. 캐시에 저장되는 media에 `cache_hit:false`와 miss 측정값을 저장하고 hit 반환 시 `cache_hit:true`, `resolve_ms:0.0`으로 덮어쓴다.
- 신규 JavaScriptCore 시나리오: 첫 video 502 + 중복 audio 502에서 폴백 0건, fresh stream 시작에서도 폴백 0건, fresh stream 자체 실패 시 폴백 1건, 42.5초 보존, client/cache 진단 확인.
- 전체 오프라인 **305건 OK(skip 3)**, 라이브 E2E **3/3**, `/health`·`/ready` 200, failed unit 0건.

## 6. 결정과 제한

- **채택:** paired track 오류가 단일 재시도를 소비하지 않도록 한 최소 상태 가드와 진단 추가.
- **미채택:** yt-dlp/추출기 교체, client 순서 변경, 반복 재시도 증가, IFrame 복귀, 주요 의존성 업그레이드.
- **제한:** 403의 YouTube 측 근본 원인은 외부 서비스 상태이며 이번 작업으로 제거되지 않는다. 이번에 확인한 것은 403 발생 시 기존 client rotation이 실제로 복구되도록 하는 것이다. client별 5회 paired 표본에서는 세 client 모두 206이었으므로 상시 실패 client라는 결론은 내리지 않는다.
- **롤백:** `git revert 6eaea6b` 후 `./scripts/deploy.sh pocobox`.
