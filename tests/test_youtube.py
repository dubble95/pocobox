"""Unit tests for PocoBox YouTube & Continuous K-Pop Music Video Streaming Service."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services"))
sys.path.insert(0, str(REPO_ROOT / "services" / "lms_client"))

from lms_client import LMSClient  # noqa: E402
from voice_control.aliases import normalize_asr_text  # noqa: E402
from voice_control.daemon import VoiceController, VoiceHTTPServer, make_handler  # noqa: E402
from voice_control.executor import (  # noqa: E402
    VoiceExecutor,
    format_command_ack,
)
from voice_control.intent_schema import ExecutionResult, IntentAction, VoiceIntent  # noqa: E402
from voice_control.rule_parser import parse_command  # noqa: E402
import voice_control.youtube
from voice_control.youtube import (  # noqa: E402
    CLASSIC_MV_CATALOG,
    KPOP_MV_CATALOG,
    YouTubePlaybackManager,
    _pick_youtube_formats,
    evict_youtube_media_cache,
    resolve_youtube_media,
    extract_video_id_from_url_or_thumb,
    extract_youtube_url,
    fetch_youtube_autoplay,
    fetch_youtube_playlist,
    get_kpop_playlist,
    is_youtube_short,
    search_youtube_videos,
    youtube_playlist_from_url,
    youtube_video_from_url,
)


class TestYouTubeRuleParser(unittest.TestCase):
    def test_kpop_mv_phrasings(self) -> None:
        cases = [
            ("유튜브 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("kpop 뮤직비디오 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("kpop 뮤비 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("케이팝 뮤직비디오 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("케이팝 뮤비 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("뮤직비디오 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("뮤비 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("kpop mv 틀어줘", "kpop", "K-POP 뮤직비디오"),
            ("걸그룹 뮤비 틀어줘", "girlgroup", "K-POP 걸그룹 뮤직비디오"),
            ("보이그룹 뮤비 틀어줘", "boygroup", "K-POP 보이그룹 뮤직비디오"),
            ("아이돌 뮤비 틀어줘", "boygroup", "K-POP 보이그룹 뮤직비디오"),
            ("뉴진스 뮤비 틀어줘", "뉴진스", "뉴진스 뮤직비디오"),
            ("아이유 뮤직비디오 틀어줘", "아이유", "아이유 뮤직비디오"),
            ("에스파 뮤비 틀어줘", "에스파", "에스파 뮤직비디오"),
            ("유튜브에서 뉴진스 틀어줘", "뉴진스", "뉴진스 뮤직비디오"),
            ("유튜브로 아이유 틀어줘", "아이유", "아이유 뮤직비디오"),
            ("유튜브 뉴진스 하입보이 틀어줘", "뉴진스 하입보이", "뉴진스 하입보이 뮤직비디오"),
            ("play kpop music video", "kpop", "K-POP 뮤직비디오"),
            ("play kpop mv", "kpop", "K-POP 뮤직비디오"),
            ("play youtube", "kpop", "K-POP 뮤직비디오"),
            ("클래식 뮤직비디오 틀어줘", "classic", "클래식 명곡 연주"),
            ("클래식 뮤비 틀어줘", "classic", "클래식 명곡 연주"),
            ("오케스트라 뮤직비디오 틀어줘", "classic", "클래식 명곡 연주"),
            ("유튜브 클래식 틀어줘", "classic", "클래식 명곡 연주"),
        ]
        for text, expected_q, expected_disp in cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.PLAY_YOUTUBE, f"Failed for {text}")
                self.assertEqual(intent.query, expected_q, f"Wrong query for {text}")
                self.assertEqual(intent.display_query, expected_disp, f"Wrong display_query for {text}")

    def test_rain_dance_marimba_routes_to_curated_youtube_with_repeat(self) -> None:
        cases = [
            ("레인 댄스 반복해서 틀어줘", True),
            ("레인댄스 틀어줘", False),
            ("유튜브에서 레인댄스 틀어줘어.", False),
            ("튜브에서 레인 댄스 틀어줘.", False),
            ("마림바로 연주하는 rain dance 반복해서 틀어줘", True),
            ("레인 댄스 반복 재생", True),
            ("레인 댄스 무한 반복", True),
            ("레인 댄스 유튜브로 틀어줘", False),
            ("유튜브에서 레인 댄스 반복해서 틀어줘", True),
        ]
        for text, expect_repeat in cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.PLAY_YOUTUBE)
                self.assertEqual(intent.query, "Rain Dance Alice Gomez")
                self.assertEqual(intent.display_query, "레인 댄스 마림바")
                self.assertEqual(intent.provider, "youtube-curated")
                self.assertEqual(intent.repeat_one, expect_repeat)
                ack = format_command_ack(intent)
                self.assertIn("레인 댄스 마림바", ack)
                if expect_repeat:
                    self.assertIn("반복해서", ack)

    def test_direct_video_url_plays_without_search_command_words(self) -> None:
        cases = [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ?t=42",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://www.youtube.com/live/dQw4w9WgXcQ?feature=share",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
            "유튜브에서 https://www.youtube.com/watch?v=dQw4w9WgXcQ 재생해줘",
        ]
        for text in cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.PLAY_YOUTUBE)
                self.assertEqual(intent.query, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
                self.assertEqual(intent.provider, "youtube-url")

    def test_mix_url_preserves_playlist_and_start_index(self) -> None:
        text = "https://www.youtube.com/watch?v=BqGTb4ZFAS8&list=RDpgYEJHJXFB4&index=2"
        intent = parse_command(text)
        self.assertEqual(intent.query, text)
        item = youtube_video_from_url(intent.query)
        self.assertEqual(item["playlist_id"], "RDpgYEJHJXFB4")
        self.assertEqual(item["playlist_index"], 1)
        self.assertEqual(item["id"], "BqGTb4ZFAS8")

    def test_playlist_url_routes_to_direct_play(self) -> None:
        cases = [
            "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI",
            "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI&index=3",
            "유튜브에서 https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI 틀어줘",
            "https://m.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI",
        ]
        for text in cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.PLAY_YOUTUBE)
                self.assertEqual(
                    intent.query,
                    "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI",
                )
                self.assertEqual(intent.provider, "youtube-url")
                item = youtube_video_from_url(intent.query)
                self.assertIsNone(item)
                playlist = youtube_playlist_from_url(intent.query)
                self.assertEqual(playlist["playlist_id"], "PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
                self.assertEqual(playlist["category"], "playlist")

    def test_watch_url_with_playlist_is_video_not_playlist_only(self) -> None:
        text = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"
        playlist = youtube_playlist_from_url(text)
        self.assertIsNone(playlist)
        item = youtube_video_from_url(text)
        self.assertEqual(item["id"], "dQw4w9WgXcQ")
        self.assertEqual(item["playlist_id"], "PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")

    def test_playlist_url_requires_list_param(self) -> None:
        cases = [
            "https://www.youtube.com/playlist",
            "https://www.youtube.com/playlist?list=",
            "https://www.youtube.com/playlist?list=한글",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIsNone(youtube_playlist_from_url(text))

    def test_non_video_or_non_youtube_urls_are_not_direct_play_commands(self) -> None:
        cases = [
            "https://www.youtube.com/watch?v=too-short",
            "https://example.com/watch?v=dQw4w9WgXcQ",
            "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertIsNone(extract_youtube_url(text))
                self.assertNotEqual(parse_command(text).provider, "youtube-url")

    def test_classic_mv_asr_normalization(self) -> None:
        raw_text = "플래식 뮤직비디오 타줘"
        norm_text = normalize_asr_text(raw_text)
        self.assertEqual(norm_text, "클래식 뮤직비디오 틀어줘")
        intent = parse_command(norm_text)
        self.assertEqual(intent.action, IntentAction.PLAY_YOUTUBE)
        self.assertEqual(intent.query, "classic")
        self.assertEqual(intent.display_query, "클래식 명곡 연주")

    def test_is_youtube_short(self) -> None:
        # Title hashtag or keyword matches
        self.assertTrue(is_youtube_short(title="베토벤 운명 1악장 #shorts"))
        self.assertTrue(is_youtube_short(title="임윤찬 라흐마니노프 #쇼츠"))
        self.assertTrue(is_youtube_short(title="Chopin Nocturne #Short"))
        self.assertTrue(is_youtube_short(title="Classical music Shorts"))
        self.assertTrue(is_youtube_short(title="[1분클래식] 쇼팽 녹턴 9-2"))
        self.assertTrue(is_youtube_short(title="바이올린 레슨 1분요약"))
        self.assertTrue(is_youtube_short(title="Piano performance #tiktok"))
        self.assertTrue(is_youtube_short(title="Cello melody #reels"))

        # URL path matches
        self.assertTrue(is_youtube_short(url="https://www.youtube.com/shorts/11cta61wi0g"))

        # Thumbnail matches sardefault (vertical Shorts thumbnail)
        self.assertTrue(is_youtube_short(image_url="https://i.ytimg.com/vi/11cta61wi0g/sardefault.jpg"))
        self.assertTrue(is_youtube_short(image_url="/imageproxy/https%3A%2F%2Fi.ytimg.com%2Fvi%2F11cta61wi0g%2Fsardefault.jpg/image.jpg"))

        # Standard videos must NOT match
        self.assertFalse(is_youtube_short(title="Chopin: Piano Concerto No. 1 in E minor Op. 11"))
        self.assertFalse(is_youtube_short(title="Seong-Jin Cho – Debussy: Suite bergamasque, L.75: III. Clair de lune"))
        self.assertFalse(is_youtube_short(title="Short Ride in a Fast Machine"))
        self.assertFalse(is_youtube_short(url="https://www.youtube.com/watch?v=614zno31dqg"))
        self.assertFalse(is_youtube_short(image_url="https://i.ytimg.com/vi/614zno31dqg/hqdefault.jpg"))

    def test_youtube_stop_phrasings(self) -> None:
        cases = [
            "유튜브 꺼줘",
            "유튜브 꺼",
            "유튜브 그만",
            "유튜브 닫아줘",
            "유튜브 종료",
            "뮤비 꺼줘",
            "뮤비 그만",
            "뮤직비디오 꺼줘",
            "뮤직비디오 닫아줘",
            "stop youtube",
            "close youtube",
            "exit youtube",
        ]
        for text in cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.STOP_YOUTUBE, f"Failed for {text}")

    def test_switch_output_phrasings(self) -> None:
        dac_cases = [
            "사운드는 dac 쪽으로 출력해줘",
            "사운드 dac으로 출력해줘",
            "소리 dac으로 바꿔줘",
            "dac으로 출력해줘",
            "사운드 dac으로 해줘",
        ]
        for text in dac_cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.SWITCH_OUTPUT)
                self.assertEqual(intent.query, "dac")

        speaker_cases = [
            "사운드 스피커로 출력해줘",
            "소리 내장 스피커로 바꿔줘",
        ]
        for text in speaker_cases:
            with self.subTest(text=text):
                intent = parse_command(text)
                self.assertEqual(intent.action, IntentAction.SWITCH_OUTPUT)
                self.assertEqual(intent.query, "speaker")

        # YouTube with DAC suffix strips DAC cleanly into query
        intent_yt = parse_command("kpop 뮤직비디오 dac 쪽으로 틀어줘")
        self.assertEqual(intent_yt.action, IntentAction.PLAY_YOUTUBE)
        self.assertEqual(intent_yt.query, "kpop")


class TestYouTubeCatalogAndPlaybackManager(unittest.TestCase):
    def test_catalog_integrity(self) -> None:
        self.assertGreaterEqual(len(KPOP_MV_CATALOG), 30)
        seen_ids = set()
        for item in KPOP_MV_CATALOG:
            self.assertIn("id", item)
            self.assertEqual(len(item["id"]), 11)
            self.assertIn("title", item)
            self.assertIn("artist", item)
            self.assertIn("category", item)
            self.assertNotIn(item["id"], seen_ids, f"Duplicate ID: {item['id']}")
            seen_ids.add(item["id"])

    def test_get_kpop_playlist_filters(self) -> None:
        all_vids = get_kpop_playlist("all", shuffle=False)
        self.assertEqual(len(all_vids), len(KPOP_MV_CATALOG))
        self.assertTrue(all_vids[0]["id"].isalnum() or "-" in all_vids[0]["id"] or "_" in all_vids[0]["id"])
        self.assertTrue(all_vids[0]["thumbnail"].startswith("https://i.ytimg.com/vi/"))

        girls = get_kpop_playlist("girlgroup", shuffle=False)
        self.assertGreaterEqual(len(girls), 10)
        for g in girls:
            self.assertEqual(g["category"], "girlgroup")

        boys = get_kpop_playlist("boygroup", shuffle=False)
        self.assertGreaterEqual(len(boys), 8)
        for b in boys:
            self.assertEqual(b["category"], "boygroup")

    def test_extract_video_id(self) -> None:
        self.assertEqual(
            extract_video_id_from_url_or_thumb("/imageproxy/https%3A%2F%2Fi.ytimg.com%2Fvi%2F11cta61wi0g%2Fmaxresdefault.jpg/image.jpg"),
            "11cta61wi0g",
        )
        self.assertEqual(
            extract_video_id_from_url_or_thumb("https://i.ytimg.com/vi/phuiAIQaU40/hqdefault.jpg"),
            "phuiAIQaU40",
        )
        self.assertEqual(
            extract_video_id_from_url_or_thumb("https://www.youtube.com/watch?v=ArmDp-zijuc"),
            "ArmDp-zijuc",
        )
        self.assertEqual(
            extract_video_id_from_url_or_thumb("https://youtu.be/XCkpalH6Ppk"),
            "XCkpalH6Ppk",
        )
        self.assertEqual(
            extract_video_id_from_url_or_thumb("vrM2mrI83uk"),
            "vrM2mrI83uk",
        )

    def test_direct_video_item_uses_exact_url_and_thumbnail(self) -> None:
        item = youtube_video_from_url("https://youtu.be/dQw4w9WgXcQ?si=share")
        self.assertIsNotNone(item)
        self.assertEqual(item["id"], "dQw4w9WgXcQ")
        self.assertEqual(item["url"], "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(item["thumbnail"], "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg")
        self.assertEqual(item["category"], "direct")

    def test_fetch_youtube_autoplay_returns_requested_video_then_mix(self) -> None:
        payload = {
            "entries": [
                {"id": "BqGTb4ZFAS8", "title": "Requested", "uploader": "Artist"},
                {"id": "4UM55ZuZdNo", "title": "Next", "duration": 200},
            ]
        }
        completed = mock.Mock(returncode=0, stdout=json.dumps(payload), stderr="")
        video = youtube_video_from_url("https://www.youtube.com/watch?v=BqGTb4ZFAS8&list=RDpgYEJHJXFB4&index=2")
        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.subprocess.run", return_value=completed) as mock_run:
            items = fetch_youtube_autoplay(video)
        self.assertEqual([item["id"] for item in items], ["BqGTb4ZFAS8", "4UM55ZuZdNo"])
        self.assertEqual(items[0]["title"], "Requested")
        self.assertEqual(items[1]["playlist_id"], "RDpgYEJHJXFB4")
        command = mock_run.call_args.args[0]
        self.assertEqual(command[0], "/fake/yt-dlp")
        self.assertIn("--flat-playlist", command)

    def test_fetch_youtube_playlist_resolves_entries(self) -> None:
        payload = {
            "entries": [
                {"id": "dQw4w9WgXcQ", "title": "First", "uploader": "Channel A"},
                {"id": "invalid-id!", "title": "Bad"},
                {"id": "4UM55ZuZdNo", "title": "Second", "duration": 210},
            ]
        }
        completed = mock.Mock(returncode=0, stdout=json.dumps(payload), stderr="")
        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.subprocess.run", return_value=completed) as mock_run:
            items = fetch_youtube_playlist("PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
        self.assertEqual([item["id"] for item in items], ["dQw4w9WgXcQ", "4UM55ZuZdNo"])
        self.assertTrue(all(item["category"] == "playlist" for item in items))
        self.assertTrue(all(item["playlist_id"] == "PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI" for item in items))
        self.assertEqual(items[0]["playlist_index"], 0)
        self.assertEqual(items[1]["playlist_index"], 2)
        command = mock_run.call_args.args[0]
        self.assertIn("https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI", command)

    def test_fetch_youtube_playlist_rejects_bad_ids_and_failures(self) -> None:
        self.assertEqual(fetch_youtube_playlist(""), [])
        self.assertEqual(fetch_youtube_playlist("not a list!"), [])
        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.subprocess.run", side_effect=OSError("boom")):
            self.assertEqual(fetch_youtube_playlist("PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"), [])

    def test_search_youtube_videos_curated_fallback(self) -> None:
        res = search_youtube_videos("뉴진스")
        self.assertGreaterEqual(len(res), 3)
        self.assertTrue(any("NewJeans" in r["artist"] or "뉴진스" in r["artist"] for r in res))

        res_iu = search_youtube_videos("아이유")
        self.assertGreaterEqual(len(res_iu), 2)
        self.assertTrue(any("IU" in r["artist"] or "아이유" in r["artist"] for r in res_iu))

    def test_classic_catalog_integrity(self) -> None:
        self.assertGreaterEqual(len(CLASSIC_MV_CATALOG), 10)
        seen_ids = set()
        for item in CLASSIC_MV_CATALOG:
            self.assertEqual(len(item["id"]), 11)
            self.assertEqual(item["category"], "classic")
            self.assertNotIn(item["id"], seen_ids)
            seen_ids.add(item["id"])

        # Key artists present
        artists = " ".join(x["artist"] for x in CLASSIC_MV_CATALOG)
        self.assertIn("조성진", artists)
        self.assertIn("임윤찬", artists)
        self.assertIn("요요마", artists)

    def test_get_kpop_playlist_classic(self) -> None:
        classic_list = get_kpop_playlist("classic", shuffle=False)
        self.assertEqual(len(classic_list), len(CLASSIC_MV_CATALOG))
        for it in classic_list:
            self.assertEqual(it["category"], "classic")
            self.assertFalse(is_youtube_short(it["title"], it["thumbnail"], it["url"]))

    def test_search_youtube_videos_classic(self) -> None:
        vids = search_youtube_videos("classic")
        self.assertGreaterEqual(len(vids), 10)
        for v in vids:
            self.assertEqual(v["category"], "classic")
            self.assertFalse(is_youtube_short(v["title"], v["thumbnail"], v["url"]))

        # Artist search matching classic catalog
        res_cho = search_youtube_videos("조성진")
        self.assertTrue(any("조성진" in r["artist"] or "Seong-Jin Cho" in r["artist"] for r in res_cho))

    def test_search_youtube_videos_filters_shorts_from_lms(self) -> None:
        mock_lms = mock.MagicMock()
        mock_lms.resolve_player_id.return_value = "02:70:6f:63:6f:01"
        # LMS returns 1 normal video and 2 shorts
        mock_lms.call.return_value = {
            "loop_loop": [
                {
                    "name": "Beethoven Symphony No. 5 Full Concert",
                    "image": "https://i.ytimg.com/vi/abc12345678/hqdefault.jpg",
                },
                {
                    "name": "1분클래식 베토벤 운명 #shorts",
                    "image": "https://i.ytimg.com/vi/sht12345678/hqdefault.jpg",
                },
                {
                    "name": "쇼팽 에튀드 연주",
                    "image": "https://i.ytimg.com/vi/sar12345678/sardefault.jpg",
                },
            ]
        }
        res = search_youtube_videos("베토벤 운명", lms_client=mock_lms)
        # Verify -shorts was passed in search query to LMS
        call_args = mock_lms.call.call_args[0][1]
        search_param = [x for x in call_args if str(x).startswith("search:")][0]
        self.assertIn("-shorts", search_param)

        # Verify only the full concert video is kept, shorts are filtered out
        titles = [r["title"] for r in res]
        self.assertIn("Beethoven Symphony No. 5 Full Concert", titles)
        self.assertNotIn("1분클래식 베토벤 운명 #shorts", titles)
        self.assertNotIn("쇼팽 에튀드 연주", titles)

    def test_search_youtube_videos_prioritizes_curated_rain_dance_marimba(self) -> None:
        for query in ("레인 댄스", "마림바 rain dance", "Rain Dance Alice Gomez"):
            with self.subTest(query=query):
                res = search_youtube_videos(query)
                self.assertGreaterEqual(len(res), 1)
                self.assertEqual(res[0]["id"], "esnBp5yxfCs")
                self.assertEqual(res[0]["title"], "Rain Dance, by Alice Gomez - Marimba Literature Library")

    def test_playback_manager_queue_and_looping(self) -> None:
        mgr = YouTubePlaybackManager()
        self.assertFalse(mgr.active)
        self.assertFalse(mgr.playing)

        items = [{"id": f"vid{i:08d}", "title": f"Song {i}"} for i in range(3)]
        st = mgr.load_queue(items, query="kpop", start_index=0)
        self.assertTrue(st["active"])
        self.assertTrue(st["playing"])
        self.assertEqual(mgr.current_video()["title"], "Song 0")

        # Next: advances 0 -> 1 -> 2 -> 0 (loop continuous)
        mgr.next_video()
        self.assertEqual(mgr.current_video()["title"], "Song 1")
        mgr.next_video()
        self.assertEqual(mgr.current_video()["title"], "Song 2")
        mgr.next_video()
        self.assertEqual(mgr.current_video()["title"], "Song 0")

        # Prev
        mgr.prev_video()
        self.assertEqual(mgr.current_video()["title"], "Song 2")

        # Explicit set_index (sync from frontend)
        mgr.set_index(1)
        self.assertEqual(mgr.current_video()["title"], "Song 1")
        self.assertEqual(mgr.index, 1)

        # to_dict includes videos
        d = mgr.to_dict()
        self.assertEqual(len(d["videos"]), 3)
        self.assertEqual(d["index"], 1)

        mgr.set_repeat_one(True)
        self.assertTrue(mgr.to_dict()["repeat_one"])

        # Pause & stop
        mgr.set_playing(False)
        self.assertFalse(mgr.playing)
        mgr.stop()
        self.assertFalse(mgr.active)
        self.assertFalse(mgr.repeat_one)

    def test_queue_starts_at_zero_without_position_carry_over(self) -> None:
        """YouTubePlaybackManager is index-only: every queue begins at start_index
        (default 0) and carries no per-track playhead offset between tracks.

        This is the PocoBox-side guarantee that the LMS YouTube plugin cannot
        provide (it carries seek/resume position across tracks and its
        ``playlist seek 0`` disconnects the player).
        """
        items = [
            {"id": "aaaaaaaaaaa", "title": "Short 1", "duration": 28},
            {"id": "bbbbbbbbbbb", "title": "Short 2", "duration": 30},
            {"id": "ccccccccccc", "title": "Short 3", "duration": 36},
        ]

        # Default start_index = 0: first track begins at position 0.
        mgr = YouTubePlaybackManager()
        st = mgr.load_queue(items, query="kpop")
        self.assertEqual(mgr.index, 0)
        self.assertEqual(mgr.current_video()["title"], "Short 1")
        self.assertTrue(mgr.playing)
        # No per-track playhead/position state that could leak across tracks.
        self.assertNotIn("position", mgr.__dict__)
        self.assertNotIn("time", mgr.__dict__)

        # Walking the queue advances index one track at a time; each track is
        # rendered by the kiosk from 0 seconds (startYtCurrent -> ytResumeAtSec = 0).
        mgr.next_video()
        self.assertEqual(mgr.index, 1)
        self.assertEqual(mgr.current_video()["title"], "Short 2")
        mgr.next_video()
        self.assertEqual(mgr.index, 2)
        self.assertEqual(mgr.current_video()["title"], "Short 3")
        mgr.next_video()  # wraps
        self.assertEqual(mgr.index, 0)

        # "처음부터 다시 재생" (playlist index 0) restarts at the first track.
        mgr.set_index(2)
        self.assertEqual(mgr.index, 2)
        mgr.set_index(0)
        self.assertEqual(mgr.index, 0)
        self.assertEqual(mgr.current_video()["title"], "Short 1")

class TestYouTubeExecutorIntegration(unittest.TestCase):
    def test_format_command_ack(self) -> None:
        kpop_intent = VoiceIntent(action=IntentAction.PLAY_YOUTUBE, query="kpop", display_query="K-POP 뮤직비디오")
        self.assertIn("K-POP 뮤직비디오", format_command_ack(kpop_intent))
        self.assertIn("연속 재생", format_command_ack(kpop_intent))

        nj_intent = VoiceIntent(action=IntentAction.PLAY_YOUTUBE, query="뉴진스", display_query="뉴진스 뮤직비디오")
        self.assertIn("뉴진스 뮤직비디오", format_command_ack(nj_intent))

        direct_intent = VoiceIntent(
            action=IntentAction.PLAY_YOUTUBE,
            query="https://youtu.be/dQw4w9WgXcQ",
            display_query="YouTube 링크",
            provider="youtube-url",
        )
        self.assertEqual(format_command_ack(direct_intent), "네, 유튜브 링크를 로컬에서 재생할게요.")

        stop_intent = VoiceIntent(action=IntentAction.STOP_YOUTUBE)
        self.assertIn("유튜브 재생을 종료", format_command_ack(stop_intent))

    def test_executor_delegates_to_youtube_handler_when_active(self) -> None:
        mock_lms = mock.MagicMock()
        yt_active = True
        handled_actions = []

        def fake_resolve_player_id(name="pocobox", timeout=2.5):
            # If YouTube is active, Squeezelite is stopped, so LMS has no players connected
            if yt_active:
                raise RuntimeError("No LMS players connected (waited up to 2.5s).")
            return "02:70:6f:63:6f:01"

        mock_lms.resolve_player_id.side_effect = fake_resolve_player_id

        def mock_yt_handler(intent: VoiceIntent, dry_run: bool = False) -> ExecutionResult:
            nonlocal yt_active
            handled_actions.append(intent.action)
            if intent.action == IntentAction.STOP_YOUTUBE:
                yt_active = False
            return ExecutionResult(ok=True, action=intent.action, message="handled_by_yt")

        executor = VoiceExecutor(
            mock_lms,
            youtube_handler=mock_yt_handler,
            is_youtube_active_fn=lambda: yt_active,
        )

        # NEXT intent while YouTube is active -> routed to YouTube handler!
        res_next = executor.execute(VoiceIntent(action=IntentAction.NEXT))
        self.assertTrue(res_next.ok)
        self.assertIn(IntentAction.NEXT, handled_actions)

        # PAUSE intent while YouTube is active -> routed to YouTube handler!
        res_pause = executor.execute(VoiceIntent(action=IntentAction.PAUSE))
        self.assertTrue(res_pause.ok)
        self.assertIn(IntentAction.PAUSE, handled_actions)

        # REPEAT_ONE intent while YouTube is active must not change hidden LMS state.
        res_repeat = executor.execute(VoiceIntent(action=IntentAction.REPEAT_ONE, enabled=True))
        self.assertTrue(res_repeat.ok)
        self.assertIn(IntentAction.REPEAT_ONE, handled_actions)

        # NOW_PLAYING intent while YouTube is active -> routed to YouTube handler!
        res_np = executor.execute(VoiceIntent(action=IntentAction.NOW_PLAYING))
        self.assertTrue(res_np.ok)
        self.assertIn(IntentAction.NOW_PLAYING, handled_actions)

        # PLAY_SEARCH arrives while YouTube active -> stops YouTube FIRST (which restores Squeezelite), then plays LMS!
        mock_lms.tidal_search_and_play.return_value = {"ok": True, "category": "songs", "title": "Celebrity"}
        res_play = executor.execute(VoiceIntent(action=IntentAction.PLAY_SEARCH, query="아이유 Celebrity"))
        self.assertTrue(res_play.ok)
        self.assertIn(IntentAction.STOP_YOUTUBE, handled_actions)
        mock_lms.tidal_search_and_play.assert_called_once()

    def test_executor_recovers_squeezelite_when_player_not_connected(self) -> None:
        mock_lms = mock.MagicMock()
        calls = []

        def fake_resolve(name="pocobox", timeout=2.5):
            calls.append("resolve")
            if len(calls) == 1:
                raise RuntimeError("No LMS players connected (waited up to 2.5s).")
            return "02:70:6f:63:6f:01"

        mock_lms.resolve_player_id.side_effect = fake_resolve
        recovered = False

        def mock_ensure():
            nonlocal recovered
            recovered = True
            return True

        executor = VoiceExecutor(
            mock_lms,
            ensure_player_running_fn=mock_ensure,
            is_youtube_active_fn=lambda: False,
        )
        mock_lms.tidal_search_and_play.return_value = {"ok": True, "category": "songs", "title": "Good Day"}
        res = executor.execute(VoiceIntent(action=IntentAction.PLAY_SEARCH, query="아이유 좋은 날"))
        self.assertTrue(res.ok)
        self.assertTrue(recovered)
        self.assertEqual(len(calls), 2)


class TestDaemonYouTubeEndpointsAndState(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with mock.patch.dict(os.environ, {"CONTINUOUS_LISTEN": "0", "LOCAL_STT_URL": ""}, clear=False):
            with mock.patch("voice_control.daemon.get_internal_speaker_volume", return_value=85):
                cls.ctrl = VoiceController()
        cls.ctrl.lms = mock.MagicMock()
        cls.ctrl.lms.resolve_player_id.return_value = "02:70:6f:63:6f:01"
        cls.ctrl.lms.now_playing.return_value = {"mode": "pause", "title": "Test"}

    def test_handle_youtube_play_intent(self) -> None:
        intent = VoiceIntent(action=IntentAction.PLAY_YOUTUBE, query="kpop", display_query="K-POP 뮤직비디오")
        res = self.ctrl.handle_youtube_intent(intent, dry_run=False)
        self.assertTrue(res.ok)
        self.assertTrue(self.ctrl.youtube.active)
        self.assertTrue(self.ctrl.youtube.playing)
        self.assertGreaterEqual(len(self.ctrl.youtube.queue), 10)

        # display_state reports keep_awake=True when YouTube is active!
        st = self.ctrl.display_state()
        self.assertTrue(st["display"]["youtube_active"])
        self.assertTrue(st["display"]["keep_awake"])

        # Stop YouTube
        res_stop = self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
        self.assertTrue(res_stop.ok)
        self.assertFalse(self.ctrl.youtube.active)
        self.assertFalse(self.ctrl.display_state()["display"]["youtube_active"])

    def test_play_youtube_with_repeat_sets_repeat_one_and_emits_event(self) -> None:
        intent = parse_command("레인 댄스 반복해서 틀어줘")
        with mock.patch.object(self.ctrl.events, "publish") as mock_publish, \
             mock.patch.object(self.ctrl, "route_youtube_to_dac_if_available"), \
             mock.patch.object(self.ctrl, "_wake_display"):
            res = self.ctrl.handle_youtube_intent(intent)
            self.assertTrue(res.ok)
            self.assertTrue(self.ctrl.youtube.active)
            self.assertTrue(self.ctrl.youtube.repeat_one)
            self.assertEqual(self.ctrl.youtube.current_video()["id"], "esnBp5yxfCs")
            play_event = next(
                call.args[0]
                for call in mock_publish.call_args_list
                if call.args[0].get("type") == "youtube_play"
            )
            self.assertTrue(play_event["repeat_one"])
            self.assertEqual(play_event["videos"][0]["id"], "esnBp5yxfCs")
        self.ctrl.youtube.stop()

    def test_repeat_one_control_targets_active_youtube_video(self) -> None:
        self.ctrl.youtube_lms_active = False
        self.ctrl.youtube.load_queue([{"id": "dQw4w9WgXcQ", "title": "Test"}], query="direct")
        try:
            with mock.patch.object(self.ctrl.events, "publish") as mock_publish:
                dry = self.ctrl.handle_youtube_intent(
                    VoiceIntent(action=IntentAction.REPEAT_ONE, enabled=True),
                    dry_run=True,
                )
                self.assertTrue(dry.ok)
                self.assertFalse(self.ctrl.youtube.repeat_one)

                enabled = self.ctrl.display_control("repeat_one")
                self.assertTrue(enabled["ok"])
                self.assertTrue(enabled["repeat_one"])
                self.assertTrue(self.ctrl.youtube.repeat_one)
                repeat_event = next(
                    call.args[0]
                    for call in mock_publish.call_args_list
                    if call.args[0].get("cmd") == "repeat_one"
                )
                self.assertTrue(repeat_event["enabled"])

                disabled = self.ctrl.handle_youtube_intent(
                    VoiceIntent(action=IntentAction.REPEAT_ONE, enabled=False)
                )
                self.assertTrue(disabled.ok)
                self.assertFalse(self.ctrl.youtube.repeat_one)
        finally:
            self.ctrl.youtube.stop()

    def test_direct_url_playback_uses_lms_without_iframe_or_search(self) -> None:
        intent = parse_command("https://www.youtube.com/watch?v=BqGTb4ZFAS8&list=RDpgYEJHJXFB4&index=2")
        with mock.patch("voice_control.daemon.search_youtube_videos") as mock_search, \
             mock.patch("voice_control.daemon.resolve_youtube_media", return_value=None), \
             mock.patch.object(self.ctrl, "release_youtube_from_dac"), \
             mock.patch.object(self.ctrl, "_youtube_lms_autoplay_worker") as mock_worker, \
             mock.patch.object(self.ctrl.events, "publish") as mock_publish:
            res = self.ctrl.handle_youtube_intent(intent)

        self.assertTrue(res.ok)
        mock_search.assert_not_called()
        self.assertTrue(self.ctrl.youtube_lms_active)
        self.assertFalse(self.ctrl.youtube.active)
        self.ctrl.lms.youtube_play.assert_called_once_with("02:70:6f:63:6f:01", "BqGTb4ZFAS8")
        self.assertEqual(res.details["backend"], "lms")
        self.assertEqual(res.details["youtube"]["current"]["playlist_id"], "RDpgYEJHJXFB4")
        state = self.ctrl.display_state()
        self.assertFalse(state["youtube"]["active"])
        self.assertTrue(state["youtube_lms"]["active"])
        mock_worker.assert_called_once()
        play_event = next(call.args[0] for call in mock_publish.call_args_list if call.args[0].get("type") == "youtube_lms_play")
        self.assertEqual(play_event["backend"], "lms")
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
        self.ctrl.lms.pause.assert_called_with("02:70:6f:63:6f:01", 1)

    def test_pick_youtube_formats_prefers_muxed_then_avc1(self) -> None:
        muxed, video, audio = _pick_youtube_formats([
            {"protocol": "https", "url": "u140", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
            {"protocol": "https", "url": "u134", "acodec": "none", "vcodec": "avc1.4D4015", "height": 288},
            {"protocol": "https", "url": "u137", "acodec": "none", "vcodec": "vp9", "height": 1080},
        ])
        self.assertIsNone(muxed)
        self.assertEqual(video["url"], "u134")
        self.assertEqual(audio["url"], "u140")

        muxed2, video2, audio2 = _pick_youtube_formats([
            {"protocol": "https", "url": "u18", "acodec": "mp4a.40.2", "vcodec": "avc1.64001E", "height": 360},
        ])
        self.assertEqual(muxed2["url"], "u18")
        self.assertIsNone(video2)
        self.assertIsNone(audio2)

    def test_run_youtube_extractor_falls_back_to_working_clients(self) -> None:
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            joined = " ".join(cmd)
            calls.append(cmd)
            if "player_client=android_sdkless" in joined:
                return mock.Mock(returncode=1, stdout="", stderr="403 Forbidden")
            return mock.Mock(returncode=0, stdout="ok", stderr="")

        env = {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch("voice_control.youtube.subprocess.run", side_effect=fake_run):
            out = voice_control.youtube.run_youtube_extractor(["-J", "https://www.youtube.com/watch?v=BqGTb4ZFAS8"])

        self.assertEqual(out, "ok")
        self.assertEqual(len(calls), 2)
        self.assertIn("player_client=android_sdkless", " ".join(calls[0]))
        self.assertIn("player_client=ios_producer", " ".join(calls[1]))

    def test_run_youtube_extractor_honors_client_override_first(self) -> None:
        env = {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp", "YOUTUBE_PLAYER_CLIENT": "tv"}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch(
                 "voice_control.youtube.subprocess.run",
                 return_value=mock.Mock(returncode=0, stdout="ok", stderr=""),
             ) as mock_run:
            out = voice_control.youtube.run_youtube_extractor(["-J", "https://www.youtube.com/watch?v=BqGTb4ZFAS8"])

        self.assertEqual(out, "ok")
        self.assertIn("player_client=tv", " ".join(mock_run.call_args.args[0]))

    def test_pick_youtube_formats_prefers_aac_over_opus(self) -> None:
        _, _, audio = _pick_youtube_formats([
            {"protocol": "https", "url": "u251", "ext": "webm", "acodec": "opus", "vcodec": "none", "abr": 160},
            {"protocol": "https", "url": "u140", "ext": "m4a", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
            {"protocol": "https", "url": "u136", "ext": "mp4", "acodec": "none", "vcodec": "avc1.4D401F", "height": 720},
        ])
        self.assertEqual(audio["url"], "u140")

    def test_resolve_rotates_player_client_after_stream_rejection(self) -> None:
        payload = {
            "title": "T",
            "formats": [
                {"protocol": "https", "url": "a", "ext": "m4a", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
                {"protocol": "https", "url": "v", "ext": "mp4", "acodec": "none", "vcodec": "avc1.4D401F", "height": 720},
            ],
        }
        calls: list[list[str]] = []

        def fake_extract(args, timeout=None, *, skipped_clients=(), capture_client=False):
            calls.append(args)
            for client in ("android_sdkless", "ios_producer", ""):
                if client not in skipped_clients:
                    return (json.dumps(payload), client) if capture_client else json.dumps(payload)
            raise RuntimeError("all clients failed")

        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.run_youtube_extractor", side_effect=fake_extract), \
             mock.patch.dict(voice_control.youtube._YOUTUBE_MEDIA_CACHE, {}, clear=True), \
             mock.patch.dict(voice_control.youtube._YOUTUBE_BAD_CLIENTS, {}, clear=True):
            first = resolve_youtube_media("BqGTb4ZFAS8")
            self.assertEqual(first["player_client"], "android_sdkless")
            self.assertEqual(len(calls), 1)  # one extractor call per resolve, no redundant re-runs
            evict_youtube_media_cache("BqGTb4ZFAS8", first["player_client"])
            second = resolve_youtube_media("BqGTb4ZFAS8")
            self.assertEqual(second["player_client"], "ios_producer")
            self.assertEqual(len(calls), 2)
            evict_youtube_media_cache("BqGTb4ZFAS8", second["player_client"])
            third = resolve_youtube_media("BqGTb4ZFAS8")
            self.assertEqual(third["player_client"], "default")
            self.assertEqual(len(calls), 3)

        # resolve delegates client-variant building to the extractor: one
        # plain extract call per resolve, never redundant re-runs.
        self.assertEqual(
            calls[0], ["-J", "--no-warnings", "--no-playlist", "https://www.youtube.com/watch?v=BqGTb4ZFAS8"]
        )
        self.assertEqual(len(calls), 3)

    def test_resolve_youtube_media_parses_and_caches(self) -> None:
        payload = {
            "title": "A Whole New World",
            "uploader": "Disney",
            "duration": 248,
            "formats": [
                {"protocol": "https", "url": "audio-url", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
                {"protocol": "https", "url": "video-url", "acodec": "none", "vcodec": "avc1.4D4015", "height": 288},
                {"protocol": "m3u8", "url": "ignored", "acodec": "mp4a.40.2", "vcodec": "avc1"},
            ],
        }
        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch(
                 "voice_control.youtube.run_youtube_extractor",
                 return_value=(json.dumps(payload), "android_sdkless"),
             ) as mock_run, \
             mock.patch.dict(voice_control.youtube._YOUTUBE_MEDIA_CACHE, {}, clear=True):
            first = resolve_youtube_media("BqGTb4ZFAS8")
            second = resolve_youtube_media("BqGTb4ZFAS8")
        self.assertEqual(first["video_url"], "video-url")
        self.assertEqual(first["audio_url"], "audio-url")
        self.assertEqual(first["video_codecs"], "avc1.4D4015")
        self.assertEqual(first["title"], "A Whole New World")
        self.assertFalse(first["cache_hit"])
        self.assertGreaterEqual(first["resolve_ms"], 0.0)
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["resolve_ms"], 0.0)
        self.assertEqual(second["video_url"], first["video_url"])
        self.assertEqual(second["audio_url"], first["audio_url"])
        mock_run.assert_called_once()

    def test_run_youtube_extractor_bounds_each_attempt_and_rotates_on_timeout(self) -> None:
        """A hung client is killed at the per-attempt deadline; the next client is tried."""
        env = {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp", "YOUTUBE_YTDLP_TIMEOUT": "25"}
        calls: list[list[str]] = []
        timeouts: list[float | None] = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            timeouts.append(kwargs.get("timeout"))
            if len(calls) == 1:
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout") or 0)
            return mock.Mock(returncode=0, stdout="ok", stderr="")

        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch("voice_control.youtube.subprocess.run", side_effect=fake_run):
            out = voice_control.youtube.run_youtube_extractor(["-J", "https://www.youtube.com/watch?v=BqGTb4ZFAS8"])

        self.assertEqual(out, "ok")
        self.assertEqual(len(calls), 2)
        self.assertLessEqual(timeouts[0], voice_control.youtube._YTDLP_PER_ATTEMPT_TIMEOUT_SEC)
        self.assertIn("player_client=android_sdkless", " ".join(calls[0]))
        self.assertIn("player_client=ios_producer", " ".join(calls[1]))

    def test_run_youtube_extractor_overall_timeout_bounds_total_runtime(self) -> None:
        """When every client hangs, total time is bounded by the overall timeout."""
        env = {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp", "YOUTUBE_YTDLP_TIMEOUT": "3"}
        calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout") or 0)

        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(
                 voice_control.youtube, "_YTDLP_PER_ATTEMPT_TIMEOUT_SEC", 0.5
             ), \
             mock.patch("voice_control.youtube.subprocess.run", side_effect=fake_run):
            with self.assertRaises(subprocess.SubprocessError):
                started = time.monotonic()
                voice_control.youtube.run_youtube_extractor(["-J", "https://www.youtube.com/watch?v=BqGTb4ZFAS8"])
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual(len(calls), 3)

    def test_resolve_youtube_media_skips_known_bad_clients_without_reruns(self) -> None:
        """resolve_youtube_media never re-runs a client already marked bad for the video."""
        payload = {
            "title": "T",
            "formats": [
                {"protocol": "https", "url": "a", "ext": "m4a", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
                {"protocol": "https", "url": "v", "ext": "mp4", "acodec": "none", "vcodec": "avc1.4D401F", "height": 720},
            ],
        }
        seen: list[tuple[str, ...]] = []

        def fake_extract(args, timeout=None, *, skipped_clients=(), capture_client=False):
            seen.append(tuple(skipped_clients))
            return (json.dumps(payload), "android_sdkless")

        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.run_youtube_extractor", side_effect=fake_extract), \
             mock.patch.dict(voice_control.youtube._YOUTUBE_MEDIA_CACHE, {}, clear=True), \
             mock.patch.dict(voice_control.youtube._YOUTUBE_BAD_CLIENTS, {}, clear=True):
            first = resolve_youtube_media("BqGTb4ZFAS8")
            self.assertEqual(first["player_client"], "android_sdkless")
            self.assertEqual(seen, [()])
            evict_youtube_media_cache("BqGTb4ZFAS8", first["player_client"])
            second = resolve_youtube_media("BqGTb4ZFAS8")
            self.assertEqual(seen, [(), ("android_sdkless",)])

    def test_direct_url_video_mode_publishes_mse_queue(self) -> None:
        intent = parse_command("https://www.youtube.com/watch?v=BqGTb4ZFAS8&list=RDpgYEJHJXFB4&index=2")
        stream = {
            "title": "A Whole New World",
            "artist": "Disney",
            "duration": 248,
            "video_url": "video-url",
            "video_codecs": "avc1.4D4015",
            "audio_url": "audio-url",
            "audio_codecs": "mp4a.40.2",
        }
        mix_next = {"id": "4UM55ZuZdNo", "title": "Next", "category": "direct"}
        with mock.patch("voice_control.daemon.resolve_youtube_media", return_value=stream), \
             mock.patch("voice_control.daemon.fetch_youtube_autoplay", return_value=[dict(intent.query and {}), mix_next]), \
             mock.patch.object(self.ctrl, "route_youtube_to_dac_if_available") as mock_dac, \
             mock.patch.object(self.ctrl.events, "publish") as mock_publish:
            res = self.ctrl.handle_youtube_intent(intent)

        self.assertTrue(res.ok)
        self.assertEqual(res.details["backend"], "video")
        mock_dac.assert_called_once()
        self.assertTrue(self.ctrl.youtube.active)
        self.assertFalse(self.ctrl.youtube_lms_active)
        self.ctrl.lms.pause.assert_called_with("02:70:6f:63:6f:01", 1)
        published = next(c.args[0] for c in mock_publish.call_args_list if c.args[0].get("type") == "youtube_play")
        self.assertEqual(published["videos"][0]["stream"]["video_url"], "video-url")
        self.assertEqual(published["videos"][1]["id"], "4UM55ZuZdNo")
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
        self.assertFalse(self.ctrl.youtube.active)

    def test_direct_url_without_stream_falls_back_to_lms(self) -> None:
        intent = parse_command("https://youtu.be/dQw4w9WgXcQ")
        with mock.patch("voice_control.daemon.resolve_youtube_media", return_value=None), \
             mock.patch.object(self.ctrl, "release_youtube_from_dac"), \
             mock.patch.object(self.ctrl, "_youtube_lms_autoplay_worker"):
            res = self.ctrl.handle_youtube_intent(intent)
        self.assertTrue(res.ok)
        self.assertTrue(self.ctrl.youtube_lms_active)
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))

    def test_youtube_stream_endpoint_returns_media_info(self) -> None:
        server = VoiceHTTPServer(("127.0.0.1", 0), make_handler(self.ctrl))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            payload = json.dumps({"id": "BqGTb4ZFAS8"}).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/youtube/stream",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            media = {"title": "T", "video_url": "v", "audio_url": "a"}
            with mock.patch("voice_control.daemon.resolve_youtube_media", return_value=media), \
                 urllib.request.urlopen(req, timeout=3.0) as response:
                body = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertTrue(body["ok"])
            self.assertEqual(body["video_url"], "v")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3.0)

    def test_media_endpoint_evicts_cache_when_stream_fetch_fails(self) -> None:
        vid = "BqGTb4ZFAS8"
        voice_control.youtube._YOUTUBE_MEDIA_CACHE[vid] = (
            time.time() + 300.0,
            {"title": "T", "video_url": "http://googlevideo/broken"},
        )
        server = VoiceHTTPServer(("127.0.0.1", 0), make_handler(self.ctrl))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/youtube/media?vid={vid}&kind=video",
                method="GET",
            )

            real_urlopen = urllib.request.urlopen

            def reject(req, timeout=None):
                if str(getattr(req, "full_url", "")).startswith("http://googlevideo/"):
                    raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
                return real_urlopen(req, timeout=timeout)

            with mock.patch("voice_control.daemon.resolve_youtube_media", return_value={"video_url": "http://googlevideo/broken"}), \
                 mock.patch("voice_control.daemon.urllib.request.urlopen", side_effect=reject), \
                 self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(req, timeout=3.0)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3.0)
        self.assertNotIn(vid, voice_control.youtube._YOUTUBE_MEDIA_CACHE)

    def test_evict_youtube_media_cache(self) -> None:
        vid = "ZbO9PBdFRdc"
        voice_control.youtube._YOUTUBE_MEDIA_CACHE[vid] = (time.time() + 300.0, {"video_url": "v"})
        voice_control.youtube.evict_youtube_media_cache(vid)
        self.assertNotIn(vid, voice_control.youtube._YOUTUBE_MEDIA_CACHE)
        voice_control.youtube.evict_youtube_media_cache("")  # no-op for blank ids

    def test_lms_autoplay_worker_appends_mix_to_lms_queue(self) -> None:
        video = youtube_video_from_url("https://youtu.be/BqGTb4ZFAS8")
        next_video = youtube_video_from_url("https://youtu.be/4UM55ZuZdNo")
        self.ctrl.youtube_lms_active = True
        self.ctrl.lms.call.reset_mock()
        generation = self.ctrl._youtube_lms_generation
        self.ctrl.youtube_lms_videos = [video]

        def stop_after_first_wait(_seconds):
            self.ctrl.youtube_lms_active = False

        with mock.patch("voice_control.daemon.fetch_youtube_autoplay", return_value=[video, next_video]), \
             mock.patch("voice_control.daemon.time.sleep", side_effect=stop_after_first_wait):
            self.ctrl._youtube_lms_autoplay_worker("02:70:6f:63:6f:01", video, generation)

        self.ctrl.lms.call.assert_called_once_with(
            "02:70:6f:63:6f:01",
            ["playlist", "add", "youtube://www.youtube.com/v/4UM55ZuZdNo"],
        )
        self.assertEqual(self.ctrl.youtube_lms_videos[-1]["id"], "4UM55ZuZdNo")
        self.ctrl.youtube_lms_videos = []

    def test_playlist_url_intent_loads_display_queue(self) -> None:
        intent = parse_command("https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
        playlist_items = [
            {"id": f"vid{i:08d}", "title": f"Song {i}", "category": "playlist",
             "playlist_id": "PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"} for i in range(3)
        ]
        with mock.patch("voice_control.daemon.fetch_youtube_playlist", return_value=playlist_items) as mock_fetch, \
             mock.patch.object(self.ctrl, "route_youtube_to_dac_if_available"), \
             mock.patch.object(self.ctrl.events, "publish") as mock_publish:
            res = self.ctrl.handle_youtube_intent(intent)

        self.assertTrue(res.ok)
        self.assertIn("플레이리스트", res.message)
        self.assertIn("3곡", res.message)
        mock_fetch.assert_called_once_with("PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
        self.assertTrue(self.ctrl.youtube.active)
        self.assertTrue(self.ctrl.youtube.playing)
        self.assertFalse(self.ctrl.youtube_lms_active)
        self.assertEqual(self.ctrl.youtube.query, "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
        self.assertEqual(len(self.ctrl.youtube.queue), 3)
        self.assertEqual(self.ctrl.youtube.queue[0]["category"], "playlist")
        self.ctrl.lms.pause.assert_called_with("02:70:6f:63:6f:01", 1)
        published = next(c.args[0] for c in mock_publish.call_args_list if c.args[0].get("type") == "youtube_play")
        self.assertEqual(published["videos"], playlist_items)
        self.assertEqual(published["index"], 0)
        # Continuous playback wraps to the first playlist entry after the last one
        self.ctrl.youtube.next_video()
        self.ctrl.youtube.next_video()
        self.assertEqual(self.ctrl.youtube.next_video()["id"], "vid00000000")
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
        self.assertFalse(self.ctrl.youtube.active)

    def test_start_display_youtube_queue_begins_at_start_index(self) -> None:
        """_start_display_youtube_queue loads the queue at start_index with no
        position carry-over, and switches away from the LMS YouTube backend."""
        with mock.patch.object(self.ctrl.lms, "resolve_player_id", return_value="02:70:6f:63:6f:01"), \
             mock.patch.object(self.ctrl.lms, "pause"), \
             mock.patch.object(self.ctrl, "route_youtube_to_dac_if_available"), \
             mock.patch.object(self.ctrl.events, "publish"):
            self.ctrl.youtube_lms_active = True  # pre-existing LMS YouTube state
            items = [{"id": f"vid{i:08d}", "title": f"Song {i}"} for i in range(3)]
            self.ctrl._start_display_youtube_queue(items, query="kpop", disp_query="K-POP 뮤직비디오", start_index=0)

        # LMS YouTube backend is released for the kiosk (MSE) queue.
        self.assertFalse(self.ctrl.youtube_lms_active)
        # Queue begins at index 0 and plays from the first track.
        self.assertTrue(self.ctrl.youtube.active)
        self.assertTrue(self.ctrl.youtube.playing)
        self.assertEqual(self.ctrl.youtube.index, 0)
        self.assertEqual(len(self.ctrl.youtube.queue), 3)
        # No per-track position is stored on the manager.
        self.assertNotIn("position", self.ctrl.youtube.__dict__)
        self.assertNotIn("time", self.ctrl.youtube.__dict__)

    def test_playlist_fetch_failure_reports_error(self) -> None:
        intent = parse_command("https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
        with mock.patch("voice_control.daemon.fetch_youtube_playlist", return_value=[]):
            res = self.ctrl.handle_youtube_intent(intent)
        self.assertFalse(res.ok)
        self.assertIn("플레이리스트", res.message)
        self.assertFalse(self.ctrl.youtube.active)

    def test_youtube_play_endpoint_accepts_playlist_url(self) -> None:
        server = VoiceHTTPServer(("127.0.0.1", 0), make_handler(self.ctrl))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            playlist_items = [
                {"id": f"vid{i:08d}", "title": f"Song {i}", "category": "playlist"} for i in range(2)
            ]
            payload = json.dumps({"url": "https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"}).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/youtube/play",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with mock.patch("voice_control.daemon.fetch_youtube_playlist", return_value=playlist_items) as mock_fetch, \
                 mock.patch.object(self.ctrl, "route_youtube_to_dac_if_available"), \
                 urllib.request.urlopen(req, timeout=3.0) as response:
                body = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertTrue(body["ok"])
            mock_fetch.assert_called_once_with("PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI")
            self.assertEqual(body["details"]["youtube"]["total"], 2)
            self.assertEqual(body["details"]["youtube"]["current"]["category"], "playlist")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3.0)
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))

    def test_youtube_play_endpoint_accepts_url(self) -> None:
        server = VoiceHTTPServer(("127.0.0.1", 0), make_handler(self.ctrl))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            payload = json.dumps({"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/youtube/play",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with mock.patch("voice_control.daemon.search_youtube_videos") as mock_search, \
                 mock.patch("voice_control.daemon.resolve_youtube_media", return_value=None), \
                 mock.patch.object(self.ctrl, "release_youtube_from_dac"), \
                 mock.patch.object(self.ctrl, "_youtube_lms_autoplay_worker"), \
                 urllib.request.urlopen(req, timeout=3.0) as response:
                body = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertTrue(body["ok"])
            self.assertEqual(body["details"]["youtube"]["current"]["id"], "dQw4w9WgXcQ")
            mock_search.assert_not_called()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3.0)
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))

    def test_lms_client_youtube_helpers(self) -> None:
        client = LMSClient()
        with mock.patch.object(client, "call", return_value={"loop_loop": [{"name": "Test Song"}]}) as mock_call:
            res = client.youtube_search("pid1", "NewJeans", search_type="video")
            self.assertEqual(len(res), 1)
            mock_call.assert_called_with("pid1", ["youtube", "items", 0, 20, "item_id:1", "search:NewJeans"])

        with mock.patch.object(client, "play_url", return_value={"ok": True}) as mock_play:
            client.youtube_play("pid1", "11cta61wi0g")
            mock_play.assert_called_with("pid1", "youtube://www.youtube.com/v/11cta61wi0g")

    def test_youtube_now_playing_in_display_state(self) -> None:
        sample_videos = [
            {"id": "vid1", "title": "IU - Celebrity MV", "artist": "아이유", "category": "kpop", "thumbnail": "https://i.ytimg.com/vi/vid1/hqdefault.jpg"},
            {"id": "vid2", "title": "NewJeans - Hype Boy", "artist": "NewJeans", "category": "kpop", "thumbnail": "https://i.ytimg.com/vi/vid2/hqdefault.jpg"},
        ]
        self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
        self.assertTrue(self.ctrl.youtube.active)
        self.assertTrue(self.ctrl.youtube.playing)

        # 1. Active & playing state reflected in now_playing
        st = self.ctrl.display_state()
        np = st["now_playing"]
        self.assertEqual(np["player_name"], "YouTube")
        self.assertEqual(np["title"], "IU - Celebrity MV")
        self.assertEqual(np["artist"], "아이유")
        self.assertEqual(np["album"], "YouTube")
        self.assertEqual(np["coverid"], "vid1")
        self.assertEqual(np["artwork_url"], "https://i.ytimg.com/vi/vid1/hqdefault.jpg")
        self.assertEqual(np["mode"], "play")
        self.assertTrue(st["display"]["music_playing"])

        # 2. Pause state reflected
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.PAUSE))
        st_paused = self.ctrl.display_state()
        self.assertEqual(st_paused["now_playing"]["mode"], "pause")
        self.assertFalse(st_paused["display"]["music_playing"])

        # 3. Next video reflected
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.NEXT))
        st_next = self.ctrl.display_state()
        self.assertEqual(st_next["now_playing"]["title"], "NewJeans - Hype Boy")
        self.assertEqual(st_next["now_playing"]["artist"], "NewJeans")
        self.assertEqual(st_next["now_playing"]["coverid"], "vid2")
        self.assertEqual(st_next["now_playing"]["mode"], "play")

        # 4. Stop YouTube -> falls back to LMS now_playing
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
        self.assertFalse(self.ctrl.youtube.active)
        st_stopped = self.ctrl.display_state()
        self.assertEqual(st_stopped["now_playing"]["title"], "Test")
        self.assertNotEqual(st_stopped["now_playing"].get("player_name"), "YouTube")

    def test_youtube_now_playing_time_tracks_play_pause_resume(self) -> None:
        """now_playing.time advances while playing, freezes on pause, resumes from the freeze point."""
        self.ctrl._yt_current_id = None  # test-isolated position state
        sample_videos = [{"id": "vid1", "title": "Track 1", "duration": 1309}]
        with mock.patch("voice_control.daemon.time.monotonic") as mock_mono:
            mock_mono.return_value = 100.0
            self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
            self.assertTrue(self.ctrl.youtube.playing)

            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 0.0)
            self.assertEqual(np["duration"], 1309)
            # display_state에도 now_playing.time이 그대로 반영된다.
            self.assertEqual(self.ctrl.display_state()["now_playing"]["time"], 0.0)

            # 재생 중 10초 경과
            mock_mono.return_value = 110.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 10.0)

            # 일시정지 시 위치가 고정되고(일시정지 구간은 빼고) 더 이상 증가하지 않는다.
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.PAUSE))
            mock_mono.return_value = 120.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["mode"], "pause")
            self.assertEqual(np["time"], 10.0)

            # 이어재생 시 고정된 위치에서 계속 증가한다.
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.RESUME))
            mock_mono.return_value = 130.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["mode"], "play")
            self.assertEqual(np["time"], 20.0)

    def test_youtube_now_playing_time_resets_on_track_change(self) -> None:
        self.ctrl._yt_current_id = None  # test-isolated position state
        sample_videos = [
            {"id": "vid1", "title": "Track 1", "duration": 1309},
            {"id": "vid2", "title": "Track 2", "duration": 500},
        ]
        with mock.patch("voice_control.daemon.time.monotonic") as mock_mono:
            mock_mono.return_value = 100.0
            self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
            # 기준점 확보: vid1 재생 시작(위치 0, ts=100)
            self.ctrl._youtube_now_playing()
            mock_mono.return_value = 150.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 50.0)  # vid1을 50초 재생
            # 곡이 바뀌면 재생 위치가 0으로 리셋된다.
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.NEXT))
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["title"], "Track 2")
            self.assertEqual(np["coverid"], "vid2")
            self.assertEqual(np["time"], 0.0)

            mock_mono.return_value = 200.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 50.0)  # vid2를 리셋 후 50초 재생

    def test_youtube_now_playing_time_resets_on_repeat_one(self) -> None:
        self.ctrl._yt_current_id = None  # test-isolated position state
        sample_videos = [{"id": "vid1", "title": "Track 1", "duration": 1309}]
        with mock.patch("voice_control.daemon.time.monotonic") as mock_mono:
            mock_mono.return_value = 100.0
            self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
            self.ctrl._youtube_now_playing()
            mock_mono.return_value = 140.0
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.PAUSE))
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 40.0)  # 40초 재생 후 일시정지

            # 한 곡 반복은 현재 곡을 처음부터 다시 재생하므로 위치를 0으로 리셋한다.
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.REPEAT_ONE, enabled=True))
            self.assertTrue(self.ctrl.youtube.repeat_one)
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 0.0)
            self.assertTrue(np["repeat_one"])

            # 일시정지 상태이므로 0에서 그대로 유지된다.
            mock_mono.return_value = 160.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 0.0)

    def test_youtube_now_playing_uses_kiosk_reported_current_time(self) -> None:
        self.ctrl._yt_current_id = None  # test-isolated position state
        sample_videos = [{"id": "vid1", "title": "Track 1", "duration": 1309}]
        with mock.patch("voice_control.daemon.time.monotonic") as mock_mono:
            mock_mono.return_value = 100.0
            self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
            self.ctrl._youtube_now_playing()  # _yt_current_id를 vid1로 고정

            # 키오스크가 보고한 currentTime이 우선 적용된다.
            self.ctrl.apply_youtube_sync({"currentTime": 123.4, "active": True, "playing": True, "index": 0})
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 123.4)

            # 보고값 기준에서 재생 중이면 경과가 누적된다.
            mock_mono.return_value = 110.0
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 133.4)

            # 키오스크가 시크한 위치를 다시 보고하면 그대로 적용된다(앞으로/뒤로 모두).
            self.ctrl.apply_youtube_sync({"currentTime": 50.0, "playing": True})
            np = self.ctrl._youtube_now_playing()
            self.assertEqual(np["time"], 50.0)

    def test_youtube_dashboard_display_controls(self) -> None:
        sample_videos = [
            {"id": "vid1", "title": "Song 1", "artist": "Artist 1"},
            {"id": "vid2", "title": "Song 2", "artist": "Artist 2"},
        ]
        self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)

        # Toggle (pause)
        res_pause = self.ctrl.display_control("toggle")
        self.assertTrue(res_pause["ok"])
        self.assertFalse(self.ctrl.youtube.playing)

        # Toggle (resume)
        res_play = self.ctrl.display_control("toggle")
        self.assertTrue(res_play["ok"])
        self.assertTrue(self.ctrl.youtube.playing)

        # Next
        res_next = self.ctrl.display_control("next")
        self.assertTrue(res_next["ok"])
        self.assertEqual(self.ctrl.youtube.current_video()["id"], "vid2")

        # Prev
        res_prev = self.ctrl.display_control("prev")
        self.assertTrue(res_prev["ok"])
        self.assertEqual(self.ctrl.youtube.current_video()["id"], "vid1")

        self.ctrl.youtube.stop()

    def test_youtube_navigation_events_publish_absolute_queue_index(self) -> None:
        videos = [{"id": f"vid{i}", "title": f"Song {i}"} for i in range(3)]
        self.ctrl.youtube.load_queue(videos, query="kpop", start_index=0)
        with mock.patch.object(self.ctrl.events, "publish") as mock_publish:
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.NEXT))
            self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.PREVIOUS))

        next_event = mock_publish.call_args_list[0].args[0]
        prev_event = mock_publish.call_args_list[1].args[0]
        self.assertEqual(next_event["type"], "youtube_cmd")
        self.assertEqual(next_event["cmd"], "next")
        self.assertEqual(next_event["index"], 1)
        self.assertEqual(prev_event["type"], "youtube_cmd")
        self.assertEqual(prev_event["cmd"], "prev")
        self.assertEqual(prev_event["index"], 0)
        self.ctrl.youtube.stop()

    def test_youtube_cover_art_fetch_when_active(self) -> None:
        sample_videos = [
            {"id": "thumb123", "title": "Test Title", "thumbnail": "https://i.ytimg.com/vi/thumb123/hqdefault.jpg"},
        ]
        self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)

        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = b"FAKE_JPEG_DATA"
        mock_resp.headers = {"Content-Type": "image/jpeg"}

        with mock.patch("urllib.request.urlopen") as mock_urlopen:
            mock_urlopen.return_value.__enter__.return_value = mock_resp
            art = self.ctrl.fetch_cover_art()
            self.assertIsNotNone(art)
            self.assertEqual(art[0], b"FAKE_JPEG_DATA")
            self.assertEqual(art[1], "image/jpeg")
            # Verify request url targeted YouTube thumbnail
            req = mock_urlopen.call_args[0][0]
            url = req.full_url if hasattr(req, "full_url") else str(req)
            self.assertIn("thumb123", url)

        self.ctrl.youtube.stop()

    def test_lms_client_now_playing_youtube_url(self) -> None:
        client = LMSClient()
        fake_status = {
            "player_name": "pocobox",
            "mode": "play",
            "playlist_tracks": 1,
            "current_title": "YouTube Stream",
            "playlist_loop": [
                {
                    "title": "youtube://www.youtube.com/v/dQw4w9WgXcQ",
                    "url": "youtube://www.youtube.com/v/dQw4w9WgXcQ",
                    "artist": "",
                }
            ],
            "remoteMeta": {
                "title": "Rick Astley - Never Gonna Give You Up",
            },
        }
        with mock.patch.object(client, "player_status", return_value=fake_status):
            np = client.now_playing("pid")
            self.assertEqual(np["artist"], "Rick Astley")
            self.assertEqual(np["title"], "Never Gonna Give You Up")
            self.assertEqual(np["album"], "YouTube")
            self.assertEqual(np["coverid"], "dQw4w9WgXcQ")
            self.assertEqual(np["artwork_url"], "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg")

    def test_youtube_dac_routing_lifecycle(self) -> None:
        from voice_control.feedback import (
            find_usb_dac_pulse_card,
            find_usb_dac_pulse_sink,
        )

        sample_cards = "1\talsa_card.platform-sound\tmodule-alsa-card.c\n8\talsa_card.usb-Burr-Brown_from_TI_USB_Audio_DAC-00\tmodule-alsa-card.c\n"
        self.assertEqual(
            find_usb_dac_pulse_card(sample_cards),
            "alsa_card.usb-Burr-Brown_from_TI_USB_Audio_DAC-00",
        )
        self.assertIsNone(find_usb_dac_pulse_card("1\talsa_card.platform-sound\tmodule-alsa-card.c\n"))

        sample_sinks = "1\talsa_output.platform-sound.Voice_Call__Speaker__sink\tmodule-alsa-card.c\n3\talsa_output.usb-Burr-Brown_from_TI_USB_Audio_DAC-00.analog-stereo\tmodule-alsa-card.c\n"
        self.assertEqual(
            find_usb_dac_pulse_sink(sample_sinks),
            "alsa_output.usb-Burr-Brown_from_TI_USB_Audio_DAC-00.analog-stereo",
        )

        with mock.patch.object(self.ctrl, "is_dac_mode", return_value=True), \
             mock.patch("voice_control.daemon.enable_usb_dac_pulseaudio", return_value="alsa_output.usb-dac.analog-stereo") as mock_enable, \
             mock.patch("voice_control.daemon.release_usb_dac_pulseaudio", return_value=True) as mock_release:

            # Play YouTube -> routes to DAC!
            intent = VoiceIntent(action=IntentAction.PLAY_YOUTUBE, query="kpop")
            res_play = self.ctrl.handle_youtube_intent(intent)
            self.assertTrue(res_play.ok)
            mock_enable.assert_called_once()

            # Switch to speaker
            res_spk = self.ctrl.handle_switch_output(VoiceIntent(action=IntentAction.SWITCH_OUTPUT, query="speaker"))
            self.assertTrue(res_spk.ok)
            self.assertIn("내장 스피커", res_spk.message)
            mock_release.assert_called_once()

            # Switch to DAC
            mock_enable.reset_mock()
            res_dac = self.ctrl.handle_switch_output(VoiceIntent(action=IntentAction.SWITCH_OUTPUT, query="dac"))
            self.assertTrue(res_dac.ok)
            self.assertIn("USB DAC", res_dac.message)
            mock_enable.assert_called_once()

            # Stop YouTube -> releases DAC back to direct ALSA!
            mock_release.reset_mock()
            res_stop = self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))
            self.assertTrue(res_stop.ok)
            mock_release.assert_called_once()

    def test_enable_and_release_usb_dac_pulseaudio_helpers(self) -> None:
        from voice_control.feedback import (
            enable_usb_dac_pulseaudio,
            release_usb_dac_pulseaudio,
        )

        sample_cards = "1\talsa_card.platform-sound\tmodule-alsa-card.c\n8\talsa_card.usb-Burr-Brown_from_TI_USB_Audio_DAC-00\tmodule-alsa-card.c\n"
        sample_sinks = "1\talsa_output.platform-sound.Voice_Call__Speaker__sink\tmodule-alsa-card.c\n3\talsa_output.usb-Burr-Brown_from_TI_USB_Audio_DAC-00.analog-stereo\tmodule-alsa-card.c\n"
        sample_inputs = "288\t3\tprotocol-native\tfirefox\n"

        def mock_run(cmd, *args, **kwargs):
            m = mock.MagicMock()
            m.returncode = 0
            if "cards" in cmd:
                m.stdout = sample_cards
            elif "sinks" in cmd:
                m.stdout = sample_sinks
            elif "sink-inputs" in cmd:
                m.stdout = sample_inputs
            else:
                m.stdout = ""
            return m

        with mock.patch("subprocess.run", side_effect=mock_run):
            sink = enable_usb_dac_pulseaudio()
            self.assertEqual(sink, "alsa_output.usb-Burr-Brown_from_TI_USB_Audio_DAC-00.analog-stereo")

            released = release_usb_dac_pulseaudio()
            self.assertTrue(released)

    def test_playback_manager_peek_next_does_not_advance(self) -> None:
        """peek_next returns the upcoming video without mutating the index,
        and wraps to the first entry at the end of the queue."""
        items = [{"id": f"vid{i:08d}", "title": f"Song {i}"} for i in range(3)]
        mgr = YouTubePlaybackManager()
        mgr.load_queue(items, query="kpop", start_index=0)
        self.assertEqual(mgr.index, 0)

        # peek_next returns Song 1 but index stays at 0.
        self.assertEqual(mgr.peek_next()["id"], "vid00000001")
        self.assertEqual(mgr.index, 0)

        # Advancing consumes the peeked video; peek_next then returns Song 2.
        mgr.next_video()
        self.assertEqual(mgr.index, 1)
        self.assertEqual(mgr.peek_next()["id"], "vid00000002")
        self.assertEqual(mgr.index, 1)

        # Advance once more to the last entry; peek_next wraps to Song 0.
        mgr.next_video()
        self.assertEqual(mgr.index, 2)
        self.assertEqual(mgr.peek_next()["id"], "vid00000000")
        self.assertEqual(mgr.index, 2)

        # Empty queue -> None.
        empty = YouTubePlaybackManager()
        self.assertIsNone(empty.peek_next())

    def test_youtube_prefetch_endpoint_warms_stream_cache(self) -> None:
        """POST /youtube/prefetch resolves and caches a stream; a subsequent
        /youtube/stream for the same id reports cache_hit and zero resolve_ms."""
        vid = "BqGTb4ZFAS8"
        payload = {
            "title": "T",
            "uploader": "Artist",
            "duration": 248,
            "formats": [
                {"protocol": "https", "url": "audio-url", "ext": "m4a", "acodec": "mp4a.40.2", "vcodec": "none", "abr": 129},
                {"protocol": "https", "url": "video-url", "ext": "mp4", "acodec": "none", "vcodec": "avc1.4D4015", "height": 720},
            ],
        }

        def fake_extract(args, timeout=None, *, skipped_clients=(), capture_client=False):
            return (json.dumps(payload), "android_sdkless")

        voice_control.youtube._YOUTUBE_MEDIA_CACHE.pop(vid, None)
        voice_control.youtube._YOUTUBE_BAD_CLIENTS.pop(vid, None)
        with mock.patch.dict(os.environ, {"YOUTUBE_YTDLP_BINARY": "/fake/yt-dlp"}), \
             mock.patch("voice_control.youtube.run_youtube_extractor", side_effect=fake_extract):
            server = VoiceHTTPServer(("127.0.0.1", 0), make_handler(self.ctrl))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def post(path, body_dict):
                    data = json.dumps(body_dict).encode("utf-8")
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{server.server_port}{path}",
                        data=data,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    return urllib.request.urlopen(req, timeout=3.0)

                # First prefetch: cache miss, resolves via yt-dlp, populates cache.
                resp = post("/youtube/prefetch", {"id": vid})
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertTrue(body["ok"])
                self.assertFalse(body["cache_hit"])
                self.assertEqual(body["id"], vid)
                self.assertEqual(body["duration"], 248)
                self.assertIn(vid, voice_control.youtube._YOUTUBE_MEDIA_CACHE)

                # Second prefetch: cache hit, resolve_ms == 0, no re-resolve.
                calls_before = len(voice_control.youtube._YOUTUBE_MEDIA_CACHE)
                resp = post("/youtube/prefetch", {"id": vid})
                body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["cache_hit"])
                self.assertEqual(body["resolve_ms"], 0.0)
                self.assertEqual(len(voice_control.youtube._YOUTUBE_MEDIA_CACHE), calls_before)

                # /youtube/stream also serves the warmed cache.
                req = urllib.request.Request(
                    f"http://127.0.0.1:{server.server_port}/youtube/stream",
                    data=json.dumps({"id": vid}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3.0) as stream_resp:
                    stream_body = json.loads(stream_resp.read().decode("utf-8"))
                self.assertTrue(stream_body["ok"])
                self.assertTrue(stream_body["cache_hit"])
                self.assertEqual(stream_body["resolve_ms"], 0.0)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3.0)

    def test_yt_set_position_duration_zero_does_not_raise(self) -> None:
        """duration이 0인 곡(종료 시점이 알려지지 않은 경우)에서도 _yt_set_position이
        예외를 일으키지 않고 now_playing.duration을 0으로 유지한다."""
        self.ctrl._yt_current_id = None
        sample_videos = [{"id": "vid1", "title": "Unknown Length", "duration": 0}]
        self.ctrl.youtube.load_queue(sample_videos, query="kpop", start_index=0)
        # duration=0 위치 보고를 받아도 클램프되지 않고 예외 없이 처리된다.
        self.ctrl._yt_set_position(999.0, True)
        np = self.ctrl._youtube_now_playing()
        self.assertEqual(np["duration"], 0)
        self.ctrl.handle_youtube_intent(VoiceIntent(action=IntentAction.STOP_YOUTUBE))


if __name__ == "__main__":
    unittest.main()
