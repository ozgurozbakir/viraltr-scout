"""Telegram delivery that can never abort a Scout run.

Telegram's sendMessage has no idempotency key, so a retry after an ambiguous failure can post the same
message twice. Delivery outcomes are therefore split three ways:

* SENT       - Telegram answered 2xx.
* FAILED     - Telegram certainly did not post it: the connection was never made, Telegram refused it
               (4xx, including 429 after the bounded wait), or an unexpected client error. Only the
               "never connected" and 429 cases are retried, because nothing was posted in either.
* UNCERTAIN  - the request reached Telegram but no usable answer came back (read timeout, dropped
               connection, 5xx). It may have been posted, so it is NOT retried.

Error texts carry only the exception type or HTTP status: httpx messages include the request URL,
which contains the bot token.
"""
from __future__ import annotations

import asyncio
import html
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum

import httpx

from ..models import VideoCandidate
from ..trends.base import TrendSignal


class DeliveryStatus(str, Enum):
    SENT = "SENT"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class DeliveryResult:
    status: DeliveryStatus
    attempts: int
    error: str | None = None
    # A refusal that will repeat for every message (bad token, bot blocked, chat not found).
    fatal: bool = False


# Raised before any byte of the request reached Telegram: safe to retry, nothing was posted.
_NOT_CONNECTED = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
# Raised after the request was (possibly) written: the message may have been posted.
_AMBIGUOUS = (httpx.ReadTimeout, httpx.ReadError, httpx.WriteTimeout, httpx.WriteError, httpx.RemoteProtocolError)

TELEGRAM_TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class TelegramNotifier:
    def __init__(
        self,
        client: httpx.AsyncClient,
        token: str,
        chat_id: str,
        *,
        max_attempts: int = 3,
        max_retry_after: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.client = client
        self.token = token
        self.chat_id = chat_id
        self.max_attempts = max(1, max_attempts)
        self.max_retry_after = max_retry_after
        self._sleep = sleep

    async def send_candidate(
        self,
        candidate: VideoCandidate,
        rank: int,
        *,
        strong_threshold: float,
        finalist_threshold: float,
    ) -> DeliveryResult:
        return await self._send(
            format_candidate(
                candidate,
                rank,
                strong_threshold=strong_threshold,
                finalist_threshold=finalist_threshold,
            ),
            source_url=candidate.source_url,
        )

    async def send_summary(
        self,
        *,
        collected: int,
        viral_pass: int,
        youtube_analyzed: int,
        youtube_search_calls: int,
        quota_exhausted: bool,
        notified: int,
        strong_candidates: int,
        finalists: int,
        notify_threshold: float,
        strong_threshold: float,
        finalist_threshold: float,
        studio_enqueued: int,
        studio_queue_total: int,
        asset_pass_or_review: int,
        top_score: float | None,
        watchlist: list[VideoCandidate],
        trend_counts: dict[str, int],
        trend_failures: list[str],
        top_trends: list[TrendSignal],
    ) -> DeliveryResult:
        top_text = f"{top_score:.1f}/100" if top_score is not None else "—"
        quota_text = "⚠️ kota/rate sınırı görüldü" if quota_exhausted else "normal"

        text = (
            "✅ <b>ViralTR Scout tamamlandı</b>\n\n"
            f"Toplanan aday: {collected}\n"
            f"Viral lisans+hak PASS: {viral_pass}\n"
            f"YouTube TR analiz edilen: {youtube_analyzed}\n"
            f"YouTube search çağrısı: {youtube_search_calls}\n"
            f"YouTube kota durumu: {quota_text}\n"
            f"{notify_threshold:.0f}+ aday: {notified}\n"
            f"{strong_threshold:.0f}+ güçlü aday: {strong_candidates}\n"
            f"{finalist_threshold:.0f}+ finalist: {finalists}\n"
            f"Studio yeni kuyruk: {studio_enqueued}\n"
            f"Studio bekleyen toplam: {studio_queue_total}\n"
            f"Asset PASS/REVIEW: {asset_pass_or_review}\n"
            f"En yüksek final skor: {top_text}\n"
            f"Çin trend sinyali: {sum(trend_counts.values())}"
        )

        if trend_counts:
            source_text = ", ".join(
                f"{html.escape(source)} {count}"
                for source, count in sorted(trend_counts.items())
            )
            text += f"\nTrend kaynakları: {source_text}"

        if trend_failures:
            text += "\nTrend erişim sorunu: " + ", ".join(
                html.escape(source) for source in trend_failures
            )

        if watchlist:
            text += f"\n\n<b>İzleme listesi ({notify_threshold:.0f} altı)</b>"
            for index, candidate in enumerate(watchlist[:3], 1):
                title = html.escape(candidate.title[:90])
                score = candidate.final_score or 0.0
                text += f"\n{index}. {title} — {score:.1f}"

        if top_trends:
            text += "\n\n<b>Çin trend radarında</b>"
            for index, signal in enumerate(top_trends[:5], 1):
                title = html.escape(signal.title[:80])
                source = html.escape(signal.source.value)
                route = html.escape(signal.route.value)
                velocity = signal.velocity_score or 0.0
                text += f"\n{index}. [{source}] {title} — {velocity:.0f} — {route}"

        return await self._send(text)

    async def _send(self, text: str, *, source_url: str | None = None) -> DeliveryResult:
        payload: dict = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        if source_url:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": "Kaynağı aç", "url": source_url}]]
            }

        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        attempt = 0
        while True:
            attempt += 1
            try:
                response = await self.client.post(url, json=payload, timeout=TELEGRAM_TIMEOUT)
            except _NOT_CONNECTED as exc:
                error = type(exc).__name__
                if attempt < self.max_attempts:
                    await self._sleep(min(2.0 * attempt, self.max_retry_after))
                    continue
                return DeliveryResult(DeliveryStatus.FAILED, attempt, error)
            except _AMBIGUOUS as exc:
                return DeliveryResult(DeliveryStatus.UNCERTAIN, attempt, type(exc).__name__)
            except httpx.HTTPError as exc:
                return DeliveryResult(DeliveryStatus.FAILED, attempt, type(exc).__name__)

            status = response.status_code
            if 200 <= status < 300:
                return DeliveryResult(DeliveryStatus.SENT, attempt)
            if status == 429:
                wait = _retry_after(response)
                if attempt < self.max_attempts and wait <= self.max_retry_after:
                    await self._sleep(wait)
                    continue
                return DeliveryResult(DeliveryStatus.FAILED, attempt, "HTTP 429")
            if status >= 500:
                return DeliveryResult(DeliveryStatus.UNCERTAIN, attempt, f"HTTP {status}")
            # 401/403/404: bad token, bot blocked or removed - every further message would fail too.
            # 400 is usually about this one message (e.g. an invalid button URL), so the rest still go.
            return DeliveryResult(DeliveryStatus.FAILED, attempt, f"HTTP {status}", fatal=status in (401, 403, 404))


