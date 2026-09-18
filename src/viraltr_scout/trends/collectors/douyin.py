from __future__ import annotations

import httpx

from ...models import Source
from ..base import ReuseRoute, TrendSignal


HOT_URL = "https://aweme.snssdk.com/aweme/v1/hot/search/list/"


class DouyinTrendCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 20) -> list[TrendSignal]:
        response = await self.client.get(
            HOT_URL,
            params={
                "device_platform": "android",
                "version_name": "13.2.0",
                "version_code": "130200",
                "aid": "1128",
            },
            headers={"User-Agent": "okhttp3"},
        )
        response.raise_for_status()
        payload = response.json()
        return parse_douyin_hot(payload, limit=limit)


def parse_douyin_hot(payload: dict, *, limit: int = 20) -> list[TrendSignal]:
    word_list = payload.get("data", {}).get("word_list", [])
    signals: list[TrendSignal] = []

    for index, item in enumerate(word_list[:limit], 1):
        rank = _as_int(item.get("position")) or index
        sentence_id = str(item.get("sentence_id") or item.get("group_id") or rank)
        title = str(item.get("word") or "").strip()
        if not title:
            continue
        hot_value = _as_int(item.get("hot_value"))
        signal = TrendSignal(
            source=Source.DOUYIN,
            external_id=sentence_id,
            title=title,
            source_url=f"https://www.douyin.com/hot/{sentence_id}",
            views=None,
            velocity_score=_hot_score(hot_value, rank),
            route=ReuseRoute.TOPIC_ONLY,
            metadata={
                "rank": rank,
                "hot_value": hot_value,
                "video_count": _as_int(item.get("video_count")),
                "event_time": item.get("event_time"),
                "group_id": item.get("group_id"),
            },
        )
        signals.append(signal)

    return signals


def _hot_score(hot_value: int | None, rank: int) -> float:
    if hot_value and hot_value > 0:
        import math
        return min(100.0, round(18.0 * math.log10(hot_value + 1), 2))
    return max(10.0, round(100.0 - (rank - 1) * 2.5, 2))


def _as_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
