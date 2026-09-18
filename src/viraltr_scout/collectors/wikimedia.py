from __future__ import annotations

import httpx

from ..models import Source, Track, VideoCandidate
from ..utils import clean_text, parse_datetime


API_URL = "https://commons.wikimedia.org/w/api.php"
WIKIMEDIA_USER_AGENT = (
    "ViralTRScoutBot/0.1 "
    "(https://github.com/ozgurozbakir/viraltr-scout)"
)


class WikimediaCollector:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def collect(self, limit: int = 50) -> list[VideoCandidate]:
        response = await self.client.get(
            API_URL,
            params={
                "action": "query",
                "format": "json",
                "formatversion": 2,
                "list": "allimages",
                "aisort": "timestamp",
                "aidir": "older",
                "ailimit": min(limit, 40),
                "aiprop": "timestamp|url|mime|mediatype|extmetadata|user",
            },
            headers={
                "User-Agent": WIKIMEDIA_USER_AGENT,
                "Api-User-Agent": WIKIMEDIA_USER_AGENT,
            },
        )
        response.raise_for_status()
        items = response.json().get("query", {}).get("allimages", [])

        candidates: list[VideoCandidate] = []
        for item in items:
            mime = str(item.get("mime") or "")
            media_type = str(item.get("mediatype") or "")
            if not (mime.startswith("video/") or media_type.upper() == "VIDEO"):
                continue

            meta = item.get("extmetadata") or {}
            license_name = _meta(meta, "LicenseShortName")
            license_url = _meta(meta, "LicenseUrl")
            artist = clean_text(_meta(meta, "Artist")) or clean_text(item.get("user"))

            title = str(item.get("name") or "").removeprefix("File:")
            page_url = item.get("descriptionurl") or (
                "https://commons.wikimedia.org/wiki/File:"
                + title.replace(" ", "_")
            )

            candidates.append(
                VideoCandidate(
                    source=Source.WIKIMEDIA,
                    track=Track.ASSET,
                    external_id=str(item.get("name") or title),
                    title=title or "Untitled Wikimedia video",
                    source_url=page_url,
                    author=artist,
                    description=clean_text(_meta(meta, "ImageDescription")),
                    language=clean_text(_meta(meta, "Language")),
                    published_at=parse_datetime(item.get("timestamp")),
                    license_name=clean_text(license_name),
                    license_url=clean_text(license_url),
                    raw={"file_url": item.get("url"), "mime": mime},
                )
            )

        return candidates


def _meta(meta: dict, key: str):
    value = meta.get(key)
    if isinstance(value, dict):
        return value.get("value")
    return value
