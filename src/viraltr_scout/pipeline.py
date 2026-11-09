from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from .collectors.internet_archive import InternetArchiveCollector
from .collectors.peertube import PeerTubeCollector
from .collectors.wikimedia import WikimediaCollector
from .config import Settings
from .dedupe import dedupe_candidates
from .evidence import capture_license_evidence
from .license_gate import apply_license_gate
from .models import GateDecision, Track, VideoCandidate
from .notifications.telegram import DeliveryResult, DeliveryStatus, TelegramNotifier, format_candidate
from .rights_gate import apply_rights_gate
from .scoring import calculate_final_score, score_candidate_pre_youtube
from .storage.sqlite import SQLiteStore
from .studio.bridge import write_studio_feed
from .studio.eligibility import candidate_studio_eligibility
from .studio.models import StudioStatus
from .trends.base import TrendSignal
from .trends.collectors.bilibili import BilibiliTrendCollector
from .trends.collectors.douyin import DouyinTrendCollector
from .trends.collectors.kuaishou import KuaishouTrendCollector
from .youtube.competition import YouTubeCompetitionChecker, YouTubeQuotaExceeded


async def run(settings: Settings, *, skip_youtube: bool = False) -> dict[str, object]:
    timeout = httpx.Timeout(30.0, connect=15.0)
    headers = {"User-Agent": "ViralTRScoutBot/0.3 (https://github.com/ozgurozbakir/viraltr-scout)"}

    async with httpx.AsyncClient(
        timeout=timeout,
        headers=headers,
        follow_redirects=True,
    ) as client:
        collectors = [
            PeerTubeCollector(client, settings.peertube_instances),
            InternetArchiveCollector(client),
            WikimediaCollector(client),
        ]
        trend_collectors = {
            "bilibili": BilibiliTrendCollector(client),
            "douyin": DouyinTrendCollector(client),
            "kuaishou": KuaishouTrendCollector(client),
        }

        candidate_batches, trend_batches = await asyncio.gather(
            asyncio.gather(
                *[_safe_collect(collector.collect(settings.collector_limit)) for collector in collectors]
            ),
            asyncio.gather(
                *[
                    _safe_trend_collect(name, collector.collect(settings.trend_limit))
                    for name, collector in trend_collectors.items()
                ]
            ),
        )

        candidates = dedupe_candidates(
            [item for batch in candidate_batches for item in batch]
        )
        trend_signals: list[TrendSignal] = []
        trend_failures: list[str] = []
        trend_counts: dict[str, int] = {}
        for source_name, signals, failed in trend_batches:
            trend_counts[source_name] = len(signals)
            trend_signals.extend(signals)
            if failed:
                trend_failures.append(source_name)

        trend_signals.sort(
            key=lambda item: item.velocity_score or 0.0,
            reverse=True,
        )

        store = SQLiteStore(settings.db_path)
        try:
            for signal in trend_signals:
                store.upsert_trend(signal)

            for candidate in candidates:
                apply_license_gate(candidate)
                apply_rights_gate(candidate)
                capture_license_evidence(candidate)
                score_candidate_pre_youtube(candidate)
                store.upsert(candidate)

            viral = [
                candidate
                for candidate in candidates
                if candidate.track == Track.VIRAL
                and candidate.license_decision == GateDecision.PASS
                and candidate.rights_decision == GateDecision.PASS
            ]
            viral.sort(key=lambda item: item.pre_score, reverse=True)
            youtube_queue = viral[: settings.youtube_top_n]

            quota_exhausted = False
            youtube_search_calls = 0

            if youtube_queue and settings.youtube_api_key and not skip_youtube:
                checker = YouTubeCompetitionChecker(
                    client,
                    settings.youtube_api_key,
                    max_queries=2,
                )
                for candidate in youtube_queue:
                    try:
                        result = await checker.analyze(candidate)
                    except YouTubeQuotaExceeded as exc:
                        quota_exhausted = True
                        print(f"[youtube-quota] stopping analysis: {exc}")
                        break
                    except (httpx.HTTPError, ValueError) as exc:
                        # Type and status only: httpx messages carry the request URL, which holds key=.
                        status = getattr(getattr(exc, "response", None), "status_code", None)
                        print(f"[youtube] {candidate.key}: {type(exc).__name__}" + (f" HTTP {status}" if status else ""))
                        continue

                    youtube_search_calls += result.search_calls
                    candidate.turkey_gap_score = result.gap_score
                    candidate.youtube_turkish_results = result.turkish_results
                    candidate.youtube_max_turkish_views = result.max_turkish_views
                    candidate.youtube_queries = list(result.queries)
                    candidate.raw["youtube_competition"] = {
                        "queries": list(result.queries),
                        "turkish_results": result.turkish_results,
                        "max_turkish_views": result.max_turkish_views,
                        "gap_score": result.gap_score,
                        "search_calls": result.search_calls,
                    }
                    calculate_final_score(candidate)
                    store.upsert(candidate)

            analyzed = [
                candidate
                for candidate in youtube_queue
                if candidate.final_score is not None
            ]
            analyzed.sort(key=lambda item: item.final_score or 0.0, reverse=True)

            notified = [
                candidate
                for candidate in analyzed
                if (candidate.final_score or 0.0) >= settings.notify_threshold
            ][: settings.notify_top_n]

            strong_candidates = [
                candidate
                for candidate in analyzed
                if (candidate.final_score or 0.0) >= settings.strong_threshold
            ]

            finalists = [
                candidate
                for candidate in analyzed
                if (candidate.final_score or 0.0) >= settings.finalist_threshold
            ]

            watchlist = [
                candidate
                for candidate in analyzed
                if (candidate.final_score or 0.0) < settings.notify_threshold
            ][:3]

            studio_enqueued = 0
            studio_feed_candidates: list[VideoCandidate] = []
            for candidate in notified:
                eligibility = candidate_studio_eligibility(candidate)
                if eligibility.can_download_for_reuse:
                    studio_feed_candidates.append(candidate)
                    if store.enqueue_studio(candidate):
                        studio_enqueued += 1
            studio_queue_total = store.studio_job_count(StudioStatus.QUEUED)

            studio_feed_path = Path(settings.db_path).parent / "studio-feed.json"
            write_studio_feed(
                studio_feed_path,
                studio_feed_candidates,
                notify_threshold=settings.notify_threshold,
            )

            asset_pass_or_review = sum(
                1
                for item in candidates
                if item.track == Track.ASSET
                and item.license_decision in (GateDecision.PASS, GateDecision.REVIEW)
            )
            top_score = analyzed[0].final_score if analyzed else None

            summary: dict[str, object] = {
                "collected": len(candidates),
                "viral_pass": len(viral),
                "youtube_analyzed": len(analyzed),
                "youtube_search_calls": youtube_search_calls,
                "quota_exhausted": quota_exhausted,
                "notified": len(notified),
                "strong_candidates": len(strong_candidates),
                "finalists": len(finalists),
                "studio_enqueued": studio_enqueued,
                "studio_queue_total": studio_queue_total,
                "studio_feed_candidates": len(studio_feed_candidates),
                "asset_pass_or_review": asset_pass_or_review,
                "database_total": store.count(),
                "trend_signals": len(trend_signals),
                "trend_database_total": store.trend_count(),
                "trend_counts": trend_counts,
                "trend_failures": trend_failures,
            }

            # Report the scan before any notification: a Telegram failure must not hide what was found.
            if trend_signals:
                print(
                    "[trend-top-5]",
                    [
                        {
                            "source": item.source.value,
                            "title": item.title[:80],
                            "velocity": item.velocity_score,
                            "route": item.route.value,
                        }
                        for item in trend_signals[:5]
                    ],
                )

            if analyzed:
                preview = [
                    {
                        "title": item.title[:80],
                        "score": item.final_score,
                        "gap": item.turkey_gap_score,
                        "queries": item.youtube_queries,
                    }
                    for item in analyzed[:5]
                ]
                print("[top-5]", preview)

            print("[summary]", summary, flush=True)

            if (
                settings.telegram_bot_token
                and settings.telegram_chat_id
                and not settings.dry_run
            ):
                notifier = TelegramNotifier(
                    client,
                    settings.telegram_bot_token,
                    settings.telegram_chat_id,
                )
                summary_kwargs = dict(
                    collected=int(summary["collected"]),
                    viral_pass=int(summary["viral_pass"]),
                    youtube_analyzed=int(summary["youtube_analyzed"]),
                    youtube_search_calls=int(summary["youtube_search_calls"]),
                    quota_exhausted=bool(summary["quota_exhausted"]),
                    notified=int(summary["notified"]),
                    strong_candidates=int(summary["strong_candidates"]),
                    finalists=int(summary["finalists"]),
                    notify_threshold=settings.notify_threshold,
                    strong_threshold=settings.strong_threshold,
                    finalist_threshold=settings.finalist_threshold,
                    studio_enqueued=int(summary["studio_enqueued"]),
                    studio_queue_total=int(summary["studio_queue_total"]),
                    asset_pass_or_review=int(summary["asset_pass_or_review"]),
                    top_score=top_score,
                    watchlist=watchlist,
                    trend_counts=trend_counts,
                    trend_failures=trend_failures,
                    top_trends=trend_signals[:5],
                )
                summary["telegram"] = await deliver_notifications(
                    notifier,
                    store,
                    summary_kwargs=summary_kwargs,
                    notified=notified,
                    strong_threshold=settings.strong_threshold,
                    finalist_threshold=settings.finalist_threshold,
                    resend=settings.telegram_resend,
                )
            else:
                summary["telegram"] = {"status": "DISABLED", "messages": []}
                if top_score is not None:
                    print(f"[top-score] {top_score:.2f}")
                for rank, candidate in enumerate(notified, 1):
                    print(
                        format_candidate(
                            candidate,
                            rank,
                            strong_threshold=settings.strong_threshold,
                            finalist_threshold=settings.finalist_threshold,
                        )
                    )

            print("[telegram]", summary["telegram"], flush=True)
            return summary
        finally:
            store.close()


