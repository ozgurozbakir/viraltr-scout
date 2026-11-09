from __future__ import annotations

import os
from dataclasses import dataclass


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value else default


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value else default


def _threshold_env(primary: str, legacy: str | None, default: float) -> float:
    value = os.getenv(primary)
    if value:
        return float(value)
    if legacy:
        legacy_value = os.getenv(legacy)
        if legacy_value:
            return float(legacy_value)
    return default


@dataclass(frozen=True, slots=True)
class Settings:
    youtube_api_key: str | None
    telegram_bot_token: str | None
    telegram_chat_id: str | None
    db_path: str
    collector_limit: int
    trend_limit: int
    youtube_top_n: int
    notify_top_n: int
    notify_threshold: float
    strong_threshold: float
    finalist_threshold: float
    peertube_instances: tuple[str, ...]
    dry_run: bool = False
    # Re-send messages already SENT/UNCERTAIN today; only after a human checked the chat.
    telegram_resend: bool = False

    @classmethod
    def from_env(cls, *, dry_run: bool = False) -> "Settings":
        instances = tuple(
            item.strip().rstrip("/")
            for item in os.getenv(
                "VIRALTR_PEERTUBE_INSTANCES",
                "https://tilvids.com,https://framatube.org",
            ).split(",")
            if item.strip()
        )
        return cls(
            youtube_api_key=os.getenv("YOUTUBE_API_KEY"),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID"),
            db_path=os.getenv("VIRALTR_DB_PATH", "data/viraltr.sqlite3"),
            collector_limit=_int_env("VIRALTR_COLLECTOR_LIMIT", 80),
            trend_limit=_int_env("VIRALTR_TREND_LIMIT", 20),
            youtube_top_n=_int_env("VIRALTR_YOUTUBE_TOP_N", 25),
            notify_top_n=_int_env("VIRALTR_NOTIFY_TOP_N", 3),
            notify_threshold=_threshold_env(
                "VIRALTR_NOTIFY_THRESHOLD",
                "VIRALTR_QUEUE_THRESHOLD",
                60.0,
            ),
            strong_threshold=_float_env("VIRALTR_STRONG_THRESHOLD", 67.0),
            finalist_threshold=_float_env("VIRALTR_FINALIST_THRESHOLD", 72.0),
            peertube_instances=instances,
            dry_run=dry_run,
            telegram_resend=os.getenv("VIRALTR_TELEGRAM_RESEND", "").strip() == "1",
        )
