from __future__ import annotations

import json
import os
from typing import Any

import httpx

from .models import Highlight, SceneSegment, TranscriptSegment, TurkishUnderstanding
from .providers import UnderstandingResult


class OpenAITurkishUnderstandingProvider:
    """Cloud semantic analysis for multilingual transcripts, with Turkish output."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gpt-5.6-luna",
        timeout_seconds: float = 120.0,
    ):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Configure it in the local environment "
                "before enabling the OpenAI semantic provider."
            )
        self.model = model
        self.timeout_seconds = timeout_seconds

    def analyze(
        self,
        *,
        title: str,
        source_language: str | None,
        transcript: list[TranscriptSegment],
        scenes: list[SceneSegment],
        max_highlights: int,
    ) -> UnderstandingResult:
        transcript_text = _format_transcript(transcript)
        scene_text = _format_scenes(scenes)

        payload = {
            "model": self.model,
            "instructions": (
                "You are the semantic analysis stage of ViralTR Studio. "
                "Understand the source content regardless of its language. "
                "Return all explanatory fields in natural Turkish. "
                "Do not invent facts that are not supported by the transcript. "
                "Select only genuinely useful moments for an original Turkish video. "
                "Highlight timestamps must stay within the supplied transcript/video ranges. "
                "Prefer moments that contain a complete idea, reveal, explanation, conflict, "
                "surprise, strong factual point, or visually/editing-useful beat. "
                "Avoid selecting filler, greetings, repetition, sponsor reads, and dead air. "
                "The output is planning metadata, not permission to reuse copyrighted media."
            ),
            "input": (
                f"Başlık: {title}\n"
                f"Algılanan kaynak dil: {source_language or 'unknown'}\n"
                f"En fazla highlight: {max_highlights}\n\n"
                "TRANSKRİPT (zaman damgalı):\n"
                f"{transcript_text}\n\n"
                "SAHNE ARALIKLARI:\n"
                f"{scene_text}\n\n"
                "İçeriği anlayıp Türkçe konu, özet, ana noktalar, neden ilginç olduğu, "
                "özgün Türkçe içerik açıları ve en önemli zaman aralıklarını çıkar."
            ),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "viraltr_semantic_analysis",
                    "strict": True,
                    "schema": _schema(max_highlights),
                }
            },
        }

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.post(
                "https://api.openai.com/v1/responses",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                detail = response.text[:1000]
                raise RuntimeError(
                    f"OpenAI semantic analysis failed with HTTP "
                    f"{response.status_code}: {detail}"
                ) from exc

        data = response.json()
        output_text = _extract_output_text(data)
        try:
            parsed = json.loads(output_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError("OpenAI semantic analysis returned invalid JSON.") from exc

        understanding = TurkishUnderstanding(
            topic_tr=str(parsed["topic_tr"]).strip(),
            summary_tr=str(parsed["summary_tr"]).strip(),
            key_points_tr=_clean_strings(parsed["key_points_tr"]),
            why_interesting_tr=_clean_strings(parsed["why_interesting_tr"]),
            content_angles_tr=_clean_strings(parsed["content_angles_tr"]),
        )
        highlights = [
            Highlight(
                start=max(0.0, float(item["start"])),
                end=max(0.0, float(item["end"])),
                score=float(item["score"]),
                reason_tr=str(item["reason_tr"]).strip(),
                transcript_excerpt=str(item["transcript_excerpt"]).strip()[:500],
                semantic=True,
            )
            for item in parsed["highlights"][:max_highlights]
            if float(item["end"]) > float(item["start"])
        ]
        highlights.sort(key=lambda item: item.start)

        return UnderstandingResult(
            provider=f"openai:{self.model}",
            understanding=understanding,
            highlights=highlights,
        )


def _format_transcript(segments: list[TranscriptSegment]) -> str:
    if not segments:
        return "(transkript yok)"
    return "\n".join(
        f"[{item.start:.2f}-{item.end:.2f}] {item.text}"
        for item in segments
        if item.text.strip()
    )


def _format_scenes(scenes: list[SceneSegment]) -> str:
    if not scenes:
        return "(sahne verisi yok)"
    return "\n".join(f"[{item.start:.2f}-{item.end:.2f}]" for item in scenes[:500])


def _schema(max_highlights: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "topic_tr": {"type": "string"},
            "summary_tr": {"type": "string"},
            "key_points_tr": {
                "type": "array",
                "items": {"type": "string"},
            },
            "why_interesting_tr": {
                "type": "array",
                "items": {"type": "string"},
            },
            "content_angles_tr": {
                "type": "array",
                "items": {"type": "string"},
            },
            "highlights": {
                "type": "array",
                "maxItems": max_highlights,
                "items": {
                    "type": "object",
                    "properties": {
                        "start": {"type": "number", "minimum": 0},
                        "end": {"type": "number", "minimum": 0},
                        "score": {"type": "number", "minimum": 0, "maximum": 10},
                        "reason_tr": {"type": "string"},
                        "transcript_excerpt": {"type": "string"},
                    },
                    "required": [
                        "start",
                        "end",
                        "score",
                        "reason_tr",
                        "transcript_excerpt",
                    ],
                    "additionalProperties": False,
                },
            },
        },
        "required": [
            "topic_tr",
            "summary_tr",
            "key_points_tr",
            "why_interesting_tr",
            "content_angles_tr",
            "highlights",
        ],
        "additionalProperties": False,
    }


def _extract_output_text(response: dict[str, Any]) -> str:
    for item in response.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if content.get("type") == "output_text" and content.get("text"):
                return str(content["text"])
            if content.get("type") == "refusal":
                raise RuntimeError(
                    f"OpenAI semantic analysis was refused: {content.get('refusal', '')}"
                )
    raise RuntimeError("OpenAI semantic analysis returned no output text.")


def _clean_strings(values: list[Any]) -> list[str]:
    return [str(value).strip() for value in values if str(value).strip()]
