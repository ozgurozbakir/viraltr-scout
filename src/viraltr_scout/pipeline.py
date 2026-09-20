from __future__ import annotations

import asyncio
from collections.abc import Awaitable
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
from .notifications.telegram import TelegramNotifier, format_candidate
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
                    except httpx.HTTPError as exc:
                        print(f"[youtube] {candidate.key}: {exc}")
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
                await notifier.send_summary(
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
                for rank, candidate in enumerate(notified, 1):
                    await notifier.send_candidate(
                        candidate,
                        rank,
                        strong_threshold=settings.strong_threshold,
                        finalist_threshold=settings.finalist_threshold,
                    )
            else:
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

            print("[summary]", summary)
            return summary
        finally:
            store.close()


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
