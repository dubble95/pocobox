"""Regression tests for the voice daemon HTTP server error handling."""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.daemon import VoiceHTTPServer  # noqa: E402


class _UnusedHandler:
    def __init__(self, request, client_address, server):
        raise AssertionError("handler must not be instantiated in these tests")


class TestVoiceHTTPServerErrorHandling(unittest.TestCase):
    """Client disconnects must not spam the journal with tracebacks."""

    def setUp(self) -> None:
        self.server = VoiceHTTPServer(("127.0.0.1", 0), _UnusedHandler)
        self.addCleanup(self.server.server_close)

    def _handle_error(self, exc: BaseException) -> str:
        try:
            raise exc
        except type(exc):
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.server.handle_error(self.server, ("127.0.0.1", 54321))
        return stderr.getvalue()

    def test_broken_pipe_is_silently_ignored(self) -> None:
        output = self._handle_error(BrokenPipeError(32, "Broken pipe"))
        self.assertEqual(output, "")

    def test_connection_reset_is_silently_ignored(self) -> None:
        output = self._handle_error(ConnectionResetError(104, "Connection reset by peer"))
        self.assertEqual(output, "")

    def test_unexpected_errors_still_print_traceback(self) -> None:
        output = self._handle_error(ValueError("boom"))
        self.assertIn("ValueError", output)
        self.assertIn("Traceback", output)


if __name__ == "__main__":
    unittest.main()
