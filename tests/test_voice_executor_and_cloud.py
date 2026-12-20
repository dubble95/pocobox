#!/usr/bin/env python3
"""Unit tests for VoiceExecutor, HybridVoiceInterpreter (Gemini/OpenAI mocks), VAD, and chimes."""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import threading
import time
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from lms_client import (  # noqa: E402
    LMSClient,
    extract_tidal_track_id,
    is_classical_movement_work,
    parse_movement_number,
)
from voice_control.audio_capture import analyze_wav_bytes, pcm_to_wav_bytes, trim_silence_wav  # noqa: E402
from voice_control.cloud_stt_intent import (  # noqa: E402
    ConversationContext,
    HybridVoiceInterpreter,
    _intent_from_llm_payload,
)
from voice_control.executor import VoiceExecutor, format_command_ack  # noqa: E402
from voice_control.feedback import _synthesize_tone_wav_cached, synthesize_tone_wav  # noqa: E402
from voice_control.intent_schema import IntentAction, VoiceIntent  # noqa: E402
from voice_control.rule_parser import parse_command  # noqa: E402


class _SttProxyHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        self.server.hits += 1
        if self.server.is_proxy:
            status = 502
            body = b'{"error": "unexpected proxy use"}'
        else:
            status = 200
            body = b'{"ok": true, "text": "\xed\x8f\xac\xec\xbd\x94\xec\x95\xbc"}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass


@contextmanager
def _stt_and_sentinel_proxy():
    direct = ThreadingHTTPServer(("127.0.0.1", 0), _SttProxyHandler)
    proxy = ThreadingHTTPServer(("127.0.0.1", 0), _SttProxyHandler)
    direct.is_proxy = False
    direct.hits = 0
    proxy.is_proxy = True
    proxy.hits = 0
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in (direct, proxy)]
    for thread in threads:
        thread.start()
    try:
        direct_url = f"http://127.0.0.1:{direct.server_port}"
        proxy_url = f"http://127.0.0.1:{proxy.server_port}"
        yield direct_url, proxy_url, direct, proxy
    finally:
        for server in (direct, proxy):
            server.shutdown()
            server.server_close()
        for thread in threads:
            thread.join(timeout=2.0)


class FakeLMSClient(LMSClient):
    """In-memory mock LMS server simulating players, TIDAL search fallback, favorites, and volume."""

    def __init__(self) -> None:
        super().__init__(host="127.0.0.1", port=9000)
        self.volume = 50
        self.muted = False
        self.mode = "stop"
        self.repeat = 0
        self.fail_play = False
        self.played_items: list[str] = []
        self.commands: list[tuple[str, list]] = []

    def call(self, player_id: str, command: list, timeout: float | None = None) -> dict:
        self.commands.append((player_id, command))
        if command[0] == "serverstatus":
            return {
                "players_loop": [
                    {"playerid": "02:70:6f:63:6f:01", "name": "pocobox", "connected": 1, "power": 1}
                ]
            }
        if command[0] == "power":
            return {}
        if command[0] == "play":
            self.mode = "play"
            return {}
        if command[0] == "pause":
            self.mode = "pause"
            return {}
        if command[0] == "playlist" and command[1] == "index":
            return {}
        if command[0] == "playlist" and command[1] == "repeat":
            self.repeat = int(command[2])
            return {}
        if command[0] == "mixer" and command[1] == "volume":
            if command[2] == "?":
                return {"_volume": self.volume}
            self.volume = int(command[2])
            return {}
        if command[0] == "mixer" and command[1] == "muting":
            self.muted = bool(command[2])
            return {}
        if command[0] == "status":
            return {
                "player_name": "pocobox",
                "mode": self.mode,
                "power": 1,
                "mixer volume": self.volume,
                "playlist_tracks": 1,
                "playlist repeat": self.repeat,
                "playlist_loop": [{"title": "Through the Night", "artist": "IU", "album": "Palette"}],
            }
        if command[0] == "favorites" and command[1] == "items":
            return {"loop_loop": [{"id": "0", "name": "Jazz Radio"}, {"id": "1", "name": "IU Favorites"}]}
        if command[0] == "favorites" and command[1] == "playlist":
            self.played_items.append(f"fav:{command[3]}")
            return {}
        if command[0] == "tidal" and command[1] == "items":
            item_id = next((c.split(":", 1)[1] for c in command if isinstance(c, str) and c.startswith("item_id:")), None)
            search = next((c.split(":", 1)[1] for c in command if isinstance(c, str) and c.startswith("search:")), None)
            if item_id is None and search is None:
                return {
                    "loop_loop": [
                        {"id": "2", "name": "My Mix", "type": "playlist"},
                        {"id": "7", "name": "Search", "type": "search"},
                    ]
                }
            if item_id == "2":
                return {"loop_loop": [{"id": "2.0", "name": "My Mix 1", "type": "playlist", "isaudio": 1}]}
            if item_id == "7" and search:
                return {
                    "loop_loop": [
                        {"id": f"7_{search}.2", "name": "Artists"},
                        {"id": f"7_{search}.3", "name": "Albums"},
                        {"id": f"7_{search}.4", "name": "Songs"},
                    ]
                }
            # Simulate Korean combined query returning 0 hits while English query succeeds!
            if item_id == "7_아이유 밤편지.4":
                return {"loop_loop": []}
            # Live TIDAL rejects the Korean musical title but matches the canonical English title.
            if item_id in ("7_오페라 유령.4", "7_오페라의 유령.4"):
                return {"loop_loop": []}
            if item_id == "7_The Phantom of the Opera.4":
                return {
                    "loop_loop": [
                        {"id": "7_phantom.4.0", "name": "The Phantom Of The Opera", "isaudio": 1, "type": "audio"},
                    ]
                }
            if item_id == "7_IU Through the Night.4":
                return {
                    "loop_loop": [
                        {"id": "7_iu.4.0", "name": "Through the Night (Karaoke)", "isaudio": 1, "type": "audio"},
                        {"id": "7_iu.4.1", "name": "Through the Night", "isaudio": 1, "type": "audio"},
                    ]
                }
            # A Korean title search can return unrelated songs. They must not win
            # merely because the remote catalog returned a non-empty result list.
            if item_id == "7_쇼팽 발라드.4":
                return {
                    "loop_loop": [
                        {"id": "7_wrong.4.0", "name": "Kata Mereka Ini Berlebihan", "isaudio": 1, "type": "audio"},
                    ]
                }
            if item_id == "7_Chopin Ballades.4":
                return {
                    "loop_loop": [
                        {"id": "7_chopin.4.0", "name": "Chopin: Ballade No. 1 in G Minor, Op. 23", "isaudio": 1, "type": "audio"},
                    ]
                }
            if item_id == "7_Coldplay.2":
                return {"loop_loop": [{"id": "7_cp.2.0", "name": "Coldplay", "isaudio": 0, "hasitems": 1}]}
            if item_id == "7_cp.2.0":
                return {"loop_loop": [{"id": "7_cp.2.0.top", "name": "Top Tracks", "isaudio": 1}]}
            # Simulate Beethoven Symphony No. 5 album with 4 movements
            if item_id == "7_Beethoven Symphony No. 5.3":
                return {
                    "loop_loop": [
                        {
                            "id": "7_beet5_alb",
                            "name": "Beethoven: Symphony No. 5, Op. 67",
                            "type": "playlist",
                            "isaudio": 1,
                            "hasitems": 1,
                        }
                    ]
                }
            if item_id == "7_beet5_alb":
                return {
                    "loop_loop": [
                        {"id": "7_b5.0", "name": "Symphony No. 5 in C Minor, Op. 67: I. Allegro con brio", "isaudio": 1, "type": "audio"},
                        {"id": "7_b5.1", "name": "Symphony No. 5 in C Minor, Op. 67: II. Andante con moto", "isaudio": 1, "type": "audio"},
                        {"id": "7_b5.2", "name": "Symphony No. 5 in C Minor, Op. 67: III. Allegro", "isaudio": 1, "type": "audio"},
                        {"id": "7_b5.3", "name": "Symphony No. 5 in C Minor, Op. 67: IV. Allegro", "isaudio": 1, "type": "audio"},
                    ]
                }
            # Simulate Rachmaninoff Piano Concerto No. 2 album with 3 movements
            if item_id == "7_Rachmaninoff Piano Concerto No. 2.3":
                return {
                    "loop_loop": [
                        {
                            "id": "7_rach2_alb",
                            "name": "Rachmaninoff: Piano Concerto No. 2 in C Minor, Op. 18",
                            "type": "playlist",
                            "isaudio": 1,
                            "hasitems": 1,
                        }
                    ]
                }
            if item_id == "7_rach2_alb":
                return {
                    "loop_loop": [
                        {"id": "7_r2.0", "name": "Piano Concerto No. 2 in C Minor, Op. 18: I. Moderato", "isaudio": 1, "type": "audio"},
                        {"id": "7_r2.1", "name": "Piano Concerto No. 2 in C Minor, Op. 18: II. Adagio sostenuto", "isaudio": 1, "type": "audio"},
                        {"id": "7_r2.2", "name": "Piano Concerto No. 2 in C Minor, Op. 18: III. Allegro scherzando", "isaudio": 1, "type": "audio"},
                    ]
                }
            # Simulate Schubert artist -> Top Tracks (used by artist-level recovery).
            # Track searches for "Schubert Erlkönig"/"Erlkönig"/"Schubert 마왕" return no hits,
            # while a direct artist lookup for "Schubert" resolves to Top Tracks.
            if item_id == "7_Schubert.2":
                return {
                    "loop_loop": [
                        {"id": "7_schubert_artist", "name": "Schubert", "isaudio": 0, "hasitems": 1}
                    ]
                }
            if item_id == "7_schubert_artist":
                return {
                    "loop_loop": [{"id": "7_schubert.2.top", "name": "Top Tracks", "isaudio": 1}]
                }
            return {"loop_loop": []}
        if command[0] == "tidal" and command[1] == "playlist" and command[2] == "play":
            self.played_items.append(command[3])
            if self.fail_play:
                self.mode = "stop"
                return {"error": "TIDAL play failed: item not playable"}
            self.mode = "play"
            return {}
        if command[0] == "tidal" and command[1] == "playlist" and command[2] == "add":
            self.played_items.append(f"add:{command[3]}")
            return {}
        if command[0] == "tidal" and command[1] == "playlist" and command[2] == "insert":
            self.played_items.append(f"insert:{command[3]}")
            return {}
        return {}


