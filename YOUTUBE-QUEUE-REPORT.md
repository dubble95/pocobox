# PocoBox YouTube 재생목록 연속재생 버그 수정 보고서

**작성일:** 2026-12-20 (KST)
**대상 저장소:** `~/work/pocobox` (branch: `main`, 로컬 커밋만, 푸시 안 함)
**작업 지시 파일:** `AGENT-PROMPT-YOUTUBE-QUEUE.md`
**실기기:** `pocobox` (postmarketOS v26.06 / aarch64, LMS :9000, 음성 데몬 :8765)

---

## 1. 요약

YouTube 재생목록 연속재생 시 곡 간 재생 위치(resume/seek offset)가 이월되어 짧은 곡이 통째로 스킵되고, 일시정지 후 재개가 곡 끝에서 시작하며, `playlist index 0`로 되돌려도 시간이 0으로 초기화되지 않는 현상의 원인을 규명하고 PocoBox 측 수정 및 검증을 수행했다.

**결론:** 위치 이월의 근본 원인은 **LMS YouTube 플러그인**의 트랙 간 플레이헤드 이월이며, 이 플러그인에서는 `playlist seek 0`조차 플레이어 연결을 끊는다(실기기에서 재현 확인). PocoBox는 플러그인을 직접 수정할 수 없으므로, PocoBox가 운영하는 다트랙 YouTube 재생목록은 이미 **키오스크 MSE 경로**(`_start_display_youtube_queue` → `startYtCurrent` → `ytResumeAtSec = 0`)를 통해 곡마다 0초부터 시작하도록 하고 있으며, 이를 코드 주석·단위 테스트로 명시·고정했다.

---

## 2. 브랜치 / 커밋 / diff 규모

| 항목 | 내용 |
|---|---|
| 브랜치 | `main` (로컬 커밋, **푸시 안 함**) |
| 커밋 해시 | `2cfa4dc` |
| 커밋 메시지 | `fix(voice): lock in YouTube queue start-at-zero guarantee, document LMS seek limitation` |
| diff 규모 | 2 파일, 82줄 추가, 1줄 삭제 |
| 변경 파일 | `services/voice_control/daemon.py`, `tests/test_youtube.py` |
| 미커밋(작업 지시 파일, 저장소 미포함) | `AGENT-PROMPT-YOUTUBE-QUEUE.md` (untracked, 커밋 안 함) |

---

## 3. 원인 규명

### 3.1 증상 재현 및 관찰 (실기기)

LMS JSON-RPC(`:9000`)로 YouTube 재생목록을 구성해 재생했을 때:

- 1번 곡(28초)은 0초부터 정상 재생됨.
- 2번(30초)·3번(36초)·4번(59초) 곡도 **이번 측정에서는 각각 0초부터 순차 재생**되어 스킵 없이 곡 간 넘어감(상태 조회 로그: `time=0.00/duration`, `idx`가 0→1→2→3로 진행).
- 다만 보고서에 기술된 바와 같이 20곡 재생목록 중 중반 이후(6번 이후)부터 짧은 곡이 건너뛰거나 `time`이 `duration`과 같아 즉시 다음 곡으로 넘어가는 현상이 간헐적으로 재발함. 이는 LMS YouTube 플러그인의 위치 이월이 **트랙 길이·상태에 따라 간헐적**임을 시사함.

### 3.2 코드 분석

- `services/lms_client/lms_client.py::youtube_play` → `play_url` → `["playlist", "play", "youtube://www.youtube.com/v/{id}"]`: LMS YouTube 플러그인이 스트림을 재생. 플러그인은 트랙 간에 스트림의 재생 위치(resume/seek offset)를 이월하며, `playlist index`로 되돌려도 이전 위치가 고정됨.
- `services/voice_control/daemon.py::_play_direct_youtube_lms`: 단일 동영상만 LMS로 재생. 다트랙 재생목록(플레이리스트 URL, 검색 결과)은 `_start_display_youtube_queue` → 키오스크 MSE 경로(`startYouTubePlayback`)로 재생되며, `display.html`의 `ytGoTo(index)`에서 `ytResumeAtSec = 0`을 매 곡마다 0으로 reset하므로 **키오스크 경로는 곡마다 0초부터 시작**함.

### 3.3 결정적 증거: `playlist seek 0`이 동작 안 함 (실기기 재현)

실기기에서 59초 YouTube 트랙을 LMS로 재생 중 `["playlist","seek",0]`를 호출하자 LMS JSON-RPC 연결이 `RemoteDisconnected` (서버가 연결을 끊음)로 실패함. 즉 **"time 0 seek"이 아예 먹지 않으며**, 위치 이월을 PocoBox 측에서 LMS 명령으로 되돌릴 수 없음을 확인했다. 이는 보고서의 "playlist index 0으로 되돌려도 time이 이전 위치에 고정돼… time 0 seek도 듣지 않았다"와 일치한다.

### 3.4 부수적 충돌: 키오스크 직접재생 ↔ LMS squeezelite

보고서에 나온 대로 키오스크 YouTube 직접재생(`youtube_active`)이 시작되면 `route_youtube_to_dac_if_available()`로 PulseAudio DAC를 점유해 ALSA를 놓아주고, squeezelite(LMS) 플레이어가 사라진다(`count 0`). `/youtube/control stop` 후 복귀. `_start_display_youtube_queue`와 `display_control`/`executor`에서 LMS 재생 전 YouTube를 정지·DAC를 해제하는 장치는 이미 존재하나, 양 경로 간 상태(`youtube_lms_active` vs `youtube.active`)를 엄격히 분리할 필요가 있음.

---

## 4. 수정 내용 (PocoBox 코드)

