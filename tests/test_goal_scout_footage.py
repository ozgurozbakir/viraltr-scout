import copy
import json

import pytest

from viraltr_scout.goal_scout import GoalError
from viraltr_scout.goal_scout.footage import (FIELDS, derive_eligibility, footage_eligibility, load_footage_sources,
                                              summarize, validate_footage_source)
from viraltr_scout.studio.eligibility import StudioRoute


def _src(**kw):
    rec = {k: "UNKNOWN" for k in FIELDS}
    rec.update(goal_id="test-goal-2018", video_url="https://beinsports.com.tr/lig/super-lig/goller/x", platform="beIN SPORTS TR web",
               publisher="beIN SPORTS Türkiye", is_official_source="YES", rights_holder="beIN Media Group / Digiturk",
               license_type="All rights reserved", research_status="SOURCE_FOUND_RIGHTS_UNKNOWN",
               remix_status="NOT_APPLICABLE", shows_goal="YES", notes="-", checked_at="2026-11-09")
    rec.update(kw)
    rec["production_eligibility"] = kw.get("production_eligibility", derive_eligibility(rec))
    return rec


def _goal(**rights):
    from viraltr_scout.goal_scout.model import CORE
    g = dict(schema_version=1, id="test-goal-2018", player="Test Oyuncu", team="A", opponent="B", competition="Süper Lig",
             season="2017-18", match_date="2018-02-25", minute="77", score_before="1-1", score_after="2-1",
             final_score="3-1", categories=["other"], description="Synthetic fixture, not research evidence",
             historical_significance="Test", sources=[],
             rights={"status": "NOT_CHECKED", "holder": None, "permission_evidence": None, "scope": {}},
             visual_suitability="licensed_footage", research_status="verified", production_status="RESEARCH",
             scoring={"aesthetic": 20, "historical": 10, "hook": 10, "story": 10, "av": None,
                      "reasons": {k: "Synthetic test" for k in ("aesthetic", "historical", "hook", "story")}},
             updated_at="2026-11-09T00:00:00+03:00", revision=0)
    for publisher, domain in (("Test A", "example.com"), ("Test B", "example.org")):
        g["sources"].append({"url": f"https://{domain}/t", "publisher": publisher, "accessed_at": g["updated_at"],
                             "claims": {k: g[k] for k in CORE}})
    if rights:
        g["rights"] = rights
    return g


def test_official_source_is_not_reuse_permission():
    rec = validate_footage_source(_src())
    assert rec["production_eligibility"] == "BLOCKED"
    elig = footage_eligibility({"id": "test-goal-2018"}, rec)
    assert elig.route == StudioRoute.NEEDS_PERMISSION and elig.can_download_for_reuse is False


def test_unknown_fields_must_be_explicit_and_fields_exact():
    rec = _src()
    rec["duration"] = ""
    with pytest.raises(GoalError, match="UNKNOWN"):
        validate_footage_source(rec)
    rec = _src()
    rec.pop("audio_rights_status")
    with pytest.raises(GoalError, match="missing"):
        validate_footage_source(rec)


def test_eligibility_cannot_be_claimed_without_evidence():
    rec = _src(production_eligibility="PRODUCTION_ELIGIBLE")
    with pytest.raises(GoalError, match="does not follow"):
        validate_footage_source(rec)
    with pytest.raises(GoalError, match="permission evidence"):
        validate_footage_source(_src(research_status="LICENSE_VERIFIED", commercial_reuse_allowed="YES",
                                     editing_allowed="YES", shorts_allowed="YES", audio_rights_status="CLEARED"))


def test_license_verified_but_narrow_scope_stays_blocked():
    rec = _src(research_status="LICENSE_VERIFIED", permission_evidence="https://example.org/licence.pdf",
               commercial_reuse_allowed="YES", editing_allowed="NO", shorts_allowed="YES", audio_rights_status="CLEARED")
    assert validate_footage_source(rec)["production_eligibility"] == "BLOCKED"
    assert footage_eligibility({"id": "test-goal-2018"}, rec).route == StudioRoute.BLOCKED


def test_remix_is_in_app_only_and_unverified_remix_is_not_assumed():
    rec = validate_footage_source(_src(platform="YouTube", video_url="https://www.youtube.com/watch?v=abc",
                                       remix_status="AVAILABLE"))
    assert rec["production_eligibility"] == "REMIX_ROUTE_ONLY"
    elig = footage_eligibility({"id": "test-goal-2018"}, rec)
    assert elig.can_download_for_reuse is False and "in-app" in elig.reason
    unverified = validate_footage_source(_src(platform="YouTube", video_url="https://www.youtube.com/watch?v=abc",
                                              remix_status="UNVERIFIED"))
    assert unverified["production_eligibility"] == "BLOCKED"


def test_youtube_platform_needs_youtube_url():
    with pytest.raises(GoalError, match="youtube.com"):
        validate_footage_source(_src(platform="YouTube", video_url="https://example.org/v"))


def test_production_needs_both_source_licence_and_goal_permission():
    rec = _src(research_status="LICENSE_VERIFIED", permission_evidence="https://example.org/licence.pdf",
               commercial_reuse_allowed="YES", editing_allowed="YES", shorts_allowed="YES", audio_rights_status="CLEARED")
    assert validate_footage_source(rec)["production_eligibility"] == "PRODUCTION_ELIGIBLE"
    goal = _goal()  # sample goal has no granted permission -> goal-level gate refuses
    with pytest.raises(GoalError, match="permission"):
        footage_eligibility(goal, rec)
    granted = _goal(status="PERMISSION_GRANTED", holder="beIN Media Group", permission_evidence="https://example.org/licence.pdf",
                    scope={"platform": "YouTube/Shorts", "commercial": True, "territories": ["TR"], "editing": True,
                           "audio_cleared": True, "commentary_cleared": True, "attribution": "beIN SPORTS",
                           "valid_from": "2026-01-01", "valid_until": "2099-12-31"})
    elig = footage_eligibility(granted, rec)
    assert elig.route == StudioRoute.REUSE_ALLOWED and elig.can_download_for_reuse is True
    with pytest.raises(GoalError, match="another goal"):
        footage_eligibility(dict(granted, id="other"), rec)


def test_load_and_group_sources():
    a = _src(goal_id="test-goal-2018")
    b = _src(goal_id="test-goal-2019", is_official_source="UNKNOWN", shows_goal="UNCLEAR", video_url="https://example.org/2")
    text = json.dumps({"sources": [a, b]})
    items = load_footage_sources(text)
    assert summarize(items) == {"A": [], "B": ["test-goal-2018"], "C": ["test-goal-2019"]}
    with pytest.raises(GoalError, match="Duplicate"):
        load_footage_sources(json.dumps({"sources": [a, copy.deepcopy(a)]}))
