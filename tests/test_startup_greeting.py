"""Unit tests for PocoBox startup greeting scheduling (night quiet window + same-day dedup).

Covers AGENT-PROMPT-GREETING.md requirements:
- 22:00-08:00 (KST): no greeting, deferred to 08:00
- 08:00-10:00: immediate greeting if not greeted today
- 10:00+: skip today, retry tomorrow at 08:00
- Same-day dedup via persisted last_greeting_date in voice_prefs.json
- VOICE_STARTUP_GREETING=false and enable_tts=false: no greeting, no retry today
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.daemon import VoiceController  # noqa: E402
from voice_control.display_ui import UI_VERSION  # noqa: E402
from voice_control.weather import (  # noqa: E402
    WeatherForecast,
    build_date_sentence_ko,
    build_morning_weather_sentence_ko,
    fetch_morning_briefing_ko,
)

_KST = timezone(timedelta(hours=9))


def _dt(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=_KST)


class GreetingHarness:
    """Builds a VoiceController with greeting-relevant state isolated for testing.

    Env vars are kept set for the lifetime of the harness so that
    announce_startup() can read them.  Use ``mock_save=False`` to let the real
    _save_voice_prefs() write to the temp prefs file (for persistence tests).
    """

    def __init__(
        self,
        tmp_path: Path,
        now: datetime,
        *,
        enable_tts: bool = True,
        startup_greeting: bool = True,
        mock_save: bool = True,
        briefing_override: str | None = None,
    ) -> None:
        self.tmp_path = tmp_path
        self.now = now
        self.enable_tts = enable_tts
        self.startup_greeting = startup_greeting
        self.mock_save = mock_save
        self.briefing_override = briefing_override
        self.spoken_texts: list[str] = []
        self.saved_prefs: list[dict] = []
        self._old_env: dict[str, str | None] = {}
        self._briefing_patcher: mock._patcher | None = None
        self._setup_env()
        self.controller = VoiceController()
        # Isolate time and TTS after construction; env stays set for announce().
        self.controller._now_kst = lambda: self.now  # type: ignore[assignment]
        self.controller._speak_answer = lambda text, **kw: self._on_speak(  # type: ignore[assignment]
            text
        )
        if mock_save:
            self.controller._save_voice_prefs = lambda: self._on_save()  # type: ignore[assignment]
        # Deterministic offline briefing: mock the weather fetch so tests do not
        # depend on live network/weather data.  Defaults to date-only briefing.
        if self.briefing_override is not None:
            briefing = self.briefing_override
        else:
            briefing = build_date_sentence_ko(self.now)
        self._briefing_patcher = mock.patch(  # type: ignore[assignment]
            "voice_control.daemon.fetch_morning_briefing_ko", return_value=briefing
        )
        self._briefing_patcher.start()

    def _setup_env(self) -> None:
        for key, val in {
            "CONTINUOUS_LISTEN": "0",
            "VOICE_STARTUP_GREETING": "1" if self.startup_greeting else "0",
            "ENABLE_TTS": "1" if self.enable_tts else "0",
            "VOICE_PREFS_FILE": str(self.tmp_path / "voice_prefs.json"),
        }.items():
            self._old_env[key] = os.environ.get(key)
            os.environ[key] = val

    def cleanup(self) -> None:
        """Restore original environment variables and stop mock patchers."""
        if self._briefing_patcher is not None:
            try:
                self._briefing_patcher.stop()
            except Exception:
                pass
        for key, val in self._old_env.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val  # type: ignore[arg-type]

    def _on_speak(self, text: str) -> None:
        self.spoken_texts.append(text)

    def _on_save(self) -> None:
        self.saved_prefs.append(
            {
                "last_greeting_date": self.controller._last_greeting_date,
                "enable_tts": self.controller.enable_tts,
            }
        )

    def announce(self) -> None:
        self.controller.announce_startup()

    def fire_deferred(self) -> None:
        """Cancel and run any scheduled deferred greeting timer (simulates the
        scheduled time arriving)."""
        timer = self.controller._greeting_timer
        if timer is not None:
            self.controller._greeting_timer = None
            try:
                timer.cancel()
            except Exception:
                pass
            timer.function(*timer.args)

    @property
    def greeted(self) -> bool:
        return bool(self.spoken_texts)

    @property
    def last_greeting_date(self) -> str | None:
        return self.controller._last_greeting_date

    @property
    def greeting_text(self) -> str:
        return f"안녕하세요, 포코박스 {UI_VERSION}입니다. {self.briefing_text}"

    @property
    def briefing_text(self) -> str:
        """하네스에 주입된(또는 기본 날짜만) 브리핑 문장."""
        if self.briefing_override is not None:
            return self.briefing_override
        return build_date_sentence_ko(self.now)

    @property
    def greeting_timer_interval(self) -> float | None:
        """현재 예약된 인사 타이머의 간격(초), 없으면 None."""
        timer = self.controller._greeting_timer
        return float(timer.interval) if timer is not None else None

    @property
    def greeting_timer_count(self) -> int:
        """현재 예약된 인사 타이머 개수(0 또는 1). 중복 생성 방지 검증용."""
        return 1 if self.controller._greeting_timer is not None else 0


class TestStartupGreetingNightDeferral(unittest.TestCase):
    """22:00-08:00: greeting deferred until 08:00, not spoken immediately."""

    def test_2300_defers_to_0800(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 19, 23, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted, "Must not speak during night hours")
                self.assertIsNone(h.last_greeting_date, "Must not mark handled before speaking")
                self.assertIsNotNone(h.controller._greeting_timer, "Must schedule a deferred timer")
                # Simulate time advancing to 08:00 next day, then fire the deferred timer
                h.controller._now_kst = lambda: _dt(2026, 12, 20, 8, 0)
                h.fire_deferred()
                self.assertTrue(h.greeted, "Must speak when deferred time arrives")
                self.assertEqual(h.last_greeting_date, "2026-12-20")
            finally:
                h.cleanup()

    def test_0200_defers_to_0800(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 2, 30))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertIsNotNone(h.controller._greeting_timer)
                h.fire_deferred()
                self.assertTrue(h.greeted)
            finally:
                h.cleanup()

    def test_0759_defers_to_0800_same_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 7, 59))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertIsNotNone(h.controller._greeting_timer)
                h.fire_deferred()
                self.assertTrue(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
            finally:
                h.cleanup()

    def test_2200_defers_not_skips(self) -> None:
        """22:00 falls in the night window (22:00-08:00), so it defers to 08:00
        rather than skipping outright (even though 22 >= 10)."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 22, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertIsNotNone(h.controller._greeting_timer)
            finally:
                h.cleanup()


