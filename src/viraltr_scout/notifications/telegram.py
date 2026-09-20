from __future__ import annotations

import html

import httpx

from ..models import VideoCandidate
from ..trends.base import TrendSignal


class TelegramNotifier:
    def __init__(self, client: httpx.AsyncClient, token: str, chat_id: str):
        self.client = client
        self.token = token
        self.chat_id = chat_id

    async def send_candidate(
        self,
        candidate: VideoCandidate,
        rank: int,
        *,
        strong_threshold: float,
        finalist_threshold: float,
    ) -> None:
        await self._send(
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
    ) -> None:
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

        await self._send(text)

    async def _send(self, text: str, *, source_url: str | None = None) -> None:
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

        response = await self.client.post(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            json=payload,
        )
        response.raise_for_status()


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