def istanbul_day(now: datetime | None = None) -> str:
    """Notification day in Turkey (permanent UTC+3 since 2016; no tz database needed on Windows)."""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone(timedelta(hours=3))).date().isoformat()


async def deliver_notifications(
    notifier: TelegramNotifier,
    store: SQLiteStore,
    *,
    summary_kwargs: dict,
    notified: list[VideoCandidate],
    strong_threshold: float,
    finalist_threshold: float,
    resend: bool = False,
    day: str | None = None,
) -> dict[str, object]:
    """Send the summary and candidate messages without ever raising into the scan.

    Each outcome is stored per Istanbul day, so a same-day re-run skips messages that were SENT or
    UNCERTAIN (possibly posted) instead of duplicating them; ``resend`` overrides that after a human
    has checked the chat. After a fatal refusal or two consecutive undelivered messages the rest are
    skipped, which bounds the run time while Telegram is down.
    """
    day = day or istanbul_day()
    jobs: list[tuple[str, str, Callable[[], Awaitable[DeliveryResult]]]] = [
        ("summary", "summary", lambda: notifier.send_summary(**summary_kwargs)),
    ]
    for rank, candidate in enumerate(notified, 1):
        jobs.append((
            "candidate",
            candidate.key,
            lambda candidate=candidate, rank=rank: notifier.send_candidate(
                candidate,
                rank,
                strong_threshold=strong_threshold,
                finalist_threshold=finalist_threshold,
            ),
        ))

    messages: list[dict[str, object]] = []
    misses = 0
    stop_reason: str | None = None
    for kind, key, send in jobs:
        if stop_reason:
            messages.append({"kind": kind, "key": key, "status": DeliveryStatus.SKIPPED.value, "error": stop_reason})
            continue
        previous = store.notification_status(day, kind, key)
        if previous in (DeliveryStatus.SENT.value, DeliveryStatus.UNCERTAIN.value) and not resend:
            messages.append({"kind": kind, "key": key, "status": DeliveryStatus.SKIPPED.value,
                             "error": f"already {previous} today"})
            continue
        try:
            result = await send()
        except Exception as exc:  # a formatting or client bug must not abort the scan either
            result = DeliveryResult(DeliveryStatus.FAILED, 1, f"{type(exc).__name__} (notifier error)")
        store.record_notification(day, kind, key, status=result.status.value,
                                  attempts=result.attempts, error=result.error)
        messages.append({"kind": kind, "key": key, "status": result.status.value,
                         "attempts": result.attempts, "error": result.error})
        misses = 0 if result.status == DeliveryStatus.SENT else misses + 1
        if result.fatal:
            stop_reason = f"stopped after fatal {result.error}"
        elif misses >= 2:
            stop_reason = "stopped after 2 undelivered messages"

    statuses = {str(m["status"]) for m in messages}
    if DeliveryStatus.FAILED.value in statuses or (stop_reason and DeliveryStatus.SKIPPED.value in statuses):
        overall = DeliveryStatus.FAILED.value
    elif DeliveryStatus.UNCERTAIN.value in statuses:
        overall = DeliveryStatus.UNCERTAIN.value
    else:
        overall = DeliveryStatus.SENT.value
    return {"status": overall, "day": day, "messages": messages}


async def _safe_collect(awaitable: Awaitable[list[VideoCandidate]]) -> list[VideoCandidate]:
    try:
        return await awaitable
    except Exception as exc:
        print(f"[collector] skipped after error: {type(exc).__name__}: {exc}")
        return []


async def _safe_trend_collect(
    name: str,
    awaitable: Awaitable[list[TrendSignal]],
) -> tuple[str, list[TrendSignal], bool]:
    try:
        signals = await awaitable
        if not signals:
            print(f"[trend:{name}] no signals returned")
            return name, [], True
        return name, signals, False
    except Exception as exc:
        print(f"[trend:{name}] skipped after error: {type(exc).__name__}: {exc}")
        return name, [], True
