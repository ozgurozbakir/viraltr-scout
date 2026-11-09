"""GOAL-015: a Short's production route must match the recorded rights; metrics are plain and honest."""
import copy

import pytest

from viraltr_scout.goal_scout import GoalError
from viraltr_scout.goal_scout.footage import FIELDS, derive_eligibility
from viraltr_scout.goal_scout.shorts import PLAN_FIELDS, summarize_metrics, validate_metrics_row, validate_short_plan

from test_goal_scout_footage import _goal

YT = "https://www.youtube.com/watch?v=Vk-lkuG18jU"


def _record(**kw):
    rec = {k: "UNKNOWN" for k in FIELDS}
    rec.update(goal_id="test-goal-2018", video_url=YT, platform="YouTube", publisher="beIN SPORTS Türkiye",
               is_official_source="YES", rights_holder="beIN Media Group / Digiturk", license_type="CC BY 3.0 declared",
               research_status="PERMISSION_REQUIRED", remix_status="UNVERIFIED", shows_goal="YES", notes="-",
               checked_at="2026-11-09")
    rec.update(kw)
    rec["production_eligibility"] = derive_eligibility(rec)
    return rec


def _plan(**kw):
    plan = dict.fromkeys(PLAN_FIELDS)
    plan.update(goal_id="test-goal-2018", route="REMIX_IN_APP", title="Quaresma'nın dış ayak sihri", duration_s=24,
                source_video_url=YT, remix_checked_at=None, remix_check_note=None, review="PENDING_HUMAN_REVIEW",
                reviewer=None, reviewed_at=None, publish_allowed=False)
    plan.update(kw)
    return plan


def test_remix_route_needs_an_in_app_confirmation_not_an_assumption():
    goal = _goal()
    with pytest.raises(GoalError, match="Remix not confirmed"):
        validate_short_plan(_plan(), goal, [_record()])
    seen = _record(remix_status="AVAILABLE")
    with pytest.raises(GoalError, match="remix_checked_at"):
        validate_short_plan(_plan(), goal, [seen])
    ok = _plan(remix_checked_at="2026-11-10", remix_check_note="Özgür, Android app: Share > Remix > Cut visible")
    assert validate_short_plan(ok, goal, [seen])["route"] == "REMIX_IN_APP"


def test_licensed_route_needs_both_layers_and_original_route_uses_no_footage():
    goal = _goal()
    with pytest.raises(GoalError, match="not licensed"):
        validate_short_plan(_plan(route="LICENSED_FOOTAGE"), goal, [_record()])
    with pytest.raises(GoalError, match="footage records"):
        validate_short_plan(_plan(route="LICENSED_FOOTAGE", source_video_url="https://example.org/other"), goal, [_record()])
    with pytest.raises(GoalError, match="null"):
        validate_short_plan(_plan(route="ORIGINAL_ANALYSIS"), goal, [_record()])
    assert validate_short_plan(_plan(route="ORIGINAL_ANALYSIS", source_video_url=None), goal, [])["publish_allowed"] is False


def test_publish_needs_named_human_approval_and_length_is_15_to_30_s():
    goal = _goal()
    original = dict(route="ORIGINAL_ANALYSIS", source_video_url=None)
    with pytest.raises(GoalError, match="APPROVED"):
        validate_short_plan(_plan(**original, publish_allowed=True), goal, [])
    with pytest.raises(GoalError, match="APPROVED"):
        validate_short_plan(_plan(**original, publish_allowed=True, review="APPROVED"), goal, [])
    approved = _plan(**original, publish_allowed=True, review="APPROVED", reviewer="Özgür", reviewed_at="2026-11-12")
    assert validate_short_plan(approved, goal, [])["publish_allowed"] is True
    for bad in (14, 31):
        with pytest.raises(GoalError, match="15..30"):
            validate_short_plan(_plan(**original, duration_s=bad), goal, [])
    with pytest.raises(GoalError, match="another goal"):
        validate_short_plan(_plan(**original, goal_id="other"), goal, [])


def _row(**kw):
    row = dict(video_id="abc123", goal_id="test-goal-2018", route="ORIGINAL_ANALYSIS", published_at="2026-11-12",
               measured_at="2026-11-19", views=2000, engaged_views=1500, subscribers_gained=6, likes=80, comments=20,
               shares=5, viewed_pct=71.5, avg_view_duration_s=17.2, copyright_status="NONE")
    row.update(kw)
    return row


def test_metrics_are_validated_and_summarised_per_latest_row():
    rows = [_row(measured_at="2026-11-13", views=500, subscribers_gained=1), _row(),
            _row(video_id="def456", views=0, subscribers_gained=0, likes=0, comments=0, copyright_status="CLAIM_MONETIZED_BY_OWNER")]
    s = summarize_metrics(rows)
    assert s["total_views"] == 2000 and s["total_subscribers"] == 6 and s["subs_per_1000_views"] == 3.0
    first = next(v for v in s["videos"] if v["video_id"] == "abc123")
    assert first["like_comment_rate_pct"] == 5.0 and first["subs_per_1000_views"] == 3.0
    assert s["with_copyright_action"] == ["def456"]
    for bad in (dict(views=-1), dict(viewed_pct=120), dict(measured_at="2026-11-01"), dict(copyright_status="OK"),
                dict(likes=True)):
        with pytest.raises(GoalError):
            validate_metrics_row(_row(**bad))
    extra = _row(); extra["guaranteed_subs"] = 1000
    with pytest.raises(GoalError, match="exactly"):
        validate_metrics_row(copy.deepcopy(extra))
