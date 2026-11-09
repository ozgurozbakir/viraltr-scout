"""Shorts plans and their performance log for the first-10 series (GOAL-015).

A plan states how one Short is made, and this module checks that the route is allowed:

* REMIX_IN_APP      - made by a human in the YouTube app with Remix (Cut/Green Screen/Collab) from the
                      official upload. Needs a footage record with remix_status AVAILABLE that someone
                      checked in the app (date + note). Nothing is downloaded or exported; Remix is
                      never a download permission.
* LICENSED_FOOTAGE  - real footage under written permission: both rights layers must pass.
* ORIGINAL_ANALYSIS - no match footage at all (own graphics, own narration).

Nothing here publishes. ``publish_allowed`` can only be true after a named human approval.
"""
from __future__ import annotations

from datetime import date

from .footage import UNKNOWN, require_reusable_footage, validate_footage_source
from .model import GoalError, production_gate

ROUTES = ("REMIX_IN_APP", "LICENSED_FOOTAGE", "ORIGINAL_ANALYSIS")
REVIEW = ("PENDING_HUMAN_REVIEW", "APPROVED", "REJECTED")
COPYRIGHT = ("NONE", "CLAIM_TRACK", "CLAIM_MONETIZED_BY_OWNER", "CLAIM_BLOCKED", "TAKEDOWN_STRIKE", UNKNOWN)
PLAN_FIELDS = ("goal_id", "route", "title", "duration_s", "source_video_url", "remix_checked_at", "remix_check_note",
               "review", "reviewer", "reviewed_at", "publish_allowed")
METRIC_INTS = ("views", "engaged_views", "subscribers_gained", "likes", "comments", "shares")
METRIC_FIELDS = ("video_id", "goal_id", "route", "published_at", "measured_at", *METRIC_INTS, "viewed_pct",
                 "avg_view_duration_s", "copyright_status")


def _day(value, name):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise GoalError(f"{name} must be an ISO date") from exc


def validate_short_plan(plan: dict, goal: dict, footage_records: list[dict]) -> dict:
    if not isinstance(plan, dict) or set(plan) != set(PLAN_FIELDS):
        raise GoalError(f"Short plan needs exactly these fields: {', '.join(PLAN_FIELDS)}")
    if plan["goal_id"] != goal.get("id"):
        raise GoalError("Short plan belongs to another goal")
    if plan["route"] not in ROUTES:
        raise GoalError(f"route must be one of {', '.join(ROUTES)}")
    if not isinstance(plan["title"], str) or not 5 <= len(plan["title"]) <= 100:
        raise GoalError("title must be 5..100 characters")
    if not isinstance(plan["duration_s"], (int, float)) or not 15 <= plan["duration_s"] <= 30:
        raise GoalError("duration_s must be 15..30 seconds")
    if plan["review"] not in REVIEW:
        raise GoalError(f"review must be one of {', '.join(REVIEW)}")
    if plan["publish_allowed"] is not False:
        if plan["publish_allowed"] is not True or plan["review"] != "APPROVED" or not plan["reviewer"]:
            raise GoalError("publish_allowed needs review APPROVED by a named reviewer")
        _day(plan["reviewed_at"], "reviewed_at")

    records = [validate_footage_source(r) for r in footage_records if r.get("goal_id") == goal.get("id")]
    if plan["route"] == "ORIGINAL_ANALYSIS":
        production_gate(goal, "original_graphics")
        if plan["source_video_url"] is not None:
            raise GoalError("ORIGINAL_ANALYSIS uses no match footage; source_video_url must be null")
        return plan

    match = [r for r in records if r["video_url"] == plan["source_video_url"]]
    if not match:
        raise GoalError("source_video_url must be one of this goal's footage records")
    record = match[0]
    if plan["route"] == "LICENSED_FOOTAGE":
        require_reusable_footage(goal, record)
        return plan
    # REMIX_IN_APP: availability must have been seen in the YouTube app, not assumed.
    if record["remix_status"] != "AVAILABLE" or record["production_eligibility"] != "REMIX_ROUTE_ONLY":
        raise GoalError("Remix not confirmed for this source (remix_status must be AVAILABLE after an in-app check)")
    _day(plan["remix_checked_at"], "remix_checked_at")
    if not isinstance(plan["remix_check_note"], str) or len(plan["remix_check_note"].strip()) < 10:
        raise GoalError("remix_check_note must say who checked Remix in the app and how")
    return plan


def validate_metrics_row(row: dict) -> dict:
    if not isinstance(row, dict) or set(row) != set(METRIC_FIELDS):
        raise GoalError(f"Metrics row needs exactly these fields: {', '.join(METRIC_FIELDS)}")
    if row["route"] not in ROUTES:
        raise GoalError("Unknown route")
    if _day(row["measured_at"], "measured_at") < _day(row["published_at"], "published_at"):
        raise GoalError("measured_at is before published_at")
    for name in METRIC_INTS:
        if not isinstance(row[name], int) or isinstance(row[name], bool) or row[name] < 0:
            raise GoalError(f"{name} must be a non-negative integer")
    if not isinstance(row["viewed_pct"], (int, float)) or not 0 <= row["viewed_pct"] <= 100:
        raise GoalError("viewed_pct must be 0..100")
    if not isinstance(row["avg_view_duration_s"], (int, float)) or row["avg_view_duration_s"] < 0:
        raise GoalError("avg_view_duration_s must be >= 0")
    if row["copyright_status"] not in COPYRIGHT:
        raise GoalError(f"copyright_status must be one of {', '.join(COPYRIGHT)}")
    return row


def summarize_metrics(rows: list[dict]) -> dict:
    """Latest row per video; subscribers per 1,000 views. No targets or forecasts."""
    latest: dict[str, dict] = {}
    for row in map(validate_metrics_row, rows):
        current = latest.get(row["video_id"])
        if current is None or row["measured_at"] >= current["measured_at"]:
            latest[row["video_id"]] = row
    videos = []
    for row in latest.values():
        per_k = round(1000 * row["subscribers_gained"] / row["views"], 2) if row["views"] else None
        engagement = round(100 * (row["likes"] + row["comments"]) / row["views"], 2) if row["views"] else None
        videos.append({"video_id": row["video_id"], "goal_id": row["goal_id"], "route": row["route"],
                       "views": row["views"], "subs_per_1000_views": per_k, "like_comment_rate_pct": engagement,
                       "viewed_pct": row["viewed_pct"], "copyright_status": row["copyright_status"]})
    views = sum(v["views"] for v in videos)
    subs = sum(latest[v["video_id"]]["subscribers_gained"] for v in videos)
    return {"videos": sorted(videos, key=lambda v: v["video_id"]), "total_views": views, "total_subscribers": subs,
            "subs_per_1000_views": round(1000 * subs / views, 2) if views else None,
            "with_copyright_action": [v["video_id"] for v in videos if v["copyright_status"] not in ("NONE", UNKNOWN)]}