class TestStartupGreetingMorningWindow(unittest.TestCase):
    """08:00-10:00: immediate greeting if not greeted today."""

    def test_0800_exact_speaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0))
            try:
                h.announce()
                self.assertTrue(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                self.assertEqual(h.spoken_texts, [h.greeting_text])
            finally:
                h.cleanup()

    def test_0930_speaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 9, 30))
            try:
                h.announce()
                self.assertTrue(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
            finally:
                h.cleanup()

    def test_0959_speaks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 9, 59))
            try:
                h.announce()
                self.assertTrue(h.greeted)
            finally:
                h.cleanup()


class TestStartupGreetingLateStart(unittest.TestCase):
    """10:00+: skip today's greeting, no retry until tomorrow 08:00."""

    def test_1000_exact_skips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 10, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted, "Must not speak after 10:00")
                self.assertEqual(h.last_greeting_date, "2026-12-20", "Must mark handled to prevent retry")
                # 10시 이후 스킵 후에도 다음 날 08:00 타이머는 재예약되어야 한다.
                self.assertIsNotNone(h.controller._greeting_timer, "Must schedule tomorrow's 08:00 timer")
                self.assertAlmostEqual(h.greeting_timer_interval, 22 * 3600, delta=1, msg="Timer should fire tomorrow 08:00")
            finally:
                h.cleanup()

    def test_1400_skips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 14, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
            finally:
                h.cleanup()


