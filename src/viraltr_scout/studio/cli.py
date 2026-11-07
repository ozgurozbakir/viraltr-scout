from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ..storage.sqlite import SQLiteStore
from .media import FFmpegAudioExtractor, FFmpegSceneDetector, YtDlpDownloader
from .models import StudioStatus
from .providers import FasterWhisperTranscriber
from .semantic_openai import OpenAITurkishUnderstandingProvider
from .run_lock import RunLock, RunLockBusy
from .runner import StudioRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ViralTR Studio local worker (language-agnostic intake and transcription)"
    )
    parser.add_argument("--db", default="data/viraltr.sqlite3")
    parser.add_argument("--work-dir", default="data/studio")
    parser.add_argument("--whisper-model", default=os.getenv("VIRALTR_WHISPER_MODEL", "tiny"))
    parser.add_argument("--whisper-device", default=os.getenv("VIRALTR_WHISPER_DEVICE", "cpu"))
    parser.add_argument("--whisper-compute-type", default=os.getenv("VIRALTR_WHISPER_COMPUTE_TYPE", "int8"))
    parser.add_argument("--max-highlights", type=int, default=8)
    parser.add_argument("--channel-fit-threshold", type=float, default=60.0)
    parser.add_argument(
        "--semantic-provider",
        choices=("auto", "none", "openai"),
        default="auto",
    )
    parser.add_argument(
        "--semantic-model",
        default=os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    # Shares the auto worker's lock so a manual run never overlaps the scheduled one.
    lock = RunLock(Path(args.work_dir).parent / "viraltr-auto.lock")
    try:
        lock.acquire()
    except RunLockBusy as exc:
        print(f"[studio] skipped: {exc}")
        return
    try:
        _process_one(args)
    finally:
        lock.release()


def _process_one(args) -> None:
    store = SQLiteStore(args.db)
    candidate = store.claim_next_studio_candidate()
    if candidate is None:
        store.close()
        print("[studio] queue is empty")
        return

    analyzer = _build_analyzer(args.semantic_provider, args.semantic_model)

    runner = StudioRunner(
        downloader=YtDlpDownloader(),
        audio_extractor=FFmpegAudioExtractor(),
        scene_detector=FFmpegSceneDetector(),
        transcriber=FasterWhisperTranscriber(
            args.whisper_model,
            device=args.whisper_device,
            compute_type=args.whisper_compute_type,
        ),
        analyzer=analyzer,
        max_highlights=args.max_highlights,
        channel_fit_threshold=args.channel_fit_threshold,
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
                "channel_category": manifest.understanding.channel_category,
                "channel_fit_score": manifest.understanding.channel_fit_score,
                "manifest_path": str(manifest_path),
                "queue_remaining": queue_remaining,
            },
            ensure_ascii=False,
        )
    )


def _build_analyzer(provider: str, model: str):
    if provider == "none":
        return None
    if provider == "auto" and not os.getenv("OPENAI_API_KEY"):
        return None
    if provider in ("auto", "openai"):
        return OpenAITurkishUnderstandingProvider(model=model)
    raise ValueError(f"Unsupported semantic provider: {provider}")


if __name__ == "__main__":
    main()
