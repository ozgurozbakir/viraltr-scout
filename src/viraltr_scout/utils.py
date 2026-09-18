from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any


_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def clean_text(value: Any) -> str | None:
    value = first(value)
    if value is None:
        return None
    text = html.unescape(_TAG_RE.sub(" ", str(value)))
    text = _SPACE_RE.sub(" ", text).strip()
    return text or None


def parse_datetime(value: Any) -> datetime | None:
    value = first(value)
    if not value:
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))


def age_days(published_at: datetime | None) -> float:
    if published_at is None:
        return 365.0
    now = datetime.now(timezone.utc)
    return max(0.0, (now - published_at).total_seconds() / 86400.0)
