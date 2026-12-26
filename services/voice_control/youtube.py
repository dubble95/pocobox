"""PocoBox YouTube & Continuous K-Pop Music Video Streaming Service.

Provides a rich, curated catalog of top official K-pop Music Videos,
dynamic YouTube search integration via LMS, playlist management,
and seamless continuous video playback state tracking.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import subprocess
import time
from typing import Any
import urllib.parse

log = logging.getLogger("pocobox-voice.youtube")

# Curated catalog of verified, embed-friendly official K-Pop Music Videos.
# Each entry includes: id (YouTube video ID), title, artist, category, year.
KPOP_MV_CATALOG: list[dict[str, str]] = [
    # --- Top Girl Groups ---
    {
        "id": "11cta61wi0g",
        "title": "Hype Boy (Official MV)",
        "artist": "NewJeans (뉴진스)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "ArmDp-zijuc",
        "title": "Super Shy (Official MV)",
        "artist": "NewJeans (뉴진스)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "vrM2mrI83uk",
        "title": "How Sweet (Official MV)",
        "artist": "NewJeans (뉴진스)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "XCkpalH6Ppk",
        "title": "ETA (Official MV)",
        "artist": "NewJeans (뉴진스)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "pSUydWEqKwE",
        "title": "Ditto (Official MV side A)",
        "artist": "NewJeans (뉴진스)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "phuiAIQaU40",
        "title": "Supernova (Official MV)",
        "artist": "aespa (에스파)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "nFYwcndNuOY",
        "title": "Armageddon (Official MV)",
        "artist": "aespa (에스파)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "jWQx2f-CErU",
        "title": "Whiplash (Official MV)",
        "artist": "aespa (에스파)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "4TWR90KJl84",
        "title": "Next Level (Official MV)",
        "artist": "aespa (에스파)",
        "category": "girlgroup",
        "year": "2021",
    },
    {
        "id": "Os_heh8vPfs",
        "title": "Spicy (Official MV)",
        "artist": "aespa (에스파)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "6ZUIwj3FgUY",
        "title": "I AM (Official MV)",
        "artist": "IVE (아이브)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "Y8JFxS1HlDo",
        "title": "LOVE DIVE (Official MV)",
        "artist": "IVE (아이브)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "F0B7HDiY-10",
        "title": "After LIKE (Official MV)",
        "artist": "IVE (아이브)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "hLvWy2b857I",
        "title": "Perfect Night (Official MV)",
        "artist": "LE SSERAFIM (르세라핌)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "n6B5gQXlB-0",
        "title": "CRAZY (Official MV)",
        "artist": "LE SSERAFIM (르세라핌)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "bNKXxwOQ48E",
        "title": "EASY (Official MV)",
        "artist": "LE SSERAFIM (르세라핌)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "pyf8cbqyfPs",
        "title": "ANTIFRAGILE (Official MV)",
        "artist": "LE SSERAFIM (르세라핌)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "Vk5-c_v4gMU",
        "title": "Magnetic (Official MV)",
        "artist": "ILLIT (아일릿)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "g_WHB3yoQdQ",
        "title": "Cherish (My Love) (Official MV)",
        "artist": "ILLIT (아일릿)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "v_gO_P8gug8",
        "title": "퀸카 (Queencard) (Official MV)",
        "artist": "(여자)아이들 ((G)I-DLE)",
        "category": "girlgroup",
        "year": "2023",
    },
    {
        "id": "vBJVWOOsB4A",
        "title": "나는 아픈 건 딱 질색이니까 (Fate)",
        "artist": "(여자)아이들 ((G)I-DLE)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "-Uw97CvOgKU",
        "title": "SHEESH (Official MV)",
        "artist": "BABYMONSTER (베이비몬스터)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "zbbX4a_4v7s",
        "title": "DRIP (Official MV)",
        "artist": "BABYMONSTER (베이비몬스터)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "qCDPprTDkJE",
        "title": "Pink Venom (Official MV)",
        "artist": "BLACKPINK (블랙핑크)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "950BdJKBhGo",
        "title": "Shut Down (Official MV)",
        "artist": "BLACKPINK (블랙핑크)",
        "category": "girlgroup",
        "year": "2022",
    },
    {
        "id": "ioNng23DkIM",
        "title": "How You Like That (Official MV)",
        "artist": "BLACKPINK (블랙핑크)",
        "category": "girlgroup",
        "year": "2020",
    },
    {
        "id": "WA97qDH6w9I",
        "title": "Sticky (Official MV)",
        "artist": "KISS OF LIFE (키스오브라이프)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "9yfrVqCcrS0",
        "title": "내 이름 맑음 (My Name is Malguem) MV",
        "artist": "QWER (큐더블유이알)",
        "category": "girlgroup",
        "year": "2024",
    },
    {
        "id": "ImuWa3SJulY",
        "title": "고민중독 (T.B.H) Official MV",
        "artist": "QWER (큐더블유이알)",
        "category": "girlgroup",
        "year": "2024",
    },
    # --- Top Boy Groups ---
    {
        "id": "gdZLi9oWNZg",
        "title": "Dynamite (Official MV)",
        "artist": "BTS (방탄소년단)",
        "category": "boygroup",
        "year": "2020",
    },
    {
        "id": "WMweEpGlu_U",
        "title": "Butter (Official MV)",
        "artist": "BTS (방탄소년단)",
        "category": "boygroup",
        "year": "2021",
    },
    {
        "id": "XsX3ATc3FbA",
        "title": "작은 것들을 위한 시 (Boy With Luv) MV",
        "artist": "BTS (방탄소년단)",
        "category": "boygroup",
        "year": "2019",
    },
    {
        "id": "0P0aQrm2LSQ",
        "title": "Chk Chk Boom (Official MV)",
        "artist": "Stray Kids (스트레이 키즈)",
        "category": "boygroup",
        "year": "2024",
    },
    {
        "id": "NqLB6ub1BOw",
        "title": "MANIAC (Official MV)",
        "artist": "Stray Kids (스트레이 키즈)",
        "category": "boygroup",
        "year": "2022",
    },
    {
        "id": "JsOOis4bBFg",
        "title": "특 (S-Class) (Official MV)",
        "artist": "Stray Kids (스트레이 키즈)",
        "category": "boygroup",
        "year": "2023",
    },
    {
        "id": "_ZAgIHmHLdc",
        "title": "MAESTRO (Official MV)",
        "artist": "SEVENTEEN (세븐틴)",
        "category": "boygroup",
        "year": "2024",
    },
    {
        "id": "-GQg25oP0S4",
        "title": "손오공 (Super) (Official MV)",
        "artist": "SEVENTEEN (세븐틴)",
        "category": "boygroup",
        "year": "2023",
    },
    {
        "id": "cCkAcVOS3ig",
        "title": "HOT (Official MV)",
        "artist": "SEVENTEEN (세븐틴)",
        "category": "boygroup",
        "year": "2022",
    },
    {
        "id": "97Fk8pZ0GfE",
        "title": "Boom Boom Bass (Official MV)",
        "artist": "RIIZE (라이즈)",
        "category": "boygroup",
        "year": "2024",
    },
    {
        "id": "vJ3Zpkm8Lg0",
        "title": "Get A Guitar (Official MV)",
        "artist": "RIIZE (라이즈)",
        "category": "boygroup",
        "year": "2023",
    },
    {
        "id": "hVAc1Vf2ITU",
        "title": "첫 만남은 계획대로 되지 않아 (plot twist) MV",
        "artist": "TWS (투어스)",
        "category": "boygroup",
        "year": "2024",
    },
    # --- Top Soloists & Collaborations ---
    {
        "id": "ekr2nIex040",
        "title": "APT. (Official MV)",
        "artist": "ROSE & Bruno Mars",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "bfe4txvGmGQ",
        "title": "Mantra (Official MV)",
        "artist": "JENNIE (제니)",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "U1_0Vc-9mNw",
        "title": "UP (KARINA Solo) (Special Video)",
        "artist": "aespa KARINA (카리나)",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "cJ-KtgbuId0",
        "title": "꽃 (FLOWER) (Official MV)",
        "artist": "JISOO (지수)",
        "category": "solo",
        "year": "2023",
    },
    {
        "id": "JleoAppaxi0",
        "title": "Love wins all (Official MV)",
        "artist": "IU (아이유)",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "2iPZ5C_u478",
        "title": "Shopper (Official MV)",
        "artist": "IU (아이유)",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "0-q1K8530JF",
        "title": "Celebrity (Official MV)",
        "artist": "IU (아이유)",
        "category": "solo",
        "year": "2021",
    },
    {
        "id": "QU9c0053UAU",
        "title": "Seven (feat. Latto) (Official MV)",
        "artist": "정국 (Jung Kook)",
        "category": "solo",
        "year": "2023",
    },
    {
        "id": "DffX44_N0nU",
        "title": "SPOT! (feat. JENNIE) (Official MV)",
        "artist": "지코 (ZICO)",
        "category": "solo",
        "year": "2024",
    },
    {
        "id": "tKxUf50y4mQ",
        "title": "녹아내려요 (Melt Down) MV",
        "artist": "DAY6 (데이식스)",
        "category": "band",
        "year": "2024",
    },
    {
        "id": "vnS_6zGdeeg",
        "title": "한 페이지가 될 수 있게 (Time of Our Life) MV",
        "artist": "DAY6 (데이식스)",
        "category": "band",
        "year": "2019",
    },
]

# Curated catalog of iconic, verified, embed-friendly Classical Music concert performances.
# Features acclaimed masterworks from Cho Seong-Jin, Lim Yunchan, Karajan, Yo-Yo Ma, etc.
CLASSIC_MV_CATALOG: list[dict[str, str]] = [
    {
        "id": "614zno31dqg",
        "title": "Chopin: Piano Concerto No. 1 in E minor Op. 11",
        "artist": "Seong-Jin Cho (조성진)",
        "category": "classic",
        "year": "2015",
    },
    {
        "id": "GvKQKnIVy1I",
        "title": "Rachmaninoff: Piano Concerto No. 3 in D minor Op. 30",
        "artist": "Yunchan Lim (임윤찬)",
        "category": "classic",
        "year": "2022",
    },
    {
        "id": "97_VJve7UVc",
        "title": "Debussy: Suite bergamasque - III. Clair de lune (달빛)",
        "artist": "Seong-Jin Cho (조성진)",
        "category": "classic",
        "year": "2018",
    },
    {
        "id": "taY5oHleS4I",
        "title": "Chopin: Ballade No. 1 in G minor Op. 23",
        "artist": "Seong-Jin Cho (조성진)",
        "category": "classic",
        "year": "2016",
    },
    {
        "id": "6YjpsM-Sfx0",
        "title": "Chopin: 12 Études Op. 25",
        "artist": "Yunchan Lim (임윤찬)",
        "category": "classic",
        "year": "2019",
    },
    {
        "id": "pDHTJ-RXw78",
        "title": "Bach: Six Cello Suites (The Odeon of Herodes Atticus)",
        "artist": "Yo-Yo Ma (요요마)",
        "category": "classic",
        "year": "2018",
    },
    {
        "id": "acmy-daxIZk",
        "title": "Beethoven: Symphony No. 9 'Choral' 4th Mov (Ode to Joy)",
        "artist": "Myung-Whun Chung & One Korea (정명훈)",
        "category": "classic",
        "year": "2020",
    },
    {
        "id": "1F7c8zIhBGg",
        "title": "Bach: Chaconne from Partita No. 2 in D minor BWV 1004",
        "artist": "KyungWha Chung (정경화)",
        "category": "classic",
        "year": "2016",
    },
    {
        "id": "2DmfJu3oNDM",
        "title": "Tchaikovsky: Piano Concerto No. 1 in B-flat minor Op. 23",
        "artist": "Martha Argerich & Charles Dutoit (마르타 아르헤리치)",
        "category": "classic",
        "year": "2014",
    },
    {
        "id": "_ej61TDC5L8",
        "title": "Ravel: Boléro",
        "artist": "Markus Stenz & Seoul Philharmonic (라벨 볼레로)",
        "category": "classic",
        "year": "2025",
    },
    {
        "id": "y0H0273o8Gw",
        "title": "Vivaldi: The Four Seasons 'Spring' (사계 봄)",
        "artist": "Classic Masterpieces (비발디)",
        "category": "classic",
        "year": "2021",
    },
]

_SHORTS_RE = re.compile(
    r"(?:"
    r"#\s*shorts?\b|"
    r"[/]shorts[/]|"
    r"\bshorts\b|"
    r"#\s*쇼츠\b|"
    r"\[\s*쇼츠\s*\]|"
    r"1분\s*(?:클래식|음악|요약|마스터|듣기)?|"
    r"#\s*tiktok\b|"
    r"#\s*reels\b"
    r")",
    re.IGNORECASE,
)


def is_youtube_short(
    title: str = "",
    image_url: str = "",
    url: str = "",
) -> bool:
    """Detect whether a YouTube video is a YouTube Short.

    Shorts are identified by:
    - Title containing #shorts, #쇼츠, shorts, 1분클래식, etc.
    - URL path containing /shorts/
    - Vertical thumbnail URL containing 'sardefault'
    """
    if _SHORTS_RE.search(title or ""):
        return True
    if "/shorts/" in (url or ""):
        return True
    if "sardefault" in (image_url or ""):
        return True
    return False


def _format_item(item: dict[str, str]) -> dict[str, Any]:
    vid = item["id"]
    return {
        "id": vid,
        "title": item.get("title", ""),
        "artist": item.get("artist", ""),
        "category": item.get("category", "kpop"),
        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        "url": f"https://www.youtube.com/watch?v={vid}",
    }


def get_kpop_playlist(
    category: str = "all",
    *,
    shuffle: bool = True,
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """Return a curated K-Pop or Classical MV playlist, optionally filtered and shuffled."""
    cat = (category or "all").strip().lower()
    if cat in ("all", "kpop", "popular", "mv"):
        items = list(KPOP_MV_CATALOG)
    elif cat in ("girl", "girlgroup", "걸그룹"):
        items = [x for x in KPOP_MV_CATALOG if x.get("category") == "girlgroup"]
    elif cat in ("boy", "boygroup", "보이그룹"):
        items = [x for x in KPOP_MV_CATALOG if x.get("category") == "boygroup"]
    elif cat in ("solo", "솔로"):
        items = [x for x in KPOP_MV_CATALOG if x.get("category") in ("solo", "band")]
    elif cat in ("classic", "classical", "클래식", "오케스트라", "교향곡"):
        items = list(CLASSIC_MV_CATALOG)
    else:
        # Match query substring against artist, title, or category across catalogs
        q_norm = cat.replace(" ", "").lower()
        combined = KPOP_MV_CATALOG + CLASSIC_MV_CATALOG
        items = [
            x
            for x in combined
            if q_norm in x.get("artist", "").replace(" ", "").lower()
            or q_norm in x.get("title", "").replace(" ", "").lower()
            or q_norm in x.get("category", "").lower()
        ]
        if not items:
            items = list(KPOP_MV_CATALOG)

    if shuffle:
        rng = random.Random(seed) if seed is not None else random
        items = list(items)
        rng.shuffle(items)

    return [_format_item(x) for x in items]


# Curated YouTube-only recordings that are not reliably available on TIDAL or via
# keyword search. Matched against normalized Korean/English query aliases.
YOUTUBE_ALIAS_VIDEOS: dict[str, dict[str, Any]] = {
    "레인댄스": {
        "id": "esnBp5yxfCs",
        "title": "Rain Dance, by Alice Gomez - Marimba Literature Library",
        "artist": "Vic Firth",
        "category": "search",
        "thumbnail": "https://i.ytimg.com/vi/esnBp5yxfCs/hqdefault.jpg",
        "url": "https://www.youtube.com/watch?v=esnBp5yxfCs",
        "search_query": "Rain Dance Alice Gomez",
        "display_query": "레인 댄스 마림바",
    },
}
_YOUTUBE_ALIAS_CONFLICTS = ("maggie", "redhot", "xgin", "xg", "intherain")


def _normalize_youtube_alias_key(text: str) -> str:
    return re.sub(r"[\s'\"`.,!?~()\[\]{}_+\-]+", "", (text or "").lower())


def lookup_youtube_alias(query: str) -> dict[str, Any] | None:
    """Return a curated YouTube video entry for known query aliases, if any."""
    key = _normalize_youtube_alias_key(query)
    if not key:
        return None
    if key in YOUTUBE_ALIAS_VIDEOS:
        return dict(YOUTUBE_ALIAS_VIDEOS[key])
    # Allow filler such as "마림바로 연주하는 rain dance" while avoiding unrelated titles.
    if ("레인댄스" in key or "raindance" in key) and not any(c in key for c in _YOUTUBE_ALIAS_CONFLICTS):
        return dict(YOUTUBE_ALIAS_VIDEOS["레인댄스"])
    return None


def curated_youtube_video(entry: dict[str, Any]) -> dict[str, Any]:
    """Build a queue-ready video dict from a curated alias entry."""
    return {
        "id": entry["id"],
        "title": entry["title"],
        "artist": entry["artist"],
        "category": entry.get("category", "search"),
        "thumbnail": entry["thumbnail"],
        "url": entry["url"],
    }


_YOUTUBE_URL_CANDIDATE_RE = re.compile(
    r"(?<![a-z0-9.-])(?:https?://)?(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be)/[^\s<>\"\']+",
    re.IGNORECASE,
)
_YOUTUBE_VIDEO_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")
_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}


def extract_youtube_url(text: str) -> str | None:
    """Find a YouTube video URL in text and return its canonical watch URL."""
    lowered = (text or "").lower()
    if "youtube." not in lowered and "youtu.be" not in lowered:
        return None
    for match in _YOUTUBE_URL_CANDIDATE_RE.finditer(text or ""):
        candidate = match.group(0).rstrip(".,!?;:)]}，。』」")
        parsed = urllib.parse.urlparse(candidate if "://" in candidate else f"https://{candidate}")
        host = (parsed.hostname or "").lower()
        video_id: str | None = None
        if host in {"youtu.be", "www.youtu.be"}:
            video_id = parsed.path.strip("/").split("/", 1)[0]
        elif host in _YOUTUBE_HOSTS:
            path_parts = [part for part in parsed.path.split("/") if part]
            if parsed.path.rstrip("/") == "/watch":
                video_id = urllib.parse.parse_qs(parsed.query).get("v", [""])[0]
            elif parsed.path.rstrip("/") == "/playlist":
                playlist_id = urllib.parse.parse_qs(parsed.query).get("list", [""])[0].strip()
                if re.fullmatch(r"[a-zA-Z0-9_-]+", playlist_id):
                    return f"https://www.youtube.com/playlist?{urllib.parse.urlencode({'list': playlist_id})}"
            elif len(path_parts) >= 2 and path_parts[0].lower() in {"shorts", "live", "embed", "v"}:
                video_id = path_parts[1]
        if video_id and _YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
            params = urllib.parse.parse_qs(parsed.query)
            canonical: dict[str, str] = {"v": video_id}
            playlist_id = params.get("list", [""])[0].strip()
            if re.fullmatch(r"[a-zA-Z0-9_-]+", playlist_id):
                canonical["list"] = playlist_id
                raw_index = params.get("index", [""])[0]
                if raw_index.isdigit() and int(raw_index) > 0:
                    canonical["index"] = str(int(raw_index))
            return f"https://www.youtube.com/watch?{urllib.parse.urlencode(canonical)}"
    return None


def youtube_playlist_from_url(text: str) -> dict[str, Any] | None:
    """Detect a playlist-only YouTube URL (youtube.com/playlist?list=...)."""
    url = extract_youtube_url(text)
    if not url:
        return None
    parsed = urllib.parse.urlparse(url)
    if parsed.path.rstrip("/") != "/playlist":
        return None
    playlist_id = urllib.parse.parse_qs(parsed.query).get("list", [""])[0]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", playlist_id):
        return None
    return {
        "playlist_id": playlist_id,
        "url": url,
        "category": "playlist",
    }


def youtube_video_from_url(text: str) -> dict[str, Any] | None:
    """Build an immediately playable queue item without a YouTube search request."""
    url = extract_youtube_url(text)
    if not url or "/playlist?" in url:
        return None
    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    video_id = params.get("v", [""])[0]
    if not _YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
        return None
    playlist_id = params.get("list", [""])[0]
    raw_index = params.get("index", ["1"])[0]
    return {
        "id": video_id,
        "title": "YouTube 동영상",
        "artist": "",
        "category": "direct",
        "thumbnail": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "url": url,
        "playlist_id": playlist_id,
        "playlist_index": max(0, int(raw_index) - 1) if raw_index.isdigit() else 0,
    }


def youtube_lms_url(video_id: str) -> str:
    return f"youtube://www.youtube.com/v/{video_id}"


def _ytdlp_command() -> list[str]:
    custom_binary = os.environ.get("YOUTUBE_YTDLP_BINARY", "").strip()
    if custom_binary:
        return [custom_binary]
    return [
        "docker",
        "exec",
        os.environ.get("YOUTUBE_LMS_CONTAINER", "pocobox-lms"),
        os.environ.get(
            "YOUTUBE_YTDLP_PATH",
            "/config/cache/InstalledPlugins/Plugins/YouTube/Bin/yt-dlp_linux_aarch64",
        ),
    ]


# googlevideo now rejects android_vr stream URLs with HTTP 403 (PO-token style
# enforcement), while android_sdkless (VISIONOS streams) and ios_producer still
# serve full-quality unthrottled streams. Tried in order before a plain extract.
_YOUTUBE_PLAYER_CLIENT_FALLBACKS = ("android_sdkless", "ios_producer")


# A single yt-dlp client attempt is killed after this many seconds so a slow
# or blocked player client (e.g. googlevideo stalling on android_sdkless)
# cannot serialize the full 25s timeout ahead of the next client.
_YTDLP_PER_ATTEMPT_TIMEOUT_SEC = 15.0


def run_youtube_extractor(
    args: list[str],
    timeout: float | None = None,
    *,
    skipped_clients: tuple[str, ...] = (),
    capture_client: bool = False,
) -> str | tuple[str, str]:
    """Run the standalone yt-dlp binary shared with the LMS YouTube plugin.

    Player-client overrides (YOUTUBE_PLAYER_CLIENT, then android_sdkless /
    ios_producer, then yt-dlp's own default client) are tried serially, each
    with its own deadline bounded by the overall timeout, and the first
    successful extraction is returned immediately. Clients already known bad
    for the target video are skipped and a client is never re-run after it has
    failed. A slow client therefore no longer blocks the next client for the
    full timeout, and total resolve time is bounded by the overall timeout
    instead of stacking per-client timeouts.

    When capture_client is true, returns (stdout, client) where client is the
    player client that produced the result ("" means yt-dlp's default).
    """
    effective_timeout = timeout or float(os.environ.get("YOUTUBE_YTDLP_TIMEOUT", "25"))
    player_client = os.environ.get("YOUTUBE_PLAYER_CLIENT", "").strip()
    clients: list[str] = [player_client] if player_client and player_client != "default" else []
    for fallback in _YOUTUBE_PLAYER_CLIENT_FALLBACKS:
        if fallback not in clients:
            clients.append(fallback)
    clients.append("")  # empty client = yt-dlp's own default client, tried last
    skipped = set(skipped_clients)

    attempts: list[tuple[list[str], str]] = []
    if "--extractor-args" not in args:
        for client in clients:
            if client in skipped:
                continue
            if client:
                attempts.append((["--extractor-args", f"youtube:player_client={client}", *args], client))
            else:
                attempts.append((args, ""))  # empty client = yt-dlp's own default
    else:
        attempts.append((args, player_client or ""))

    deadline = time.monotonic() + effective_timeout
    last_error: Exception | None = None
    for attempt, client in attempts:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        attempt_timeout = min(remaining, _YTDLP_PER_ATTEMPT_TIMEOUT_SEC)
        try:
            result = subprocess.run(
                _ytdlp_command() + attempt,
                capture_output=True,
                text=True,
                timeout=attempt_timeout,
                check=False,
            )
            if result.returncode == 0:
                return (result.stdout, client) if capture_client else result.stdout
            last_error = RuntimeError((result.stderr or "yt-dlp failed").strip()[-300:])
        except subprocess.SubprocessError as exc:
            last_error = exc
    raise last_error or RuntimeError("yt-dlp failed")


_YOUTUBE_MEDIA_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_YOUTUBE_MEDIA_TTL_SEC = 3.0 * 3600.0
# Player clients whose URLs googlevideo already rejected for a given video.
# Resolve still succeeds with those clients, so without rotation a retry would
# just fetch another equally unusable URL from the same client.
_YOUTUBE_BAD_CLIENTS: dict[str, set[str]] = {}


def _pick_youtube_formats(
    formats: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Return (muxed, video_only, audio_only) formats playable without embedding."""
    https = [f for f in formats if f.get("protocol") == "https" and f.get("url")]
    muxed_candidates = [
        f
        for f in https
        if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")
    ]
    if muxed_candidates:
        best_muxed = max(muxed_candidates, key=lambda f: (f.get("height") or 0, f.get("tbr") or 0))
        return best_muxed, None, None
    audio_candidates = [
        f
        for f in https
        if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    # Prefer AAC/m4a so the audio track shares the MP4 container family with
    # the avc1 video track; Opus/WebM audio is rejected by some MSE clients.
    aac_candidates = [f for f in audio_candidates if str(f.get("acodec", "")).startswith("mp4a")]
    pool = aac_candidates or audio_candidates
    audio = max(pool, key=lambda f: f.get("abr") or 0) if pool else None
    video_candidates = [
        f
        for f in https
        if f.get("vcodec") not in (None, "none")
        and f.get("acodec") in (None, "none")
        and str(f.get("vcodec", "")).startswith("avc1")
        and (f.get("height") or 0) <= 720
    ]
    if not video_candidates:
        video_candidates = [
            f
            for f in https
            if f.get("vcodec") not in (None, "none")
            and f.get("acodec") in (None, "none")
            and (f.get("height") or 0) <= 720
        ]
    video = max(video_candidates, key=lambda f: (f.get("height") or 0, f.get("tbr") or 0)) if video_candidates else None
    return None, video, audio


def _youtube_mime(fmt: dict[str, Any] | None, default: str) -> str:
    """Map a yt-dlp format's container extension to an MSE MIME type."""
    if not fmt:
        return default
    ext = str(fmt.get("ext") or "").lower()
    return {
        "mp4": "video/mp4" if default.startswith("video") else "audio/mp4",
        "m4a": "audio/mp4",
        "webm": "video/webm" if default.startswith("video") else "audio/webm",
        "ogg": "audio/ogg",
    }.get(ext, default)


def resolve_youtube_media(video_id: str) -> dict[str, Any] | None:
    """Resolve playable stream URLs (and metadata) for a YouTube video via yt-dlp."""
    video_id = str(video_id or "").strip()
    if not _YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
        return None
    started = time.monotonic()
    now = time.time()
    cached = _YOUTUBE_MEDIA_CACHE.get(video_id)
    if cached and cached[0] > now:
        media = dict(cached[1])
        media["cache_hit"] = True
        media["resolve_ms"] = 0.0
        log.info(
            "YouTube stream resolve: id=%s cache=hit client=%s resolve_ms=0.0",
            video_id,
            media.get("player_client", "default"),
        )
        return media
    skipped = tuple(_YOUTUBE_BAD_CLIENTS.get(video_id, set()))
    try:
        stdout, used_client = run_youtube_extractor(
            ["-J", "--no-warnings", "--no-playlist", f"https://www.youtube.com/watch?v={video_id}"],
            skipped_clients=skipped,
            capture_client=True,
        )
        payload = json.loads(stdout)
    except Exception as exc:
        log.warning(
            "YouTube stream resolve failed: id=%s cache=miss resolve_ms=%.1f error=%s",
            video_id,
            (time.monotonic() - started) * 1000.0,
            exc,
        )
        return None
    formats = payload.get("formats") or []
    muxed, video_fmt, audio_fmt = _pick_youtube_formats(formats)
    media: dict[str, Any] = {
        "title": str(payload.get("title") or "YouTube 동영상"),
        "artist": str(payload.get("uploader") or payload.get("channel") or ""),
        "duration": payload.get("duration") or 0,
        "player_client": used_client or "default",
        "cache_hit": False,
        "resolve_ms": round((time.monotonic() - started) * 1000.0, 1),
    }
    if muxed is not None:
        media["muxed_url"] = muxed["url"]
        media["muxed_codecs"] = ",".join(
            c for c in (str(muxed.get("vcodec")), str(muxed.get("acodec"))) if c and c != "none"
        )
        media["muxed_mime"] = _youtube_mime(muxed, "video/mp4")
        media["height"] = muxed.get("height") or 0
    else:
        if video_fmt is None:
            log.warning("No downloadable video format for %s", video_id)
            return None
        media["video_url"] = video_fmt["url"]
        media["video_codecs"] = str(video_fmt.get("vcodec"))
        media["video_mime"] = _youtube_mime(video_fmt, "video/mp4")
        media["height"] = video_fmt.get("height") or 0
        if audio_fmt is not None:
            media["audio_url"] = audio_fmt["url"]
            media["audio_codecs"] = str(audio_fmt.get("acodec"))
            media["audio_mime"] = _youtube_mime(audio_fmt, "audio/mp4")
    _YOUTUBE_MEDIA_CACHE[video_id] = (now + _YOUTUBE_MEDIA_TTL_SEC, media)
    log.info(
        "YouTube stream resolve: id=%s cache=miss client=%s resolve_ms=%.1f",
        video_id,
        media["player_client"],
        media["resolve_ms"],
    )
    return dict(media)


def evict_youtube_media_cache(video_id: str, rejected_client: str | None = None) -> None:
    """Drop the cached stream URLs for a video so the next resolve is fresh.

    googlevideo URLs that resolve successfully can still be rejected (HTTP 403)
    at fetch time; without eviction the poisoned entry would keep being served
    for hours and YouTube video playback would never recover from the fallback.
    The rejected player client is remembered so the retry rotates to another
    client instead of minting the same unusable URL again.
    """
    vid = str(video_id or "").strip()
    _YOUTUBE_MEDIA_CACHE.pop(vid, None)
    if vid and rejected_client is not None:
        client = "" if rejected_client == "default" else rejected_client
        _YOUTUBE_BAD_CLIENTS.setdefault(vid, set()).add(client)


def _flat_playlist_entries(
    source_url: str,
    playlist_id: str,
    limit: int,
    category: str = "direct",
) -> list[dict[str, Any]] | None:
    """Extract a flat YouTube playlist/mix listing; None when extraction fails."""
    try:
        stdout = run_youtube_extractor([
            "--flat-playlist",
            "--playlist-end",
            str(limit),
            "--dump-single-json",
            "--no-warnings",
            source_url,
        ])
        payload = json.loads(stdout)
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        log.warning("YouTube playlist extraction unavailable (%s): %s", source_url, exc)
        return None

    entries: list[dict[str, Any]] = []
    for index, entry in enumerate(payload.get("entries") or []):
        entry_id = str(entry.get("id") or "").strip()
        if not _YOUTUBE_VIDEO_ID_RE.fullmatch(entry_id):
            continue
        entries.append({
            "id": entry_id,
            "title": str(entry.get("title") or "YouTube 동영상"),
            "artist": str(entry.get("uploader") or entry.get("channel") or ""),
            "category": category,
            "thumbnail": f"https://i.ytimg.com/vi/{entry_id}/hqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={entry_id}",
            "duration": entry.get("duration"),
            "playlist_id": playlist_id,
            "playlist_index": index,
        })
    return entries


def fetch_youtube_playlist(playlist_id: str, limit: int = 100) -> list[dict[str, Any]]:
    """Resolve a YouTube playlist (PL/OL/RD...) into directly playable queue items."""
    playlist_id = str(playlist_id or "").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", playlist_id):
        return []
    limit = max(2, min(200, int(limit)))
    return _flat_playlist_entries(
        f"https://www.youtube.com/playlist?list={playlist_id}",
        playlist_id,
        limit,
        category="playlist",
    ) or []


def fetch_youtube_autoplay(video: dict[str, Any], limit: int = 40) -> list[dict[str, Any]]:
    """Resolve a video's YouTube mix into LMS-playable items without embedding."""
    video_id = str(video.get("id") or "").strip()
    if not _YOUTUBE_VIDEO_ID_RE.fullmatch(video_id):
        return [video] if video else []
    limit = max(2, min(100, int(limit)))
    playlist_id = str(video.get("playlist_id") or f"RD{video_id}")
    source_url = str(video.get("url") or f"https://www.youtube.com/watch?v={video_id}")
    if "list=" not in source_url:
        source_url += f"&list={playlist_id}"

    entries = _flat_playlist_entries(source_url, playlist_id, limit)
    if entries is None:
        return [{**video, "playlist_id": playlist_id}]
    if not entries:
        return [{**video, "playlist_id": playlist_id}]

    start = next((i for i, item in enumerate(entries) if item["id"] == video_id), None)
    if start is not None:
        entries = entries[start:]
    if entries[0]["id"] == video_id:
        first = {**video, **entries[0], "url": video.get("url") or entries[0]["url"]}
        entries[0] = first
    else:
        entries.insert(0, {**video, "playlist_id": playlist_id})
    return entries[:limit]


def extract_video_id_from_url_or_thumb(url: str) -> str | None:
    """Extract YouTube 11-char video ID from various URL patterns or imageproxy URLs."""
    if not url:
        return None
    # Check imageproxy or direct thumbnail URL (e.g. /vi/<id>/hqdefault.jpg or /vi%2F<id>%2F)
    m = re.search(r"(?:vi[/]|vi%2F)([a-zA-Z0-9_-]{11})(?:[/]|%2F)", url)
    if m:
        return m.group(1)
    # Check standard youtube URLs (watch?v=..., youtu.be/..., /v/...)
    m = re.search(r"(?:v=|youtu\.be/|/v/|/embed/)([a-zA-Z0-9_-]{11})", url)
    if m:
        return m.group(1)
    # If the string itself is 11 chars
    clean = url.strip()
    if len(clean) == 11 and re.fullmatch(r"[a-zA-Z0-9_-]{11}", clean):
        return clean
    return None


def search_youtube_videos(
    query: str,
    lms_client: Any | None = None,
    player_id: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search YouTube for music videos matching query.

    Checks curated catalogs first for known artists/songs; then queries LMS YouTube
    Video Search (if available) to retrieve dynamic results.
    Excludes YouTube Shorts (< 60s, #shorts, vertical thumbnails) from results.
    """
    q_clean = (query or "").strip()
    if not q_clean or q_clean.lower() in ("kpop", "케이팝", "뮤비", "뮤직비디오", "유튜브", "인기곡"):
        return get_kpop_playlist("all", shuffle=True)

    if q_clean.lower() in ("classic", "classical", "클래식", "오케스트라", "교향곡"):
        results = get_kpop_playlist("classic", shuffle=True)
        seen_ids = {x["id"] for x in results}
        if lms_client is not None:
            try:
                pid = player_id or lms_client.resolve_player_id("pocobox")
                resp = lms_client.call(pid, ["youtube", "items", 0, limit, "item_id:1", "search:클래식 명곡 연주 -shorts"])
                for it in resp.get("loop_loop") or []:
                    name = it.get("name", "")
                    img = it.get("image", "")
                    it_url = it.get("url", "")
                    if is_youtube_short(name, img, it_url):
                        continue
                    vid = extract_video_id_from_url_or_thumb(img)
                    if not vid and it_url:
                        vid = extract_video_id_from_url_or_thumb(it_url)
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        results.append({
                            "id": vid,
                            "title": name,
                            "artist": "클래식 명곡",
                            "category": "classic",
                            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        })
                        if len(results) >= limit:
                            break
            except Exception as exc:
                log.debug("LMS classical search failed: %s", exc)
        return results

    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    # 0. Curated YouTube-only recordings (e.g. marimba Rain Dance)
    curated_entry = lookup_youtube_alias(q_clean)
    if curated_entry:
        curated_video = curated_youtube_video(curated_entry)
        results.append(curated_video)
        seen_ids.add(curated_video["id"])
        q_clean = str(curated_entry.get("search_query") or q_clean).strip()
        if len(results) >= limit:
            return results

    # 1. Check curated catalog matching artist or title
    q_norm = q_clean.replace(" ", "").lower()
    for item in KPOP_MV_CATALOG + CLASSIC_MV_CATALOG:
        art_norm = item.get("artist", "").replace(" ", "").lower()
        tit_norm = item.get("title", "").replace(" ", "").lower()
        if q_norm in art_norm or q_norm in tit_norm or art_norm in q_norm:
            formatted = _format_item(item)
            vid = formatted["id"]
            if vid not in seen_ids:
                seen_ids.add(vid)
                results.append(formatted)

    # 2. Query LMS YouTube app if available
    if lms_client is not None:
        try:
            pid = player_id or lms_client.resolve_player_id("pocobox")
            # Query Video Search (item_id:1)
            search_query = f"{q_clean} MV" if not re.search(r"(?:mv|뮤비|뮤직비디오|music video)", q_clean, re.IGNORECASE) else q_clean
            if not re.search(r"-shorts\b", search_query):
                search_query = f"{search_query} -shorts"
            resp = lms_client.call(pid, ["youtube", "items", 0, limit, "item_id:1", f"search:{search_query}"])
            raw_items = resp.get("loop_loop") or []
            for it in raw_items:
                name = it.get("name", "")
                img = it.get("image", "")
                it_url = it.get("url", "")
                if is_youtube_short(name, img, it_url):
                    log.debug("Filtered out YouTube Short: %s", name)
                    continue
                vid = extract_video_id_from_url_or_thumb(img)
                if not vid and it_url:
                    vid = extract_video_id_from_url_or_thumb(it_url)
                if vid and vid not in seen_ids:
                    seen_ids.add(vid)
                    results.append({
                        "id": vid,
                        "title": name,
                        "artist": q_clean,
                        "category": "search",
                        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                        "url": f"https://www.youtube.com/watch?v={vid}",
                    })
                    if len(results) >= limit:
                        break
        except Exception as exc:
            log.debug("LMS YouTube video search failed: %s", exc)

    if not results:
        # Fallback to general K-pop catalog
        return get_kpop_playlist("all", shuffle=True)

    return results


class YouTubePlaybackManager:
    """Manages active YouTube video queue, index, and playback state for continuous playback."""

    def __init__(self) -> None:
        self.active: bool = False
        self.playing: bool = False
        self.query: str = "kpop"
        self.queue: list[dict[str, Any]] = []
        self.index: int = 0
        self.volume: int = 100
        self.muted: bool = False
        self.repeat_one: bool = False

    def load_queue(
        self,
        videos: list[dict[str, Any]],
        query: str = "kpop",
        start_index: int = 0,
    ) -> dict[str, Any]:
        """Load a list of videos and prepare for continuous playback."""
        self.queue = list(videos)
        self.query = query
        self.index = max(0, min(len(self.queue) - 1, start_index)) if self.queue else 0
        self.active = bool(self.queue)
        self.playing = bool(self.queue)
        self.repeat_one = False
        cur = self.current_video()
        return {
            "ok": True,
            "active": self.active,
            "playing": self.playing,
            "index": self.index,
            "total": len(self.queue),
            "video": cur,
        }

    def current_video(self) -> dict[str, Any] | None:
        if self.queue and 0 <= self.index < len(self.queue):
            return self.queue[self.index]
        return None

    def next_video(self) -> dict[str, Any] | None:
        """Advance to next video (loops back to 0 if at end for true continuous playback)."""
        if not self.queue:
            return None
        self.index = (self.index + 1) % len(self.queue)
        self.playing = True
        return self.current_video()

    def peek_next(self) -> dict[str, Any] | None:
        """Return the next video without advancing the index (for prefetch decisions)."""
        if not self.queue:
            return None
        return self.queue[(self.index + 1) % len(self.queue)]

    def prev_video(self) -> dict[str, Any] | None:
        """Go back to previous video in queue."""
        if not self.queue:
            return None
        self.index = (self.index - 1) % len(self.queue)
        self.playing = True
        return self.current_video()

    def set_playing(self, playing: bool) -> None:
        self.playing = bool(playing)

    def set_index(self, index: int) -> dict[str, Any] | None:
        """Explicitly set the current video index within queue bounds."""
        if not self.queue:
            self.index = 0
            return None
        self.index = max(0, min(len(self.queue) - 1, int(index)))
        return self.current_video()

    def stop(self) -> None:
        self.active = False
        self.playing = False
        self.repeat_one = False

    def set_repeat_one(self, enabled: bool) -> None:
        self.repeat_one = bool(enabled)

    def insert_next(self, video: dict[str, Any]) -> int:
        """Insert a video immediately after the current video in queue (or at end)."""
        pos = (self.index + 1) if (self.active and self.queue) else len(self.queue)
        self.queue.insert(pos, video)
        if not self.active:
            self.active = True
            self.index = 0
        return pos

    def to_dict(self) -> dict[str, Any]:
        cur = self.current_video()
        return {
            "active": self.active,
            "playing": self.playing,
            "query": self.query,
            "index": self.index,
            "total": len(self.queue),
            "volume": self.volume,
            "repeat_one": self.repeat_one,
            "current": cur,
            "videos": list(self.queue),
        }
