"""Licence allow-list for automatic reuse: CC0 and CC BY only.

Order matters. A restriction anywhere in the evidence (NC, ND, SA) rejects first, so a CC0 or CC BY
mention can never outvote it. Licence URLs count only on the creativecommons.org host. When the
name and the URL point to different licences, or a CC name comes with a non-CC licence URL, the
item goes to human REVIEW instead of PASS.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .models import GateDecision, VideoCandidate


@dataclass(frozen=True, slots=True)
class LicenseResult:
    decision: GateDecision
    normalized_license: str
    reason: str


_CC_HOST = r"^(?:https?:)?//(?:www\.)?creativecommons\.org/"
_CC0_URL = re.compile(_CC_HOST + r"publicdomain/zero/", re.I)
_CC_BY_URL = re.compile(_CC_HOST + r"licenses/by/(?:(?:1\.0|2\.0|2\.5|3\.0|4\.0)(?:/|$)|$)", re.I)
_PD_MARK_URL = re.compile(_CC_HOST + r"publicdomain/mark/", re.I)
_ANY_CC_URL = re.compile(_CC_HOST, re.I)

_CC0_NAME = re.compile(r"cc\s*0(?:\s*1\.0)?(?:\s+universal)?|cc\s*zero|creative\s+commons\s+zero(?:\s+1\.0)?", re.I)
_CC_BY_NAME = re.compile(
    r"(?:cc\s*)?attribution(?:\s+\d(?:\.\d)?)?(?:\s+international)?"
    r"|cc[\s-]*by(?:[\s-]+\d(?:\.\d)?)?(?:\s+international)?"
    r"|creative\s+commons\s+attribution(?:\s+\d(?:\.\d)?)?(?:\s+international)?",
    re.I,
)

_FORBIDDEN = (
    "by-nc",
    "by-nd",
    "by-sa",
    "by nc",
    "by nd",
    "by sa",
    "noncommercial",
    "non-commercial",
    "non commercial",
    "no derivatives",
    "noderivatives",
    "noderivs",
    "sharealike",
    "share alike",
    "share-alike",
)


def _url_family(url: str) -> str | None:
    if not url:
        return None
    if _CC0_URL.search(url):
        return "CC0"
    if _CC_BY_URL.search(url):
        return "CC BY"
    if _PD_MARK_URL.search(url):
        return "PD"
    if _ANY_CC_URL.search(url):
        return "OTHER_CC"
    return "NON_CC"


def _name_family(name: str) -> str | None:
    if not name:
        return None
    if _CC0_NAME.fullmatch(name):
        return "CC0"
    if _CC_BY_NAME.fullmatch(name):
        return "CC BY"
    if "public domain" in name:
        return "PD"
    return None


def evaluate_license_text(license_name: str | None, license_url: str | None) -> LicenseResult:
    name = " ".join((license_name or "").split()).lower()
    url = (license_url or "").strip().lower()
    combined = f"{name} {url}"

    if any(token in combined for token in _FORBIDDEN):
        return LicenseResult(GateDecision.REJECT, name or url or "unknown", "License is outside the v0.1 allow-list.")

    from_name, from_url = _name_family(name), _url_family(url)
    if from_name in ("CC0", "CC BY") and from_url not in (None, from_name):
        return LicenseResult(
            GateDecision.REVIEW,
            from_name,
            f"License name says {from_name} but the license URL does not; needs human review.",
        )

    family = from_url if from_url in ("CC0", "CC BY") else from_name
    if family == "CC0":
        return LicenseResult(GateDecision.PASS, "CC0", "CC0 is on the v0.1 commercial-adaptation allow-list.")
    if family == "CC BY":
        return LicenseResult(GateDecision.PASS, "CC BY", "Commercial adaptation is allowed with attribution.")
    if from_url == "PD" or from_name == "PD":
        return LicenseResult(
            GateDecision.REVIEW,
            "Public Domain",
            "Public-domain status requires provenance/jurisdiction review.",
        )
    return LicenseResult(GateDecision.REJECT, name or url or "unknown", "No approved CC0/CC BY license was detected.")


def evaluate_license(candidate: VideoCandidate) -> LicenseResult:
    return evaluate_license_text(candidate.license_name, candidate.license_url)


def apply_license_gate(candidate: VideoCandidate) -> LicenseResult:
    result = evaluate_license(candidate)
    candidate.license_decision = result.decision
    candidate.license_reason = result.reason
    return result
