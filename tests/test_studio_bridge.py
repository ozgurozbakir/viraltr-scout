from pathlib import Path

from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.storage.sqlite import SQLiteStore
from viraltr_scout.studio.bridge import import_studio_feed, write_studio_feed
from viraltr_scout.studio.models import StudioStatus


def _candidate() -> VideoCandidate:
    item = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="bridge-1",
        title="Bridge candidate",
        source_url="https://example.test/video",
        author="Creator",
        license_name="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
    )
    item.license_decision = GateDecision.PASS
    item.rights_decision = GateDecision.PASS
    item.final_score = 68.0
    item.raw["license_evidence"] = {"captured_at": "2026-09-20T00:00:00Z"}
    return item


def test_feed_round_trip_into_local_queue(tmp_path: Path):
    feed = tmp_path / "studio-feed.json"
    write_studio_feed(feed, [_candidate()], notify_threshold=67.0)

    store = SQLiteStore(str(tmp_path / "local.sqlite3"))
    result = import_studio_feed(feed, store)

    assert result == {"found": 1, "imported": 1, "skipped_existing": 0}
    assert store.studio_job_count(StudioStatus.QUEUED) == 1

    second = import_studio_feed(feed, store)
    assert second == {"found": 1, "imported": 0, "skipped_existing": 1}
    assert store.studio_job_count(StudioStatus.QUEUED) == 1
    store.close()


def test_empty_feed_is_valid(tmp_path: Path):
    feed = tmp_path / "studio-feed.json"
    write_studio_feed(feed, [], notify_threshold=67.0)

    store = SQLiteStore(str(tmp_path / "local.sqlite3"))
    result = import_studio_feed(feed, store)

    assert result == {"found": 0, "imported": 0, "skipped_existing": 0}
    store.close()