class TestStartupGreetingSameDayDedup(unittest.TestCase):
    """Same-day duplicate greetings must be prevented."""

    def test_no_duplicate_after_spoken(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0))
            try:
                h.announce()
                self.assertTrue(h.greeted)
                # Second announce same day: no-op
                h.announce()
                self.assertEqual(len(h.spoken_texts), 1)
            finally:
                h.cleanup()

    def test_no_duplicate_after_morning_skip(self) -> None:
        """After 10:00 skip, a second announce same day must still not speak."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 11, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                h.announce()
                self.assertFalse(h.greeted)
            finally:
                h.cleanup()

    def test_new_day_allows_greeting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0))
            try:
                h.announce()
                self.assertTrue(h.greeted)
            finally:
                h.cleanup()
            # Next day at 08:00: greeting allowed again (fresh harness,
            # last_greeting_date carried over from persisted prefs)
            h2 = GreetingHarness(Path(tmp), _dt(2026, 12, 21, 8, 0))
            try:
                h2.controller._last_greeting_date = h.last_greeting_date
                h2.announce()
                self.assertTrue(h2.greeted, "Different day -> should greet again")
                self.assertEqual(h2.last_greeting_date, "2026-12-21")
            finally:
                h2.cleanup()


class TestStartupGreetingDisabled(unittest.TestCase):
    """VOICE_STARTUP_GREETING=false and enable_tts=false suppress greeting."""

    def test_startup_greeting_false_no_speak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), startup_greeting=False)
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20", "Must mark handled to prevent retry")
            finally:
                h.cleanup()

    def test_enable_tts_false_no_speak(self) -> None:
        """Silent mode: no greeting, and no retry later same day."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), enable_tts=False)
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                # Even if TTS is re-enabled later same day, no retry
                h.controller.enable_tts = True
                h.announce()
                self.assertFalse(h.greeted, "Must not retry after silent skip")
            finally:
                h.cleanup()


class TestStartupGreetingPersistence(unittest.TestCase):
    """last_greeting_date is persisted in voice_prefs.json."""

    def test_last_greeting_date_saved_to_prefs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prefs_file = Path(tmp) / "voice_prefs.json"
            # Do not mock _save_voice_prefs so it writes to the real file.
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), mock_save=False)
            try:
                h.announce()
                self.assertTrue(h.greeted)
                # Verify prefs file was written
                self.assertTrue(prefs_file.exists(), "voice_prefs.json should be created")
                data = json.loads(prefs_file.read_text(encoding="utf-8"))
                self.assertEqual(data["last_greeting_date"], "2026-12-20")
            finally:
                h.cleanup()

    def test_last_greeting_date_loaded_from_prefs(self) -> None:
        """A controller constructed with existing prefs should not re-greet."""
        with tempfile.TemporaryDirectory() as tmp:
            # First controller greets and saves (real save to file)
            h1 = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), mock_save=False)
            try:
                h1.announce()
                self.assertTrue(h1.greeted)
            finally:
                h1.cleanup()
            # Second controller reads same prefs -> last_greeting_date loaded
            h2 = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 9, 0))
            try:
                self.assertEqual(h2.last_greeting_date, "2026-12-20")
                h2.announce()
                self.assertFalse(h2.greeted, "Must not re-greet same day from persisted prefs")
            finally:
                h2.cleanup()


