from __future__ import annotations

import httpx

from ..models import Source, Track, VideoCandidate
from ..utils import clean_text, first, parse_datetime


SEARCH_URL = "https://archive.org/advancedsearch.php"


class InternetArchiveCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 80) -> list[VideoCandidate]:
        response = await self.client.get(
            SEARCH_URL,
            params=[
                ("q", "mediatype:movies AND licenseurl:*"),
                ("fl[]", "identifier"),
                ("fl[]", "title"),
                ("fl[]", "creator"),
                ("fl[]", "description"),
                ("fl[]", "language"),
                ("fl[]", "licenseurl"),
                ("fl[]", "publicdate"),
                ("fl[]", "downloads"),
                ("sort[]", "addeddate desc"),
                ("rows", min(limit, 200)),
                ("page", 1),
                ("output", "json"),
            ],
        )
        response.raise_for_status()
        docs = response.json().get("response", {}).get("docs", [])

        candidates: list[VideoCandidate] = []
        for item in docs:
            identifier = str(item.get("identifier") or "").strip()
            if not identifier:
                continue

            license_url = clean_text(first(item.get("licenseurl")))
            candidates.append(
                VideoCandidate(
                    source=Source.INTERNET_ARCHIVE,
                    track=Track.ASSET,
                    external_id=identifier,
                    title=clean_text(item.get("title")) or identifier,
                    source_url=f"https://archive.org/details/{identifier}",
                    author=clean_text(item.get("creator")),
                    description=clean_text(item.get("description")),
                    language=clean_text(item.get("language")),
                    published_at=parse_datetime(item.get("publicdate")),
                    license_url=license_url,
                    license_name=_license_name_from_url(license_url),
                    views_all_time=_as_int(item.get("downloads")),
                    raw={"identifier": identifier},
                )
            )

        return candidates


def _license_name_from_url(url: str | None) -> str | None:
    if not url:
        return None
    lower = url.lower()
    if "/publicdomain/zero/" in lower:
        return "CC0"
    if "/licenses/by/" in lower:
        return "CC BY"
    if "/publicdomain/mark/" in lower:
        return "Public Domain"
    return None


def _as_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
