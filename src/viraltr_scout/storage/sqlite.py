from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from ..models import GateDecision, Source, Track, VideoCandidate
from ..studio.models import StudioStatus
from ..trends.base import TrendSignal


_CANDIDATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    track TEXT NOT NULL,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    author TEXT,
    license_name TEXT,
    license_url TEXT,
    license_decision TEXT,
    rights_decision TEXT,
    pre_score REAL,
    asset_score REAL,
    turkey_gap_score REAL,
    final_score REAL,
    payload_json TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    PRIMARY KEY (source, external_id)
);
"""

_TREND_SCHEMA = """
CREATE TABLE IF NOT EXISTS trend_signals (
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL,
    creator TEXT,
    views INTEGER,
    velocity_score REAL,
    route TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    PRIMARY KEY (source, external_id)
);
"""

_STUDIO_JOB_SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_jobs (
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    status TEXT NOT NULL,
    candidate_payload_json TEXT NOT NULL,
    manifest_path TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (source, external_id)
);
"""

# One row per (Istanbul day, message kind, item): lets a same-day re-run skip messages that were
# already posted or may have been posted, instead of sending them twice.
_NOTIFICATION_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS notification_log (
    day TEXT NOT NULL,
    kind TEXT NOT NULL,
    item_key TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL,
    error TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (day, kind, item_key)
);
"""


_STALE_MARKER = "Stale processing recovered"


class SQLiteStore:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute(_CANDIDATE_SCHEMA)
        self.connection.execute(_TREND_SCHEMA)
        self.connection.execute(_STUDIO_JOB_SCHEMA)
        self.connection.execute(_NOTIFICATION_LOG_SCHEMA)
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def notification_status(self, day: str, kind: str, item_key: str) -> str | None:
        row = self.connection.execute(
            "SELECT status FROM notification_log WHERE day = ? AND kind = ? AND item_key = ?",
            (day, kind, item_key),
        ).fetchone()
        return str(row[0]) if row else None

    def record_notification(
        self,
        day: str,
        kind: str,
        item_key: str,
        *,
        status: str,
        attempts: int,
        error: str | None,
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO notification_log (day, kind, item_key, status, attempts, error, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(day, kind, item_key) DO UPDATE SET
                status = excluded.status,
                attempts = notification_log.attempts + excluded.attempts,
                error = excluded.error,
                updated_at = excluded.updated_at
            """,
            (day, kind, item_key, status, attempts, error, datetime.now(timezone.utc).isoformat()),
        )
        self.connection.commit()

    def upsert(self, candidate: VideoCandidate) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = _candidate_payload(candidate)

        self.connection.execute(
            """
            INSERT INTO candidates (
                source, external_id, track, title, source_url, author,
                license_name, license_url, license_decision, rights_decision,
                pre_score, asset_score, turkey_gap_score, final_score,
                payload_json, first_seen, last_seen
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source, external_id) DO UPDATE SET
                track=excluded.track,
                title=excluded.title,
                source_url=excluded.source_url,
                author=excluded.author,
                license_name=excluded.license_name,
                license_url=excluded.license_url,
                license_decision=excluded.license_decision,
                rights_decision=excluded.rights_decision,
                pre_score=excluded.pre_score,
                asset_score=excluded.asset_score,
                turkey_gap_score=excluded.turkey_gap_score,
                final_score=excluded.final_score,
                payload_json=excluded.payload_json,
                last_seen=excluded.last_seen
            """,
            (
                candidate.source.value,
                candidate.external_id,
                candidate.track.value,
                candidate.title,
                candidate.source_url,
                candidate.author,
                candidate.license_name,
                candidate.license_url,
                candidate.license_decision.value if candidate.license_decision else None,
                candidate.rights_decision.value if candidate.rights_decision else None,
                candidate.pre_score,
                candidate.asset_score,
                candidate.turkey_gap_score,
                candidate.final_score,
                payload,
                now,
                now,
            ),
        )
        self.connection.commit()

    def upsert_trend(self, signal: TrendSignal) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(
            asdict(signal),
            ensure_ascii=False,
            default=_json_default,
            sort_keys=True,
        )
        self.connection.execute(
            """
            INSERT INTO trend_signals (
                source, external_id, title, source_url, creator, views,
                velocity_score, route, payload_json, first_seen, last_seen
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source, external_id) DO UPDATE SET
                title=excluded.title,
                source_url=excluded.source_url,
                creator=excluded.creator,
                views=excluded.views,
                velocity_score=excluded.velocity_score,
                route=excluded.route,
                payload_json=excluded.payload_json,
                last_seen=excluded.last_seen
            """,
            (
                signal.source.value,
                signal.external_id,
                signal.title,
                signal.source_url,
                signal.creator,
                signal.views,
                signal.velocity_score,
                signal.route.value,
                payload,
                now,
                now,
            ),
        )
        self.connection.commit()

    def enqueue_studio(self, candidate: VideoCandidate) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.connection.execute(
            """
            INSERT OR IGNORE INTO studio_jobs (
                source, external_id, status, candidate_payload_json,
                manifest_path, error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, NULL, NULL, ?, ?)
            """,
            (
                candidate.source.value,
                candidate.external_id,
                StudioStatus.QUEUED.value,
                _candidate_payload(candidate),
                now,
                now,
            ),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def claim_next_studio_candidate(self) -> VideoCandidate | None:
        row = self.connection.execute(
            """
            SELECT source, external_id, candidate_payload_json
            FROM studio_jobs
            WHERE status = ?
            ORDER BY created_at ASC
            LIMIT 1
            """,
            (StudioStatus.QUEUED.value,),
        ).fetchone()
        if not row:
            return None

        source, external_id, payload = row
        now = datetime.now(timezone.utc).isoformat()
        cursor = self.connection.execute(
            """
            UPDATE studio_jobs
            SET status = ?, updated_at = ?
            WHERE source = ? AND external_id = ? AND status = ?
            """,
            (
                StudioStatus.PROCESSING.value,
                now,
                source,
                external_id,
                StudioStatus.QUEUED.value,
            ),
        )
        self.connection.commit()
        if cursor.rowcount != 1:
            return None
        return _candidate_from_payload(json.loads(payload))

    def update_studio_job(
        self,
        candidate: VideoCandidate,
        *,
        status: StudioStatus,
        manifest_path: str | None = None,
        error: str | None = None,
    ) -> None:
        self.connection.execute(
            """
            UPDATE studio_jobs
            SET status = ?, manifest_path = COALESCE(?, manifest_path),
                error = ?, updated_at = ?
            WHERE source = ? AND external_id = ?
            """,
            (
                status.value,
                manifest_path,
                error,
                datetime.now(timezone.utc).isoformat(),
                candidate.source.value,
                candidate.external_id,
            ),
        )
        self.connection.commit()

    def recover_stale_processing(self, *, older_than_seconds: float) -> dict[str, int]:
        """Release jobs left in PROCESSING by a killed or crashed worker.

        A job is requeued once; if it gets stuck again it is marked FAILED so a
        source that repeatedly kills the worker cannot loop forever.
        """
        cutoff = datetime.fromtimestamp(
            datetime.now(timezone.utc).timestamp() - older_than_seconds,
            timezone.utc,
        ).isoformat()
        now = datetime.now(timezone.utc).isoformat()
        rows = self.connection.execute(
            """
            SELECT source, external_id, error
            FROM studio_jobs
            WHERE status = ? AND updated_at < ?
            """,
            (StudioStatus.PROCESSING.value, cutoff),
        ).fetchall()

        requeued = 0
        failed = 0
        for source, external_id, error in rows:
            if (error or "").startswith(_STALE_MARKER):
                status = StudioStatus.FAILED
                message = f"{_STALE_MARKER} twice; giving up."
                failed += 1
            else:
                status = StudioStatus.QUEUED
                message = f"{_STALE_MARKER} once; requeued."
                requeued += 1
            self.connection.execute(
                """
                UPDATE studio_jobs
                SET status = ?, error = ?, updated_at = ?
                WHERE source = ? AND external_id = ? AND status = ?
                """,
                (
                    status.value,
                    message,
                    now,
                    source,
                    external_id,
                    StudioStatus.PROCESSING.value,
                ),
            )
        self.connection.commit()
        return {"requeued": requeued, "failed": failed}

    def count(self) -> int:
        row = self.connection.execute("SELECT COUNT(*) FROM candidates").fetchone()
        return int(row[0]) if row else 0

    def trend_count(self) -> int:
        row = self.connection.execute("SELECT COUNT(*) FROM trend_signals").fetchone()
        return int(row[0]) if row else 0

    def studio_job_count(self, status: StudioStatus | None = None) -> int:
        if status is None:
            row = self.connection.execute("SELECT COUNT(*) FROM studio_jobs").fetchone()
        else:
            row = self.connection.execute(
                "SELECT COUNT(*) FROM studio_jobs WHERE status = ?",
                (status.value,),
            ).fetchone()
        return int(row[0]) if row else 0


def _candidate_payload(candidate: VideoCandidate) -> str:
    return json.dumps(
        asdict(candidate),
        ensure_ascii=False,
        default=_json_default,
        sort_keys=True,
    )


def _candidate_from_payload(data: dict[str, Any]) -> VideoCandidate:
    data = dict(data)
    data["source"] = Source(data["source"])
    data["track"] = Track(data["track"])
    if data.get("license_decision"):
        data["license_decision"] = GateDecision(data["license_decision"])
    if data.get("rights_decision"):
        data["rights_decision"] = GateDecision(data["rights_decision"])
    if isinstance(data.get("published_at"), str):
        data["published_at"] = datetime.fromisoformat(data["published_at"])
    return VideoCandidate(**data)


def _json_default(value: Any):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot JSON-encode {type(value)!r}")
