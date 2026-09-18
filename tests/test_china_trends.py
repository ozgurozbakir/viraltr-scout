from viraltr_scout.trends.base import ReuseRoute
from viraltr_scout.trends.collectors.bilibili import parse_bilibili_popular
from viraltr_scout.trends.collectors.douyin import parse_douyin_hot
from viraltr_scout.trends.collectors.kuaishou import parse_kuaishou_home


def test_bilibili_no_reprint_is_topic_only():
    payload = {
        "code": 0,
        "data": {
            "list": [
                {
                    "bvid": "BV1test",
                    "title": "热门视频",
                    "owner": {"name": "UP主"},
                    "stat": {"view": 123456},
                    "rights": {"no_reprint": 1},
                }
            ]
        },
    }
    signals = parse_bilibili_popular(payload)
    assert signals[0].route == ReuseRoute.TOPIC_ONLY
    assert signals[0].views == 123456


def test_douyin_hot_is_topic_only():
    payload = {
        "data": {
            "word_list": [
                {
                    "sentence_id": "123",
                    "word": "热门话题",
                    "position": 1,
                    "hot_value": 8000000,
                }
            ]
        }
    }
    signals = parse_douyin_hot(payload)
    assert signals[0].external_id == "123"
    assert signals[0].route == ReuseRoute.TOPIC_ONLY


def test_kuaishou_apollo_state_parses():
    state = {
        "defaultClient": {
            '$ROOT_QUERY.visionHotRank({"page":"home"})': {"items": [{"id": "Hot:1"}]},
            "Hot:1": {
                "id": "Hot:1",
                "name": "快手热门",
                "hotValue": "12.3万",
                "poster": "https://img.test/x?clientCacheKey=abc123",
            },
        }
    }
    import json
    html = f"<script>window.__APOLLO_STATE__={json.dumps(state)};(function(){{}})</script>"
    signals = parse_kuaishou_home(html)
    assert signals[0].external_id == "abc123"
    assert signals[0].metadata["hot_value"] == 123000
