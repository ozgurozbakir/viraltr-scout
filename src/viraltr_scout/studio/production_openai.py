from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

from .production_models import EditBeat, EditPlan


class OpenAIEditPlanner:
    """Turns a ready Studio manifest into an original Turkish short-form edit plan."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gpt-5.6-luna",
        timeout_seconds: float = 120.0,
    ):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is required for production planning.")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def create_plan(self, manifest_path: Path) -> EditPlan:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        status = str(manifest.get("status") or "")
        if status != "ready_for_edit_plan":
            raise RuntimeError(
                f"Manifest is not ready for production planning: status={status!r}"
            )

        understanding = manifest.get("understanding") or {}
        fit_score = understanding.get("channel_fit_score")
        if fit_score is None or float(fit_score) < 60.0:
            raise RuntimeError(
                f"Channel fit must be >= 60 before production planning; got {fit_score!r}."
            )

        highlights = list(manifest.get("highlights") or [])
        allowed_ranges = [
            (float(item["start"]), float(item["end"]))
            for item in highlights
            if float(item.get("end", 0)) > float(item.get("start", 0))
        ]
        if not allowed_ranges:
            raise RuntimeError("No semantic highlight ranges are available for edit planning.")

        payload = {
            "model": self.model,
            "reasoning": {"effort": "low"},
            "max_output_tokens": 2200,
            "instructions": (
                "You are ViralTR's Turkish short-video editor. Create a genuinely original "
                "Turkish story from the supplied understanding and licensed source highlights. "
                "Do not translate the source line by line and do not imitate its wording. "
                "The narration must add structure, context and explanation. Never invent facts "
                "not supported by the supplied material. Target a natural 45-90 second video, "
                "prefer around 60 seconds, with a strong 2-3 second curiosity hook. "
                "Use 4-8 visual beats. Every beat must use a source timestamp entirely inside "
                "one of the ALLOWED HIGHLIGHT RANGES. Prefer 5-12 second source clips and never "
                "ask for a clip longer than 15 seconds. Avoid greetings, filler and sponsor "
                "material. The narration should work even if the original source audio is muted. "
                "Return all audience-facing text in natural Turkish."
            ),
            "input": _planner_input(manifest),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "viraltr_edit_plan",
                    "strict": True,
                    "schema": _schema(),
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
                raise RuntimeError(
                    f"OpenAI edit planning failed with HTTP {response.status_code}: "
                    f"{response.text[:1000]}"
                ) from exc

        parsed = json.loads(_extract_output_text(response.json()))
        beats = _validated_beats(parsed.get("beats") or [], allowed_ranges)
        if not beats:
            raise RuntimeError("Edit planner returned no valid source beats.")

        attribution = _attribution_text(manifest)
        description = str(parsed["description_tr"]).strip()
        if attribution:
            description = f"{description}\n\nKaynak / lisans:\n{attribution}"

        return EditPlan(
            plan_version=1,
            title_tr=str(parsed["title_tr"]).strip(),
            hook_tr=str(parsed["hook_tr"]).strip(),
            narration_tr=str(parsed["narration_tr"]).strip(),
            description_tr=description,
            thumbnail_text_tr=str(parsed["thumbnail_text_tr"]).strip(),
            target_duration_seconds=int(parsed["target_duration_seconds"]),
            beats=beats,
            attribution_text=attribution,
        )


def _planner_input(manifest: dict[str, Any]) -> str:
    understanding = manifest.get("understanding") or {}
    highlights = manifest.get("highlights") or []
    compact_highlights = [
        {
            "start": item.get("start"),
            "end": item.get("end"),
            "score": item.get("score"),
            "reason_tr": item.get("reason_tr"),
            "transcript_excerpt": item.get("transcript_excerpt"),
        }
        for item in highlights
    ]
    source = {
        "source_title": manifest.get("title"),
        "source_author": manifest.get("author"),
        "source_language": manifest.get("source_language"),
        "topic_tr": understanding.get("topic_tr"),
        "summary_tr": understanding.get("summary_tr"),
        "key_points_tr": understanding.get("key_points_tr"),
        "why_interesting_tr": understanding.get("why_interesting_tr"),
        "content_angles_tr": understanding.get("content_angles_tr"),
        "channel_category": understanding.get("channel_category"),
        "channel_fit_score": understanding.get("channel_fit_score"),
        "highlights": compact_highlights,
    }
    return (
        "Aşağıdaki veri yalnızca kaynak/araştırma malzemesidir. Özgün Türkçe anlatı üret.\n"
        + json.dumps(source, ensure_ascii=False, indent=2)
        + "\n\nALLOWED HIGHLIGHT RANGES dışına çıkma."
    )


def _schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "title_tr": {"type": "string"},
            "hook_tr": {"type": "string"},
            "narration_tr": {"type": "string"},
            "description_tr": {"type": "string"},
            "thumbnail_text_tr": {"type": "string"},
            "target_duration_seconds": {
                "type": "integer",
                "minimum": 45,
                "maximum": 90,
            },
            "beats": {
                "type": "array",
                "minItems": 4,
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "properties": {
                        "order": {"type": "integer", "minimum": 1, "maximum": 8},
                        "source_start": {"type": "number", "minimum": 0},
                        "source_end": {"type": "number", "minimum": 0},
                        "narration_tr": {"type": "string"},
                        "purpose_tr": {"type": "string"},
                    },
                    "required": [
                        "order",
                        "source_start",
                        "source_end",
                        "narration_tr",
                        "purpose_tr",
                    ],
                    "additionalProperties": False,
                },
            },
        },
        "required": [
            "title_tr",
            "hook_tr",
            "narration_tr",
            "description_tr",
            "thumbnail_text_tr",
            "target_duration_seconds",
            "beats",
        ],
        "additionalProperties": False,
    }


def _validated_beats(
    raw_beats: list[dict[str, Any]],
    allowed_ranges: list[tuple[float, float]],
) -> list[EditBeat]:
    result: list[EditBeat] = []
    for raw in raw_beats:
        start = max(0.0, float(raw["source_start"]))
        end = float(raw["source_end"])
        containing = next(
            (
                (allowed_start, allowed_end)
                for allowed_start, allowed_end in allowed_ranges
                if start >= allowed_start - 0.25 and end <= allowed_end + 0.25
            ),
            None,
        )
        if containing is None or end <= start:
            continue
        allowed_start, allowed_end = containing
        start = max(start, allowed_start)
        end = min(end, allowed_end, start + 15.0)
        if end - start < 2.0:
            continue
        result.append(
            EditBeat(
                order=int(raw["order"]),
                source_start=round(start, 3),
                source_end=round(end, 3),
                narration_tr=str(raw["narration_tr"]).strip(),
                purpose_tr=str(raw["purpose_tr"]).strip(),
            )
        )
    result.sort(key=lambda item: item.order)
    for index, item in enumerate(result, 1):
        item.order = index
    return result


def _attribution_text(manifest: dict[str, Any]) -> str:
    parts = [
        str(manifest.get("title") or "").strip(),
        str(manifest.get("author") or "").strip(),
        str(manifest.get("source_url") or "").strip(),
        str(manifest.get("license_name") or "").strip(),
        str(manifest.get("license_url") or "").strip(),
    ]
    return " | ".join(part for part in parts if part)


def _extract_output_text(response: dict[str, Any]) -> str:
    for item in response.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if content.get("type") == "output_text" and content.get("text"):
                return str(content["text"])
            if content.get("type") == "refusal":
                raise RuntimeError(
                    f"OpenAI production planning was refused: {content.get('refusal', '')}"
                )
    raise RuntimeError("OpenAI production planning returned no output text.")
