from __future__ import annotations

import math

from .models import GateDecision, Source, VideoCandidate
from .utils import age_days, clamp


def score_virality(candidate: VideoCandidate) -> float:
    age = max(1.0, age_days(candidate.published_at))

    if candidate.views_7d is not None:
        daily_velocity = max(0.0, candidate.views_7d / 7.0)
    elif candidate.views_30d is not None:
        daily_velocity = max(0.0, candidate.views_30d / 30.0)
    else:
        daily_velocity = max(0.0, (candidate.views_all_time or 0) / (age + 7.0))

    return round(clamp(20.0 * math.log10(daily_velocity + 1.0)), 2)


def score_freshness(candidate: VideoCandidate) -> float:
    age = age_days(candidate.published_at)
    return round(clamp(100.0 * math.exp(-age / 180.0)), 2)


def score_transformability(candidate: VideoCandidate) -> float:
    duration = candidate.duration_seconds
    if duration is None:
        score = 70.0
    elif 45 <= duration <= 1200:
        score = 90.0
    elif 20 <= duration < 45 or 1200 < duration <= 3600:
        score = 75.0
    elif duration > 3600:
        score = 55.0
    else:
        score = 60.0

    if candidate.description and len(candidate.description) >= 120:
        score += 5.0
    if candidate.rights_decision == GateDecision.REVIEW:
        score -= 20.0
    return round(clamp(score), 2)


def score_source_confidence(candidate: VideoCandidate) -> float:
    score = 35.0
    if candidate.author:
        score += 25.0
    if candidate.license_url:
        score += 25.0
    elif candidate.license_name:
        score += 15.0
    if candidate.source in (Source.WIKIMEDIA, Source.INTERNET_ARCHIVE):
        score += 5.0
    if candidate.rights_decision == GateDecision.REVIEW:
        score -= 20.0
    return round(clamp(score), 2)


def score_candidate_pre_youtube(candidate: VideoCandidate) -> None:
    candidate.virality_score = score_virality(candidate)
    candidate.freshness_score = score_freshness(candidate)
    candidate.transformability_score = score_transformability(candidate)
    candidate.source_confidence_score = score_source_confidence(candidate)

    candidate.pre_score = round(
        candidate.virality_score * 0.45
        + candidate.transformability_score * 0.25
        + candidate.freshness_score * 0.15
        + candidate.source_confidence_score * 0.15,
        2,
    )
    candidate.asset_score = round(
        candidate.transformability_score * 0.45
        + candidate.source_confidence_score * 0.40
        + candidate.freshness_score * 0.15,
        2,
    )


def calculate_final_score(candidate: VideoCandidate) -> float:
    if candidate.turkey_gap_score is None:
        raise ValueError("Turkey gap analysis must run before final scoring.")

    candidate.final_score = round(
        candidate.virality_score * 0.30
        + candidate.turkey_gap_score * 0.30
        + candidate.transformability_score * 0.20
        + candidate.freshness_score * 0.10
        + candidate.source_confidence_score * 0.10,
        2,
    )
    return candidate.final_score
