"""Measured quotas and a serialized reservation. No automatic cleanup/downloads."""
from __future__ import annotations

import hashlib
import shutil
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from ..compact import create_jsonl_gz
from .locking import file_lock
from .model import GoalError, production_gate


@dataclass(frozen=True)
class Budget:
    cache_bytes: int = 5 * 1024**3
    temp_bytes: int = 2 * 1024**3
    minimum_free_fraction: float = .20

    def __post_init__(self):
        if any(type(x) is not int or x < 0 for x in (self.cache_bytes, self.temp_bytes)) or not 0 <= self.minimum_free_fraction < 1:
            raise GoalError("Invalid disk budget")


def inventory(root: Path):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(root)
    sizes, candidates = {}, []
    for area in ("cache", "temp"):
        folder = root / area
        total = 0
        if folder.exists() and folder.is_symlink():
            raise GoalError("Storage area must not be a symlink")
        for path in folder.rglob("*") if folder.exists() else []:
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise GoalError("Storage path escapes managed root")
            if path.is_file():
                size = path.stat().st_size
                total += size
                if area == "temp":
                    candidates.append({"path": str(path), "bytes": size, "action": "REVIEW_ONLY"})
        sizes[area] = total
    return {"disk_total": disk.total, "disk_free": disk.free, "usage": sizes,
            "cleanup_dry_run": candidates, "deletion_performed": False}


@contextmanager
def reserve(root: Path, area: str, expected_bytes: int, budget: Budget):
    root = Path(root).resolve()
    if area not in {"cache", "temp"} or type(expected_bytes) is not int or expected_bytes < 0:
        raise GoalError("Invalid reservation")
    with file_lock(root / ".storage.lock", timeout=5):
        measured = inventory(root)
        quota = getattr(budget, area + "_bytes")
        if measured["usage"][area] + expected_bytes > quota:
            raise GoalError(f"{area} quota exceeded")
        if measured["disk_free"] - expected_bytes < measured["disk_total"] * budget.minimum_free_fraction:
            raise GoalError("Minimum free disk margin would be breached")
        folder = root / area
        folder.mkdir(exist_ok=True)
        yield folder
        actual = inventory(root)
        if actual["usage"][area] > quota:
            raise GoalError("Writer exceeded quota; files retained for review")


def archive_records(target: Path, records):
    return create_jsonl_gz(target, records)


def register_licensed_asset(store, goal_id, path: Path, source_url: str, *, footage_record, territory="TR"):
    from .footage import require_reusable_footage
    from .model import url
    goal = store.get(goal_id)
    production_gate(goal, "licensed_footage", territory=territory)
    url(source_url)
    require_reusable_footage(goal, footage_record, territory=territory)
    if footage_record["video_url"] != source_url:
        raise GoalError("Asset source URL must be the licensed footage record's URL")
    path = Path(path).resolve()
    if not path.is_file():
        raise GoalError("Asset missing")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    try:
        with store.connect() as db:
            db.execute("INSERT INTO assets VALUES(?,?,?,?)", (sha, source_url, str(path), goal_id))
    except Exception as exc:
        import sqlite3
        if isinstance(exc, sqlite3.IntegrityError):
            raise GoalError("Duplicate asset content or URL; reuse existing asset") from exc
        raise
    return sha


def budget_report(budget):
    return asdict(budget)
