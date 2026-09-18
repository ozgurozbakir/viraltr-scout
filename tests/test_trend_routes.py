from viraltr_scout.models import Source
from viraltr_scout.trends.base import ReuseRoute, TrendSignal, route_trend_signal


def test_unlicensed_creator_routes_to_permission_c():
    signal = TrendSignal(
        source=Source.BILIBILI,
        external_id="x",
        title="viral",
        source_url="https://example.test",
        creator="creator",
    )
    assert route_trend_signal(signal) == ReuseRoute.PERMISSION_C


def test_unowned_signal_is_topic_only():
    signal = TrendSignal(
        source=Source.DOUYIN,
        external_id="x",
        title="viral",
        source_url="https://example.test",
    )
    assert route_trend_signal(signal) == ReuseRoute.TOPIC_ONLY
