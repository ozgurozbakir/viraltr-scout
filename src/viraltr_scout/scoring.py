from __future__ import annotations

import math
import re
import unicodedata

from .models import GateDecision, Source, VideoCandidate
from .utils import age_days, clamp


_CHANNEL_POSITIVE_TERMS = {
    "technology": 18,
    "teknoloji": 18,
    "technologie": 18,
    "engineering": 20,
    "muhendislik": 20,
    "ingenierie": 20,
    "robot": 22,
    "robotics": 22,
    "machine": 18,
    "maschinen": 18,
    "factory": 16,
    "fabrika": 16,
    "usine": 16,
    "manufacturing": 18,
    "production line": 18,
    "invention": 20,
    "inventor": 18,
    "electric vehicle": 16,
    "battery": 14,
    "space": 20,
    "uzay": 20,
    "astronomy": 20,
    "telescope": 18,
    "science": 20,
    "bilim": 20,
    "wissenschaft": 20,
    "physics": 18,
    "physik": 18,
    "chemistry": 16,
    "biology": 16,
    "experiment": 20,
    "nature": 16,
    "natur": 16,
    "wildlife": 20,
    "animal": 12,
    "ocean": 18,
    "volcano": 20,
    "vulkan": 20,
    "restoration": 20,
    "repair": 16,
    "craftsmanship": 22,
    "artisan": 18,
    "handwerk": 20,
    "maker": 16,
    "fabrication": 16,
    "rescue": 18,
    "expedition": 18,
    "skill": 14,
    "how it works": 20,
    "how its made": 20,
}

_CHANNEL_NEGATIVE_TERMS = {
    "webinar": 22,
    "summit": 18,
    "conference": 14,
    "keynote": 18,
    "panel discussion": 18,
    "corporate": 18,
    "enterprise strategy": 20,
    "business strategy": 20,
    "management": 12,
    "it strategy": 18,
    "podcast": 8,
}

_SPACE_RE = re.compile(r"\s+")


def _fold_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    folded = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return _SPACE_RE.sub(" ", folded.casefold()).strip()


def score_virality(candidate: VideoCandidate) -> float:
    age = max(1.0, age_days(candidate.published_at))

    if candidate.views_7d is not None:
        daily_velocity = max(0.0, candidate.views_7d / 7.0)
    elif candidate.views_30d is not None:
        daily_velocity = max(0.0, candidate.views_30d / 30.0)
    else:
        daily_velocity = max(
            0.0,
            (candidate.views_all_time or 0) / (age + 7.0),
        )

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


def score_channel_affinity(candidate: VideoCandidate) -> float:
    """Cheap metadata prior for ranking the expensive YouTube-analysis queue.

    Studio's semantic CHANNEL_FIT_SCORE remains authoritative for production.
    """
    title = _fold_text(candidate.title or "")
    description = _fold_text(candidate.description or "")
    score = 12.0

    for term, weight in _CHANNEL_POSITIVE_TERMS.items():
        folded_term = _fold_text(term)
        if folded_term in title:
            score += weight
        elif folded_term in description:
            score += weight * 0.45

    for term, weight in _CHANNEL_NEGATIVE_TERMS.items():
        folded_term = _fold_text(term)
        if folded_term in title:
            score -= weight
        elif folded_term in description:
            score -= weight * 0.35

    if candidate.raw.get("discovery_route") == "channel_query":
        score += 10.0

    return round(clamp(score), 2)


def score_candidate_pre_youtube(candidate: VideoCandidate) -> None:
    candidate.virality_score = score_virality(candidate)
    candidate.freshness_score = score_freshness(candidate)
    candidate.transformability_score = score_transformability(candidate)
    candidate.source_confidence_score = score_source_confidence(candidate)
    candidate.channel_affinity_score = score_channel_affinity(candidate)

    candidate.pre_score = round(
        candidate.virality_score * 0.35
        + candidate.transformability_score * 0.20
        + candidate.freshness_score * 0.15
        + candidate.source_confidence_score * 0.10
        + candidate.channel_affinity_score * 0.20,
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
