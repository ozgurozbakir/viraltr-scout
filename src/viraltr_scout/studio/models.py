from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class StudioStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    DOWNLOADED = "downloaded"
    TRANSCRIBED = "transcribed"
    NEEDS_SEMANTIC_ANALYSIS = "needs_semantic_analysis"
    READY_FOR_EDIT_PLAN = "ready_for_edit_plan"
    NOT_CHANNEL_FIT = "not_channel_fit"
    FAILED = "failed"


@dataclass(slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass(slots=True)
class SceneSegment:
    start: float
    end: float


@dataclass(slots=True)
class Highlight:
    start: float
    end: float
    score: float
    reason_tr: str
    transcript_excerpt: str = ""
    semantic: bool = False


@dataclass(slots=True)
class TurkishUnderstanding:
    topic_tr: str = ""
    summary_tr: str = ""
    key_points_tr: list[str] = field(default_factory=list)
    why_interesting_tr: list[str] = field(default_factory=list)
    content_angles_tr: list[str] = field(default_factory=list)
    channel_category: str = ""
    channel_fit_score: float | None = None
    channel_fit_reason_tr: str = ""


@dataclass(slots=True)
class StudioManifest:
    manifest_version: int
    job_id: str
    source_key: str
    source_url: str
    title: str
    author: str | None
    license_name: str | None
    license_url: str | None
    license_evidence: dict[str, Any]
    status: StudioStatus

    video_path: str | None = None
    audio_path: str | None = None
    duration_seconds: float | None = None

    transcript_provider: str | None = None
    source_language: str | None = None
    source_language_probability: float | None = None
    transcript: list[TranscriptSegment] = field(default_factory=list)
    scenes: list[SceneSegment] = field(default_factory=list)

    understanding_provider: str | None = None
    understanding: TurkishUnderstanding = field(default_factory=TurkishUnderstanding)
    highlights: list[Highlight] = field(default_factory=list)

    errors: list[str] = field(default_factory=list)
