from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.rights_gate import evaluate_rights


def test_missing_author_goes_to_review():
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="1",
        title="Engineering explainer",
        source_url="https://example.test/1",
        license_name="CC BY",
        license_decision=GateDecision.PASS,
    )
    assert evaluate_rights(item).decision == GateDecision.REVIEW


def test_obvious_third_party_signal_goes_to_review():
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="2",
        title="Official movie trailer compilation",
        source_url="https://example.test/2",
        author="Uploader",
        license_name="CC BY",
        license_decision=GateDecision.PASS,
    )
    assert evaluate_rights(item).decision == GateDecision.REVIEW
