from copy import deepcopy
from datetime import datetime, timezone

import pytest

from viraltr_scout.campaigns import check_packet

NOW = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)


def approved_packet():
    packet = {key: "fixture evidence" for key in (
        "campaign_url", "owner", "source_url", "account_reference",
        "brief_evidence", "permission_evidence", "disclosure_text")}
    packet.update({key: True for key in (
        "campaign_open", "turkey_campaign_eligible", "kyc_approved",
        "bank_method_confirmed", "terms_approved_by_ozgur", "rights_verified",
        "account_requirements_met", "quality_review_passed", "rules_resolved")})
    packet.update(platform="tiktok", allowed_platforms=["tiktok"],
                  checked_at="2026-11-10T10:00:00+00:00",
                  valid_until="2026-11-11T10:00:00+00:00",
                  planned_operations=["trim"], operation_permissions={"trim": "written brief"},
                  draft_sha256="a" * 64)
    fingerprint = check_packet(packet, now=NOW)["packet_sha256"]
    packet["publication_approval"] = {"by": "Özgür", "packet_sha256": fingerprint,
                                      "evidence": "test approval"}
    return packet


def test_unknown_permissions_never_pass():
    assert check_packet({}, now=NOW)["status"] == "BLOCKED"


def test_review_is_manual_and_does_not_verify_income():
    result = check_packet(approved_packet(), now=NOW)
    assert result["blockers"] == []
    assert result["status"] == "READY_FOR_MANUAL_PUBLICATION"
    assert result["automatic_publication"] is False
    assert result["income_verified"] is False


@pytest.mark.parametrize("key,value", [
    ("turkey_campaign_eligible", False), ("kyc_approved", "true"),
    ("bank_method_confirmed", None), ("rules_resolved", False),
    ("platform", "youtube"), ("planned_operations", ["turkish_voiceover"]),
    ("valid_until", "2026-11-09T10:00:00+00:00"),
    ("checked_at", "2026-11-10T10:00:00"),
    ("draft_sha256", "not-a-hash"),
])
def test_unsafe_or_changed_packet_is_blocked(key, value):
    packet = deepcopy(approved_packet())
    packet[key] = value
    assert check_packet(packet, now=NOW)["status"] == "BLOCKED"


def test_approval_cannot_be_reused_after_account_or_brief_change():
    packet = approved_packet()
    packet["account_reference"] = "another account"
    assert "missing_or_stale_ozgur_publication_approval" in check_packet(
        packet, now=NOW)["blockers"]
