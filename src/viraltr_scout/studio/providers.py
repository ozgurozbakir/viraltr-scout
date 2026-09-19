from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .models import Highlight, SceneSegment, TranscriptSegment, TurkishUnderstanding


@dataclass(slots=True)
class TranscriptResult:
    provider: str
    language: str | None
    language_probability: float | None
    segments: list[TranscriptSegment]


@dataclass(slots=True)
class UnderstandingResult:
    provider: str
    understanding: TurkishUnderstanding
    highlights: list[Highlight]


class TranscriptProvider(Protocol):
    def transcribe(self, audio_path: Path) -> TranscriptResult: ...


class TurkishUnderstandingProvider(Protocol):
    def analyze(
        self,
        *,
        title: str,
        source_language: str | None,
        transcript: list[TranscriptSegment],
        scenes: list[SceneSegment],
        max_highlights: int,
    ) -> UnderstandingResult: ...


class FasterWhisperTranscriber:
    """Local multilingual speech-to-text with automatic source-language detection."""

    def __init__(
        self,
        model_size: str = "small",
        *,
        device: str = "auto",
        compute_type: str = "default",
    ):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                'Studio transcription needs the optional "studio" dependencies: '
                'pip install -e ".[studio]"'
            ) from exc
        self._model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
        )
        self._model_size = model_size

    def transcribe(self, audio_path: Path) -> TranscriptResult:
        segments, info = self._model.transcribe(
            str(audio_path),
            language=None,
            vad_filter=True,
            beam_size=5,
        )
        items = [
            TranscriptSegment(
                start=float(segment.start),
                end=float(segment.end),
                text=segment.text.strip(),
            )
            for segment in segments
            if segment.text.strip()
        ]
        return TranscriptResult(
            provider=f"faster-whisper:{self._model_size}",
            language=getattr(info, "language", None),
            language_probability=_as_float(
                getattr(info, "language_probability", None)
            ),
            segments=items,
        )


def _as_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