class TestVoiceExecutorAndCloud(unittest.TestCase):
    def test_tidal_fallback_and_karaoke_penalty(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = parse_command("아이유 밤편지 틀어줘")
        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        # Should pick original track over Karaoke variant
        self.assertEqual(res.details["title"], "Through the Night")
        self.assertEqual(lms.played_items[-1], "item_id:7_iu.4.1")

    def test_artist_drilldown_to_top_tracks(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = parse_command("콜드플레이 틀어줘")
        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.details["category"], "artists")
        self.assertEqual(lms.played_items[-1], "item_id:7_cp.2.0.top")

    def test_parse_command_schubert_erlkönig_uses_canonical_query(self) -> None:
        # "슈베르트의 마왕 틀어줘" must resolve to the canonical TIDAL title
        # "Schubert Erlkönig" instead of failing on the Korean-only title.
        intent = parse_command("슈베르트의 마왕 틀어줘")
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "Schubert Erlkönig")
        self.assertIn("Erlkönig", intent.all_queries())

    def test_korean_chopin_ballade_uses_canonical_track_query(self) -> None:
        intent = parse_command("쇼팽 발라드 틀어줘")

        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "Chopin Ballades")
        self.assertEqual(intent.search_type, "track")
        self.assertIn("쇼팽 발라드", intent.fallback_queries)

        lms = FakeLMSClient()
        result = VoiceExecutor(lms).execute(intent)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.details["matched_query"], "Chopin Ballades")
        self.assertIn("Ballade No. 1", result.details["title"])
        self.assertEqual(lms.played_items[-1], "item_id:7_chopin.4.0")

    def test_korean_phantom_of_the_opera_uses_canonical_tidal_query(self) -> None:
        intent = parse_command("오페라의 유령 틀어줘")

        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "The Phantom of the Opera")
        self.assertEqual(intent.search_type, "track")
        self.assertEqual(intent.display_query, "오페라의 유령")
        self.assertIn("오페라의 유령", intent.fallback_queries)

        lms = FakeLMSClient()
        result = VoiceExecutor(lms).execute(intent)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.details["matched_query"], "The Phantom of the Opera")
        self.assertEqual(result.details["title"], "The Phantom Of The Opera")
        self.assertEqual(lms.played_items[-1], "item_id:7_phantom.4.0")

    def test_korean_ballade_without_composer_remains_genre_playlist(self) -> None:
        intent = parse_command("발라드 틀어줘")

        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.search_type, "playlist")
        self.assertNotIn("Ballades", intent.all_queries())

    def test_unrelated_tidal_result_does_not_block_canonical_fallback(self) -> None:
        intent = VoiceIntent(
            action=IntentAction.PLAY_SEARCH,
            raw_text="쇼팽 발라드 틀어줘",
            query="쇼팽 발라드",
            fallback_queries=["Chopin Ballades"],
            search_type="track",
        )
        lms = FakeLMSClient()

        result = VoiceExecutor(lms).execute(intent)

        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.details["matched_query"], "Chopin Ballades")
        self.assertIn("Ballade No. 1", result.details["title"])
        self.assertNotIn("item_id:7_wrong.4.0", lms.played_items)

    def test_llm_payload_promotes_canonical_alias_before_korean_fallback(self) -> None:
        intent = _intent_from_llm_payload(
            {
                "action": "play_search",
                "query": "쇼팽 발라드",
                "answer": "",
            },
            provider="local-slm-test",
            raw_fallback="쇼팽 발라드 틀어줘",
        )

        self.assertEqual(intent.query, "Chopin Ballades")
        self.assertEqual(intent.fallback_queries[0], "쇼팽 발라드")

    def test_llm_fallback_queries_require_string_arrays(self) -> None:
        for invalid in ("밤편지", {"query": "밤편지"}):
            with self.subTest(invalid=invalid):
                intent = _intent_from_llm_payload(
                    {
                        "action": "play_search",
                        "query": "Unknown Song",
                        "fallback_queries": invalid,
                    },
                    provider="gemini-text",
                    raw_fallback="포코야 Unknown Song 틀어줘",
                )
                self.assertEqual(intent.fallback_queries, [])

        intent = _intent_from_llm_payload(
            {
                "action": "play_search",
                "query": "Unknown Song",
                "fallback_queries": ["밤편지", 42, "", "IU"],
            },
            provider="gemini-text",
            raw_fallback="포코야 Unknown Song 틀어줘",
        )
        self.assertEqual(intent.fallback_queries, ["밤편지", "IU"])

    def test_tidal_artist_recovery_plays_top_tracks_when_track_not_found(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = VoiceIntent(
            action=IntentAction.PLAY_SEARCH,
            raw_text="슈베르트의 마왕 틀어줘",
            query="Schubert Erlkönig",
            fallback_queries=["Erlkönig", "Schubert 마왕", "Schubert"],
            display_query="마왕",
            search_type="track",
            confidence=0.9,
        )
        res = executor._tidal_artist_top_tracks_recovery(
            "02:70:6f:63:6f:01", "Schubert Erlkönig", intent, dry_run=False
        )
        self.assertIsNotNone(res)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.details["recovery"], "artist_top_tracks")
        self.assertEqual(res.details["artist"], "Schubert")
        self.assertEqual(res.details["original_query"], "Schubert Erlkönig")
        self.assertIn("대표곡", res.message)
        self.assertEqual(lms.played_items[-1], "item_id:7_schubert.2.top")

    def test_tidal_artist_recovery_skipped_when_no_artist_named(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = VoiceIntent(
            action=IntentAction.PLAY_SEARCH,
            raw_text="존재하지 않는 가수 미상곡 틀어줘",
            query="존재하지 않는 가수 미상곡",
            fallback_queries=[],
            display_query="존재하지 않는 가수 미상곡",
            search_type="track",
            confidence=0.5,
        )
        res = executor._tidal_artist_top_tracks_recovery(
            "02:70:6f:63:6f:01", "존재하지 않는 가수 미상곡", intent, dry_run=False
        )
        self.assertIsNone(res)

    def test_tidal_search_failure_is_graceful_without_crash(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = parse_command("존재하지 않는 가수 미상곡 틀어줘")
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        res = executor.execute(intent)
        self.assertFalse(res.ok)
        self.assertIn("검색 결과를 찾지 못했습니다", res.message)
        # No exception and no spurious playback
        self.assertFalse(any("play" in str(c) for c in lms.played_items))

    def test_tidal_play_failure_is_reported_not_silent_success(self) -> None:
        # TIDAL search finds a track but the LMS play command fails.
        # Before the fix, tidal_search_and_play returned {"ok": True} even when
        # the play command failed, so the executor reported "재생 시작" with no audio.
        lms = FakeLMSClient()
        lms.fail_play = True
        executor = VoiceExecutor(lms)
        intent = parse_command("아이유 밤편지 틀어줘")
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        res = executor.execute(intent)
        # Play failure must be reported as ok=False, not silent success.
        self.assertFalse(res.ok, res.message)
        # The play command was attempted (not silently skipped) — played_items
        # records the item_id passed to "tidal playlist play".
        self.assertTrue(lms.played_items, "no play command was sent to LMS")

    def test_queue_next_command_parsing_and_execution(self) -> None:
        lms = FakeLMSClient()
        lms.mode = "play"
        executor = VoiceExecutor(lms)

        # 1. "다음곡으로 ... 틀어줘"
        intent1 = parse_command("다음곡으로 아이유 밤편지 틀어줘")
        self.assertEqual(intent1.action, IntentAction.QUEUE_NEXT)
        self.assertIn("Through the Night", intent1.query)
        self.assertEqual(format_command_ack(intent1), "네, 아이유 밤편지 다음 곡으로 예약해둘게요.")
        res1 = executor.execute(intent1)
        self.assertTrue(res1.ok, res1.message)
        self.assertEqual(res1.action, "queue_next")
        self.assertEqual(lms.played_items[-1], "insert:item_id:7_iu.4.1")

        # 2. "아이유 밤편지 예약해줘"
        intent2 = parse_command("아이유 밤편지 예약해줘")
        self.assertEqual(intent2.action, IntentAction.QUEUE_NEXT)
        self.assertEqual(format_command_ack(intent2), "네, 아이유 밤편지 다음 곡으로 예약해둘게요.")
        res2 = executor.execute(intent2)
        self.assertTrue(res2.ok, res2.message)
        self.assertEqual(res2.action, "queue_next")
        self.assertEqual(lms.played_items[-1], "insert:item_id:7_iu.4.1")

        # 3. "다음 곡으로 뉴진스 하입보이 예약해줘"
        intent3 = parse_command("다음 곡으로 뉴진스 하입보이 예약해줘")
        self.assertEqual(intent3.action, IntentAction.QUEUE_NEXT)
        self.assertIn("NewJeans Hype Boy", intent3.query)

        # 4. "뉴진스 디토 다음 곡으로 틀어줘"
        intent4 = parse_command("뉴진스 디토 다음 곡으로 틀어줘")
        self.assertEqual(intent4.action, IntentAction.QUEUE_NEXT)
        self.assertIn("NewJeans Ditto", intent4.query)

        # 5. "아이유 좋은 날 예약"
        intent5 = parse_command("아이유 좋은 날 예약")
        self.assertEqual(intent5.action, IntentAction.QUEUE_NEXT)

        # 6. "Play Fix You next"
        intent6 = parse_command("Play Fix You next")
        self.assertEqual(intent6.action, IntentAction.QUEUE_NEXT)
        self.assertIn("Fix You", intent6.query)

        # 7. "add Fix You to queue"
        intent7 = parse_command("add Fix You to queue")
        self.assertEqual(intent7.action, IntentAction.QUEUE_NEXT)
        self.assertIn("Fix You", intent7.query)

        # 8. "다음곡으로 틀어줘" (no song query) -> NEXT
        intent8 = parse_command("다음곡으로 틀어줘")
        self.assertEqual(intent8.action, IntentAction.NEXT)

    def test_queue_next_classical_suite(self) -> None:
        lms = FakeLMSClient()
        lms.mode = "play"
        executor = VoiceExecutor(lms)

        intent = parse_command("베토벤 교향곡 5번 예약해줘")
        self.assertEqual(intent.action, IntentAction.QUEUE_NEXT)
        self.assertEqual(intent.search_type, "classical")

        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.action, "queue_next")
        # All 4 movements should have been inserted
        inserted_items = [x for x in lms.played_items if x.startswith("insert:")]
        self.assertEqual(len(inserted_items), 4)
        # Because we insert in reversed order, final queue order is mvt 1, 2, 3, 4
        # In LMS, last inserted ends up at cur_index + 1
        self.assertEqual(inserted_items[-1], "insert:item_id:7_b5.0")

    def test_classical_movement_parser_and_work_detector(self) -> None:
        self.assertTrue(is_classical_movement_work("베토벤 교향곡 5번"))
        self.assertTrue(is_classical_movement_work("차이코프스키 심포니 6번"))
        self.assertTrue(is_classical_movement_work("라흐마니노프 피아노 협주곡 2번"))
        self.assertTrue(is_classical_movement_work("모차르트 피아노 소나타 16번"))
        self.assertTrue(is_classical_movement_work("바흐 첼로 모음곡 1번"))
        self.assertTrue(is_classical_movement_work("현악 4중주 1번"))
        self.assertTrue(is_classical_movement_work("Beethoven Symphony No. 5"))
        self.assertTrue(is_classical_movement_work("Chopin Piano Sonata No. 2"))
        self.assertFalse(is_classical_movement_work("아이유 밤편지"))
        self.assertFalse(is_classical_movement_work("콜드플레이 픽스 유"))
        self.assertFalse(is_classical_movement_work("쇼팽 겨울바람"))

        # Movement number parser tests
        self.assertEqual(parse_movement_number("Symphony No. 5: I. Allegro con brio"), 1)
        self.assertEqual(parse_movement_number("Symphony No. 5: II. Andante con moto"), 2)
        self.assertEqual(parse_movement_number("Piano Concerto No. 2: 2. Adagio sostenuto"), 2)
        self.assertEqual(parse_movement_number("Piano Concerto No. 2: 3. Allegro scherzando"), 3)
        self.assertEqual(parse_movement_number("Piano Sonata No. 2: III. Marche funèbre"), 3)
        self.assertEqual(parse_movement_number("Piano Sonata No. 2: IV. Finale"), 4)
        self.assertEqual(parse_movement_number("Piano Concerto No. 1: 1a. Allegro non troppo"), 1)
        self.assertEqual(parse_movement_number("Cello Suite No. 1: I. Prélude"), 1)
        self.assertEqual(parse_movement_number("베토벤 교향곡 5번 1악장"), 1)
        self.assertEqual(parse_movement_number("라흐마니노프 협주곡 제2악장"), 2)
        self.assertIsNone(parse_movement_number("Through the Night"))
        self.assertIsNone(parse_movement_number("Fix You"))

    def test_classical_multi_movement_sequential_playback(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = parse_command("베토벤 교향곡 5번 틀어줘")
        self.assertEqual(intent.search_type, "classical")

        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.details["category"], "classical_work")
        self.assertEqual(res.details["movements_count"], 4)
        self.assertIn("전 4악장", res.details["title"])

        # Movement 1 played first (playlist play), followed by movements 2, 3, 4 sequentially (playlist add)
        expected_sequence = [
            "item_id:7_b5.0",
            "add:item_id:7_b5.1",
            "add:item_id:7_b5.2",
            "add:item_id:7_b5.3",
        ]
        self.assertEqual(lms.played_items, expected_sequence)

    def test_classical_concerto_sequential_playback(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        intent = parse_command("라흐마니노프 피아노 협주곡 2번 틀어줘")
        self.assertEqual(intent.search_type, "classical")

        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.details["category"], "classical_work")
        self.assertEqual(res.details["movements_count"], 3)
        self.assertIn("전 3악장", res.details["title"])

        expected_sequence = [
            "item_id:7_r2.0",
            "add:item_id:7_r2.1",
            "add:item_id:7_r2.2",
        ]
        self.assertEqual(lms.played_items, expected_sequence)

    def test_classical_explicit_movement_request(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)
        # Explicit request for Movement 2
        intent = parse_command("베토벤 교향곡 5번 2악장 틀어줘")
        res = executor.execute(intent)
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.details["category"], "classical_work")
        self.assertEqual(res.details["start_movement"], 2)
        # Should start from Movement 2 and queue subsequent movements 3 and 4
        expected_sequence = [
            "item_id:7_b5.1",
            "add:item_id:7_b5.2",
            "add:item_id:7_b5.3",
        ]
        self.assertEqual(lms.played_items, expected_sequence)

    def test_playback_volume_and_mix_controls(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)

        self.assertTrue(executor.execute(parse_command("마이믹스 틀어줘")).ok)
        self.assertEqual(lms.played_items[-1], "item_id:2.0")

        self.assertTrue(executor.execute(parse_command("볼륨 70으로 맞춰줘")).ok)
        self.assertEqual(lms.volume, 70)

        self.assertTrue(executor.execute(parse_command("조금만 줄여줘")).ok)
        self.assertEqual(lms.volume, 65)

        self.assertTrue(executor.execute(parse_command("음소거 해줘")).ok)
        self.assertTrue(lms.muted)

        self.assertTrue(executor.execute(parse_command("음소거 해제")).ok)
        self.assertFalse(lms.muted)

        np = executor.execute(parse_command("지금 나오는 노래 뭐야?"))
        self.assertTrue(np.ok)
        self.assertIn("Through the Night", np.message)

        neg = executor.execute(parse_command("오늘 점심 뭐 먹지?"))
        self.assertFalse(neg.ok)
        self.assertEqual(neg.action, IntentAction.UNKNOWN.value)

    def test_single_track_repeat_voice_commands_and_toggle(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)

        intent = parse_command("한곡 무한 재생")
        self.assertEqual(intent.action, IntentAction.REPEAT_ONE)
        self.assertTrue(intent.enabled)
        self.assertEqual(format_command_ack(intent), "네, 현재 곡을 계속 반복할게요.")
        res = executor.execute(intent)
        self.assertTrue(res.ok)
        self.assertTrue(res.details["repeat_one"])
        self.assertEqual(lms.repeat, 1)
        self.assertTrue(lms.now_playing("02:70:6f:63:6f:01")["repeat_one"])

        toggle = executor.execute(VoiceIntent(action=IntentAction.REPEAT_ONE))
        self.assertTrue(toggle.ok)
        self.assertFalse(toggle.details["repeat_one"])
        self.assertEqual(lms.repeat, 0)

        lms.repeat = 1
        off_intent = parse_command("반복 재생 꺼줘")
        self.assertFalse(off_intent.enabled)
        self.assertEqual(format_command_ack(off_intent), "네, 한 곡 반복을 해제할게요.")
        self.assertTrue(executor.execute(off_intent).ok)
        self.assertEqual(lms.repeat, 0)

        dry_run = executor.execute(intent, dry_run=True)
        self.assertTrue(dry_run.ok)
        self.assertEqual(lms.repeat, 0)

    def test_repeat_modifier_on_play_command_enables_repeat(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms)

        for text in ("현재곡을 무한반복해줘", "이 노래 반복해줘", "지금 곡 반복"):
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.REPEAT_ONE)
                self.assertTrue(intent.enabled)

        intent = parse_command("아이유 밤편지 반복해서 틀어줘")
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertTrue(intent.repeat_one)
        self.assertEqual(format_command_ack(intent), "네, 아이유 밤편지 반복해서 틀어드릴게요.")
        res = executor.execute(intent)
        self.assertTrue(res.ok)
        self.assertEqual(lms.repeat, 1)
        self.assertTrue(res.details.get("repeat_one"))

    def test_dac_mode_volume_controls_disabled_and_explains(self) -> None:
        lms = FakeLMSClient()
        executor = VoiceExecutor(lms, is_dac_mode_fn=lambda: True)

        res = executor.execute(parse_command("볼륨 70으로 맞춰줘"))
        self.assertTrue(res.ok)
        self.assertTrue(res.details.get("volume_disabled"))
        self.assertEqual(res.details.get("fixed_volume"), 100)
        self.assertIn("100%로 고정", res.message)
        self.assertEqual(lms.volume, 50)  # LMS volume left untouched

        res_down = executor.execute(parse_command("볼륨 줄여줘"))
        self.assertTrue(res_down.ok)
        self.assertTrue(res_down.details.get("volume_disabled"))
        self.assertEqual(lms.volume, 50)

        res_mute = executor.execute(parse_command("음소거 해줘"))
        self.assertTrue(res_mute.ok)
        self.assertTrue(res_mute.details.get("volume_disabled"))
        self.assertFalse(lms.muted)

        intent_vol = parse_command("볼륨 올려줘")
        self.assertIsNone(format_command_ack(intent_vol, is_dac_mode=True))
        self.assertIsNotNone(format_command_ack(intent_vol, is_dac_mode=False))

    def test_gemini_audio_single_shot_mock(self) -> None:
        interp = HybridVoiceInterpreter(provider="gemini", gemini_api_key="test-key")
        fake_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "transcript": "아이유 블루밍 틀어줘",
                                    "action": "play_search",
                                    "query": "IU Blueming",
                                    "fallback_queries": ["블루밍"],
                                    "search_type": "track",
                                    "volume": None,
                                    "delta": None,
                                    "confidence": 0.97,
                                })
                            }
                        ]
                    }
                }
            ]
        }
        with patch.object(interp, "_http_json", return_value=fake_response):
            wav = synthesize_tone_wav([(440.0, 0.3)])
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "IU Blueming")
        self.assertEqual(intent.provider, "gemini-audio")
        self.assertIn("블루밍", intent.fallback_queries)

    def test_quiz_generation_uses_fresh_variation_seed(self) -> None:
        interp = HybridVoiceInterpreter(provider="gemini", gemini_api_key="test-key")
        fake_response = {"candidates": [{"content": {"parts": [{"text": '{"questions": []}'}]}}]}
        prompts: list[str] = []

        def capture_prompt(_url: str, payload: dict, **_kwargs: object) -> dict:
            prompts.append(payload["contents"][0]["parts"][0]["text"])
            return fake_response

        with patch.object(interp, "_http_json", side_effect=capture_prompt):
            interp.generate_kids_quiz_questions(topic="all", count=3)
            interp.generate_kids_quiz_questions(topic="all", count=3)

        self.assertEqual(len(prompts), 2)
        self.assertIn("Variation seed:", prompts[0])
        self.assertNotEqual(prompts[0], prompts[1])

    def test_openai_stt_uses_fast_rule_path(self) -> None:
        interp = HybridVoiceInterpreter(provider="openai", openai_api_key="test-key")
        with patch.object(interp, "_openai_transcribe", return_value="다음 곡"), \
             patch.object(interp, "_openai_text_intent") as mock_chat:
            wav = synthesize_tone_wav([(440.0, 0.3)])
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.NEXT)
        self.assertEqual(intent.provider, "openai-stt+rule")
        mock_chat.assert_not_called()

    def test_vad_and_silence_trimming(self) -> None:
        # 0.5s silence + 0.5s loud 440Hz tone + 0.5s silence
        sr = 16000
        silence = b"\x00\x00" * (sr // 2)
        tone_samples = [int(0.4 * 32767 * math.sin(2 * math.pi * 440 * i / sr)) for i in range(sr // 2)]
        tone = struct.pack(f"<{len(tone_samples)}h", *tone_samples)

        silent_wav = pcm_to_wav_bytes(silence)
        self.assertFalse(analyze_wav_bytes(silent_wav).has_speech)

        full_wav = pcm_to_wav_bytes(silence + tone + silence)
        metrics = analyze_wav_bytes(full_wav)
        self.assertTrue(metrics.has_speech)
        self.assertGreater(metrics.rms_peak, 5000)

        trimmed = trim_silence_wav(full_wav)
        trimmed_metrics = analyze_wav_bytes(trimmed)
        self.assertTrue(trimmed_metrics.has_speech)
        self.assertLess(trimmed_metrics.duration_sec, metrics.duration_sec)

    def test_chime_wav_generation(self) -> None:
        wav = synthesize_tone_wav([(587.33, 0.08), (880.0, 0.1)])
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertGreater(len(wav), 2000)

    def test_chime_synthesis_reuses_identical_wav(self) -> None:
        _synthesize_tone_wav_cached.cache_clear()
        notes = [(587.33, 0.08), (880.0, 0.1)]
        first = synthesize_tone_wav(notes, volume=0.25)
        second = synthesize_tone_wav(notes, volume=0.25)
        synthesize_tone_wav(notes, volume=0.5)

        self.assertEqual(first, second)
        info = _synthesize_tone_wav_cached.cache_info()
        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 2)

    def test_local_sensevoice_can_disable_cloud_fallback(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
            enable_local_llm=False,
        )
        unknown = VoiceIntent(
            action=IntentAction.UNKNOWN,
            raw_text="양자 컴퓨터 원리가 뭐야?",
            provider="sensevoice-local",
        )
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"text": "양자 컴퓨터 원리가 뭐야?", "is_music_only": False},
        ), patch.object(interp, "_parse_with_learning", return_value=unknown), patch.object(
            interp, "_gemini_text_intent"
        ) as mock_cloud_text, patch.object(interp, "_gemini_audio_intent") as mock_cloud_audio:
            intent = interp.interpret_audio(b"private-wav", use_cloud_fallback=False)

        self.assertEqual(intent.action, IntentAction.UNKNOWN)
        self.assertEqual(intent.provider, "sensevoice-local")
        mock_cloud_text.assert_not_called()
        mock_cloud_audio.assert_not_called()

    def test_local_stt_failure_does_not_use_cloud_audio_when_fallback_disabled(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
            enable_local_llm=False,
        )
        with patch.object(interp, "transcribe_local_audio", side_effect=RuntimeError("offline")), patch.object(
            interp, "_gemini_audio_intent"
        ) as mock_cloud_audio:
            with self.assertRaisesRegex(RuntimeError, "Local STT error"):
                interp.interpret_audio(b"private-wav", use_cloud_fallback=False)

        mock_cloud_audio.assert_not_called()

    def test_local_sensevoice_fast_path_skips_cloud(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
        )
        self.assertTrue(interp.can_transcribe_audio())
        wav = synthesize_tone_wav([(440.0, 0.3)])
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "골드 플레이 노래 틀 어 줘.", "lang": "ko", "event": "Speech", "is_music_only": False},
        ), patch.object(interp, "_gemini_audio_intent") as mock_gem_audio, patch.object(
            interp, "_gemini_text_intent"
        ) as mock_gem_text:
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "Coldplay")
        self.assertEqual(intent.provider, "sensevoice+rule")
        mock_gem_audio.assert_not_called()
        mock_gem_text.assert_not_called()

    def test_local_sensevoice_classical_winter_wind_fast_path(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
        )
        wav = synthesize_tone_wav([(440.0, 0.3)])
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "겨울 바람 틀어 줘.", "lang": "ko", "event": "Speech", "is_music_only": False},
        ), patch.object(interp, "_gemini_text_intent") as mock_gem_text, patch.object(
            interp, "_local_llm_text_intent"
        ) as mock_slm:
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "Winter Wind")
        self.assertEqual(intent.provider, "sensevoice+rule")
        mock_gem_text.assert_not_called()
        mock_slm.assert_not_called()

    def test_llm_payload_guards_against_now_playing_hallucination_on_chitchat(self) -> None:
        from voice_control.cloud_stt_intent import _intent_from_llm_payload

        # Random conversational statement: LLM hallucinating now_playing MUST be downgraded to unknown
        fake_slm_payload = {"action": "now_playing", "query": "인생이 달라지는 거야."}
        intent = _intent_from_llm_payload(fake_slm_payload, provider="local-slm-qwen0.5b", raw_fallback="인생이 달라지는 거야.")
        self.assertEqual(intent.action, IntentAction.UNKNOWN)

        # Genuine inquiry: preserved as now_playing
        genuine_payload = {"action": "now_playing", "query": "지금 나오는 노래 뭐야"}
        genuine_intent = _intent_from_llm_payload(genuine_payload, provider="local-slm-qwen0.5b", raw_fallback="지금 나오는 노래 뭐야")
        self.assertEqual(genuine_intent.action, IntentAction.NOW_PLAYING)

    def test_llm_payload_guards_against_play_search_hallucination_on_chitchat(self) -> None:
        from voice_control.cloud_stt_intent import _intent_from_llm_payload

        # Random conversational statement: SLM hallucinating play_search MUST be downgraded to unknown
        fake_slm_payload = {"action": "play_search", "query": "저 어렵긴 해요."}
        intent = _intent_from_llm_payload(fake_slm_payload, provider="local-slm-qwen0.5b", raw_fallback="저 어렵긴 해요.")
        self.assertEqual(intent.action, IntentAction.UNKNOWN)

        # Genuine request with play verb: preserved
        genuine_payload = {"action": "play_search", "query": "아이유 밤편지 틀어줘"}
        genuine_intent = _intent_from_llm_payload(genuine_payload, provider="local-slm-qwen0.5b", raw_fallback="아이유 밤편지 틀어줘")
        self.assertEqual(genuine_intent.action, IntentAction.PLAY_SEARCH)

        # Genuine request with matched alias: preserved
        alias_payload = {"action": "play_search", "query": "아이유 밤편지"}
        alias_intent = _intent_from_llm_payload(alias_payload, provider="local-slm-qwen0.5b", raw_fallback="아이유 밤편지")
        self.assertEqual(alias_intent.action, IntentAction.PLAY_SEARCH)

    def test_local_sensevoice_music_only_skips_cloud(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
        )
        wav = synthesize_tone_wav([(440.0, 0.3)])
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "", "lang": "nospeech", "event": "BGM", "is_music_only": True},
        ), patch.object(interp, "_gemini_audio_intent") as mock_gem_audio:
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.UNKNOWN)
        self.assertEqual(intent.provider, "sensevoice-local")
        mock_gem_audio.assert_not_called()

    def test_local_sensevoice_qa_escalates_text_only_to_cloud(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
        )
        wav = synthesize_tone_wav([(440.0, 0.3)])
        qa_intent = VoiceIntent(
            action=IntentAction.ANSWER_QA,
            raw_text="프랑스 수도가 어디야?",
            answer="프랑스의 수도는 파리입니다.",
            confidence=0.95,
            provider="gemini-text",
        )
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "프랑스 수도가 어디야?", "lang": "ko", "event": "Speech", "is_music_only": False},
        ), patch.object(interp, "_gemini_text_intent", return_value=qa_intent) as mock_text, patch.object(
            interp, "_gemini_audio_intent"
        ) as mock_audio:
            intent = interp.interpret_audio(wav)
        self.assertEqual(intent.action, IntentAction.ANSWER_QA)
        self.assertEqual(intent.provider, "sensevoice+gemini-text")
        mock_text.assert_called_once_with("프랑스 수도가 어디야?")
        mock_audio.assert_not_called()

    def test_local_sensevoice_blind_quiz_audio(self) -> None:
        interp = HybridVoiceInterpreter(provider="local", local_stt_url="http://127.0.0.1:8766")
        self.assertTrue(interp.can_transcribe_audio())
        wav = synthesize_tone_wav([(440.0, 0.2)])
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "Dolphin.", "lang": "en", "event": "Speech", "is_music_only": False},
        ):
            self.assertEqual(interp.transcribe_blind_audio(wav), "Dolphin")

    def test_post_wake_dynamic_vad_ends_on_ducked_music_floor(self) -> None:
        from voice_control.continuous_listener import ContinuousVoiceListener

        listener = ContinuousVoiceListener(on_utterance=lambda _: None)
        listener.music_playing = True
        listener.ambient_rms = 250.0
        floor = listener.initial_wake_cmd_floor()
        # Simulate ducked room floor (~75 RMS), then speech (~380 RMS), then return to ~75 RMS
        speech_seen = False
        silent_run = 0
        rms_trace = [80.0, 75.0, 74.0, 350.0, 420.0, 390.0, 310.0] + [75.0] * 10
        stopped_at = None
        for idx, rms in enumerate(rms_trace):
            th = listener.wake_cmd_threshold(floor, speech_seen)
            is_speech = rms >= th
            floor = listener.update_wake_cmd_floor(floor, rms, is_speech)
            if is_speech:
                speech_seen = True
                silent_run = 0
            elif speech_seen:
                silent_run += 1
                if silent_run >= listener.wake_silence_chunks:
                    stopped_at = idx
                    break
        self.assertTrue(speech_seen)
        self.assertIsNotNone(stopped_at)
        self.assertLess(stopped_at, len(rms_trace) - 1)

    def test_tidal_dstm_and_track_radio_auto_queue_and_dedup(self) -> None:
        self.assertEqual(extract_tidal_track_id("tidal://17603023.flc"), "17603023")
        self.assertEqual(extract_tidal_track_id("tidal://track:4242"), "4242")
        self.assertEqual(extract_tidal_track_id("https://tidal.com/browse/track/98765"), "98765")
        self.assertIsNone(extract_tidal_track_id("http://stream.wqxr.org/wqxr"))
        self.assertIsNone(extract_tidal_track_id(""))

        class RadioLMS(LMSClient):
            def __init__(self) -> None:
                super().__init__(host="127.0.0.1", port=9000)
                self.dstm_provider: str | None = None
                self.queue: list[dict] = [{"url": "tidal://17603023.flc", "title": "Seed Track"}]
                self.cur_idx = 0
                self.calls: list[list] = []

            def call(self, player_id: str, command: list, timeout: float | None = None) -> dict:
                self.calls.append(list(command))
                if command[0] == "serverstatus":
                    return {"players_loop": [{"playerid": "02:70:6f:63:6f:01", "name": "pocobox", "connected": 1}]}
                if command[0] == "playerpref" and command[1] == "plugin.dontstopthemusic:provider":
                    if command[2] == "?":
                        return {"_p2": self.dstm_provider}
                    self.dstm_provider = str(command[2])
                    return {}
                if command[0] == "status":
                    start = self.cur_idx if command[1] == "-" else int(command[1])
                    count = int(command[2])
                    return {
                        "playlist_tracks": len(self.queue),
                        "playlist_cur_index": str(self.cur_idx),
                        "playlist_loop": self.queue[start : start + count],
                    }
                if command[0] == "tidal_browse" and command[1:3] == ["playlist", "add"]:
                    # Simulate TIDAL returning seed track first + 2 recommendations
                    self.queue.extend([
                        {"url": "tidal://17603023.flc", "title": "Seed Track"},
                        {"url": "tidal://22222222.flc", "title": "Rec 1"},
                        {"url": "tidal://33333333.flc", "title": "Rec 2"},
                    ])
                    return {}
                if command[0] == "playlist" and command[1] == "delete":
                    del self.queue[int(command[2])]
                    return {}
                if command[0] == "playlist" and command[1] == "index" and command[2] == "+1":
                    self.cur_idx = min(len(self.queue) - 1, self.cur_idx + 1)
                    return {}
                return {}

        lms = RadioLMS()
        self.assertEqual(lms.get_dstm_provider("p1"), "")
        self.assertTrue(lms.ensure_tidal_dstm("p1"))
        self.assertEqual(lms.get_dstm_provider("p1"), "PLUGIN_TIDAL_DSTM")

        # Appending radio on a single-track queue deduplicates the seed track at index 1
        res = lms.append_tidal_track_radio("p1", only_if_single_track=True, dedup_timeout_sec=0.5)
        self.assertTrue(res["ok"])
        self.assertTrue(res["deduped_seed"])
        self.assertEqual(res["added"], 2)
        self.assertEqual([t["url"] for t in lms.queue], [
            "tidal://17603023.flc",
            "tidal://22222222.flc",
            "tidal://33333333.flc",
        ])

        # Skips if queue already has multiple tracks (e.g. album/playlist)
        skip_res = lms.append_tidal_track_radio("p1", only_if_single_track=True)
        self.assertTrue(skip_res["skipped"])

        # Executor NEXT on last track automatically fills TIDAL track radio before advancing
        lms2 = RadioLMS()
        ex = VoiceExecutor(lms2, auto_queue_radio=True, radio_settle_sec=0.0)
        next_res = ex.execute(parse_command("다음 곡"))
        self.assertTrue(next_res.ok)
        self.assertEqual(lms2.cur_idx, 1)
        self.assertEqual(lms2.queue[lms2.cur_idx]["url"], "tidal://22222222.flc")


