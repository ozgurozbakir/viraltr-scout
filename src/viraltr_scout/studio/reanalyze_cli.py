from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
from typing import Any

from .models import SceneSegment, TranscriptSegment
from .semantic_openai import OpenAITurkishUnderstandingProvider


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Re-run semantic/channel-fit analysis from an existing Studio manifest "
            "without downloading or transcribing the source again."
        )
    )
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--channel-fit-threshold", type=float, default=60.0)
    parser.add_argument(
        "--model",
        default=os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
    )
    parser.add_argument("--max-highlights", type=int, default=8)
    return parser


def reanalyze_manifest(
    path: Path,
    *,
    channel_fit_threshold: float = 60.0,
    model: str | None = None,
    max_highlights: int = 8,
) -> dict[str, Any]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))

    transcript = [
        TranscriptSegment(
            start=float(item["start"]),
            end=float(item["end"]),
            text=str(item["text"]),
        )
        for item in data.get("transcript") or []
    ]
    scenes = [
        SceneSegment(
            start=float(item["start"]),
            end=float(item["end"]),
        )
        for item in data.get("scenes") or []
    ]
    if not transcript:
        raise RuntimeError("Manifest has no transcript to re-analyze.")

    analyzer = OpenAITurkishUnderstandingProvider(
        model=model or os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna")
    )
    result = analyzer.analyze(
        title=str(data.get("title") or ""),
        source_language=data.get("source_language"),
        transcript=transcript,
        scenes=scenes,
        max_highlights=max_highlights,
    )

    data["understanding_provider"] = result.provider
    data["understanding"] = asdict(result.understanding)
    data["highlights"] = [asdict(item) for item in result.highlights]
    score = result.understanding.channel_fit_score
    if score is not None and float(score) < channel_fit_threshold:
        data["status"] = "not_channel_fit"
    else:
        data["status"] = "ready_for_edit_plan"

    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)

    return {
        "status": data["status"],
        "channel_category": result.understanding.channel_category,
        "channel_fit_score": result.understanding.channel_fit_score,
        "highlights": len(result.highlights),
        "manifest_path": str(path),
    }


def main() -> None:
    args = build_parser().parse_args()
    result = reanalyze_manifest(
        Path(args.manifest),
        channel_fit_threshold=args.channel_fit_threshold,
        model=args.model,
        max_highlights=args.max_highlights,
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
