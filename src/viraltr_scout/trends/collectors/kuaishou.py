from __future__ import annotations

import json
import re

import httpx

from ...models import Source
from ..base import ReuseRoute, TrendSignal


HOME_URL = "https://www.kuaishou.com/?isHome=1"
GRAPHQL_URL = "https://www.kuaishou.com/graphql"
DAILYHOT_URLS = (
    "https://api-hot.imsyy.top/kuaishou",
    "https://api-hot.imsyy.top/kuaishou/",
    "https://api-hot.lhzzs.top/kuaishou/",
    "https://daily-hot-api.dshuais.com/kuaishou/",
)
_APOLLO_RE = re.compile(r"window\.__APOLLO_STATE__=(.*?);\(function\(\)", re.S)
_CLIENT_KEY_RE = re.compile(r"clientCacheKey=([A-Za-z0-9_-]+)")
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Content-Type": "application/json",
    "Referer": "https://www.kuaishou.com/",
}


class KuaishouTrendCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 20) -> list[TrendSignal]:
        graphql = await self._collect_graphql(limit)
        if graphql:
            return graphql

        homepage = await self._collect_home(limit)
        if homepage:
            return homepage

        fallback = await self._collect_dailyhot(limit)
        if fallback:
            return fallback

        return []

    async def _collect_graphql(self, limit: int) -> list[TrendSignal]:
        body = {
            "operationName": "visionHotRank",
            "variables": {"page": "home"},
            "query": (
                "query visionHotRank($page: String) { "
                "visionHotRank(page: $page) { "
                "items { id name hotValue poster photoIds } "
                "} }"
            ),
        }
        try:
            response = await self.client.post(
                GRAPHQL_URL,
                json=body,
                headers=_BROWSER_HEADERS,
            )
            response.raise_for_status()
            signals = parse_kuaishou_graphql(response.json(), limit=limit)
            if signals:
                return signals
        except (httpx.HTTPError, ValueError):
            pass
        return []

    async def _collect_home(self, limit: int) -> list[TrendSignal]:
        try:
            response = await self.client.get(
                HOME_URL,
                headers={
                    "Referer": "https://www.kuaishou.com/",
                    "Accept": "text/html,application/xhtml+xml",
                    "User-Agent": _BROWSER_HEADERS["User-Agent"],
                },
            )
            response.raise_for_status()
            signals = parse_kuaishou_home(response.text, limit=limit)
            if signals:
                for signal in signals:
                    signal.metadata["provenance"] = "kuaishou_home_apollo"
                return signals
        except httpx.HTTPError:
            pass
        return []

    async def _collect_dailyhot(self, limit: int) -> list[TrendSignal]:
        for url in DAILYHOT_URLS:
            try:
                response = await self.client.get(url)
                response.raise_for_status()
                signals = parse_dailyhot_kuaishou(response.json(), limit=limit)
                if signals:
                    for signal in signals:
                        signal.metadata["fallback_url"] = url
                    return signals
            except (httpx.HTTPError, ValueError):
                continue
        return []


def parse_kuaishou_graphql(payload: dict, *, limit: int = 20) -> list[TrendSignal]:
    items = (
        payload.get("data", {})
        .get("visionHotRank", {})
        .get("items", [])
    )
    if not isinstance(items, list):
        return []

    signals: list[TrendSignal] = []
    for rank, item in enumerate(items[:limit], 1):
        title = str(item.get("name") or "").strip()
        if not title:
            continue

        photo_ids = item.get("photoIds") or []
        photo_id = str(photo_ids[0]).strip() if photo_ids else ""
        external_id = photo_id or str(item.get("id") or rank).strip()
        hot_value = _parse_hot(item.get("hotValue"))

        if photo_id:
            source_url = f"https://www.kuaishou.com/short-video/{photo_id}"
        else:
            source_url = (
                "https://www.kuaishou.com/search/video?searchKey="
                + httpx.QueryParams({"q": title}).get("q", title)
            )

        signals.append(
            TrendSignal(
                source=Source.KUAISHOU,
                external_id=external_id,
                title=title,
                source_url=source_url,
                velocity_score=_hot_score(hot_value, rank),
                route=ReuseRoute.TOPIC_ONLY,
                metadata={
                    "rank": rank,
                    "hot_value": hot_value,
                    "provenance": "kuaishou_graphql",
                    "graph_id": item.get("id"),
                },
            )
        )
    return signals


def parse_kuaishou_home(text: str, *, limit: int = 20) -> list[TrendSignal]:
    match = _APOLLO_RE.search(text)
    if not match:
        return []

    payload = json.loads(match.group(1))
    client = payload.get("defaultClient") or {}
    root_key = '$ROOT_QUERY.visionHotRank({"page":"home"})'
    root = client.get(root_key) or {}
    items = root.get("items") or []
    signals: list[TrendSignal] = []

    for rank, ref in enumerate(items[:limit], 1):
        node = client.get(ref.get("id")) if isinstance(ref, dict) else None
        if not isinstance(node, dict):
            continue
        title = str(node.get("name") or "").strip()
        if not title:
            continue
        poster = str(node.get("poster") or "")
        key_match = _CLIENT_KEY_RE.search(poster)
        external_id = key_match.group(1) if key_match else str(node.get("id") or rank)
        hot_value = _parse_hot(node.get("hotValue"))
        signals.append(
            TrendSignal(
                source=Source.KUAISHOU,
                external_id=external_id,
                title=title,
                source_url=f"https://www.kuaishou.com/short-video/{external_id}",
                velocity_score=_hot_score(hot_value, rank),
                route=ReuseRoute.TOPIC_ONLY,
                metadata={"rank": rank, "hot_value": hot_value},
            )
        )

    return signals


def parse_dailyhot_kuaishou(payload: dict, *, limit: int = 20) -> list[TrendSignal]:
    items = payload.get("data")
    if not isinstance(items, list):
        return []

    signals: list[TrendSignal] = []
    for rank, item in enumerate(items[:limit], 1):
        external_id = str(item.get("id") or rank).strip()
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        hot_value = _parse_hot(item.get("hot"))
        source_url = str(
            item.get("url")
            or item.get("mobileUrl")
            or f"https://www.kuaishou.com/short-video/{external_id}"
        )
        signals.append(
            TrendSignal(
                source=Source.KUAISHOU,
                external_id=external_id,
                title=title,
                source_url=source_url,
                velocity_score=_hot_score(hot_value, rank),
                route=ReuseRoute.TOPIC_ONLY,
                metadata={
                    "rank": rank,
                    "hot_value": hot_value,
                    "provenance": "dailyhot_public_fallback",
                },
            )
        )
    return signals


def _parse_hot(value) -> int | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    try:
        if text.endswith("万"):
            return int(float(text[:-1]) * 10_000)
        if text.endswith("亿"):
            return int(float(text[:-1]) * 100_000_000)
        return int(float(text))
    except ValueError:
        return None


def _hot_score(hot_value: int | None, rank: int) -> float:
    if hot_value and hot_value > 0:
        import math
        return min(100.0, round(18.0 * math.log10(hot_value + 1), 2))
    return max(10.0, round(100.0 - (rank - 1) * 2.5, 2))
