"""Regression tests for the voice daemon HTTP server error handling."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from voice_control.daemon import (  # noqa: E402
    MAX_REQUEST_BODY_BYTES,
    RepeatedYouTubeIssueLog,
    VoiceHTTPServer,
    make_handler,
)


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

    def test_repeated_progress_snapshots_are_summarized(self) -> None:
        throttle = RepeatedYouTubeIssueLog(interval_sec=60.0)
        self.assertEqual(throttle.record("progress", now=100.0), 0)
        self.assertIsNone(throttle.record("progress", now=100.1))
        self.assertIsNone(throttle.record("progress", now=159.9))
        self.assertEqual(throttle.record("progress", now=160.0), 2)
        self.assertEqual(throttle.record("pump-video", now=160.0), 0)


class TestVoiceTextDryRunQuery(unittest.TestCase):
    """/voice/text must honor curl-style query flags, not only JSON fields."""

    def _handler(self):
        controller = MagicMock()
        result = MagicMock()
        result.ok = True
        result.to_dict.return_value = {"ok": True, "action": "play_search"}
        controller.handle_text.return_value = result
        handler_cls = make_handler(controller)
        handler = handler_cls.__new__(handler_cls)
        sent = []
        handler._send_json = lambda code, payload: sent.append((code, payload))
        return handler, controller, sent

    def _post(self, handler, path, payload):
        body = json.dumps(payload).encode("utf-8")
        handler.path = path
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.do_POST()

    def test_query_dry_run_is_honored(self):
        handler, controller, sent = self._handler()
        self._post(handler, "/voice/text?dry_run=1", {"text": "아이유 밤편지 틀어줘", "use_cloud": False})
        controller.handle_text.assert_called_once_with("아이유 밤편지 틀어줘", dry_run=True, use_cloud=False)
        self.assertEqual(sent, [(200, {"ok": True, "action": "play_search"})])

    def test_body_dry_run_still_works(self):
        handler, controller, sent = self._handler()
        self._post(handler, "/voice/text", {"text": "아이유 밤편지 틀어줘", "dry_run": True})
        controller.handle_text.assert_called_once_with("아이유 밤편지 틀어줘", dry_run=True, use_cloud=True)

    def test_no_dry_run_defaults_to_false(self):
        handler, controller, sent = self._handler()
        self._post(handler, "/voice/text?dry_run=0", {"text": "아이유 밤편지 틀어줘"})
        controller.handle_text.assert_called_once_with("아이유 밤편지 틀어줘", dry_run=False, use_cloud=True)

    def test_use_cloud_query_flag(self):
        handler, controller, sent = self._handler()
        self._post(handler, "/voice/text?dry_run=1&use_cloud=0", {"text": "아이유 밤편지 틀어줘"})
        controller.handle_text.assert_called_once_with("아이유 밤편지 틀어줘", dry_run=True, use_cloud=False)

    def test_use_cloud_query_flag_enabled(self):
        handler, controller, sent = self._handler()
        self._post(handler, "/voice/text?dry_run=true&use_cloud=1", {"text": "아이유 밤편지 틀어줘"})
        controller.handle_text.assert_called_once_with("아이유 밤편지 틀어줘", dry_run=True, use_cloud=True)


class TestYouTubeProgressEndpoint(unittest.TestCase):
    def _handler(self):
        handler_cls = make_handler(MagicMock())
        handler = handler_cls.__new__(handler_cls)
        sent = []
        handler._send_json = lambda code, payload: sent.append((code, payload))
        return handler, sent

    def _post_progress(self, handler):
        body = json.dumps({"reason": "progress", "detail": "{}"}).encode("utf-8")
        handler.path = "/youtube/debug"
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.do_POST()

    def test_progress_requests_keep_responses_but_throttle_logs(self):
        handler, sent = self._handler()
        with self.assertLogs("pocobox-voice", level="INFO") as captured:
            for _ in range(200):
                self._post_progress(handler)
        progress_logs = [
            record for record in captured.records
            if "YOUTUBE-MEDIA progress" in record.getMessage()
        ]
        self.assertEqual(len(progress_logs), 1)
        self.assertEqual(sent, [(200, {"ok": True})] * 200)


class TestRequestBodyLimits(unittest.TestCase):
    def _handler(self):
        handler_cls = make_handler(MagicMock())
        handler = handler_cls.__new__(handler_cls)
        sent = []
        handler._send_json = lambda code, payload: sent.append((code, payload))
        handler.rfile = io.BytesIO(b"")
        return handler, sent

    def test_oversized_body_is_rejected_with_413(self):
        handler, sent = self._handler()
        handler.path = "/voice/text"
        handler.headers = {"Content-Length": str(MAX_REQUEST_BODY_BYTES + 1)}
        handler.do_POST()
        self.assertEqual(sent[0][0], 413)
        self.assertFalse(sent[0][1]["ok"])

    def test_invalid_content_length_is_rejected_with_400(self):
        handler, sent = self._handler()
        handler.path = "/voice/text"
        handler.headers = {"Content-Length": "not-a-number"}
        handler.do_POST()
        self.assertEqual(sent[0][0], 400)

    def test_negative_content_length_is_rejected_with_400(self):
        handler, sent = self._handler()
        handler.path = "/voice/text"
        handler.headers = {"Content-Length": "-5"}
        handler.do_POST()
        self.assertEqual(sent[0][0], 400)


class TestSecurityHeaders(unittest.TestCase):
    def test_html_response_includes_security_headers(self):
        handler_cls = make_handler(MagicMock())
        handler = handler_cls.__new__(handler_cls)
        headers = []
        handler.send_response = lambda code: None
        handler.send_header = lambda key, value: headers.append((key, value))
        handler.end_headers = lambda: None
        handler.wfile = io.BytesIO()
        handler._send_bytes(200, b"<!doctype html>", "text/html; charset=utf-8")
        hdrs = dict(headers)
        self.assertEqual(hdrs["X-Content-Type-Options"], "nosniff")
        self.assertEqual(hdrs["Referrer-Policy"], "no-referrer")
        self.assertEqual(hdrs["X-Frame-Options"], "SAMEORIGIN")
        self.assertIn("Content-Security-Policy", hdrs)

    def test_non_html_response_keeps_nosniff_without_csp(self):
        handler_cls = make_handler(MagicMock())
        handler = handler_cls.__new__(handler_cls)
        headers = []
        handler.send_response = lambda code: None
        handler.send_header = lambda key, value: headers.append((key, value))
        handler.end_headers = lambda: None
        handler.wfile = io.BytesIO()
        handler._send_bytes(200, b"{}", "application/json; charset=utf-8")
        hdrs = dict(headers)
        self.assertEqual(hdrs["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Content-Security-Policy", hdrs)


class TestPrivateAudioEndpoints(unittest.TestCase):
    def _handler(self, client_ip: str):
        controller = MagicMock()
        handler_cls = make_handler(controller)
        handler = handler_cls.__new__(handler_cls)
        handler.client_address = (client_ip, 12345)
        sent_json = []
        sent_bytes = []
        handler._send_json = lambda code, payload: sent_json.append((code, payload))
        handler._send_bytes = lambda code, data, content_type: sent_bytes.append((code, data, content_type))
        return handler, controller, sent_json, sent_bytes

    def test_non_loopback_clients_cannot_download_private_audio(self):
        for path in (
            "/debug/audio_history/recent.wav?seconds=1&channel=clean",
            "/telemetry/command_clip?file=command.wav",
            "/telemetry/wake_clip?file=wake.wav&label=pending",
        ):
            with self.subTest(path=path):
                handler, controller, sent_json, sent_bytes = self._handler("192.0.2.10")
                handler.path = path
                handler.do_GET()
                self.assertEqual(sent_json, [(403, {"ok": False, "error": "Private audio is available only from localhost"})])
                self.assertEqual(sent_bytes, [])
                controller.rolling_recorder.get_recent_wav.assert_not_called()

    def test_loopback_client_can_download_command_clip(self):
        with tempfile.TemporaryDirectory() as td:
            handler, controller, sent_json, sent_bytes = self._handler("127.0.0.1")
            controller.telemetry.command_clips_dir = Path(td)
            Path(td, "command.wav").write_bytes(b"test-wav")
            handler.path = "/telemetry/command_clip?file=command.wav"
            handler.do_GET()
            self.assertEqual(sent_json, [])
            self.assertEqual(sent_bytes, [(200, b"test-wav", "audio/wav")])

    def test_loopback_recent_wav_has_no_wildcard_cors(self):
        handler, controller, sent_json, _ = self._handler("127.0.0.1")
        controller.rolling_recorder.get_recent_wav.return_value = b"test-wav"
        headers = []
        statuses = []
        handler.path = "/debug/audio_history/recent.wav?seconds=1&channel=clean"
        handler.send_response = statuses.append
        handler.send_header = lambda key, value: headers.append((key, value))
        handler.end_headers = lambda: None
        handler.wfile = io.BytesIO()
        handler.do_GET()
        self.assertEqual(statuses, [200])
        self.assertEqual(handler.wfile.getvalue(), b"test-wav")
        self.assertNotIn("Access-Control-Allow-Origin", dict(headers))
        self.assertEqual(sent_json, [])

    def test_non_loopback_client_cannot_replay_audio_history(self):
        handler, controller, sent_json, _ = self._handler("192.0.2.10")
        handler.path = "/debug/audio_history/replay"
        handler.headers = {"Content-Length": "0"}
        handler.rfile = io.BytesIO()
        handler.do_POST()
        self.assertEqual(sent_json, [(403, {"ok": False, "error": "Private audio is available only from localhost"})])
        controller.replay_audio_history.assert_not_called()

    def test_loopback_client_can_replay_audio_history(self):
        handler, controller, sent_json, _ = self._handler("127.0.0.1")
        controller.replay_audio_history.return_value = {"ok": True, "replayed": True}
        body = b'{"seconds": 1, "channel": "clean"}'
        handler.path = "/debug/audio_history/replay"
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = io.BytesIO(body)
        handler.do_POST()
        self.assertEqual(sent_json, [(200, {"ok": True, "replayed": True})])
        controller.replay_audio_history.assert_called_once_with(seconds=1.0, channel="clean")


if __name__ == "__main__":
    unittest.main()