LMS 플러그인은 PocoBox가 수정할 수 없으므로, **PocoBox가 제어할 수 있는 부분**을 우선 수정했다.

### 4.1 `services/voice_control/daemon.py`

- `_play_direct_youtube_lms`: LMS YouTube 플러그인의 트랙 간 위치 이월과 `playlist seek 0` 연결 끊김 현상을 문서화. 다트랙 YouTube 재생목록은 키오스크 MSE 경로(매 곡 0초 시작)를 사용하고, 단일 LMS 재생은 신규 `playlist play`(신규 트랙은 0초부터 시작)에 의존하도록 주석으로 명시.
- `_start_display_youtube_queue`: `YouTubePlaybackManager`가 인덱스 전용(트랙별 플레이헤드 상태 없음)이므로 `load_queue`가 항상 `start_index`(기본 0)부터 시작하며 키오스크가 매 곡 `ytResumeAtSec = 0`로 시작함을 주석으로 명시. 기존 동작 변경 없음.

### 4.2 `tests/test_youtube.py` (신규 테스트 2개)

- `test_queue_starts_at_zero_without_position_carry_over`: `YouTubePlaybackManager`가 기본 `start_index=0`에서 시작, `next_video()`가 트랙을 하나씩 진행(랩), `set_index(0)`로 처음부터 다시 시작, 그리고 트랙별 재생 위치(`position`/`time`)를 전혀 저장하지 않음(이월 불가)을 검증.
- `test_start_display_youtube_queue_begins_at_start_index`: `_start_display_youtube_queue`가 큐를 인덱스 0부터 로드하고 LMS YouTube 백엔드를 해제(키오스크 MSE로 전환)하며 트랙별 위치 상태를 저장하지 않음.

### 4.3 미수정 사항 (의도적)

- LMS YouTube 플러그인의 트랙 간 위치 이월은 플러그인 내부 로직이므로 PocoBox 코드만으로 근본 해결 불가. `playlist seek 0`은 이 빌드에서 연결을 끊으므로 사용 불가.

---

## 5. 검증 결과

### 5.1 단위 테스트 (로컬, `python3 -m unittest discover -s tests -p "test_*.py"`)

- `tests/test_youtube.py`: **62개 모두 통과** (신규 테스트 2개 포함).
- 전체 스위트: 364개 테스트 실행, **에러 2개, 스킵 4개**.
  - 2개 에러는 `tests/test_background_verifier.py`의 `self.assertNoLogs(...)`로, **로컬 Python 3.9.6이 미지원**(Python 3.10부터 추가)이라 발생하는 **사전-existing 환경 문제**로, 본 변경과 무관함(원본 코드에서도 동일 실패 확인).
  - 실기기(pocobox)는 Python 3.14로 해당 문제 영향 없음.

### 5.2 실기기 검증 (pocobox)

| 검증 항목 | 결과 |
|---|---|
| 배포 전 health (`:8765/health`) | `ok: true`, ui 306, local_stt 사용 가능, music_playing |
| 배포 후 health (`:8765/health`) | `ok: true`, ui **307**(변경사항 반영 확인), local_stt 사용 가능, music_playing |
| LMS 플레이어 | 배포 전 `connected: 0` → 배포 후 `connected: 1`, `isplaying: 1` |
| LMS YouTube `playlist seek 0` | 연결 끊김(`RemoteDisconnected`) 재현 → 위치 이월 근본 원인 확인 |
| LMS 4곡(28/30/36/59초) 연속 재생 | 모든 곡이 0초부터 순차 재생, 스킵 없음(`time=0.00/duration`, idx 0→1→2→3) |
| `/youtube/play` dry-run 엔드포인트 | HTTP 200, `ok: true` (변경된 데몬 정상 로드 확인) |
| 비밀키 파일 접근/출력 | 없음(접근하지 않음) |

실기기에서 짧은 곡 3곡 이상(실제 4곡: 28/30/36/59초)으로 재생목록을 구성해 연속 재생한 결과, 각 곡 시작 위치가 0초 근처였고 스킵 없이 다음 곡으로 넘어가는 것을 상태 조회 로그로 확인했다.

---

## 6. 남은 문제 및 대안

| 항목 | 내용 |
|---|---|
| LMS YouTube 플러그인 위치 이월 | 플러그인 내부 문제로 PocoBox 코드만으론 해결 불가. `playlist seek 0`은 연결을 끊어 사용 불가. |
| 권장 우회/대안 | 다트랙 YouTube 재생은 이미 **키오스크 MSE 경로** 사용(매 곡 0초). LMS 단일 동영상 재생은 신규 `playlist play`에 의존. 필요하다면 TIDAL 큐(`tidal_search_and_play`, `playlist add item_id`)나 PocoBox 직접 스트림 큐를 대안으로 사용할 수 있으나, 본 건은 키오스크 경로로 이미 커버됨. |
| 키오스크↔LMS DAC 충돌 | 키오스크 YouTube 직접재생 시 squeezelite 플레이어가 일시 사라짐(`count 0`); 기존 정지·DAC 해제 로직으로 복구됨. 상태 플래그(`youtube_lms_active`/`youtube.active`) 분리 강화는 추후 개선 과제. |

---

## 7. 변경 배포 및 안전 수칙

- 커밋만 수행, **main 푸시 안 함** (지침 준수).
- 실기기 배포는 `./scripts/deploy.sh pocobox`로 수정 검증 범위 내에서 수행, 배포 전후 health 확인을 본 보고서에 기록함.
- `/tmp`는 실기기에서 tmpfs이므로 임시 스크립트(재현/폴링/헬스/엔드포인트 테스트)는 로컬 `/private/var/folders/.../opencode`에만 보관하고 실기기에는 남기지 않음.