def _retry_after(response: httpx.Response) -> float:
    """Seconds Telegram asked us to wait (JSON parameters.retry_after, then the Retry-After header)."""
    try:
        value = response.json().get("parameters", {}).get("retry_after")
    except (ValueError, AttributeError):
        value = None
    if value is None:
        value = response.headers.get("Retry-After")
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return 5.0


def format_candidate(
    candidate: VideoCandidate,
    rank: int,
    *,
    strong_threshold: float,
    finalist_threshold: float,
) -> str:
    title = html.escape(candidate.title)
    author = html.escape(candidate.author or "Bilinmiyor")
    license_name = html.escape(candidate.license_name or "Bilinmiyor")
    views = candidate.views_all_time or 0
    final = candidate.final_score or 0.0
    gap = candidate.turkey_gap_score or 0.0
    if final >= finalist_threshold:
        status = "FINALIST"
    elif final >= strong_threshold:
        status = "GÜÇLÜ ADAY"
    else:
        status = "ADAY"

    return (
        f"🔥 <b>ViralTR Scout — #{rank} — {status}</b>\n\n"
        f"<b>{title}</b>\n"
        f"Kaynak: {candidate.source.value}\n"
        f"Üretici/Yükleyen: {author}\n"
        f"Lisans: {license_name}\n"
        f"İzlenme: {views:,}\n\n"
        f"<b>Final skor:</b> {final:.1f}/100\n"
        f"Virallik: {candidate.virality_score:.1f}\n"
        f"Türkiye boşluğu: {gap:.1f}\n"
        f"Dönüştürülebilirlik: {candidate.transformability_score:.1f}\n"
        f"Kaynak güveni: {candidate.source_confidence_score:.1f}\n\n"
        f"TR sonuç sayısı: {candidate.youtube_turkish_results or 0}\n"
        f"En büyük TR rakip izlenmesi: {candidate.youtube_max_turkish_views or 0:,}"
    )
