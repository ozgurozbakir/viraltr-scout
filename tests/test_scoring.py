from datetime import datetime, timedelta, timezone

from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.scoring import calculate_final_score, score_candidate_pre_youtube, score_channel_affinity
from viraltr_scout.youtube.competition import calculate_gap_score


def make_candidate():
    return VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="score",
        title="How machines work",
        source_url="https://example.test",
        author="Creator",
        published_at=datetime.now(timezone.utc) - timedelta(days=10),
        duration_seconds=300,
        license_name="CC BY",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        views_all_time=250_000,
        license_decision=GateDecision.PASS,
        rights_decision=GateDecision.PASS,
    )


def test_pre_score_is_bounded():
    item = make_candidate()
    score_candidate_pre_youtube(item)
    assert 0 <= item.pre_score <= 100


def test_gap_is_higher_when_no_turkish_results():
    assert calculate_gap_score(0, 0) > calculate_gap_score(5, 100_000)


def test_final_score_is_bounded():
    item = make_candidate()
    score_candidate_pre_youtube(item)
    item.turkey_gap_score = 90
    score = calculate_final_score(item)
    assert 0 <= score <= 100



def test_channel_affinity_prefers_robot_engineering_over_corporate_webinar():
    technical = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="technical",
        title="Amazing Robot Factory Engineering: How It Works",
        source_url="https://example.test/technical",
        description="A machine manufacturing process and invention.",
        raw={"discovery_route": "channel_query"},
    )
    corporate = VideoCandidate(
        source=Source.PEERTUBE,
        track=Track.VIRAL,
        external_id="corporate",
        title="Enterprise IT Strategy Webinar and Management Summit",
        source_url="https://example.test/corporate",
        description="Corporate business strategy panel discussion.",
    )

    assert score_channel_affinity(technical) >= 70
    assert score_channel_affinity(corporate) < 20


def test_final_score_formula_does_not_directly_include_channel_affinity():
    item = make_candidate()
    score_candidate_pre_youtube(item)
    item.turkey_gap_score = 80
    item.channel_affinity_score = 0
    score_without = calculate_final_score(item)

    item.channel_affinity_score = 100
    score_with = calculate_final_score(item)

    assert score_with == score_without
