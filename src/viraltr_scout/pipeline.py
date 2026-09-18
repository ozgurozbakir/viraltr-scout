from __future__ import annotations

import asyncio
from collections.abc import Awaitable

import httpx

from .collectors.internet_archive import InternetArchiveCollector
from .collectors.peertube import PeerTubeCollector
from .collectors.wikimedia import WikimediaCollector
from .config import Settings
from .license_gate import apply_license_gate
from .models import GateDecision, Track, VideoCandidate
from .notifications.telegram import TelegramNotifier, format_candidate
from .rights_gate import apply_rights_gate
from .scoring import calculate_final_score, score_candidate_pre_youtube
from .storage.sqlite import SQLiteStore
from .youtube.competition import YouTubeCompetitionChecker


async def run(settings: Settings, *, skip_youtube: bool = False) -> dict[str, int]:
    timeout = httpx.Timeout(30.0, connect=15.0)
    headers = {"User-Agent": "ViralTRScoutBot/0.1 (https://github.com/ozgurozbakir/viraltr-scout)"}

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

        batches = await asyncio.gather(
            *[_safe_collect(collector.collect(settings.collector_limit)) for collector in collectors]
        )
        candidates = _dedupe([item for batch in batches for item in batch])

        store = SQLiteStore(settings.db_path)
        try:
            for candidate in candidates:
                apply_license_gate(candidate)
                apply_rights_gate(candidate)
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

            if youtube_queue and settings.youtube_api_key and not skip_youtube:
                checker = YouTubeCompetitionChecker(client, settings.youtube_api_key)
                for candidate in youtube_queue:
                    try:
                        result = await checker.analyze(candidate)
                    except httpx.HTTPError as exc:
                        print(f"[youtube] {candidate.key}: {exc}")
                        continue

                    candidate.turkey_gap_score = result.gap_score
                    candidate.youtube_turkish_results = result.turkish_results
                    candidate.youtube_max_turkish_views = result.max_turkish_views
                    candidate.youtube_queries = list(result.queries)
                    calculate_final_score(candidate)
                    store.upsert(candidate)

            analyzed = [
                candidate
                for candidate in youtube_queue
                if candidate.final_score is not None
            ]
            analyzed.sort(key=lambda item: item.final_score or 0.0, reverse=True)

            finalists = [
                candidate
                for candidate in analyzed
                if (candidate.final_score or 0.0) >= settings.queue_threshold
            ][: settings.notify_top_n]

            asset_pass_or_review = sum(
                1
                for item in candidates
                if item.track == Track.ASSET
                and item.license_decision in (GateDecision.PASS, GateDecision.REVIEW)
            )
            top_score = analyzed[0].final_score if analyzed else None

            summary = {
                "collected": len(candidates),
                "viral_pass": len(viral),
                "youtube_analyzed": len(analyzed),
                "finalists": len(finalists),
                "asset_pass_or_review": asset_pass_or_review,
                "database_total": store.count(),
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
                    collected=summary["collected"],
                    viral_pass=summary["viral_pass"],
                    youtube_analyzed=summary["youtube_analyzed"],
                    finalists=summary["finalists"],
                    asset_pass_or_review=summary["asset_pass_or_review"],
                    top_score=top_score,
                )
                for rank, candidate in enumerate(finalists, 1):
                    await notifier.send_candidate(candidate, rank)
            else:
                if top_score is not None:
                    print(f"[top-score] {top_score:.2f}")
                for rank, candidate in enumerate(finalists, 1):
                    print(format_candidate(candidate, rank))

            if analyzed:
                preview = [
                    {
                        "title": item.title[:80],
                        "score": item.final_score,
                        "gap": item.turkey_gap_score,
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
    except Exception as exc:  # Keep one source outage from stopping the daily run.
        print(f"[collector] skipped after error: {type(exc).__name__}: {exc}")
        return []


def _dedupe(candidates: list[VideoCandidate]) -> list[VideoCandidate]:
    unique: dict[str, VideoCandidate] = {}
    for candidate in candidates:
        unique[candidate.key] = candidate
    return list(unique.values())
