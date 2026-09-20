from __future__ import annotations

import re
from pathlib import Path

from ..models import VideoCandidate
from .eligibility import candidate_studio_eligibility
from .manifest import write_manifest
from .models import Highlight, StudioManifest, StudioStatus, TranscriptSegment
from .providers import TranscriptProvider, TurkishUnderstandingProvider


class StudioRunner:
    def __init__(
        self,
        *,
        downloader,
        audio_extractor,
        scene_detector,
        transcriber: TranscriptProvider,
        analyzer: TurkishUnderstandingProvider | None = None,
        max_highlights: int = 8,
        channel_fit_threshold: float = 60.0,
    ):
        self.downloader = downloader
        self.audio_extractor = audio_extractor
        self.scene_detector = scene_detector
        self.transcriber = transcriber
        self.analyzer = analyzer
        self.max_highlights = max(1, max_highlights)
        self.channel_fit_threshold = float(channel_fit_threshold)

    def process(self, candidate: VideoCandidate, work_root: Path) -> StudioManifest:
        eligibility = candidate_studio_eligibility(candidate)
        if not eligibility.can_download_for_reuse:
            raise ValueError(eligibility.reason)

        job_id = _safe_job_id(candidate.key)
        job_dir = work_root / job_id
        manifest_path = job_dir / "manifest.json"
        manifest = StudioManifest(
            manifest_version=1,
            job_id=job_id,
            source_key=candidate.key,
            source_url=candidate.source_url,
            title=candidate.title,
            author=candidate.author,
            license_name=candidate.license_name,
            license_url=candidate.license_url,
            license_evidence=dict(candidate.raw.get("license_evidence") or {}),
            status=StudioStatus.PROCESSING,
        )
        write_manifest(manifest_path, manifest)

        try:
            video_path = self.downloader.download(candidate.source_url, job_dir / "source")
            manifest.video_path = str(video_path)
            manifest.status = StudioStatus.DOWNLOADED
            write_manifest(manifest_path, manifest)

            audio_path = self.audio_extractor.extract(video_path, job_dir / "audio.wav")
            manifest.audio_path = str(audio_path)
            manifest.duration_seconds = self.scene_detector.duration(video_path)
            manifest.scenes = self.scene_detector.detect(video_path)

            transcript = self.transcriber.transcribe(audio_path)
            manifest.transcript_provider = transcript.provider
            manifest.source_language = transcript.language
            manifest.source_language_probability = transcript.language_probability
            manifest.transcript = transcript.segments
            manifest.status = StudioStatus.TRANSCRIBED
            write_manifest(manifest_path, manifest)

            if self.analyzer is None:
                manifest.highlights = structural_highlights(
                    manifest.transcript,
                    max_items=self.max_highlights,
                )
                manifest.status = StudioStatus.NEEDS_SEMANTIC_ANALYSIS
                write_manifest(manifest_path, manifest)
                return manifest

            result = self.analyzer.analyze(
                title=candidate.title,
                source_language=manifest.source_language,
                transcript=manifest.transcript,
                scenes=manifest.scenes,
                max_highlights=self.max_highlights,
            )
            manifest.understanding_provider = result.provider
            manifest.understanding = result.understanding
            manifest.highlights = result.highlights[: self.max_highlights]
            fit_score = manifest.understanding.channel_fit_score
            if fit_score is not None and fit_score < self.channel_fit_threshold:
                manifest.status = StudioStatus.NOT_CHANNEL_FIT
            else:
                manifest.status = StudioStatus.READY_FOR_EDIT_PLAN
            write_manifest(manifest_path, manifest)
            return manifest
        except Exception as exc:
            manifest.status = StudioStatus.FAILED
            manifest.errors.append(f"{type(exc).__name__}: {exc}")
            write_manifest(manifest_path, manifest)
            raise


def structural_highlights(
    transcript: list[TranscriptSegment],
    *,
    max_items: int,
) -> list[Highlight]:
    """Language-agnostic fallback; semantic importance is intentionally unverified."""
    scored: list[tuple[float, TranscriptSegment]] = []
    for segment in transcript:
        duration = max(0.25, segment.end - segment.start)
        tokens = [item for item in segment.text.split() if item]
        density = min(3.0, len(tokens) / duration)
        length_bonus = 1.0 if 4.0 <= duration <= 18.0 else 0.3
        opening_bonus = 0.4 if segment.start <= 30.0 else 0.0
        score = density * 0.65 + length_bonus + opening_bonus
        scored.append((score, segment))

    selected: list[Highlight] = []
    for score, segment in sorted(scored, key=lambda item: item[0], reverse=True):
        if any(_overlap_ratio(segment, existing) > 0.5 for existing in selected):
            continue
        selected.append(
            Highlight(
                start=round(segment.start, 3),
                end=round(segment.end, 3),
                score=round(score, 3),
                reason_tr=(
                    "Yapısal ön seçim: konuşma yoğunluğu/süre açısından güçlü. "
                    "İçerik önemi Türkçe semantik analizde doğrulanmalı."
                ),
                transcript_excerpt=segment.text[:300],
                semantic=False,
            )
        )
        if len(selected) >= max_items:
            break
    return sorted(selected, key=lambda item: item.start)


def _overlap_ratio(segment: TranscriptSegment, highlight: Highlight) -> float:
    overlap = max(
        0.0,
        min(segment.end, highlight.end) - max(segment.start, highlight.start),
    )
    base = max(
        0.25,
        min(segment.end - segment.start, highlight.end - highlight.start),
    )
    return overlap / base


def _safe_job_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "__", value)
    return cleaned.strip("._-") or "studio-job"