class TestGeminiOptimizationAndTelemetry(unittest.TestCase):
    def test_gemini_quota_tracker_rpm_and_daily_limits(self) -> None:
        from voice_control.cloud_stt_intent import GeminiQuotaTracker
        tracker = GeminiQuotaTracker(daily_limit=3, max_rpm=2)
        # 1st call
        can, _ = tracker.can_call()
        self.assertTrue(can)
        tracker.record_call()

        # 2nd call (at max_rpm=2)
        can, _ = tracker.can_call()
        self.assertTrue(can)
        tracker.record_call()

        # 3rd call in same minute -> blocked by RPM
        can, reason = tracker.can_call()
        self.assertFalse(can)
        self.assertIn("rpm_limit_exceeded", reason)

        # Clear minute calls to test daily limit
        tracker._minute_calls.clear()
        can, _ = tracker.can_call()
        self.assertTrue(can)
        tracker.record_call()  # 3rd daily call

        # 4th daily call -> blocked by daily limit (3/3)
        can, reason = tracker.can_call()
        self.assertFalse(can)
        self.assertIn("daily_limit_exceeded", reason)

        stats = tracker.stats()
        self.assertEqual(stats["daily_calls"], 3)
        self.assertEqual(stats["daily_remaining"], 0)
        self.assertGreaterEqual(stats["rate_limited_count"], 2)

    def test_intent_ttl_cache_dedup_and_eviction(self) -> None:
        from voice_control.cloud_stt_intent import IntentTTLCache
        cache = IntentTTLCache(ttl_sec=1.0, max_entries=2)
        intent = VoiceIntent(action=IntentAction.ANSWER_QA, raw_text="프랑스 수도가 어디야?", answer="파리입니다.")

        cache.put("프랑스 수도가 어디야?", intent)
        # Lookup ignoring wake word
        cached = cache.get("포코야 프랑스 수도가 어디야")
        self.assertIsNotNone(cached)
        self.assertEqual(cached.answer, "파리입니다.")

        # Unknown action is not cached
        cache.put("모르는 말", VoiceIntent(action=IntentAction.UNKNOWN))
        self.assertIsNone(cache.get("모르는 말"))

    def test_is_meaningful_cloud_candidate_filters_ambient_chatter(self) -> None:
        from voice_control.cloud_stt_intent import is_meaningful_cloud_candidate
        # Ambient noise / statements -> False
        self.assertFalse(is_meaningful_cloud_candidate("버지."))
        self.assertFalse(is_meaningful_cloud_candidate("어 그날 안"))
        self.assertFalse(is_meaningful_cloud_candidate("자기전에 안구 이건는."))
        self.assertFalse(is_meaningful_cloud_candidate("저 어렵긴 해요."))

        # Actionable question / music / quiz -> True
        self.assertTrue(is_meaningful_cloud_candidate("포코야 프랑스 수도가 어디야?"))
        self.assertTrue(is_meaningful_cloud_candidate("콜드플레이가 어떤 밴드야?"))
        self.assertTrue(is_meaningful_cloud_candidate("아이유 밤편지"))
        self.assertTrue(is_meaningful_cloud_candidate("영어 퀴즈 내줘"))

    def test_interpret_audio_enforce_wake_word_skips_cloud_and_slm_on_ambient_speech(self) -> None:
        from voice_control.telemetry import VoiceTelemetryLogger
        telemetry = VoiceTelemetryLogger()
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
            telemetry=telemetry,
        )
        wav = synthesize_tone_wav([(440.0, 0.3)])
        # Ambient speech without wake word
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "자기전에 안구 이건는.", "lang": "ko", "event": "Speech", "is_music_only": False},
        ), patch.object(interp, "_gemini_text_intent") as mock_gemini, patch.object(
            interp, "_local_llm_text_intent"
        ) as mock_slm:
            intent = interp.interpret_audio(wav, enforce_wake_word=True)

        self.assertEqual(intent.action, IntentAction.UNKNOWN)
        self.assertFalse(intent.wake_word_detected)
        self.assertEqual(intent.provider, "sensevoice-local")
        # Neither SLM nor Gemini should have been called!
        mock_slm.assert_not_called()
        mock_gemini.assert_not_called()

    def test_ambient_speech_with_wake_word_is_gated_from_gemini(self) -> None:
        telemetry_mock = MagicMock()
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            local_stt_url="http://127.0.0.1:8766",
            telemetry=telemetry_mock,
        )
        wav = synthesize_tone_wav([(440.0, 0.3)])
        # Wake word present, but followed by unintelligible ambient fragment
        with patch.object(
            interp,
            "transcribe_local_audio",
            return_value={"ok": True, "text": "포코야 버지.", "lang": "ko", "event": "Speech", "is_music_only": False},
        ), patch.object(interp, "_gemini_text_intent") as mock_gemini, patch.object(
            interp, "_local_llm_text_intent", return_value=None
        ):
            intent = interp.interpret_audio(wav, enforce_wake_word=True)

        self.assertEqual(intent.action, IntentAction.UNKNOWN)
        self.assertTrue(intent.wake_word_detected)
        # Gemini should NOT have been called!
        mock_gemini.assert_not_called()
        self.assertEqual(interp.quota_tracker.stats()["skipped_ambient"], 1)
        telemetry_mock.record.assert_any_call(
            "gemini_skipped_ambient",
            transcript="포코야 버지.",
            reason="no_intent_cues",
        )

    def test_gemini_ttl_cache_hit_avoids_duplicate_api_calls(self) -> None:
        telemetry_mock = MagicMock()
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            telemetry=telemetry_mock,
        )
        fake_gemini_resp = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "action": "answer_qa",
                                    "answer": "프랑스의 수도는 파리입니다.",
                                    "confidence": 0.95,
                                    "wake_word_detected": True,
                                })
                            }
                        ]
                    }
                }
            ]
        }
        with patch.object(interp, "_http_json", return_value=fake_gemini_resp) as mock_http:
            # 1st call -> HTTP JSON called
            intent1 = interp._gemini_text_intent("프랑스 수도가 어디야?")
            self.assertEqual(intent1.action, IntentAction.ANSWER_QA)
            self.assertEqual(mock_http.call_count, 1)
            self.assertEqual(interp.quota_tracker.stats()["daily_calls"], 1)

            # 2nd call with same query -> Cache HIT (0 HTTP calls)
            intent2 = interp._gemini_text_intent("포코야 프랑스 수도가 어디야")
            self.assertEqual(intent2.action, IntentAction.ANSWER_QA)
            self.assertEqual(intent2.provider, "gemini-cache")
            self.assertEqual(mock_http.call_count, 1)  # Unchanged!
            self.assertEqual(interp.quota_tracker.stats()["cache_hits"], 1)

    def test_gemini_quota_exhaustion_returns_polite_offline_answer(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
            gemini_daily_limit=1,
        )
        fake_resp = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps({"action": "answer_qa", "answer": "1번", "confidence": 0.9})}]}}
            ]
        }
        with patch.object(interp, "_http_json", return_value=fake_resp):
            # 1st call succeeds
            res1 = interp._gemini_text_intent("질문 1")
            self.assertEqual(res1.provider, "gemini-text")

            # 2nd call exceeds daily quota -> graceful fallback
            res2 = interp._gemini_text_intent("질문 2")
            self.assertEqual(res2.provider, "gemini-quota-blocked")
            self.assertIn("한도에 도달", res2.answer)

    def test_conversation_context_tracking(self) -> None:
        ctx = ConversationContext(expiry_sec=10.0)
        self.assertFalse(ctx.is_active())
        self.assertFalse(ctx.is_recent_music_playback())

        ctx.record_turn("user", "트래팍 틀어줘", action="play_search", query="Trepak")
        ctx.record_turn("assistant", "TIDAL [songs] 'Big Moe' 재생 시작", track_title="Big Moe")

        self.assertTrue(ctx.is_active())
        self.assertTrue(ctx.is_recent_music_playback())
        self.assertEqual(ctx.last_action, "play_search")
        self.assertEqual(ctx.last_query, "Trepak")
        self.assertEqual(ctx.last_track_title, "Big Moe")
        self.assertEqual(len(ctx.turns), 2)

        # Simulate expiry
        ctx.last_timestamp = time.time() - 15.0
        self.assertFalse(ctx.is_active())
        self.assertFalse(ctx.is_recent_music_playback())

    def test_partitive_and_correction_voice_commands(self) -> None:
        # 1. "트래팍 틀어줘" -> Trepak
        intent1 = parse_command("트래팍 틀어줘")
        self.assertEqual(intent1.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent1.query, "Trepak")
        self.assertIn("Russian Dance", intent1.fallback_queries)

        # 2. "아니 호두까기 인형 중 트래팍" -> The Nutcracker Trepak
        intent2 = parse_command("아니 호두까기 인형 중 트래팍")
        self.assertEqual(intent2.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent2.query, "The Nutcracker Trepak")
        self.assertEqual(intent2.display_query, "호두까기 인형 중 트레팍")
        self.assertTrue(intent2.wake_word_detected)

        # 3. "포코야 트래팍" -> Trepak (noun-only with wake word)
        intent3 = parse_command("포코야 트래팍")
        self.assertEqual(intent3.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent3.query, "Trepak")
        self.assertTrue(intent3.wake_word_detected)

        # 4. "호두까기 인형 중 트레팍" -> The Nutcracker Trepak
        intent4 = parse_command("호두까기 인형 중 트레팍")
        self.assertEqual(intent4.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent4.query, "The Nutcracker Trepak")

        # 5. "사계 중 봄" -> The Four Seasons Spring
        intent5 = parse_command("사계 중 봄")
        self.assertEqual(intent5.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent5.query, "The Four Seasons Spring")

        # 6. "호두까기 인형 중 꽃의 왈츠"
        intent6 = parse_command("호두까기 인형 중 꽃의 왈츠")
        self.assertEqual(intent6.action, IntentAction.PLAY_SEARCH)
        self.assertIn("Waltz of the Flowers", intent6.query)

        # 7. Correction with recent playback context: "아니 그거 말고 백조의 호수"
        ctx = ConversationContext(expiry_sec=45.0)
        ctx.record_turn("user", "트래팍 틀어줘", action="play_search", query="Trepak")
        intent7 = parse_command("아니 그거 말고 백조의 호수", context=ctx)
        self.assertEqual(intent7.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent7.query, "Swan Lake")

    def test_llm_payload_preserves_classical_play_search_without_play_verb(self) -> None:
        payload = {
            "transcript": "아니 호두까기 인형 중 트래팍",
            "action": "play_search",
            "query": "Tchaikovsky The Nutcracker Trepak",
            "display_query": "호두까기 인형 중 트레팍",
            "fallback_queries": ["호두까기 인형 트레팍"],
            "search_type": "track",
            "confidence": 0.95,
        }
        intent = _intent_from_llm_payload(payload, provider="gemini-text", raw_fallback="아니 호두까기 인형 중 트래팍")
        self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
        self.assertEqual(intent.query, "Tchaikovsky The Nutcracker Trepak")

    def test_hybrid_interpreter_passes_dialogue_context_to_gemini(self) -> None:
        interp = HybridVoiceInterpreter(
            provider="gemini",
            gemini_api_key="test-key",
        )
        ctx = ConversationContext(expiry_sec=45.0)
        ctx.record_turn("user", "트래팍 틀어줘", action="play_search", query="Trepak")
        ctx.record_turn("assistant", "TIDAL [songs] 'Big Moe' 재생 시작", track_title="Big Moe")

        fake_resp = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "transcript": "아니 호두까기 인형 중 트래팍",
                                    "action": "play_search",
                                    "query": "Tchaikovsky The Nutcracker Trepak",
                                    "display_query": "호두까기 인형 중 트레팍",
                                    "search_type": "track",
                                    "confidence": 0.95,
                                })
                            }
                        ]
                    }
                }
            ]
        }
        with patch.object(interp, "_http_json", return_value=fake_resp) as mock_http:
            intent = interp._gemini_text_intent("아니 호두까기 인형 중 트래팍", context=ctx)
            self.assertEqual(intent.action, IntentAction.PLAY_SEARCH)
            self.assertEqual(intent.query, "Tchaikovsky The Nutcracker Trepak")
            # Verify context turns were passed in contents
            body_arg = mock_http.call_args[0][1]
            contents = body_arg["contents"]
            self.assertGreaterEqual(len(contents), 3)  # user, model, user
            self.assertEqual(contents[0]["parts"][0]["text"], "트래팍 틀어줘")
            self.assertEqual(contents[1]["parts"][0]["text"], "TIDAL [songs] 'Big Moe' 재생 시작")
            self.assertEqual(contents[2]["parts"][0]["text"], "아니 호두까기 인형 중 트래팍")

    def test_gemini_http_uses_header_without_url_credentials(self) -> None:
        interp = HybridVoiceInterpreter(provider="gemini", gemini_api_key="test-key")
        response = MagicMock(status_code=200)
        response.json.return_value = {"ok": True}
        session = MagicMock()
        session.post.return_value = response
        interp._session = session
        url = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
        interp._http_json(url, {"contents": []})
        called_url = session.post.call_args.args[0]
        headers = session.post.call_args.kwargs["headers"]
        self.assertEqual(called_url, url)
        self.assertNotIn("test-key", called_url)
        self.assertEqual(headers["x-goog-api-key"], "test-key")

    def test_gemini_urllib_fallback_uses_header_without_url_credentials(self) -> None:
        interp = HybridVoiceInterpreter(provider="gemini", gemini_api_key="test-key")
        interp._session = None
        response = MagicMock()
        response.read.return_value = b'{"ok": true}'
        response.__enter__.return_value = response
        url = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
        with patch("urllib.request.urlopen", return_value=response) as mock_urlopen:
            interp._http_json(url, {"contents": []})
        request = mock_urlopen.call_args.args[0]
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(request.full_url, url)
        self.assertNotIn("test-key", request.full_url)
        self.assertEqual(headers["x-goog-api-key"], "test-key")

    def test_local_stt_requests_session_bypasses_environment_proxy(self) -> None:
        try:
            import requests  # noqa: F401
        except Exception:
            self.skipTest("requests module not available")
        with _stt_and_sentinel_proxy() as (stt_url, proxy_url, direct, proxy):
            interp = HybridVoiceInterpreter(provider="local", local_stt_url=stt_url)
            env = {
                "HTTP_PROXY": proxy_url,
                "HTTPS_PROXY": proxy_url,
                "http_proxy": proxy_url,
                "https_proxy": proxy_url,
                "NO_PROXY": "",
                "no_proxy": "",
            }
            with patch.dict(os.environ, env), patch("requests.utils.should_bypass_proxies", return_value=False):
                result = interp.transcribe_local_audio(b"private-wav")

            self.assertEqual(result["text"], "포코야")
            self.assertEqual(direct.hits, 1)
            self.assertEqual(proxy.hits, 0)
            self.assertFalse(interp._local_stt_session.trust_env)
            self.assertTrue(interp._session.trust_env)

    def test_local_stt_urllib_fallback_bypasses_environment_proxy(self) -> None:
        with _stt_and_sentinel_proxy() as (stt_url, proxy_url, direct, proxy):
            interp = HybridVoiceInterpreter(provider="local", local_stt_url=stt_url)
            interp._local_stt_session = None
            with patch("urllib.request.getproxies", return_value={"http": proxy_url, "https": proxy_url}), \
                 patch("urllib.request.proxy_bypass", return_value=False):
                result = interp.transcribe_local_audio(b"private-wav")

            self.assertEqual(result["text"], "포코야")
            self.assertEqual(direct.hits, 1)
            self.assertEqual(proxy.hits, 0)

    def test_transcribe_local_audio_engine_parameter(self) -> None:
        """Verify engine selection in transcribe_local_audio."""
        interp = HybridVoiceInterpreter(
            provider="local",
            local_stt_url="http://127.0.0.1:8766",
            local_stt_engine="sensevoice",
        )
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"ok": True, "text": "테스트", "engine": "qwen3-asr"}
        mock_session = MagicMock()
        mock_session.post.return_value = mock_resp
        interp._local_stt_session = mock_session

        res = interp.transcribe_local_audio(b"fake-wav", engine="qwen3")
        self.assertEqual(res["text"], "테스트")
        called_url = mock_session.post.call_args[0][0]
        self.assertIn("engine=qwen3", called_url)
        self.assertIn("language=ko", called_url)

    def test_stt_server_qwen3_routing(self) -> None:
        """Verify stt_server handler properly routes between SenseVoice and Qwen3-ASR."""
        from infra.stt.stt_server import build_handler
        import io

        mock_sense = MagicMock()
        mock_sense.model_dir = "/models/sensevoice"
        mock_sense.default_language = "ko"
        mock_sense.num_threads = 4
        mock_sense.load_sec = 0.5
        mock_sense.transcribe_wav.return_value = {
            "ok": True,
            "text": "센스보이스 결과",
            "lang": "ko",
            "event": "Speech",
            "emotion": "NEUTRAL",
            "is_music_only": False,
            "duration_sec": 1.0,
            "latency_ms": 150.0,
        }

        mock_qwen = MagicMock()
        mock_qwen.available = True
        mock_qwen.model_dir = "/models/qwen3"
        mock_qwen.load_sec = 1.2
        mock_qwen.transcribe_wav.return_value = {
            "ok": True,
            "text": "Qwen3 결과",
            "lang": "ko",
            "event": "Speech",
            "emotion": "NEUTRAL",
            "is_music_only": False,
            "duration_sec": 1.0,
            "latency_ms": 1200.0,
            "engine": "qwen3-asr",
        }

        handler_cls = build_handler(
            engine=mock_sense,
            qwen3_engine=mock_qwen,
            default_stt_engine="sensevoice",
        )

        # 1. Test GET /health
        class DummyRequest:
            def makefile(self, *args, **kwargs):
                return io.BytesIO()

        h = handler_cls.__new__(handler_cls)
        h.path = "/health"
        h.headers = {}
        sent_payloads = []

        def fake_send_json(code, payload):
            sent_payloads.append((code, payload))

        h._send_json = fake_send_json
        h.do_GET()

        self.assertEqual(len(sent_payloads), 1)
        code, health_info = sent_payloads[0]
        self.assertEqual(code, 200)
        self.assertTrue(health_info["qwen3_available"])
        self.assertIn("qwen3", health_info["available_stt_engines"])

        # 2. Test POST /transcribe?engine=qwen3
        h.path = "/transcribe?engine=qwen3"
        h.headers = {"Content-Length": "4"}
        h.rfile = io.BytesIO(b"test")
        sent_payloads.clear()
        h.do_POST()

        self.assertEqual(len(sent_payloads), 1)
        code, transcribe_info = sent_payloads[0]
        self.assertEqual(code, 200)
        self.assertEqual(transcribe_info["text"], "Qwen3 결과")
        mock_qwen.transcribe_wav.assert_called_once()
        mock_sense.transcribe_wav.assert_not_called()

    def test_stt_server_supertonic_serves_english_when_tts_engine_none(self) -> None:
        """Verify shared Supertonic-3 engine handles English /tts requests without loading Kokoro."""
        from infra.stt.stt_server import build_handler
        import io
        import json

        mock_sense = MagicMock()
        mock_sense.model_dir = "/models/sensevoice"
        mock_sense.default_language = "ko"
        mock_sense.num_threads = 4
        mock_sense.load_sec = 0.5

        mock_supertonic = MagicMock()
        mock_supertonic.available = True
        mock_supertonic.engine_type = "supertonic-ko"
        mock_supertonic.model_dir = "/models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
        mock_supertonic.load_sec = 1.8
        mock_supertonic.generate_wav.return_value = b"RIFFfakewav"

        handler_cls = build_handler(
            engine=mock_sense,
            tts_engine=None,
            tts_ko_engine=mock_supertonic,
            default_stt_engine="sensevoice",
        )
        h = handler_cls.__new__(handler_cls)
        h.path = "/tts"
        body = json.dumps({"text": "Hello quiz", "lang": "en", "num_steps": 3}).encode("utf-8")
        h.headers = {"Content-Length": str(len(body))}
        h.rfile = io.BytesIO(body)
        h.wfile = io.BytesIO()
        h.send_response = MagicMock()
        h.send_header = MagicMock()
        h.end_headers = MagicMock()
        h.do_POST()

        h.send_response.assert_called_once_with(200)
        mock_supertonic.generate_wav.assert_called_once_with("Hello quiz", sid=0, speed=1.0, lang="en", num_steps=3)
        self.assertEqual(h.wfile.getvalue(), b"RIFFfakewav")


if __name__ == "__main__":
    unittest.main(verbosity=2)
