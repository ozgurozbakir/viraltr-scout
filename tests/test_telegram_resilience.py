"""Telegram must never abort a Scout run, and must never post a message twice on purpose.

Regression for Daily Scout run 42621533548 (2026-11-09): httpx.ReadTimeout on the summary POST
crashed the job, so the Studio feed upload and the database cache save were skipped.
"""
import asyncio
import json

import httpx
import pytest

from viraltr_scout import pipeline
from viraltr_scout.__main__ import report_notification_status
from viraltr_scout.config import Settings
from viraltr_scout.models import Source, Track, VideoCandidate
from viraltr_scout.notifications.telegram import DeliveryResult, DeliveryStatus, TelegramNotifier
from viraltr_scout.storage.sqlite import SQLiteStore

TOKEN = "123456:test-only-token"


class _Calls:
    def __init__(self, *steps):
        self.steps = list(steps)
        self.count = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.count += 1
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if isinstance(step, type) and issubclass(step, Exception):
            raise step("simulated", request=request)
        if isinstance(step, httpx.Response):
            return step
        return httpx.Response(step, json={"ok": 200 <= step < 300})


def _send(*steps, max_attempts=3, max_retry_after=30.0):
    calls = _Calls(*steps)
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(calls)) as client:
            notifier = TelegramNotifier(client, TOKEN, "42", max_attempts=max_attempts,
                                        max_retry_after=max_retry_after, sleep=fake_sleep)
            return await notifier._send("hello")

    return asyncio.run(go()), calls.count, sleeps


def test_read_timeout_is_uncertain_and_never_retried():
    result, calls, sleeps = _send(httpx.ReadTimeout)
    assert result.status == DeliveryStatus.UNCERTAIN and result.error == "ReadTimeout"
    assert calls == 1 and sleeps == []


def test_dropped_connection_after_send_is_uncertain():
    result, calls, _ = _send(httpx.RemoteProtocolError)
    assert result.status == DeliveryStatus.UNCERTAIN and calls == 1


def test_server_error_is_uncertain_and_not_retried():
    result, calls, _ = _send(502)
    assert result.status == DeliveryStatus.UNCERTAIN and result.error == "HTTP 502" and calls == 1


def test_rate_limit_waits_retry_after_then_sends():
    limited = httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 3}})
    result, calls, sleeps = _send(limited, 200)
    assert result.status == DeliveryStatus.SENT and result.attempts == 2
    assert calls == 2 and sleeps == [3.0]


def test_rate_limit_too_long_or_exhausted_fails_without_duplicate():
    long_wait = httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 600}})
    result, calls, sleeps = _send(long_wait)
    assert result.status == DeliveryStatus.FAILED and calls == 1 and sleeps == []
    short = httpx.Response(429, headers={"Retry-After": "1"}, json={"ok": False})
    result, calls, sleeps = _send(short)
    assert result.status == DeliveryStatus.FAILED and result.error == "HTTP 429"
    assert calls == 3 and sleeps == [1.0, 1.0]


def test_connect_failure_is_retried_because_nothing_was_posted():
    result, calls, sleeps = _send(httpx.ConnectError, 200)
    assert result.status == DeliveryStatus.SENT and calls == 2 and sleeps == [2.0]
    result, calls, _ = _send(httpx.ConnectTimeout)
    assert result.status == DeliveryStatus.FAILED and result.attempts == 3 and calls == 3


def test_refusal_is_fatal_and_error_never_contains_the_token():
    result, calls, _ = _send(401)
    assert result.status == DeliveryStatus.FAILED and result.fatal and calls == 1
    bad_button = _send(httpx.Response(400, json={"ok": False, "description": "Bad Request: BUTTON_URL_INVALID"}))[0]
    assert bad_button.status == DeliveryStatus.FAILED and not bad_button.fatal  # one bad message, not a dead bot
    for steps in ((401,), (httpx.ReadTimeout,), (httpx.ConnectError,), (502,)):
        assert TOKEN not in str(_send(*steps)[0])


class _FakeNotifier:
    def __init__(self, outcomes):
        self.outcomes = dict(outcomes)
        self.sent: list[str] = []

    async def send_summary(self, **_):
        return self._result("summary")

    async def send_candidate(self, candidate, rank, **_):
        return self._result(candidate.key)

    def _result(self, key):
        self.sent.append(key)
        outcome = self.outcomes.get(key, DeliveryResult(DeliveryStatus.SENT, 1))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _candidate(external_id: str) -> VideoCandidate:
    return VideoCandidate(source=Source.WIKIMEDIA, external_id=external_id, title=f"Clip {external_id}",
                          source_url=f"https://commons.wikimedia.org/wiki/File:{external_id}.webm",
                          track=Track.VIRAL)


def _deliver(notifier, store, notified, **kw):
    return asyncio.run(pipeline.deliver_notifications(
        notifier, store, summary_kwargs={}, notified=notified,
        strong_threshold=67.0, finalist_threshold=72.0, day="2026-11-09", **kw))


