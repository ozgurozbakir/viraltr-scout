from __future__ import annotations

from urllib.parse import urljoin, urlparse

import httpx

from ..models import Source, Track, VideoCandidate
from ..utils import clean_text, parse_datetime


CHANNEL_SEARCH_QUERIES = (
    "robot",
    "technology",
    "engineering",
    "machine",
    "science",
    "space",
    "nature",
    "wildlife",
    "restoration",
    "invention",
)


class PeerTubeCollector:
    def __init__(self, client: httpx.AsyncClient, instances: tuple[str, ...]):
        self.client = client
        self.instances = instances

    async def collect(self, limit: int = 80) -> list[VideoCandidate]:
        if not self.instances:
            return []

        per_instance = max(10, limit // len(self.instances))
        search_count = max(5, min(10, per_instance // 4))
        merged: dict[str, VideoCandidate] = {}

        for instance in self.instances:
            # Keep broad discovery so the channel can still discover unexpected hits.
            for sort in ("-views", "-publishedAt"):
                try:
                    items = await self._fetch(instance, per_instance, sort)
                except (httpx.HTTPError, ValueError, KeyError):
                    continue

                for item in items:
                    candidate = self._map(instance, item)
                    if candidate:
                        self._remember(
                            merged,
                            candidate,
                            route="global",
                            query=None,
                        )

            # Bias a second lane toward the agreed Channel DNA. The semantic
            # CHANNEL_FIT_SCORE later remains the authoritative production gate.
            for query in CHANNEL_SEARCH_QUERIES:
                try:
                    items = await self._search(
                        instance,
                        search_count,
                        query,
                        sort="-views",
                    )
                except (httpx.HTTPError, ValueError, KeyError):
                    continue

                for item in items:
                    candidate = self._map(instance, item)
                    if candidate:
                        self._remember(
                            merged,
                            candidate,
                            route="channel_query",
                            query=query,
                        )

        return list(merged.values())[: limit * 4]

    async def _fetch(self, instance: str, count: int, sort: str) -> list[dict]:
        response = await self.client.get(
            f"{instance}/api/v1/videos",
            params={
                "start": 0,
                "count": min(count, 100),
                "sort": sort,
                "nsfw": "false",
                "isLive": "false",
            },
        )
        response.raise_for_status()
        payload = response.json()
        return payload.get("data", [])

    async def _search(
        self,
        instance: str,
        count: int,
        query: str,
        *,
        sort: str,
    ) -> list[dict]:
        response = await self.client.get(
            f"{instance}/api/v1/search/videos",
            params={
                "search": query,
                "start": 0,
                "count": min(count, 100),
                "sort": sort,
                "nsfw": "false",
                "isLive": "false",
            },
        )
        response.raise_for_status()
        payload = response.json()
        return payload.get("data", [])

    def _remember(
        self,
        merged: dict[str, VideoCandidate],
        candidate: VideoCandidate,
        *,
        route: str,
        query: str | None,
    ) -> None:
        existing = merged.get(candidate.key)
        target = existing or candidate

        routes = set(target.raw.get("discovery_routes") or [])
        routes.add(route)
        target.raw["discovery_routes"] = sorted(routes)
        if route == "channel_query":
            target.raw["discovery_route"] = "channel_query"
        elif "discovery_route" not in target.raw:
            target.raw["discovery_route"] = route

        if query:
            queries = set(target.raw.get("channel_queries") or [])
            queries.add(query)
            target.raw["channel_queries"] = sorted(queries)

        if existing is None:
            merged[candidate.key] = target

    def _map(self, instance: str, item: dict) -> VideoCandidate | None:
        uuid = str(item.get("uuid") or item.get("shortUUID") or "").strip()
        if not uuid:
            return None

        licence = item.get("licence") or item.get("license") or {}
        language = item.get("language") or {}
        account = item.get("account") or {}
        channel = item.get("channel") or {}

        if isinstance(licence, dict):
            license_name = licence.get("label") or licence.get("name")
        else:
            license_name = str(licence) if licence else None

        if isinstance(language, dict):
            language_name = (
                language.get("id")
                or language.get("label")
                or language.get("name")
            )
        else:
            language_name = str(language) if language else None

        author = (
            account.get("displayName")
            or account.get("name")
            or channel.get("displayName")
            or channel.get("name")
        )

        host = urlparse(instance).netloc
        source_url = item.get("url") or urljoin(instance + "/", f"w/{uuid}")

        return VideoCandidate(
            source=Source.PEERTUBE,
            track=Track.VIRAL,
            external_id=f"{host}:{uuid}",
            title=clean_text(item.get("name")) or uuid,
            source_url=source_url,
            author=clean_text(author),
            description=clean_text(item.get("description")),
            language=clean_text(language_name),
            published_at=parse_datetime(
                item.get("publishedAt")
                or item.get("published")
                or item.get("createdAt")
            ),
            duration_seconds=_as_int(item.get("duration")),
            license_name=clean_text(license_name),
            views_all_time=_as_int(item.get("views")),
            raw={"instance": instance, "uuid": uuid},
        )


def _as_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
