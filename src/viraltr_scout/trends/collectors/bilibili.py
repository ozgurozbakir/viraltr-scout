from __future__ import annotations

import httpx

from ...models import Source
from ..base import ReuseRoute, TrendSignal, route_trend_signal


POPULAR_URL = "https://api.bilibili.com/x/web-interface/popular"
RANKING_URL = "https://api.bilibili.com/x/web-interface/ranking/v2"
DAILYHOT_URLS = (
    "https://api-hot.imsyy.top/bilibili",
    "https://api-hot.imsyy.top/bilibili/",
)
_BROWSER_HEADERS = {
    "Referer": "https://www.bilibili.com/v/popular/rank/all",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


class BilibiliTrendCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 20) -> list[TrendSignal]:
        direct = await self._collect_direct(limit)
        if direct:
            return direct

        fallback = await self._collect_dailyhot(limit)
        if fallback:
            return fallback

        return []

    async def _collect_direct(self, limit: int) -> list[TrendSignal]:
        attempts = (
            (POPULAR_URL, {"pn": 1, "ps": min(max(limit, 1), 50)}, "popular"),
            (RANKING_URL, {"rid": 0, "type": "all"}, "ranking_v2"),
        )
        for url, params, provenance in attempts:
            try:
                response = await self.client.get(url, params=params, headers=_BROWSER_HEADERS)
                response.raise_for_status()
                payload = response.json()
                if payload.get("code") != 0:
                    continue
                signals = parse_bilibili_popular(payload, limit=limit)
                for signal in signals:
                    signal.metadata["provenance"] = provenance
                if signals:
                    return signals
            except (httpx.HTTPError, ValueError):
                continue
        return []

    async def _collect_dailyhot(self, limit: int) -> list[TrendSignal]:
        for url in DAILYHOT_URLS:
            try:
                response = await self.client.get(url)
                response.raise_for_status()
                signals = parse_dailyhot_bilibili(response.json(), limit=limit)
                if signals:
                    return signals
            except (httpx.HTTPError, ValueError):
                continue
        return []


def parse_bilibili_popular(payload: dict, *, limit: int = 20) -> list[TrendSignal]:
    items = payload.get("data", {}).get("list", [])
    signals: list[TrendSignal] = []

    for rank, item in enumerate(items[:limit], 1):
        bvid = str(item.get("bvid") or item.get("aid") or "").strip()
        if not bvid:
            continue
        owner = item.get("owner") or {}
        stat = item.get("stat") or {}
        rights = item.get("rights") or {}
        creator = str(owner.get("name") or "").strip() or None
        no_reprint = bool(rights.get("no_reprint"))

        signal = TrendSignal(
            source=Source.BILIBILI,
            external_id=bvid,
            title=str(item.get("title") or bvid),
            source_url=f"https://www.bilibili.com/video/{bvid}",
            views=_as_int(stat.get("view")),
            velocity_score=_rank_score(rank),
            creator=creator,
            metadata={
                "rank": rank,
                "duration_seconds": _as_int(item.get("duration")),
                "published_at": item.get("pubdate"),
                "category": item.get("tname"),
                "no_reprint": no_reprint,
                "copyright_flag": item.get("copyright"),
            },
        )
        signal.route = ReuseRoute.TOPIC_ONLY if no_reprint else route_trend_signal(signal)
        signals.append(signal)

    return signals


def parse_dailyhot_bilibili(payload: dict, *, limit: int = 20) -> list[TrendSignal]:
    items = payload.get("data")
    if not isinstance(items, list):
        return []

    signals: list[TrendSignal] = []
    for rank, item in enumerate(items[:limit], 1):
        external_id = str(item.get("id") or rank).strip()
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        source_url = str(
            item.get("url")
            or item.get("mobileUrl")
            or f"https://www.bilibili.com/video/{external_id}"
        )
        signal = TrendSignal(
            source=Source.BILIBILI,
            external_id=external_id,
            title=title,
            source_url=source_url,
            views=_as_int(item.get("hot")),
            velocity_score=_rank_score(rank),
            route=ReuseRoute.TOPIC_ONLY,
            metadata={
                "rank": rank,
                "provenance": "dailyhot_public_fallback",
                "description": item.get("desc"),
            },
        )
        signals.append(signal)
    return signals


def _rank_score(rank: int) -> float:
    return max(10.0, round(100.0 - (rank - 1) * 2.5, 2))


def _as_int(value) -> int | None:
    try:
        return int(float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None
