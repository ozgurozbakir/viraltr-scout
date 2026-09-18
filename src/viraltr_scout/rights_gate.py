from __future__ import annotations

import re
from dataclasses import dataclass

from .models import GateDecision, VideoCandidate


@dataclass(frozen=True, slots=True)
class RightsResult:
    decision: GateDecision
    reasons: tuple[str, ...]


_RISK_PATTERNS = (
    r"\btrailer\b",
    r"\bfull movie\b",
    r"\bfilm clip\b",
    r"\btv broadcast\b",
    r"\btelevision\b",
    r"\bsports? highlights?\b",
    r"\bcompilation\b",
    r"\bmusic video\b",
    r"\bconcert\b",
    r"\bepisode\b",
    r"\bnews footage\b",
)


def evaluate_rights(candidate: VideoCandidate) -> RightsResult:
    reasons: list[str] = []

    if candidate.license_decision == GateDecision.REJECT:
        return RightsResult(GateDecision.REJECT, ("License gate rejected the item.",))

    if not candidate.author:
        reasons.append("Author/uploader attribution is missing.")

    haystack = f"{candidate.title} {candidate.description or ''}".lower()
    for pattern in _RISK_PATTERNS:
        if re.search(pattern, haystack, flags=re.I):
            reasons.append(f"Possible third-party-content signal: {pattern}.")
            break

    if not candidate.license_url and not candidate.license_name:
        reasons.append("No machine-readable license evidence is present.")

    if reasons:
        return RightsResult(GateDecision.REVIEW, tuple(reasons))

    return RightsResult(GateDecision.PASS, ("No obvious v0.1 rights-risk signal detected.",))


def apply_rights_gate(candidate: VideoCandidate) -> RightsResult:
    result = evaluate_rights(candidate)
    candidate.rights_decision = result.decision
    candidate.rights_reasons = list(result.reasons)
    return result