def test_uncertain_summary_does_not_block_candidates_and_rerun_does_not_duplicate(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    a, b = _candidate("a"), _candidate("b")
    first = _FakeNotifier({"summary": DeliveryResult(DeliveryStatus.UNCERTAIN, 1, "ReadTimeout")})
    report = _deliver(first, store, [a, b])
    assert first.sent == ["summary", a.key, b.key]
    assert report["status"] == "UNCERTAIN"

    rerun = _FakeNotifier({})
    report = _deliver(rerun, store, [a, b])
    assert rerun.sent == []  # SENT and possibly-posted messages are not sent twice the same day
    assert {m["status"] for m in report["messages"]} == {"SKIPPED"}

    forced = _FakeNotifier({})
    _deliver(forced, store, [a, b], resend=True)
    assert forced.sent == ["summary", a.key, b.key]
    store.close()


def test_failed_message_is_retried_on_a_rerun(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    a = _candidate("a")
    _deliver(_FakeNotifier({a.key: DeliveryResult(DeliveryStatus.FAILED, 3, "ConnectError")}), store, [a])
    rerun = _FakeNotifier({})
    assert _deliver(rerun, store, [a])["status"] == "SENT"
    assert rerun.sent == [a.key]
    store.close()


def test_fatal_refusal_or_outage_stops_the_rest_and_reports_failure(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    cands = [_candidate(x) for x in "abc"]
    fatal = _FakeNotifier({"summary": DeliveryResult(DeliveryStatus.FAILED, 1, "HTTP 401", fatal=True)})
    report = _deliver(fatal, store, cands)
    assert fatal.sent == ["summary"] and report["status"] == "FAILED"
    assert [m["status"] for m in report["messages"]] == ["FAILED", "SKIPPED", "SKIPPED", "SKIPPED"]

    store2 = SQLiteStore(str(tmp_path / "db2.sqlite3"))
    down = _FakeNotifier({k: DeliveryResult(DeliveryStatus.UNCERTAIN, 1, "ReadTimeout")
                          for k in ["summary"] + [c.key for c in cands]})
    report = _deliver(down, store2, cands)
    assert down.sent == ["summary", cands[0].key] and report["status"] == "FAILED"
    store.close()
    store2.close()


def test_notifier_bug_is_contained(tmp_path):
    store = SQLiteStore(str(tmp_path / "db.sqlite3"))
    report = _deliver(_FakeNotifier({"summary": ValueError("boom")}), store, [])
    assert report["status"] == "FAILED" and "ValueError" in report["messages"][0]["error"]
    store.close()


class _NoCandidates:
    def __init__(self, *args, **kwargs):
        pass

    async def collect(self, limit):
        return []


class _BrokenCollector(_NoCandidates):
    async def collect(self, limit):
        raise httpx.ConnectTimeout("collector down")


def test_scan_finishes_and_writes_studio_feed_when_telegram_times_out(tmp_path, monkeypatch):
    for name in ("PeerTubeCollector", "WikimediaCollector", "BilibiliTrendCollector",
                 "DouyinTrendCollector", "KuaishouTrendCollector"):
        monkeypatch.setattr(pipeline, name, _NoCandidates)
    monkeypatch.setattr(pipeline, "InternetArchiveCollector", _BrokenCollector)
    telegram_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.telegram.org"  # no other network in this test
        telegram_calls.append(request)
        raise httpx.ReadTimeout("simulated", request=request)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(pipeline.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    db = tmp_path / "data" / "viraltr.sqlite3"
    settings = Settings(youtube_api_key=None, telegram_bot_token=TOKEN, telegram_chat_id="42", db_path=str(db),
                        collector_limit=5, trend_limit=5, youtube_top_n=5, notify_top_n=3,
                        notify_threshold=60.0, strong_threshold=67.0, finalist_threshold=72.0,
                        peertube_instances=())

    summary = asyncio.run(pipeline.run(settings))

    assert summary["telegram"]["status"] == "UNCERTAIN" and len(telegram_calls) == 1
    feed = json.loads((db.parent / "studio-feed.json").read_text(encoding="utf-8"))
    assert feed["candidates"] == []
    store = SQLiteStore(str(db))
    assert store.notification_status(summary["telegram"]["day"], "summary", "summary") == "UNCERTAIN"
    store.close()

    rerun = asyncio.run(pipeline.run(settings))  # same day: the possibly-posted summary is not re-sent
    assert len(telegram_calls) == 1 and rerun["telegram"]["status"] == "SENT"


@pytest.mark.parametrize("status,warns", [("FAILED", True), ("UNCERTAIN", True), ("SENT", False), (None, False)])
def test_status_is_exported_to_github_actions(tmp_path, capsys, status, warns):
    out, step = tmp_path / "out.txt", tmp_path / "summary.md"
    summary = {"telegram": {"status": status, "messages": [{"kind": "summary", "status": status}]}} if status else {}
    env = {"GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(step), "GITHUB_ACTIONS": "true"}
    assert report_notification_status(summary, environ=env) == (status or "DISABLED")
    assert out.read_text(encoding="utf-8") == f"telegram_status={status or 'DISABLED'}\n"
    assert step.read_text(encoding="utf-8").startswith(f"### Telegram: {status or 'DISABLED'}")
    assert ("::warning" in capsys.readouterr().out) is warns

