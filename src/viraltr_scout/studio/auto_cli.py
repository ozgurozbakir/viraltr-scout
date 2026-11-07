from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..storage.sqlite import SQLiteStore
from .run_lock import DEFAULT_STALE_SECONDS, RunLock, RunLockBusy
from .bridge import DEFAULT_REPO, sync_latest_artifact
from .media import FFmpegAudioExtractor, FFmpegSceneDetector, YtDlpDownloader
from .models import StudioStatus
from .production_cli import produce_manifest
from .providers import FasterWhisperTranscriber
from .reanalyze_cli import reanalyze_manifest
from .runner import StudioRunner
from .semantic_openai import OpenAITurkishUnderstandingProvider


# Paid stages (semantic re-analysis, production) are retried at most this many
# times per manifest across daily runs.
MAX_FAILED_ATTEMPTS = 2
ATTEMPTS_FILENAME = "auto_attempts.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "One-command ViralTR local worker: sync Daily Scout, process queued "
            "candidates, apply Channel DNA, and render review drafts."
        )
    )
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--db", default="data/viraltr.sqlite3")
    parser.add_argument("--work-dir", default="data/studio")
    parser.add_argument("--inbox", default="data/studio-inbox")
    parser.add_argument("--max-jobs", type=int, default=3)
    parser.add_argument("--max-productions", type=int, default=3)
    parser.add_argument("--channel-fit-threshold", type=float, default=60.0)
    parser.add_argument(
        "--whisper-model",
        default=os.getenv("VIRALTR_WHISPER_MODEL", "tiny"),
    )
    parser.add_argument(
        "--whisper-device",
        default=os.getenv("VIRALTR_WHISPER_DEVICE", "cpu"),
    )
    parser.add_argument(
        "--whisper-compute-type",
        default=os.getenv("VIRALTR_WHISPER_COMPUTE_TYPE", "int8"),
    )
    parser.add_argument(
        "--semantic-model",
        default=os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
    )
    parser.add_argument(
        "--production-model",
        default=os.getenv(
            "VIRALTR_PRODUCTION_MODEL",
            os.getenv("VIRALTR_SEMANTIC_MODEL", "gpt-5.6-luna"),
        ),
    )
    parser.add_argument("--no-sync", action="store_true")
    parser.add_argument("--no-produce", action="store_true")
    return parser


def default_lock_path(work_dir: Path) -> Path:
    return Path(work_dir).parent / "viraltr-auto.lock"


def run_auto(
    *,
    repo: str,
    db_path: Path,
    work_dir: Path,
    inbox_dir: Path,
    max_jobs: int = 3,
    max_productions: int = 3,
    channel_fit_threshold: float = 60.0,
    whisper_model: str = "tiny",
    whisper_device: str = "cpu",
    whisper_compute_type: str = "int8",
    semantic_model: str = "gpt-5.6-luna",
    production_model: str = "gpt-5.6-luna",
    do_sync: bool = True,
    do_produce: bool = True,
    lock_path: Path | None = None,
    stale_processing_seconds: float = DEFAULT_STALE_SECONDS,
    max_failed_attempts: int = MAX_FAILED_ATTEMPTS,
) -> dict[str, Any]:
    lock = RunLock(lock_path or default_lock_path(work_dir))
    try:
        lock.acquire()
    except RunLockBusy as exc:
        # Never run two workers at once: they would double-process and double-pay.
        return {"skipped": True, "reason": str(exc)}
    try:
        return _run_auto_locked(
            repo=repo,
            db_path=db_path,
            work_dir=work_dir,
            inbox_dir=inbox_dir,
            max_jobs=max_jobs,
            max_productions=max_productions,
            channel_fit_threshold=channel_fit_threshold,
            whisper_model=whisper_model,
            whisper_device=whisper_device,
            whisper_compute_type=whisper_compute_type,
            semantic_model=semantic_model,
            production_model=production_model,
            do_sync=do_sync,
            do_produce=do_produce,
            stale_processing_seconds=stale_processing_seconds,
            max_failed_attempts=max_failed_attempts,
        )
    finally:
        lock.release()


