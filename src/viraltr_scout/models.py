from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class Source(StrEnum):
    PEERTUBE = "peertube"
    INTERNET_ARCHIVE = "internet_archive"
    WIKIMEDIA = "wikimedia"
    VIMEO = "vimeo"
    DOUYIN = "douyin"
    KUAISHOU = "kuaishou"
    BILIBILI = "bilibili"


class Track(StrEnum):
    VIRAL = "viral"
    ASSET = "asset"
    TREND = "trend"


class GateDecision(StrEnum):
    PASS = "pass"
    REVIEW = "review"
    REJECT = "reject"


@dataclass(slots=True)
class VideoCandidate:
    source: Source
    track: Track
    external_id: str
    title: str
    source_url: str

    author: str | None = None
    description: str | None = None
    language: str | None = None
    published_at: datetime | None = None
    duration_seconds: int | None = None

    license_name: str | None = None
    license_url: str | None = None

    views_all_time: int | None = None
    views_30d: int | None = None
    views_7d: int | None = None

    license_decision: GateDecision | None = None
    license_reason: str | None = None
    rights_decision: GateDecision | None = None
    rights_reasons: list[str] = field(default_factory=list)

    virality_score: float = 0.0
    transformability_score: float = 0.0
    freshness_score: float = 0.0
    source_confidence_score: float = 0.0
    channel_affinity_score: float = 0.0
    pre_score: float = 0.0
    asset_score: float = 0.0

    turkey_gap_score: float | None = None
    youtube_turkish_results: int | None = None
    youtube_max_turkish_views: int | None = None
    youtube_queries: list[str] = field(default_factory=list)
    final_score: float | None = None

    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def key(self) -> str:
        return f"{self.source.value}:{self.external_id}"
