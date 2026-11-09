"""Real-footage source records and the rights gate in front of Studio (GOAL-014, REAL FOOTAGE FIRST).

A footage source (where a goal's real broadcast clip can be seen) and the permission to reuse it are recorded
separately. Finding an official upload never implies reuse rights. Only a LICENSE_VERIFIED source whose scope
covers YouTube Shorts, commercial use, editing and audio, AND whose goal passes ``production_gate(...,
"licensed_footage")`` may ever be handed to a downloader or renderer. YouTube Remix is an in-app route only:
it is never a download or export permission. Nothing here downloads, contacts anyone or pays.
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit

from ..studio.eligibility import StudioEligibility, StudioRoute
from .model import GoalError, production_gate, url

UNKNOWN = "UNKNOWN"
RIGHTS_STATUSES = ("SOURCE_FOUND_RIGHTS_UNKNOWN", "PERMISSION_REQUIRED", "REMIX_ONLY", "LICENSE_VERIFIED", "REJECTED")
REMIX_STATUSES = ("UNVERIFIED", "AVAILABLE", "DISABLED", "NOT_APPLICABLE")
TRI = ("YES", "NO", UNKNOWN)
QUALITY = ("HIGH", "MEDIUM", "LOW", UNKNOWN)
ELIGIBILITY = ("PRODUCTION_ELIGIBLE", "REMIX_ROUTE_ONLY", "BLOCKED")
FIELDS = ("goal_id", "video_url", "platform", "publisher", "is_official_source", "rights_holder", "license_type",
          "commercial_reuse_allowed", "editing_allowed", "shorts_allowed", "audio_rights_status",
          "permission_evidence", "footage_quality", "duration", "resolution", "research_status",
          "production_eligibility", "remix_status", "shows_goal", "notes", "checked_at")


def _choice(record, name, allowed):
    if record.get(name) not in allowed:
        raise GoalError(f"{name} must be one of {', '.join(allowed)}")


def derive_eligibility(record: dict) -> str:
    """Eligibility follows from the evidence, never from a free-text claim."""
    if record["research_status"] == "LICENSE_VERIFIED":
        scoped = all(record[k] == "YES" for k in ("commercial_reuse_allowed", "editing_allowed", "shorts_allowed"))
        if scoped and record["audio_rights_status"] == "CLEARED" and record["permission_evidence"] != UNKNOWN:
            return "PRODUCTION_ELIGIBLE"
        return "BLOCKED"
    if record["remix_status"] == "AVAILABLE" and record["research_status"] in ("REMIX_ONLY", "SOURCE_FOUND_RIGHTS_UNKNOWN",
                                                                               "PERMISSION_REQUIRED"):
        return "REMIX_ROUTE_ONLY"
    return "BLOCKED"


def validate_footage_source(record: dict) -> dict:
    if not isinstance(record, dict) or set(record) != set(FIELDS):
        missing = sorted(set(FIELDS) - set(record or {}))
        extra = sorted(set(record or {}) - set(FIELDS))
        raise GoalError(f"Footage source fields mismatch; missing={missing} extra={extra}")
    for name in FIELDS:
        if not isinstance(record[name], str) or not record[name].strip():
            raise GoalError(f"{name} must be a non-empty string (use {UNKNOWN} when not known)")
    url(record["video_url"])
    if record["permission_evidence"] != UNKNOWN:
        url(record["permission_evidence"])
    _choice(record, "is_official_source", TRI)
    for name in ("commercial_reuse_allowed", "editing_allowed", "shorts_allowed"):
        _choice(record, name, TRI)
    _choice(record, "audio_rights_status", ("CLEARED", "NOT_CLEARED", UNKNOWN))
    _choice(record, "footage_quality", QUALITY)
    _choice(record, "research_status", RIGHTS_STATUSES)
    _choice(record, "remix_status", REMIX_STATUSES)
    _choice(record, "shows_goal", ("YES", "LIKELY", "UNCLEAR", "NO"))
    _choice(record, "production_eligibility", ELIGIBILITY)
    if record["research_status"] == "LICENSE_VERIFIED" and record["permission_evidence"] == UNKNOWN:
        raise GoalError("LICENSE_VERIFIED requires permission evidence")
    if record["research_status"] == "LICENSE_VERIFIED" and record["is_official_source"] != "YES":
        raise GoalError("LICENSE_VERIFIED requires the rights holder's official source")
    if record["production_eligibility"] != derive_eligibility(record):
        raise GoalError("production_eligibility does not follow from the recorded rights evidence")
    if record["platform"].lower() == "youtube" and urlsplit(record["video_url"]).hostname not in (
            "www.youtube.com", "youtube.com", "youtu.be", "m.youtube.com"):
        raise GoalError("YouTube platform requires a youtube.com URL")
    return record


def footage_eligibility(goal: dict, record: dict, *, territory: str = "TR") -> StudioEligibility:
    """Gate in front of any Studio download/render. Mirrors studio.eligibility; never mixes in channel fit."""
    validate_footage_source(record)
    if record["goal_id"] != goal.get("id"):
        raise GoalError("Footage source belongs to another goal")
    verdict = record["production_eligibility"]
    if verdict == "PRODUCTION_ELIGIBLE":
        # Both layers must agree: the source record AND the goal's own scoped written permission.
        production_gate(goal, "licensed_footage", territory=territory)
        return StudioEligibility(StudioRoute.REUSE_ALLOWED, True,
                                 "LICENSE_VERIFIED source and goal permission scope cover Shorts, commercial use, editing and audio.")
    if verdict == "REMIX_ROUTE_ONLY":
        return StudioEligibility(StudioRoute.TOPIC_ONLY, False,
                                 "YouTube Remix is an in-app route only; no download, export or external editing.")
    if record["research_status"] in ("SOURCE_FOUND_RIGHTS_UNKNOWN", "PERMISSION_REQUIRED"):
        return StudioEligibility(StudioRoute.NEEDS_PERMISSION, False,
                                 "Official footage found but reuse permission is not verified; request a licence first.")
    return StudioEligibility(StudioRoute.BLOCKED, False, "Footage rejected or not eligible.")


def require_reusable_footage(goal: dict, record: dict | None, *, territory: str = "TR") -> dict:
    """Raise unless this exact footage record may be reused for this goal (both rights layers)."""
    if record is None:
        raise GoalError("licensed_footage needs a LICENSE_VERIFIED footage record for this goal")
    eligibility = footage_eligibility(goal, record, territory=territory)
    if not eligibility.can_download_for_reuse:
        raise GoalError(f"Footage source not licensed for reuse ({eligibility.route.value}): {eligibility.reason}")
    return record


def load_footage_sources(text: str) -> list:
    data = json.loads(text)
    items = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(items, list) or len(items) > 2000:
        raise GoalError("Footage file needs a 'sources' list (max 2000)")
    seen = set()
    for item in items:
        validate_footage_source(item)
        key = (item["goal_id"], item["video_url"])
        if key in seen:
            raise GoalError("Duplicate footage source")
        seen.add(key)
    return items


def summarize(items) -> dict:
    groups = {"A": [], "B": [], "C": []}
    by_goal = {}
    for item in items:
        by_goal.setdefault(item["goal_id"], []).append(item)
    for goal_id, sources in by_goal.items():
        if any(s["production_eligibility"] == "PRODUCTION_ELIGIBLE" for s in sources):
            groups["A"].append(goal_id)
        elif any(s["is_official_source"] == "YES" and s["shows_goal"] in ("YES", "LIKELY") for s in sources):
            groups["B"].append(goal_id)
        else:
            groups["C"].append(goal_id)
    return groups
