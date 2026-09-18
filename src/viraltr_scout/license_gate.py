from __future__ import annotations

import re
from dataclasses import dataclass

from .models import GateDecision, VideoCandidate


@dataclass(frozen=True, slots=True)
class LicenseResult:
    decision: GateDecision
    normalized_license: str
    reason: str


_CC0 = re.compile(r"creativecommons\.org/publicdomain/zero/", re.I)
_CC_BY = re.compile(r"creativecommons\.org/licenses/by/(?:1\.0|2\.0|2\.5|3\.0|4\.0)(?:/|$)", re.I)
_PD_MARK = re.compile(r"creativecommons\.org/publicdomain/mark/", re.I)


def evaluate_license(candidate: VideoCandidate) -> LicenseResult:
    name = (candidate.license_name or "").strip().lower()
    url = (candidate.license_url or "").strip().lower()
    combined = f"{name} {url}"

    if _CC0.search(combined) or re.search(r"\bcc0\b", name):
        return LicenseResult(
            GateDecision.PASS,
            "CC0",
            "CC0 is on the v0.1 commercial-adaptation allow-list.",
        )

    forbidden = (
        "by-nc",
        "by-nd",
        "by-sa",
        "noncommercial",
        "non-commercial",
        "no derivatives",
        "noderivatives",
        "sharealike",
        "share alike",
    )
    if any(token in combined for token in forbidden):
        return LicenseResult(
            GateDecision.REJECT,
            name or url or "unknown",
            "License is outside the v0.1 allow-list.",
        )

    if _CC_BY.search(combined) or re.fullmatch(
        r"(?:cc\s*)?attribution(?:\s+\d(?:\.\d)?)?|cc\s*by(?:\s+\d(?:\.\d)?)?",
        name,
        flags=re.I,
    ):
        return LicenseResult(
            GateDecision.PASS,
            "CC BY",
            "Commercial adaptation is allowed with attribution.",
        )

    if _PD_MARK.search(combined) or "public domain" in name:
        return LicenseResult(
            GateDecision.REVIEW,
            "Public Domain",
            "Public-domain status requires provenance/jurisdiction review.",
        )

    return LicenseResult(
        GateDecision.REJECT,
        name or url or "unknown",
        "No approved CC0/CC BY license was detected.",
    )


def apply_license_gate(candidate: VideoCandidate) -> LicenseResult:
    result = evaluate_license(candidate)
    candidate.license_decision = result.decision
    candidate.license_reason = result.reason
    return result
