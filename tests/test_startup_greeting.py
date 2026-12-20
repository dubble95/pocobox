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

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.daemon import VoiceController  # noqa: E402
from voice_control.display_ui import UI_VERSION  # noqa: E402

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
    ) -> None:
        self.tmp_path = tmp_path
        self.now = now
        self.enable_tts = enable_tts
        self.startup_greeting = startup_greeting
        self.mock_save = mock_save
        self.spoken_texts: list[str] = []
        self.saved_prefs: list[dict] = []
        self._old_env: dict[str, str | None] = {}
        self._setup_env()
        self.controller = VoiceController()
        # Isolate time and TTS after construction; env stays set for announce().
        self.controller._now_kst = lambda: self.now  # type: ignore[assignment]
        self.controller._speak_answer = lambda text, **kw: self._on_speak(  # type: ignore[assignment]
            text
        )
        if mock_save:
            self.controller._save_voice_prefs = lambda: self._on_save()  # type: ignore[assignment]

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
        """Restore original environment variables."""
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
        return f"안녕하세요, 포코박스 {UI_VERSION}입니다."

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


if __name__ == "__main__":
    unittest.main()
