"""Explicit, inert Studio EditPlan handoff. Does not run or change Studio."""
from pathlib import Path

from ..studio.production_models import EditBeat, EditPlan, write_edit_plan
from .model import GoalError, production_gate


def export_edit_plan(goal, content, target: Path, route="original_graphics", *, footage_record=None):
    gate = production_gate(goal, route)
    if route == "licensed_footage":
        from .footage import require_reusable_footage
        require_reusable_footage(goal, footage_record)
    if target.exists():
        raise FileExistsError(target)
    beats = content["storyboard"]
    if not beats or not 20 <= content["duration_seconds"] <= 45:
        raise GoalError("Pilot must be 20..45 seconds")
    for i, beat in enumerate(beats):
        if beat["start"] != (0 if i == 0 else beats[i-1]["end"]) or beat["end"] <= beat["start"]:
            raise GoalError("Storyboard must be contiguous")
    if beats[-1]["end"] != content["duration_seconds"]:
        raise GoalError("Storyboard duration mismatch")
    plan = EditPlan(title_tr=content["title"], hook_tr=beats[0]["screen_text"],
                    narration_tr=content["narration"], description_tr=content["description"],
                    thumbnail_text_tr=content["thumbnail_text"],
                    target_duration_seconds=content["duration_seconds"],
                    beats=[EditBeat(order=i+1, source_start=b["start"], source_end=b["end"],
                                    narration_tr=b.get("narration", ""), purpose_tr=b["screen_text"]) for i, b in enumerate(beats)],
                    attribution_text=gate.get("label", goal["rights"]["scope"].get("attribution", "")))
    target.parent.mkdir(parents=True, exist_ok=True)
    write_edit_plan(target, plan)
    return plan
