from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path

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


def main() -> None:
    args = build_parser().parse_args()
    path = Path(args.manifest)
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

    analyzer = OpenAITurkishUnderstandingProvider(model=args.model)
    result = analyzer.analyze(
        title=str(data.get("title") or ""),
        source_language=data.get("source_language"),
        transcript=transcript,
        scenes=scenes,
        max_highlights=args.max_highlights,
    )

    data["understanding_provider"] = result.provider
    data["understanding"] = asdict(result.understanding)
    data["highlights"] = [asdict(item) for item in result.highlights]
    score = result.understanding.channel_fit_score
    if score is not None and float(score) < args.channel_fit_threshold:
        data["status"] = "not_channel_fit"
    else:
        data["status"] = "ready_for_edit_plan"

    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temp.replace(path)

    print(
        json.dumps(
            {
                "status": data["status"],
                "channel_category": result.understanding.channel_category,
                "channel_fit_score": result.understanding.channel_fit_score,
                "highlights": len(result.highlights),
                "manifest_path": str(path),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
