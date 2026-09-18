from __future__ import annotations

import httpx

from ...models import Source
from ..base import ReuseRoute, TrendSignal, route_trend_signal


POPULAR_URL = "https://api.bilibili.com/x/web-interface/popular"


class BilibiliTrendCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 20) -> list[TrendSignal]:
        response = await self.client.get(
            POPULAR_URL,
            params={"pn": 1, "ps": min(max(limit, 1), 50)},
            headers={"Referer": "https://www.bilibili.com/"},
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 0:
            raise ValueError(f"Bilibili API error: {payload.get('message')}")
        return parse_bilibili_popular(payload, limit=limit)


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


def _rank_score(rank: int) -> float:
    return max(10.0, round(100.0 - (rank - 1) * 2.5, 2))


def _as_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
