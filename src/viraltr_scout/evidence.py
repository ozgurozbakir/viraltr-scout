from __future__ import annotations

from datetime import datetime, timezone

from .models import VideoCandidate


def capture_license_evidence(candidate: VideoCandidate) -> None:
    candidate.raw["license_evidence"] = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "source": candidate.source.value,
        "source_url": candidate.source_url,
        "author": candidate.author,
        "license_name": candidate.license_name,
        "license_url": candidate.license_url,
        "license_decision": (
            candidate.license_decision.value if candidate.license_decision else None
        ),
        "license_reason": candidate.license_reason,
        "rights_decision": (
            candidate.rights_decision.value if candidate.rights_decision else None
        ),
        "rights_reasons": list(candidate.rights_reasons),
    }
