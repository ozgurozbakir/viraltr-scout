from __future__ import annotations

import math
import re
from dataclasses import dataclass

import httpx

from ..models import VideoCandidate
from ..utils import clamp
from .semantic import build_semantic_queries


SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


class YouTubeQuotaExceeded(RuntimeError):
    """Raised when YouTube indicates that the current quota/rate budget is exhausted."""


@dataclass(frozen=True, slots=True)
class CompetitionResult:
    gap_score: float
    turkish_results: int
    max_turkish_views: int
    queries: tuple[str, ...]
    search_calls: int


class YouTubeCompetitionChecker:
    def __init__(self, client: httpx.AsyncClient, api_key: str, *, max_queries: int = 2):
        self.client = client
        self.api_key = api_key
        self.max_queries = max_queries

    async def analyze(self, candidate: VideoCandidate) -> CompetitionResult:
        queries = build_semantic_queries(candidate, max_queries=self.max_queries)
        videos: dict[str, dict] = {}
        search_calls = 0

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
            search_calls += 1
            _raise_for_quota(response)
            response.raise_for_status()

            for item in response.json().get("items", []):
                video_id = item.get("id", {}).get("videoId")
                if video_id:
                    videos[video_id] = item.get("snippet", {})

        if not videos:
            return CompetitionResult(95.0, 0, 0, queries, search_calls)

        ids = list(videos)[:50]
        response = await self.client.get(
            VIDEOS_URL,
            params={
                "part": "snippet,statistics",
                "id": ",".join(ids),
                "key": self.api_key,
            },
        )
        _raise_for_quota(response)
        response.raise_for_status()

        turkish_count = 0
        max_views = 0
        for item in response.json().get("items", []):
            snippet = item.get("snippet", {})
            language = str(
                snippet.get("defaultLanguage")
                or snippet.get("defaultAudioLanguage")
                or ""
            ).lower()
            text = f"{snippet.get('title', '')} {snippet.get('description', '')}"

            if not (language.startswith("tr") or looks_turkish(text)):
                continue

            turkish_count += 1
            try:
                views = int(item.get("statistics", {}).get("viewCount", 0))
            except (TypeError, ValueError):
                views = 0
            max_views = max(max_views, views)

        score = calculate_gap_score(turkish_count, max_views)
        return CompetitionResult(score, turkish_count, max_views, queries, search_calls)


def looks_turkish(text: str) -> bool:
    lower = text.lower()
    if any(char in lower for char in "çğıöşü"):
        return True

    tokens = set(re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ]+", lower))
    common = {
        "ve", "bir", "bu", "için", "ile", "nasıl", "nedir", "neden",
        "olan", "olarak", "dünyanın", "türkçe", "video", "çok", "en",
        "ne", "kim", "nerede", "hakkında", "gerçek", "yeni", "izle",
    }
    return len(tokens & common) >= 2


def calculate_gap_score(turkish_count: int, max_views: int) -> float:
    if turkish_count <= 0:
        return 95.0

    count_penalty = min(35.0, turkish_count * 5.0)
    view_penalty = min(40.0, math.log10(max_views + 1.0) * 6.5)
    return round(clamp(95.0 - count_penalty - view_penalty), 2)


def _raise_for_quota(response: httpx.Response) -> None:
    if response.status_code == 429:
        raise YouTubeQuotaExceeded("YouTube returned HTTP 429.")

    if response.status_code != 403:
        return

    body = response.text.casefold()
    quota_markers = (
        "quotaexceeded",
        "dailylimitexceeded",
        "ratelimitexceeded",
        "quota exceeded",
    )
    if any(marker in body for marker in quota_markers):
        raise YouTubeQuotaExceeded("YouTube quota/rate limit was reached.")
