from viraltr_scout.dedupe import dedupe_candidates
from viraltr_scout.models import Source, Track, VideoCandidate


def make(source: Source, external_id: str, title: str, views: int):
    return VideoCandidate(
        source=source,
        track=Track.VIRAL,
        external_id=external_id,
        title=title,
        source_url=f"https://example.test/{external_id}",
        views_all_time=views,
    )


def test_cross_source_exact_topic_dedupe_prefers_more_views():
    candidates = [
        make(Source.PEERTUBE, "1", "Amazing Robot Factory", 100),
        make(Source.VIMEO, "2", "Amazing Robot Factory", 500),
    ]
    result = dedupe_candidates(candidates)
    assert len(result) == 1
    assert result[0].views_all_time == 500
