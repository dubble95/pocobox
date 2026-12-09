"""HTTP helpers that keep loopback voice requests off environment proxies."""

from __future__ import annotations

import urllib.request
from typing import Any


def create_local_session() -> Any | None:
    try:
        import requests
    except ImportError:
        return None
    session = requests.Session()
    session.trust_env = False
    return session


def open_local_url(request: urllib.request.Request | str, *, timeout: float):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=timeout)
