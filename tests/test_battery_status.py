"""Tests for sysfs battery status reading exposed on /display/state."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.daemon import _read_battery_status, _resolve_battery_supply  # noqa: E402


class TestReadBatteryStatus(unittest.TestCase):
    def test_unavailable_when_sysfs_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            info = _read_battery_status(Path(tmp) / "nonexistent")
        self.assertFalse(info["available"])

    def test_parses_full_sysfs_battery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "capacity").write_text("87\n")
            (root / "status").write_text("Charging")
            (root / "temp").write_text("312")
            (root / "current_now").write_text("-1245000")
            (root / "voltage_now").write_text("4350000")
            (root / "charge_full").write_text("2800000")
            (root / "charge_full_design").write_text("3400000")
            (root / "cycle_count").write_text("214")
            info = _read_battery_status(root)
        self.assertTrue(info["available"])
        self.assertEqual(info["capacity"], 87)
        self.assertEqual(info["status"], "Charging")
        self.assertEqual(info["temp_c"], 31.2)
        self.assertEqual(info["current_ma"], -1245)
        self.assertEqual(info["voltage_mv"], 4350)
        self.assertEqual(info["health_pct"], 82)
        self.assertEqual(info["cycle_count"], 214)

    def test_capacity_only_is_enough(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "capacity").write_text("45")
            info = _read_battery_status(root)
        self.assertTrue(info["available"])
        self.assertEqual(info["capacity"], 45)
        self.assertNotIn("temp_c", info)
        self.assertNotIn("health_pct", info)

    def test_garbage_files_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "capacity").write_text("not-a-number")
            (root / "status").write_text("")
            info = _read_battery_status(root)
        self.assertFalse(info["available"])

    def test_discovers_battery_typed_supply(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            psu = Path(tmp)
            usb = psu / "pmi8998-charger"
            usb.mkdir()
            (usb / "type").write_text("USB")
            bat = psu / "qcom-battery"
            bat.mkdir()
            (bat / "type").write_text("Battery")
            (bat / "capacity").write_text("99")
            (bat / "status").write_text("Charging")
            (bat / "temp").write_text("318")
            (bat / "current_now").write_text("-547851")
            (bat / "voltage_now").write_text("4061513")
            (bat / "charge_full_design").write_text("4000000")
            info = _read_battery_status(_resolve_battery_supply(psu))
        self.assertTrue(info["available"])
        self.assertEqual(info["capacity"], 99)
        self.assertEqual(info["status"], "Charging")
        self.assertEqual(info["temp_c"], 31.8)
        self.assertEqual(info["current_ma"], -548)
        self.assertEqual(info["voltage_mv"], 4062)
        self.assertNotIn("health_pct", info)


if __name__ == "__main__":
    unittest.main()
