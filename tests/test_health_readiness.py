from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))

from voice_control.daemon import VoiceController, make_handler  # noqa: E402


class VoiceReadinessEndpointTest(unittest.TestCase):
    def _handler(self, *, lms: bool, stt: bool):
        controller = MagicMock()
        controller.health.return_value = {
            "ok": True,
            "lms_connected": lms,
            "local_stt": {"available": stt},
        }
        controller.interpreter.local_stt_health.return_value = {"available": stt}
        controller.readiness = lambda: VoiceController.readiness(controller)
        handler_cls = make_handler(controller)
        handler = handler_cls.__new__(handler_cls)
        sent = []
        handler._send_json = lambda code, payload: sent.append((code, payload))
        handler._send_bytes = lambda code, body, content_type, head_only=False: sent.append((code, head_only))
        return handler, sent

    def test_ready_returns_200_only_when_lms_and_stt_are_available(self) -> None:
        handler, sent = self._handler(lms=True, stt=True)
        handler.path = "/ready"
        handler.do_GET()
        self.assertEqual(sent, [(200, {"ok": True, "ready": True, "dependencies": {"lms": True, "stt": True}})])

    def test_dependency_failures_return_503_without_changing_health(self) -> None:
        for lms, stt in ((False, True), (True, False), (False, False)):
            with self.subTest(lms=lms, stt=stt):
                handler, sent = self._handler(lms=lms, stt=stt)
                handler.path = "/ready"
                handler.do_GET()
                self.assertEqual(sent[0][0], 503)
                self.assertFalse(sent[0][1]["ready"])
                sent.clear()
                handler.path = "/health"
                handler.do_GET()
                self.assertEqual(sent, [(200, {"ok": True, "lms_connected": lms, "local_stt": {"available": stt}})])

    def test_ready_head_matches_get_status(self) -> None:
        handler, sent = self._handler(lms=True, stt=False)
        handler.path = "/ready"
        handler.do_HEAD()
        self.assertEqual(sent, [(503, True)])


if __name__ == "__main__":
    unittest.main()
