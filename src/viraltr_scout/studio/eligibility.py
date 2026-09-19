from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from ..models import GateDecision, VideoCandidate
from ..trends.base import ReuseRoute, TrendSignal


class StudioRoute(StrEnum):
    REUSE_ALLOWED = "reuse_allowed"
    NEEDS_PERMISSION = "needs_permission"
    TOPIC_ONLY = "topic_only"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class StudioEligibility:
    route: StudioRoute
    can_download_for_reuse: bool
    reason: str


def candidate_studio_eligibility(candidate: VideoCandidate) -> StudioEligibility:
    if candidate.license_decision != GateDecision.PASS:
        return StudioEligibility(
            StudioRoute.BLOCKED,
            False,
            "License gate is not PASS; automatic Studio media intake is blocked.",
        )
    if candidate.rights_decision != GateDecision.PASS:
        return StudioEligibility(
            StudioRoute.BLOCKED,
            False,
            "Rights gate is not PASS; automatic Studio media intake is blocked.",
        )
    return StudioEligibility(
        StudioRoute.REUSE_ALLOWED,
        True,
        "License and rights gates are PASS.",
    )


def trend_studio_eligibility(signal: TrendSignal) -> StudioEligibility:
    if signal.route == ReuseRoute.LICENSED_B:
        return StudioEligibility(
            StudioRoute.REUSE_ALLOWED,
            True,
            "Explicit reusable-license route.",
        )
    if signal.route == ReuseRoute.PERMISSION_C:
        return StudioEligibility(
            StudioRoute.NEEDS_PERMISSION,
            False,
            "Creator is identifiable but reuse permission must be obtained first.",
        )
    return StudioEligibility(
        StudioRoute.TOPIC_ONLY,
        False,
        "Trend is research/topic input only; do not ingest the clip for reuse.",
    )
