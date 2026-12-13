"""Regression tests for restoring the fixed kiosk rotation during boot."""

from __future__ import annotations

import importlib.util
import os
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
MODULE_PATH = REPO_ROOT / "infra" / "display" / "pocobox-autorotate.py"


def load_autorotate():
    spec = importlib.util.spec_from_file_location("pocobox_autorotate_boot", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class DisplayRotationBootTests(unittest.TestCase):
    def test_persistent_lock_is_read_before_user_runtime_appears(self) -> None:
        autorotate = load_autorotate()
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp) / "run" / "user" / "10000"
            lock_file = runtime_dir / "pocobox-rotation-lock"
            persist = Path(tmp) / "display-rotation"
            persist.write_text("270", encoding="utf-8")

            with mock.patch.dict(os.environ, {"DISPLAY_ROTATION_PERSIST": str(persist)}):
                autorotate.restore_persistent_rotation(lock_file)
                self.assertFalse(runtime_dir.exists())
                self.assertEqual(autorotate.read_rotation_lock(lock_file), "270")

                runtime_dir.mkdir(parents=True)
                lock_file.write_text("90", encoding="utf-8")
                self.assertEqual(autorotate.read_rotation_lock(lock_file), "90")

            self.assertEqual(lock_file.read_text(encoding="utf-8"), "90")

    def test_locked_rotation_applies_without_accelerometer_monitor(self) -> None:
        autorotate = load_autorotate()
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp) / "runtime"
            runtime_dir.mkdir()
            (runtime_dir / "wayland-0").write_bytes(b"")
            persist = Path(tmp) / "display-rotation"
            persist.write_text("270", encoding="utf-8")
            env = {
                "DISPLAY_ROTATION": "auto",
                "DISPLAY_ROTATION_PERSIST": str(persist),
                "KIOSK_RUNTIME_DIR": str(runtime_dir),
                "WAYLAND_DISPLAY": "wayland-0",
            }

            def stop_after_apply(_runtime_dir: str, transform: str, _output: str = "") -> bool:
                self.assertEqual(transform, "270")
                signal.raise_signal(signal.SIGTERM)
                return True

            with mock.patch.dict(os.environ, env), mock.patch.object(
                autorotate.shutil,
                "which",
                side_effect=lambda name: None if name == "monitor-sensor" else "/usr/bin/wlr-randr",
            ), mock.patch.object(autorotate.select, "select", return_value=([], [], [])), mock.patch.object(
                autorotate, "apply_transform", side_effect=stop_after_apply
            ) as apply_transform:
                self.assertEqual(autorotate.main(), 0)

            apply_transform.assert_called_once_with(str(runtime_dir), "270", "")


if __name__ == "__main__":
    unittest.main()