def _run_auto_locked(
    *,
    repo: str,
    db_path: Path,
    work_dir: Path,
    inbox_dir: Path,
    max_jobs: int,
    max_productions: int,
    channel_fit_threshold: float,
    whisper_model: str,
    whisper_device: str,
    whisper_compute_type: str,
    semantic_model: str,
    production_model: str,
    do_sync: bool,
    do_produce: bool,
    stale_processing_seconds: float,
    max_failed_attempts: int,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "sync": None,
        "sync_error": None,
        "stale_recovered": None,
        "processed": [],
        "processing_errors": [],
        "reanalyzed": [],
        "produced": [],
        "production_errors": [],
        "skipped_after_failures": [],
    }

    if do_sync:
        try:
            summary["sync"] = sync_latest_artifact(
                repo=repo,
                db_path=db_path,
                inbox_dir=inbox_dir,
            )
        except Exception as exc:
            # A temporary GitHub/network problem must not prevent local queued work.
            summary["sync_error"] = f"{type(exc).__name__}: {exc}"

    store = SQLiteStore(str(db_path))
    runner: StudioRunner | None = None
    try:
        summary["stale_recovered"] = store.recover_stale_processing(
            older_than_seconds=stale_processing_seconds,
        )
        for _ in range(max(0, max_jobs)):
            candidate = store.claim_next_studio_candidate()
            if candidate is None:
                break

            if runner is None:
                analyzer = (
                    OpenAITurkishUnderstandingProvider(model=semantic_model)
                    if os.getenv("OPENAI_API_KEY")
                    else None
                )
                runner = StudioRunner(
                    downloader=YtDlpDownloader(),
                    audio_extractor=FFmpegAudioExtractor(),
                    scene_detector=FFmpegSceneDetector(),
                    transcriber=FasterWhisperTranscriber(
                        whisper_model,
                        device=whisper_device,
                        compute_type=whisper_compute_type,
                    ),
                    analyzer=analyzer,
                    max_highlights=8,
                    channel_fit_threshold=channel_fit_threshold,
                )

            try:
                manifest = runner.process(candidate, work_dir)
                manifest_path = work_dir / manifest.job_id / "manifest.json"
                store.update_studio_job(
                    candidate,
                    status=manifest.status,
                    manifest_path=str(manifest_path),
                    error=None,
                )
                summary["processed"].append(
                    {
                        "source_key": manifest.source_key,
                        "status": manifest.status.value,
                        "channel_fit_score": manifest.understanding.channel_fit_score,
                        "manifest_path": str(manifest_path),
                    }
                )
            except Exception as exc:
                store.update_studio_job(
                    candidate,
                    status=StudioStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                )
                summary["processing_errors"].append(
                    {
                        "source_key": candidate.key,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
    finally:
        summary["queue_remaining"] = store.studio_job_count(StudioStatus.QUEUED)
        store.close()

    if not do_produce or not os.getenv("OPENAI_API_KEY"):
        return summary

    production_attempts = 0
    reanalysis_attempts = 0
    for manifest_path in _manifest_paths(work_dir):
        stage = "read"
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            status = str(data.get("status") or "")
            understanding = data.get("understanding") or {}
            fit_score = understanding.get("channel_fit_score")

            if status in {"needs_semantic_analysis", "ready_for_edit_plan"} and fit_score is None:
                stage = "semantic"
                if _failures(manifest_path, stage) >= max_failed_attempts:
                    summary["skipped_after_failures"].append(
                        {"manifest_path": str(manifest_path), "stage": stage}
                    )
                    continue
                if reanalysis_attempts >= max(0, max_productions):
                    continue
                reanalysis_attempts += 1
                result = reanalyze_manifest(
                    manifest_path,
                    channel_fit_threshold=channel_fit_threshold,
                    model=semantic_model,
                    max_highlights=8,
                )
                summary["reanalyzed"].append(result)
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                status = str(data.get("status") or "")

            if status != StudioStatus.READY_FOR_EDIT_PLAN.value:
                continue

            draft_path = manifest_path.parent / "production" / "draft_vertical.mp4"
            if draft_path.exists() and draft_path.stat().st_size > 0:
                continue

            stage = "production"
            if _failures(manifest_path, stage) >= max_failed_attempts:
                summary["skipped_after_failures"].append(
                    {"manifest_path": str(manifest_path), "stage": stage}
                )
                continue
            if production_attempts >= max(0, max_productions):
                break
            production_attempts += 1
            result = produce_manifest(
                manifest_path,
                model=production_model,
            )
            summary["produced"].append(result)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            if stage in {"semantic", "production"}:
                _record_failure(manifest_path, stage, error)
            summary["production_errors"].append(
                {
                    "manifest_path": str(manifest_path),
                    "stage": stage,
                    "error": error,
                }
            )

    return summary


def _attempts_path(manifest_path: Path) -> Path:
    return manifest_path.parent / ATTEMPTS_FILENAME


def _load_attempts(manifest_path: Path) -> dict[str, Any]:
    path = _attempts_path(manifest_path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _failures(manifest_path: Path, stage: str) -> int:
    entry = _load_attempts(manifest_path).get(stage) or {}
    try:
        return int(entry.get("failures", 0))
    except (TypeError, ValueError):
        return 0


def _record_failure(manifest_path: Path, stage: str, error: str) -> None:
    """Persist paid-stage failures so the daily worker stops retrying after a limit.

    Delete the attempts file to allow another try after fixing the cause.
    """
    data = _load_attempts(manifest_path)
    entry = data.get(stage) if isinstance(data.get(stage), dict) else {}
    entry["failures"] = int(entry.get("failures", 0)) + 1
    entry["last_error"] = error[:1000]
    entry["last_failed_at"] = datetime.now(timezone.utc).isoformat()
    data[stage] = entry
    _attempts_path(manifest_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _manifest_paths(work_dir: Path) -> list[Path]:
    if not work_dir.exists():
        return []
    paths = list(work_dir.glob("*/manifest.json"))
    paths.sort(key=lambda item: item.stat().st_mtime)
    return paths


def main() -> None:
    args = build_parser().parse_args()
    result = run_auto(
        repo=args.repo,
        db_path=Path(args.db),
        work_dir=Path(args.work_dir),
        inbox_dir=Path(args.inbox),
        max_jobs=args.max_jobs,
        max_productions=args.max_productions,
        channel_fit_threshold=args.channel_fit_threshold,
        whisper_model=args.whisper_model,
        whisper_device=args.whisper_device,
        whisper_compute_type=args.whisper_compute_type,
        semantic_model=args.semantic_model,
        production_model=args.production_model,
        do_sync=not args.no_sync,
        do_produce=not args.no_produce,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
