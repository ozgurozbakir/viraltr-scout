"""ViralTR Studio: rights-gated, language-agnostic source understanding pipeline."""

from .eligibility import StudioEligibility, candidate_studio_eligibility, trend_studio_eligibility
from .models import (
    Highlight,
    SceneSegment,
    StudioManifest,
    StudioStatus,
    TranscriptSegment,
    TurkishUnderstanding,
)

__all__ = [
    "Highlight",
    "SceneSegment",
    "StudioEligibility",
    "StudioManifest",
    "StudioStatus",
    "TranscriptSegment",
    "TurkishUnderstanding",
    "candidate_studio_eligibility",
    "trend_studio_eligibility",
]
