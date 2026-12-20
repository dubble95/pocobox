# GREETING-REPORT — 아침 인사 브리핑 추가

## 개요
매일 08:00 KST 인사(커밋 779a36e, 7026bd4) 뒤에 간단한 아침 브리핑을 이어서 말하는 기능 추가.
대상: PocoBox (Xiaomi POCO F1 / postmarketOS v26.06), voice daemon (`services/voice_control/`).

## 요구사항 출처
`AGENT-PROMPT-BRIEFING.md` (PocoBox AGENTS.md 브리핑 파일).

## 변경 파일
1. `services/voice_control/weather.py`
   - `_KO_WEEKDAYS`, `_BRIEFING_LOCATION="분당"`, `_BRIEFING_WEATHER_TIMEOUT_SEC=5.0` 상수 추가
   - `build_date_sentence_ko(now_kst)`: "오늘은 12월 21일 월요일입니다." 날짜·요일 문장 구성
   - `build_morning_weather_sentence_ko(fc)`: "분당은 맑고 현재 영하 2도, 낮 최고 5도입니다. 비 소식은 없습니다." 형태 날씨 문장 구성(기온 일부 누락에도 문장 깨지지 않음)
   - `fetch_morning_briefing_ko(location_query="분당", *, now_kst, timeout=5.0, fetcher=fetch_weather)`: 날짜+날씨 브리핑 전체 반환. 날씨 조회 실패/타임아웃 시 날짜만 반환해 인사 자체가 실패하지 않음
   - 기본 지역(`POCOBOX_LOCATION_NAME`)이 **서울**이므로 브리핑용으로 **분당을 명시**해 조회
2. `services/voice_control/daemon.py`
   - `from voice_control.weather import fetch_morning_briefing_ko, get_default_location` 임포트 추가
   - `_speak_greeting_now()`: 인사 문장(`안녕하세요, 포코박스 {UI_VERSION}입니다.`) 뒤에 브리핑(`fetch_morning_briefing_ko("분당")`)을 이어서 발화. 전체 20초 안쪽으로 짧게 구성. 날씨 실패 시 날짜만 발화해 인사 실패 없음
   - 기존 규칙 유지: 22:00~08:00 인사 금지,同日 중복 방지, 다음 날 08:00 재예약, `VOICE_STARTUP_GREETING`/`enable_tts` 게이트
3. `tests/test_startup_greeting.py`
   - `GreetingHarness`: 브리핑 fetch를 모킹(`voice_control.daemon.fetch_morning_briefing_ko`)해 테스트를 오프라인·deterministic하게 운영. `briefing_override` 파라미터, `briefing_text`/`greeting_text` 프로퍼티 갱신, `cleanup`에서 패처 중지
   - 신규 `TestMorningBriefing` 클래스: 날짜·요일 표기, 날씨 성공/강수 있음/기온 누락, 날씨 조회 실패 시 날짜만, 인사 발화 텍스트에 브리핑 포함 여부 등 8개 테스트
4. `GREETING-REPORT.md`: 본 문서(신규)

## 커밋
- 변경 파일 3건 + GREETING-REPORT.md 1건을 한 커밋으로 커밋함
- **main 브랜치 푸시는 금지함** (요구사항 7)
- 커밋 메시지 예: `feat(voice): 08:00 아침 인사 뒤에 분당 날씨 브리핑 추가`

## 테스트
- `tests/test_startup_greeting.py`: 기존 22개 + 신규 8개 = 30개 모두 통과
- 전체 스위트: 394개 실행, 에러 2개(모두 기존 baseline인 `test_background_verifier.py`의 `assertNoLogs`, Python 3.9 미지원 — 내 변경과 무관), 스킵 4개. **신규 실패 없음**
- 기존 실패는 baseline과 동일(2개), 내 변경으로 인한 신규 실패 없음을 확인

## 배포·복원·예약 확인(실기기 pocobox)
1. 배포 전 내장 스피커 무음: `speaker_volume=0`, `enable_chime=false`, `enable_tts=false`, `enable_command_ack=false` (`/srv/pocobox/logs/voice_prefs.json`)
2. `./scripts/deploy.sh pocobox` (SKIP_TESTS=1, 로컬 테스트 사전 검증 완료) → 배포 완료, `pocobox-voice.service` 재시작
3. 배포 후 원래 설정 복원: `speaker_volume=75`, `enable_chime=true`, `enable_tts=true`, `enable_command_ack=true`
4. 재시작 중 `enable_tts=false` 게이트로 `last_greeting_date`가 오늘(`2026-12-21`)로 잘못 기록될 위험이 있어, 설정 복원 후 `last_greeting_date`를 삭제하고 데몬 재시작
5. 저널 확인: `Next greeting scheduled at 2026-12-21 08:00 KST` 기록됨 → 오늘 08:00 인사 예약 유지
6. `last_greeting_date`: `ABSENT` → 오늘 인사가 스킵되지 않음
7. 서비스 상태: `active`, `enabled`

## 비고
- 배포 시각이 08:00 KST 이전(야간 정숙 구간)이었으므로 데몬 재시작 후 인사 지연(08:00 예약) 동작이 정상 작동함
- `AGENT-PROMPT-BRIEFING.md` 등 기존 `AGENT-PROMPT-*.md` 파일은 작업 지시 파일로 커밋하지 않음
