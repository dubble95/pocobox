"""Real-time PocoBox Voice, AEC Mic Meter, USB DAC, and LMS Control Dashboard."""

from __future__ import annotations

from pathlib import Path

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"

DASHBOARD_HTML = (_ASSETS_DIR / "dashboard.html").read_text(encoding="utf-8")
