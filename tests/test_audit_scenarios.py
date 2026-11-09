"""SYS-005 audit scenarios that had no direct test: Studio sync outage and duplicate feed entries."""
import json
from pathlib import Path

import httpx

from viraltr_scout.models import GateDecision, Source, Track, VideoCandidate
from viraltr_scout.storage.sqlite import SQLiteStore
from viraltr_scout.studio import auto_cli
from viraltr_scout.studio.bridge import import_studio_feed, write_studio_feed
from viraltr_scout.studio.models import StudioStatus


def _candidate(external_id: str) -> VideoCandidate:
    item = VideoCandidate(source=Source.PEERTUBE, track=Track.VIRAL, external_id=external_id, title="Example",
                          source_url=f"https://example.test/{external_id}", license_name="CC BY 4.0",
                          license_url="https://creativecommons.org/licenses/by/4.0/")
    item.license_decision = GateDecision.PASS
    item.rights_decision = GateDecision.PASS
    return item


class _OneViralClip:
    def __init__(self, *args, **kwargs):
        pass

    async def collect(self, limit):
        item = VideoCandidate(source=Source.WIKIMEDIA, track=Track.VIRAL, external_id="clip-1",
                              title="Amazing glacier timelapse", source_url="https://commons.wikimedia.org/wiki/File:x.webm",
                              author="Uploader", license_name="CC BY 4.0",
                              license_url="https://creativecommons.org/licenses/by/4.0/", views_all_time=900000)
        return [item]


class _Nothing(_OneViralClip):
    async def collect(self, limit):
        return []


def test_broken_youtube_response_is_skipped_and_never_logs_the_key(tmp_path, monkeypatch, capsys):
    import asyncio

    from viraltr_scout import pipeline
    from viraltr_scout.config import Settings

    monkeypatch.setattr(pipeline, "WikimediaCollector", _OneViralClip)
    for name in ("PeerTubeCollector", "InternetArchiveCollector", "BilibiliTrendCollector",
                 "DouyinTrendCollector", "KuaishouTrendCollector"):
        monkeypatch.setattr(pipeline, name, _Nothing)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.googleapis.com"
        seen.append(request.url.path)
        return httpx.Response(200, text="<html>not json</html>")

    real_client = httpx.AsyncClient
    monkeypatch.setattr(pipeline.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    secret = "AIza-test-only-not-a-real-key"
    settings = Settings(youtube_api_key=secret, telegram_bot_token=None, telegram_chat_id=None,
                        db_path=str(tmp_path / "data" / "viraltr.sqlite3"), collector_limit=5, trend_limit=5,
                        youtube_top_n=5, notify_top_n=3, notify_threshold=60.0, strong_threshold=67.0,
                        finalist_threshold=72.0, peertube_instances=())
    summary = asyncio.run(pipeline.run(settings))
    out = capsys.readouterr().out
    assert summary["viral_pass"] == 1 and seen and "[youtube] wikimedia:clip-1: JSONDecodeError" in out
    assert summary["youtube_analyzed"] == 0 and summary["telegram"]["status"] == "DISABLED"
    assert secret not in out


def test_studio_sync_outage_does_not_stop_the_worker(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def offline(**_):
        raise httpx.ConnectError("simulated GitHub outage")

    monkeypatch.setattr(auto_cli, "sync_latest_artifact", offline)
    result = auto_cli.run_auto(repo="owner/repo", db_path=tmp_path / "viraltr.sqlite3", work_dir=tmp_path / "studio",
                               inbox_dir=tmp_path / "inbox", max_jobs=0, max_productions=0, do_sync=True,
                               do_produce=False)
    assert result["sync"] is None and result["sync_error"].startswith("ConnectError")
    assert result["processing_errors"] == []


def test_same_candidate_twice_in_one_feed_and_across_days_is_queued_once(tmp_path: Path):
    feed = tmp_path / "studio-feed.json"
    write_studio_feed(feed, [_candidate("a"), _candidate("a"), _candidate("b")], notify_threshold=60.0)
    store = SQLiteStore(str(tmp_path / "local.sqlite3"))
    first = import_studio_feed(feed, store)
    again = import_studio_feed(feed, store)
    assert first == {"found": 3, "imported": 2, "skipped_existing": 1}
    assert again == {"found": 3, "imported": 0, "skipped_existing": 3}
    assert store.studio_job_count(StudioStatus.QUEUED) == 2
    store.close()
    assert json.loads(feed.read_text(encoding="utf-8"))["schema_version"] == 1
