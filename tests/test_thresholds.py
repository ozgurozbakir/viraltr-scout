from viraltr_scout.config import Settings
from viraltr_scout.models import Source, Track, VideoCandidate
from viraltr_scout.notifications.telegram import format_candidate


def test_default_thresholds(monkeypatch):
    monkeypatch.delenv("VIRALTR_NOTIFY_THRESHOLD", raising=False)
    monkeypatch.delenv("VIRALTR_QUEUE_THRESHOLD", raising=False)
    monkeypatch.delenv("VIRALTR_STRONG_THRESHOLD", raising=False)
    monkeypatch.delenv("VIRALTR_FINALIST_THRESHOLD", raising=False)
    settings = Settings.from_env(dry_run=True)
    assert settings.notify_threshold == 60.0
    assert settings.strong_threshold == 67.0
    assert settings.finalist_threshold == 72.0


def test_legacy_queue_threshold_still_sets_notify_threshold(monkeypatch):
    monkeypatch.delenv("VIRALTR_NOTIFY_THRESHOLD", raising=False)
    monkeypatch.setenv("VIRALTR_QUEUE_THRESHOLD", "68")
    settings = Settings.from_env(dry_run=True)
    assert settings.notify_threshold == 68.0


def _candidate(score: float) -> VideoCandidate:
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id=f"score-{score}",
        title="Candidate",
        source_url="https://example.test",
    )
    item.final_score = score
    return item


def test_candidate_labels():
    assert "ADAY" in format_candidate(
        _candidate(60.0),
        1,
        strong_threshold=67.0,
        finalist_threshold=72.0,
    )
    assert "GÜÇLÜ ADAY" in format_candidate(
        _candidate(67.0),
        1,
        strong_threshold=67.0,
        finalist_threshold=72.0,
    )
    assert "FINALIST" in format_candidate(
        _candidate(72.0),
        1,
        strong_threshold=67.0,
        finalist_threshold=72.0,
    )
