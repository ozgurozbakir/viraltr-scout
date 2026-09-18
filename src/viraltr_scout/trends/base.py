from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ..models import Source


class ReuseRoute(StrEnum):
    LICENSED_B = "licensed_b"
    PERMISSION_C = "permission_c"
    TOPIC_ONLY = "topic_only"


@dataclass(slots=True)
class TrendSignal:
    source: Source
    external_id: str
    title: str
    source_url: str
    views: int | None = None
    velocity_score: float | None = None
    creator: str | None = None
    license_name: str | None = None
    license_url: str | None = None
    route: ReuseRoute = ReuseRoute.TOPIC_ONLY
    metadata: dict = field(default_factory=dict)


def route_trend_signal(signal: TrendSignal) -> ReuseRoute:
    license_text = f"{signal.license_name or ''} {signal.license_url or ''}".casefold()
    if "creativecommons.org/publicdomain/zero/" in license_text or "cc0" in license_text:
        return ReuseRoute.LICENSED_B
    if "creativecommons.org/licenses/by/" in license_text or "cc by" in license_text:
        return ReuseRoute.LICENSED_B
    if signal.creator:
        return ReuseRoute.PERMISSION_C
    return ReuseRoute.TOPIC_ONLY
