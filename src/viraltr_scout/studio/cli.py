from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..storage.sqlite import SQLiteStore
from .media import FFmpegAudioExtractor, FFmpegSceneDetector, YtDlpDownloader
from .models import StudioStatus
from .providers import FasterWhisperTranscriber
from .runner import StudioRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ViralTR Studio local worker (language-agnostic intake and transcription)"
    )
    parser.add_argument("--db", default="data/viraltr.sqlite3")
    parser.add_argument("--work-dir", default="data/studio")
    parser.add_argument("--whisper-model", default="small")
    parser.add_argument("--whisper-device", default="auto")
    parser.add_argument("--whisper-compute-type", default="default")
    parser.add_argument("--max-highlights", type=int, default=8)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    store = SQLiteStore(args.db)
    candidate = store.claim_next_studio_candidate()
    if candidate is None:
        store.close()
        print("[studio] queue is empty")
        return

    runner = StudioRunner(
        downloader=YtDlpDownloader(),
        audio_extractor=FFmpegAudioExtractor(),
        scene_detector=FFmpegSceneDetector(),
        transcriber=FasterWhisperTranscriber(
            args.whisper_model,
            device=args.whisper_device,
            compute_type=args.whisper_compute_type,
        ),
        analyzer=None,
        max_highlights=args.max_highlights,
    )

    try:
        manifest = runner.process(candidate, Path(args.work_dir))
    except Exception as exc:
        store.update_studio_job(
            candidate,
            status=StudioStatus.FAILED,
            error=f"{type(exc).__name__}: {exc}",
        )
        store.close()
        raise

    manifest_path = Path(args.work_dir) / manifest.job_id / "manifest.json"
    store.update_studio_job(
        candidate,
        status=manifest.status,
        manifest_path=str(manifest_path),
        error=None,
    )
    queue_remaining = store.studio_job_count(StudioStatus.QUEUED)
    store.close()

    print(
        json.dumps(
            {
                "source_key": manifest.source_key,
                "status": manifest.status.value,
                "source_language": manifest.source_language,
                "transcript_segments": len(manifest.transcript),
                "scenes": len(manifest.scenes),
                "highlights": len(manifest.highlights),
                "manifest_path": str(manifest_path),
                "queue_remaining": queue_remaining,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
