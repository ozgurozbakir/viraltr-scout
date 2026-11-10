"""Offline pilot checklist. No downloading, paid providers, account linking or publishing.

Human-reviewed evidence is an assertion, not independent rights verification.
This module deliberately cannot feed campaigns into the CC-only Studio queue.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def check_packet(packet: dict, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    blockers: list[str] = []
    for key in ("campaign_url", "owner", "source_url", "platform", "account_reference",
                "brief_evidence", "permission_evidence", "disclosure_text"):
        if not isinstance(packet.get(key), str) or not packet[key].strip():
            blockers.append(f"missing:{key}")
    try:
        checked = datetime.fromisoformat(packet["checked_at"])
        expires = datetime.fromisoformat(packet["valid_until"])
        if checked.tzinfo is None or expires.tzinfo is None:
            raise ValueError("timezone required")
        if not checked <= now < expires:
            blockers.append("evidence_outside_validity_window")
    except (KeyError, TypeError, ValueError):
        blockers.append("invalid_evidence_dates")
    for key in ("campaign_open", "turkey_campaign_eligible", "kyc_approved",
                "bank_method_confirmed", "terms_approved_by_ozgur", "rights_verified",
                "account_requirements_met", "quality_review_passed", "rules_resolved"):
        if packet.get(key) is not True:
            blockers.append(f"not_confirmed:{key}")
    platforms = packet.get("allowed_platforms")
    if not isinstance(platforms, list) or packet.get("platform") not in platforms:
        blockers.append("platform_not_explicitly_permitted")
    operations = packet.get("planned_operations")
    permissions = packet.get("operation_permissions")
    if not isinstance(operations, list) or not operations:
        blockers.append("missing:planned_operations")
    elif not isinstance(permissions, dict):
        blockers.append("missing:operation_permissions")
    else:
        for operation in operations:
            if (not isinstance(operation, str) or not operation.strip()
                    or not isinstance(permissions.get(operation), str)
                    or not permissions[operation].strip()):
                blockers.append(f"operation_without_written_permission:{operation}")
    # Approval binds to the current brief, account, operations and exact final file hash.
    digest = packet.get("draft_sha256", "")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        char not in "0123456789abcdef" for char in digest
    ):
        blockers.append("invalid:draft_sha256")
    payload = {key: value for key, value in packet.items() if key != "publication_approval"}
    fingerprint = hashlib.sha256(json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    approval = packet.get("publication_approval")
    if not isinstance(approval, dict) or not (
        approval.get("by") == "Özgür"
        and approval.get("packet_sha256") == fingerprint
        and isinstance(approval.get("evidence"), str)
        and approval["evidence"].strip()
    ):
        blockers.append("missing_or_stale_ozgur_publication_approval")
    return {
        "status": "BLOCKED" if blockers else "READY_FOR_MANUAL_PUBLICATION",
        "blockers": blockers,
        "packet_sha256": fingerprint,
        "automatic_publication": False,
        "income_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8-sig"))
        if not isinstance(packet, dict):
            raise ValueError("Packet must be a JSON object")
        result = check_packet(packet)
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}))
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(2 if result["blockers"] else 0)


if __name__ == "__main__":
    main()
