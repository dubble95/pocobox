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

from voice_control.daemon import RepeatedYouTubeIssueLog, VoiceHTTPServer  # noqa: E402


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


class TestYouTubeDiagnosticLogging(unittest.TestCase):
    def test_successful_debug_polling_is_quiet_but_failures_remain(self) -> None:
        self.assertFalse(VoiceHTTPServer.should_log_request(('"POST /youtube/debug HTTP/1.1"', "200", "12")))
        self.assertTrue(VoiceHTTPServer.should_log_request(('"POST /youtube/debug HTTP/1.1"', "500", "12")))
        self.assertTrue(VoiceHTTPServer.should_log_request(('"POST /youtube/stream HTTP/1.1"', "200", "12")))

    def test_repeated_viewer_errors_are_summarized_without_losing_other_errors(self) -> None:
        throttle = RepeatedYouTubeIssueLog(interval_sec=60.0)
        results = []
        for reason in ("mse-unsupported-mime", "viewer-media-error"):
            results.append(throttle.record(reason, now=100.0))
            results.extend(throttle.record(reason, now=100.1) for _ in range(99))
        self.assertEqual(results, [0, *([None] * 99), 0, *([None] * 99)])
        self.assertEqual(throttle.record("pump-video", now=100.2), 0)
        self.assertEqual(throttle.record("mse-unsupported-mime", now=160.0), 99)
        self.assertEqual(throttle.record("viewer-media-error", now=160.0), 99)


if __name__ == "__main__":
    unittest.main()
