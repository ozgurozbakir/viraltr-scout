from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path


@dataclass(slots=True)
class EditBeat:
    order: int
    source_start: float
    source_end: float
    narration_tr: str
    purpose_tr: str


@dataclass(slots=True)
class EditPlan:
    plan_version: int = 1
    title_tr: str = ""
    hook_tr: str = ""
    narration_tr: str = ""
    description_tr: str = ""
    thumbnail_text_tr: str = ""
    target_duration_seconds: int = 60
    beats: list[EditBeat] = field(default_factory=list)
    attribution_text: str = ""


def write_edit_plan(path: Path, plan: EditPlan) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        asdict(plan),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    path.write_text(payload + "\n", encoding="utf-8")


def read_edit_plan(path: Path) -> EditPlan:
    data = json.loads(path.read_text(encoding="utf-8"))
    beats = [EditBeat(**item) for item in data.get("beats") or []]
    return EditPlan(
        plan_version=int(data.get("plan_version", 1)),
        title_tr=str(data.get("title_tr", "")),
        hook_tr=str(data.get("hook_tr", "")),
        narration_tr=str(data.get("narration_tr", "")),
        description_tr=str(data.get("description_tr", "")),
        thumbnail_text_tr=str(data.get("thumbnail_text_tr", "")),
        target_duration_seconds=int(data.get("target_duration_seconds", 60)),
        beats=beats,
        attribution_text=str(data.get("attribution_text", "")),
    )
