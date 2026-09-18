from __future__ import annotations

from urllib.parse import urljoin, urlparse

import httpx

from ..models import Source, Track, VideoCandidate
from ..utils import clean_text, parse_datetime


class PeerTubeCollector:
    def __init__(self, client: httpx.AsyncClient, instances: tuple[str, ...]):
        self.client = client
        self.instances = instances

    async def collect(self, limit: int = 80) -> list[VideoCandidate]:
        if not self.instances:
            return []

        per_instance = max(10, limit // len(self.instances))
        merged: dict[str, VideoCandidate] = {}

        for instance in self.instances:
            for sort in ("-views", "-publishedAt"):
                try:
                    items = await self._fetch(instance, per_instance, sort)
                except (httpx.HTTPError, ValueError, KeyError):
                    continue

                for item in items:
                    candidate = self._map(instance, item)
                    if candidate:
                        merged[candidate.key] = candidate

        return list(merged.values())[: limit * 2]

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
            language_name = language.get("id") or language.get("label") or language.get("name")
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