class TestStartupGreetingReschedule(unittest.TestCase):
    """모든 경로(발화/스킵/게이트/중복) 다음 날 08:00 타이머 재예약 및 중복 방지."""

    def test_speak_then_schedule_tomorrow_0800(self) -> None:
        """08:00에 발화 후 다음 날 08:00 타이머가 재예약된다."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 30))
            try:
                h.announce()
                self.assertTrue(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertAlmostEqual(h.greeting_timer_interval, 23 * 3600 + 30 * 60, delta=1,
                                       msg="Tomorrow 08:00 from 08:30")
            finally:
                h.cleanup()

    def test_skip_after_10_schedule_tomorrow_0800(self) -> None:
        """14:00 스킵 후 다음 날 08:00 타이머가 재예약된다."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 14, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertAlmostEqual(h.greeting_timer_interval, 18 * 3600, delta=1,
                                       msg="Tomorrow 08:00 from 14:00")
            finally:
                h.cleanup()

    def test_night_defer_fires_then_schedule_tomorrow(self) -> None:
        """밤 이연 타이머가 08:00에 발화하고 다시 다음 날 08:00를 예약한다."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 23, 0))
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.greeting_timer_count, 1)
                # 자정 시점->내일 08:00 = 9시간
                self.assertAlmostEqual(h.greeting_timer_interval, 9 * 3600, delta=1)
                # 예약된 시각으로 시간을進めて 타이머 실행
                h.controller._now_kst = lambda: _dt(2026, 12, 21, 8, 0)
                h.fire_deferred()
                self.assertTrue(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-21")
                # 발화 후 다시 다음 날 08:00 예약
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertAlmostEqual(h.greeting_timer_interval, 24 * 3600, delta=1,
                                       msg="Day after tomorrow 08:00")
            finally:
                h.cleanup()

    def test_timer_dedup_replaces_existing(self) -> None:
        """announce_startup을 연속 호출해도 타이머는 하나만 남는다(기존 취소 후 교체)."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0))
            try:
                h.announce()
                self.assertEqual(h.greeting_timer_count, 1)
                first_timer = h.controller._greeting_timer
                # 같은 날 재호출: 중복 발화 없음, 타이머 교체(카운트 1 유지)
                h.announce()
                self.assertEqual(len(h.spoken_texts), 1)
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertIsNot(h.controller._greeting_timer, first_timer,
                                 "기존 타이머가 취소되고 새 타이머로 교체되어야 한다")
            finally:
                h.cleanup()

    def test_disabled_gate_still_schedules_tomorrow(self) -> None:
        """VOICE_STARTUP_GREETING=false: 오늘은 발화 안 하지만 내일 08:00 타이머는 예약된다."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), startup_greeting=False)
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertAlmostEqual(h.greeting_timer_interval, 24 * 3600, delta=1)
            finally:
                h.cleanup()

    def test_tts_silent_still_schedules_tomorrow(self) -> None:
        """enable_tts=false: 오늘은 발화 안 하지만 내일 08:00 타이머는 예약된다."""
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(Path(tmp), _dt(2026, 12, 20, 8, 0), enable_tts=False)
            try:
                h.announce()
                self.assertFalse(h.greeted)
                self.assertEqual(h.last_greeting_date, "2026-12-20")
                self.assertEqual(h.greeting_timer_count, 1)
                self.assertAlmostEqual(h.greeting_timer_interval, 24 * 3600, delta=1)
            finally:
                h.cleanup()


class TestMorningBriefing(unittest.TestCase):
    """아침 브리핑 문장 구성(날짜/요일, 날씨 성공·실패·강수)은 AGENT-PROMPT-BRIEFING.md 요구사항."""

    def _fc(
        self,
        *,
        condition_ko: str = "맑음",
        current_temp_c: float | None = -2.0,
        max_temp_c: float | None = 5.0,
        min_temp_c: float | None = -5.0,
        precip_prob_pct: int | None = 0,
        has_precip_now: bool = False,
        has_precip_expected: bool = False,
        precip_kind_ko: str = "비",
        location_name: str = "분당",
    ) -> WeatherForecast:
        return WeatherForecast(
            location_name=location_name,
            en_location_name="Bundang",
            day_offset=0,
            provider="mock-kma",
            condition_ko=condition_ko,
            condition_en="Clear",
            current_temp_c=current_temp_c,
            min_temp_c=min_temp_c,
            max_temp_c=max_temp_c,
            precip_prob_pct=precip_prob_pct,
            has_precip_now=has_precip_now,
            has_precip_expected=has_precip_expected,
            precip_kind_ko=precip_kind_ko,
        )

    def test_build_date_sentence_ko(self) -> None:
        """날짜·요일 표기는 '오늘은 12월 21일 월요일입니다.' 형태여야 한다."""
        kst = timezone(timedelta(hours=9))
        self.assertEqual(
            build_date_sentence_ko(datetime(2026, 12, 21, 8, 0, tzinfo=kst)),
            "오늘은 12월 21일 월요일입니다.",
        )
        self.assertEqual(
            build_date_sentence_ko(datetime(2026, 12, 20, 8, 0, tzinfo=kst)),
            "오늘은 12월 20일 일요일입니다.",
        )
        self.assertEqual(
            build_date_sentence_ko(datetime(2026, 12, 22, 8, 0, tzinfo=kst)),
            "오늘은 12월 22일 화요일입니다.",
        )

    def test_build_morning_weather_sentence_clear_no_precip(self) -> None:
        """맑음·강수 없음: '분당은 맑고 현재 영하 2도, 낮 최고 5도입니다. 비 소식은 없습니다.'"""
        fc = self._fc(condition_ko="맑음", current_temp_c=-2.0, max_temp_c=5.0)
        ans = build_morning_weather_sentence_ko(fc)
        self.assertIn("분당은 맑고", ans)
        self.assertIn("현재 영하 2도", ans)
        self.assertIn("낮 최고 5도", ans)
        self.assertIn("비 소식은 없습니다.", ans)

    def test_build_morning_weather_sentence_rain_precip(self) -> None:
        """비·강수 있음: 강수 소식 문장이 포함돼야 한다."""
        fc = self._fc(
            condition_ko="비",
            current_temp_c=10.0,
            max_temp_c=15.0,
            has_precip_expected=True,
            precip_prob_pct=60,
            precip_kind_ko="비",
        )
        ans = build_morning_weather_sentence_ko(fc)
        self.assertIn("분당은 비가 오고", ans)
        self.assertIn("비 소식이 있습니다.", ans)

    def test_build_morning_weather_sentence_missing_temps(self) -> None:
        """기온 일부 누락 시 문장이 깨지지 않아야 한다."""
        fc = self._fc(condition_ko="구름 많음", current_temp_c=None, max_temp_c=None)
        ans = build_morning_weather_sentence_ko(fc)
        self.assertIn("분당은 구름이 많고", ans)
        self.assertIn("비 소식은 없습니다.", ans)
        self.assertNotIn("None", ans)

    def test_fetch_morning_briefing_weather_success(self) -> None:
        """날씨 조회 성공: 날짜 + 날씨 브리핑, 기본 지역은 분당."""
        seen: list[str] = []

        def fake_fetch(loc_q: str, day_offset: int, **kwargs) -> WeatherForecast:
            seen.append(loc_q)
            return self._fc(condition_ko="맑음", current_temp_c=-2.0, max_temp_c=5.0)

        kst = timezone(timedelta(hours=9))
        now = datetime(2026, 12, 21, 8, 0, tzinfo=kst)
        ans = fetch_morning_briefing_ko("분당", now_kst=now, fetcher=fake_fetch)
        self.assertIn("오늘은 12월 21일 월요일입니다.", ans)
        self.assertIn("분당은 맑고", ans)
        self.assertIn("비 소식은 없습니다.", ans)
        self.assertEqual(seen, ["분당"])

    def test_fetch_morning_briefing_weather_failure_returns_date_only(self) -> None:
        """날씨 조회 실패: 날씨 문장을 빼고 날짜만 말하며 인사 자체는 실패하지 않는다."""

        def failing_fetch(*args, **kwargs) -> WeatherForecast:
            raise RuntimeError("KMA down")

        kst = timezone(timedelta(hours=9))
        now = datetime(2026, 12, 21, 8, 0, tzinfo=kst)
        ans = fetch_morning_briefing_ko("분당", now_kst=now, fetcher=failing_fetch)
        self.assertEqual(ans, "오늘은 12월 21일 월요일입니다.")

    def test_greeting_includes_weather_briefing_on_success(self) -> None:
        """날씨 성공 시 인사 발화 텍스트에 날씨 브리핑이 이어져야 한다."""
        briefing = (
            "오늘은 12월 21일 월요일입니다. "
            "분당은 맑고 현재 영하 2도, 낮 최고 5도입니다. 비 소식은 없습니다."
        )
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(
                Path(tmp),
                _dt(2026, 12, 21, 8, 0),
                briefing_override=briefing,
            )
            try:
                h.announce()
                self.assertTrue(h.greeted)
                self.assertEqual(
                    h.spoken_texts,
                    [f"안녕하세요, 포코박스 {UI_VERSION}입니다. {briefing}"],
                )
                self.assertEqual(h.last_greeting_date, "2026-12-21")
            finally:
                h.cleanup()

    def test_greeting_date_only_when_weather_fails(self) -> None:
        """날씨 실패 시 인사에는 날짜만 포함되며(날씨 문장 제외) 발화는 이뤄져야 한다."""
        briefing = "오늘은 12월 21일 월요일입니다."
        with tempfile.TemporaryDirectory() as tmp:
            h = GreetingHarness(
                Path(tmp),
                _dt(2026, 12, 21, 8, 0),
                briefing_override=briefing,
            )
            try:
                h.announce()
                self.assertTrue(h.greeted)
                self.assertEqual(
                    h.spoken_texts,
                    [f"안녕하세요, 포코박스 {UI_VERSION}입니다. {briefing}"],
                )
                self.assertNotIn("날씨", h.spoken_texts[0])
                self.assertNotIn("분당", h.spoken_texts[0])
            finally:
                h.cleanup()


if __name__ == "__main__":
    unittest.main()
