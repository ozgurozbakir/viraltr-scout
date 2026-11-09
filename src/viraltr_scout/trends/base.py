from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ..license_gate import evaluate_license_text
from ..models import GateDecision, Source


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
    # Same allow-list as the video licence gate: a "cc by" substring would also match BY-NC/SA/ND.
    if evaluate_license_text(signal.license_name, signal.license_url).decision == GateDecision.PASS:
        return ReuseRoute.LICENSED_B
    if signal.creator:
        return ReuseRoute.PERMISSION_C
    return ReuseRoute.TOPIC_ONLY
