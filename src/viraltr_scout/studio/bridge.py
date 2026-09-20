from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from ..models import GateDecision, Source, Track, VideoCandidate
from ..storage.sqlite import SQLiteStore


DEFAULT_REPO = "ozgurozbakir/viraltr-scout"
ARTIFACT_NAME = "studio-queue"
FEED_FILENAME = "studio-feed.json"


def write_studio_feed(
    path: Path,
    candidates: list[VideoCandidate],
    *,
    notify_threshold: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "notify_threshold": notify_threshold,
        "candidates": [asdict(candidate) for candidate in candidates],
    }
    path.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            default=_json_default,
        )
        + "\n",
        encoding="utf-8",
    )


def import_studio_feed(path: Path, store: SQLiteStore) -> dict[str, int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    raw_candidates = data.get("candidates") or []
    imported = 0
    skipped = 0

    for item in raw_candidates:
        candidate = candidate_from_dict(item)
        if store.enqueue_studio(candidate):
            imported += 1
        else:
            skipped += 1

    return {
        "found": len(raw_candidates),
        "imported": imported,
        "skipped_existing": skipped,
    }


def sync_latest_artifact(
    *,
    repo: str,
    db_path: Path,
    inbox_dir: Path,
) -> dict[str, Any]:
    _require_gh()
    run_id = _latest_successful_daily_run(repo)

    with tempfile.TemporaryDirectory(prefix="viraltr-studio-sync-") as temp_dir:
        temp_path = Path(temp_dir)
        _run(
            [
                "gh",
                "run",
                "download",
                str(run_id),
                "--repo",
                repo,
                "--name",
                ARTIFACT_NAME,
                "--dir",
                str(temp_path),
            ]
        )
        feed_path = temp_path / FEED_FILENAME
        if not feed_path.exists():
            candidates = list(temp_path.rglob(FEED_FILENAME))
            if len(candidates) == 1:
                feed_path = candidates[0]
        if not feed_path.exists():
            raise RuntimeError(
                f"{FEED_FILENAME} was not found in artifact {ARTIFACT_NAME} "
                f"for run {run_id}."
            )

        inbox_dir.mkdir(parents=True, exist_ok=True)
        saved_feed = inbox_dir / f"studio-feed-run-{run_id}.json"
        shutil.copy2(feed_path, saved_feed)

        store = SQLiteStore(str(db_path))
        try:
            result = import_studio_feed(saved_feed, store)
            result["queue_total"] = store.studio_job_count()
        finally:
            store.close()

    return {
        "run_id": run_id,
        "feed_path": str(saved_feed),
        **result,
    }


def candidate_from_dict(data: dict[str, Any]) -> VideoCandidate:
    item = dict(data)
    item["source"] = Source(item["source"])
    item["track"] = Track(item["track"])
    if item.get("license_decision"):
        item["license_decision"] = GateDecision(item["license_decision"])
    if item.get("rights_decision"):
        item["rights_decision"] = GateDecision(item["rights_decision"])
    if isinstance(item.get("published_at"), str):
        item["published_at"] = datetime.fromisoformat(item["published_at"])
    return VideoCandidate(**item)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pull the latest Daily Scout Studio queue from GitHub Actions."
    )
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--db", default="data/viraltr.sqlite3")
    parser.add_argument("--inbox", default="data/studio-inbox")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    result = sync_latest_artifact(
        repo=args.repo,
        db_path=Path(args.db),
        inbox_dir=Path(args.inbox),
    )
    print(json.dumps(result, ensure_ascii=False))


def _latest_successful_daily_run(repo: str) -> int:
    output = _run(
        [
            "gh",
            "run",
            "list",
            "--repo",
            repo,
            "--workflow",
            "Daily Scout",
            "--status",
            "success",
            "--limit",
            "1",
            "--json",
            "databaseId",
        ]
    )
    data = json.loads(output)
    if not data:
        raise RuntimeError("No successful Daily Scout run was found.")
    return int(data[0]["databaseId"])


def _require_gh() -> None:
    if shutil.which("gh") is None:
        raise RuntimeError(
            "GitHub CLI (gh) is required for Studio sync and was not found in PATH."
        )


def _run(command: list[str]) -> str:
    result = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _json_default(value: Any):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot JSON-encode {type(value)!r}")


if __name__ == "__main__":
    main()
