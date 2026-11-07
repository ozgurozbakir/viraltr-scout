from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from .production_models import EditPlan, read_edit_plan, write_edit_plan
from .production_openai import OpenAIEditPlanner
from .render import FFmpegVerticalRenderer
from .tts_openai import OpenAITurkishTTS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Create an original Turkish edit plan, narration and vertical draft "
            "from a READY_FOR_EDIT_PLAN Studio manifest."
        )
    )
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output-dir")
    parser.add_argument(
        "--model",
        default=os.getenv(
            "VIRALTR_PRODUCTION_MODEL",
            os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
        ),
    )
    parser.add_argument(
        "--tts-model",
        default=os.getenv("VIRALTR_TTS_MODEL", "gpt-4o-mini-tts"),
    )
    parser.add_argument(
        "--voice",
        default=os.getenv("VIRALTR_TTS_VOICE", "marin"),
    )
    parser.add_argument("--width", type=int, default=720)
    parser.add_argument("--height", type=int, default=1280)
    parser.add_argument("--plan-only", action="store_true")
    return parser


def produce_manifest(
    manifest_path: Path,
    *,
    output_dir: Path | None = None,
    model: str | None = None,
    tts_model: str | None = None,
    voice: str | None = None,
    width: int = 720,
    height: int = 1280,
    plan_only: bool = False,
) -> dict[str, Any]:
    manifest_path = Path(manifest_path)
    output_dir = output_dir or manifest_path.parent / "production"
    output_dir.mkdir(parents=True, exist_ok=True)

    model = model or os.getenv(
        "VIRALTR_PRODUCTION_MODEL",
        os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
    )
    tts_model = tts_model or os.getenv("VIRALTR_TTS_MODEL", "gpt-4o-mini-tts")
    voice = voice or os.getenv("VIRALTR_TTS_VOICE", "marin")

    plan_path = output_dir / "edit_plan.json"
    plan = _reusable_plan(plan_path)
    plan_reused = plan is not None
    if plan is None:
        planner = OpenAIEditPlanner(model=model)
        plan = planner.create_plan(manifest_path)
        write_edit_plan(plan_path, plan)
    _write_package_files(output_dir, plan)

    if plan_only:
        return {
            "status": "plan_ready",
            "plan_path": str(plan_path),
            "plan_reused": plan_reused,
            "beats": len(plan.beats),
            "target_duration_seconds": plan.target_duration_seconds,
            "title_tr": plan.title_tr,
        }

    # Resolve local media before paying for TTS so a missing source fails for free.
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_video = _resolve_source_video(manifest, manifest_path)

    narration_path = output_dir / "narration.wav"
    narration_reused = _usable_file(narration_path) and plan_reused
    if not narration_reused:
        tts = OpenAITurkishTTS(model=tts_model, voice=voice)
        narration_path = tts.synthesize(plan.narration_tr, narration_path)

    renderer = FFmpegVerticalRenderer(
        width=width,
        height=height,
    )
    draft_path = renderer.render(
        source_video=source_video,
        narration_audio=narration_path,
        plan=plan,
        output_path=output_dir / "draft_vertical.mp4",
    )
    first_beat = plan.beats[0]
    thumbnail_path = renderer.extract_thumbnail(
        source_video=source_video,
        timestamp=(first_beat.source_start + first_beat.source_end) / 2.0,
        output_path=output_dir / "thumbnail_frame.jpg",
    )

    return {
        "status": "draft_ready",
        "plan_reused": plan_reused,
        "narration_reused": narration_reused,
        "title_tr": plan.title_tr,
        "beats": len(plan.beats),
        "target_duration_seconds": plan.target_duration_seconds,
        "plan_path": str(plan_path),
        "narration_path": str(narration_path),
        "draft_path": str(draft_path),
        "thumbnail_path": str(thumbnail_path),
        "thumbnail_text_path": str(output_dir / "thumbnail_text.txt"),
        "description_path": str(output_dir / "youtube_description.txt"),
        "attribution_path": str(output_dir / "attribution.txt"),
    }


def main() -> None:
    args = build_parser().parse_args()
    result = produce_manifest(
        Path(args.manifest),
        output_dir=Path(args.output_dir) if args.output_dir else None,
        model=args.model,
        tts_model=args.tts_model,
        voice=args.voice,
        width=args.width,
        height=args.height,
        plan_only=args.plan_only,
    )
    print(json.dumps(result, ensure_ascii=False))


def _resolve_source_video(manifest: dict, manifest_path: Path) -> Path:
    stored = str(manifest.get("video_path") or "").strip()
    if stored:
        path = Path(stored)
        if path.exists():
            return path

    source_dir = manifest_path.parent / "source"
    if source_dir.exists():
        candidates = [
            path
            for path in source_dir.iterdir()
            if path.is_file()
            and path.suffix.lower()
            in {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi"}
        ]
        if candidates:
            candidates.sort(key=lambda item: item.stat().st_size, reverse=True)
            return candidates[0]

    raise FileNotFoundError(
        "Could not resolve the downloaded source video from the Studio manifest."
    )


def _reusable_plan(plan_path: Path) -> EditPlan | None:
    """Return an already-paid-for edit plan so a retry does not call the planner again."""
    if not _usable_file(plan_path):
        return None
    try:
        plan = read_edit_plan(plan_path)
    except (OSError, ValueError, TypeError, KeyError):
        return None
    if not plan.beats or not plan.narration_tr.strip():
        return None
    return plan


def _usable_file(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _write_package_files(output_dir: Path, plan) -> None:
    (output_dir / "youtube_title.txt").write_text(
        plan.title_tr.strip() + "\n",
        encoding="utf-8",
    )
    (output_dir / "youtube_description.txt").write_text(
        plan.description_tr.strip() + "\n",
        encoding="utf-8",
    )
    (output_dir / "thumbnail_text.txt").write_text(
        plan.thumbnail_text_tr.strip() + "\n",
        encoding="utf-8",
    )
    (output_dir / "attribution.txt").write_text(
        plan.attribution_text.strip() + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
