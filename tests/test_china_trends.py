from viraltr_scout.trends.base import ReuseRoute
from viraltr_scout.trends.collectors.bilibili import (
    parse_bilibili_popular,
    parse_dailyhot_bilibili,
)
from viraltr_scout.trends.collectors.douyin import parse_douyin_hot
from viraltr_scout.trends.collectors.kuaishou import (
    parse_dailyhot_kuaishou,
    parse_kuaishou_graphql,
    parse_kuaishou_home,
)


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


def test_bilibili_dailyhot_fallback_is_topic_only():
    signals = parse_dailyhot_bilibili(
        {
            "data": [
                {
                    "id": "BVx",
                    "title": "热门",
                    "hot": 999,
                    "url": "https://b23.tv/BVx",
                }
            ]
        }
    )
    assert signals[0].external_id == "BVx"
    assert signals[0].route == ReuseRoute.TOPIC_ONLY
    assert signals[0].metadata["provenance"] == "dailyhot_public_fallback"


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


def test_kuaishou_graphql_parses():
    payload = {
        "data": {
            "visionHotRank": {
                "items": [
                    {
                        "id": "hot-1",
                        "name": "快手热门",
                        "hotValue": "12.3万",
                        "photoIds": ["photo123"],
                    }
                ]
            }
        }
    }
    signals = parse_kuaishou_graphql(payload)
    assert signals[0].external_id == "photo123"
    assert signals[0].metadata["hot_value"] == 123000
    assert signals[0].metadata["provenance"] == "kuaishou_graphql"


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


def test_kuaishou_dailyhot_fallback_parses():
    signals = parse_dailyhot_kuaishou(
        {
            "data": [
                {
                    "id": "ks1",
                    "title": "快手热榜",
                    "hot": 123000,
                    "url": "https://www.kuaishou.com/short-video/ks1",
                }
            ]
        }
    )
    assert signals[0].external_id == "ks1"
    assert signals[0].route == ReuseRoute.TOPIC_ONLY
    assert signals[0].metadata["hot_value"] == 123000
