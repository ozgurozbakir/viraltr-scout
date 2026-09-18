from viraltr_scout.license_gate import evaluate_license
from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate


def candidate(name=None, url=None):
    return VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="x",
        title="Example",
        source_url="https://example.test/x",
        license_name=name,
        license_url=url,
    )


def test_cc0_passes():
    result = evaluate_license(
        candidate("CC0", "https://creativecommons.org/publicdomain/zero/1.0/")
    )
    assert result.decision == GateDecision.PASS


def test_cc_by_passes():
    result = evaluate_license(
        candidate("Attribution 4.0", "https://creativecommons.org/licenses/by/4.0/")
    )
    assert result.decision == GateDecision.PASS


def test_cc_by_sa_rejected():
    result = evaluate_license(
        candidate("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/")
    )
    assert result.decision == GateDecision.REJECT


def test_nc_rejected():
    result = evaluate_license(candidate("CC BY-NC 4.0"))
    assert result.decision == GateDecision.REJECT


def test_public_domain_is_review():
    result = evaluate_license(candidate("Public Domain"))
    assert result.decision == GateDecision.REVIEW
