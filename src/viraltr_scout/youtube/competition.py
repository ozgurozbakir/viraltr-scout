from __future__ import annotations

import math
import re
from dataclasses import dataclass

import httpx

from ..models import VideoCandidate
from ..utils import clamp


SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


@dataclass(frozen=True, slots=True)
class CompetitionResult:
    gap_score: float
    turkish_results: int
    max_turkish_views: int
    queries: tuple[str, ...]


class YouTubeCompetitionChecker:
    def __init__(self, client: httpx.AsyncClient, api_key: str):
        self.client = client
        self.api_key = api_key

    async def analyze(self, candidate: VideoCandidate) -> CompetitionResult:
        queries = build_queries(candidate.title)
        videos: dict[str, dict] = {}

        for query in queries:
            response = await self.client.get(
                SEARCH_URL,
                params={
                    "part": "snippet",
                    "q": query,
                    "type": "video",
                    "maxResults": 10,
                    "regionCode": "TR",
                    "relevanceLanguage": "tr",
                    "safeSearch": "moderate",
                    "key": self.api_key,
                },
            )
            response.raise_for_status()

            for item in response.json().get("items", []):
                video_id = item.get("id", {}).get("videoId")
                if video_id:
                    videos[video_id] = item.get("snippet", {})

        if not videos:
            return CompetitionResult(95.0, 0, 0, queries)

        ids = list(videos)[:50]
        response = await self.client.get(
            VIDEOS_URL,
            params={
                "part": "snippet,statistics",
                "id": ",".join(ids),
                "key": self.api_key,
            },
        )
        response.raise_for_status()

        turkish_count = 0
        max_views = 0
        for item in response.json().get("items", []):
            snippet = item.get("snippet", {})
            text = f"{snippet.get('title', '')} {snippet.get('description', '')}"
            if not looks_turkish(text):
                continue
            turkish_count += 1
            try:
                views = int(item.get("statistics", {}).get("viewCount", 0))
            except (TypeError, ValueError):
                views = 0
            max_views = max(max_views, views)

        score = calculate_gap_score(turkish_count, max_views)
        return CompetitionResult(score, turkish_count, max_views, queries)


def build_queries(title: str) -> tuple[str, str, str]:
    normalized = re.sub(r"\s+", " ", title).strip()
    return (
        normalized,
        f"{normalized} türkçe",
        f"{normalized} nasıl çalışır",
    )


def looks_turkish(text: str) -> bool:
    lower = text.lower()
    if any(char in lower for char in "çğıöşü"):
        return True

    tokens = set(re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ]+", lower))
    common = {
        "ve", "bir", "bu", "için", "ile", "nasıl", "nedir", "neden",
        "olan", "olarak", "dünyanın", "türkçe", "video", "çok", "en",
    }
    return len(tokens & common) >= 2


def calculate_gap_score(turkish_count: int, max_views: int) -> float:
    if turkish_count <= 0:
        return 95.0

    count_penalty = min(35.0, turkish_count * 5.0)
    view_penalty = min(40.0, math.log10(max_views + 1.0) * 6.5)
    return round(clamp(95.0 - count_penalty - view_penalty), 2)
