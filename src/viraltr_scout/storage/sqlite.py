from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from ..models import VideoCandidate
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


class SQLiteStore:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.execute(_CANDIDATE_SCHEMA)
        self.connection.execute(_TREND_SCHEMA)
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()

    def upsert(self, candidate: VideoCandidate) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(
            asdict(candidate),
            ensure_ascii=False,
            default=_json_default,
            sort_keys=True,
        )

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

    def count(self) -> int:
        row = self.connection.execute("SELECT COUNT(*) FROM candidates").fetchone()
        return int(row[0]) if row else 0

    def trend_count(self) -> int:
        row = self.connection.execute("SELECT COUNT(*) FROM trend_signals").fetchone()
        return int(row[0]) if row else 0


def _json_default(value: Any):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot JSON-encode {type(value)!r}")
