from viraltr_scout.models import Source, Track, VideoCandidate
from viraltr_scout.youtube.semantic import build_semantic_queries, extract_keywords


def candidate(title: str, description: str = "") -> VideoCandidate:
    return VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="semantic",
        title=title,
        description=description,
        source_url="https://example.test/semantic",
    )


def test_semantic_queries_are_quota_bounded():
    queries = build_semantic_queries(
        candidate("How artificial intelligence changes factory safety"),
        max_queries=2,
    )
    assert len(queries) == 2


def test_known_domain_phrase_gets_turkish_variant():
    queries = build_semantic_queries(
        candidate("Artificial Intelligence in factories"),
        max_queries=2,
    )
    assert any("yapay zeka" in query.lower() for query in queries)


def test_keywords_remove_common_noise():
    keywords = extract_keywords("How the robot and the factory robot work", limit=4)
    folded = {keyword.lower() for keyword in keywords}
    assert "the" not in folded
    assert "robot" in folded
