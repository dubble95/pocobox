"""Always-on Fullscreen Now Playing Kiosk HTML/CSS/JS UI with Portrait/Landscape Rotation & Live SSE Subtitles."""

from __future__ import annotations

import json
import os
from pathlib import Path

UI_VERSION = os.environ.get("POCOBOX_UI_VERSION", "15")

DISPLAY_MANIFEST = json.dumps(
    {
        "name": "PocoBox Now Playing",
        "short_name": "PocoBox",
        "start_url": "/display",
        "scope": "/",
        "display": "fullscreen",
        "orientation": "any",
        "background_color": "#0b0d12",
        "theme_color": "#0b0d12",
        "icons": [
            {
                "src": "/favicon.svg",
                "sizes": "any",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    },
    ensure_ascii=False,
)

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"

DISPLAY_HTML = (_ASSETS_DIR / "display.html").read_text(encoding="utf-8").replace("__UI_VERSION__", UI_VERSION)
