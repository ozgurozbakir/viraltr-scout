from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from .model import GoalError, load_json, now, score, validate_goal

APPLICATION_ID = 0x47534C31


def identity(g):
    # Null dates/minutes retain player/opponent/season identity: do not duplicate unknown events.
    fields = [g[k] or "?" for k in ("player", "team", "opponent", "season", "match_date", "minute")]
    text = "|".join(" ".join(unicodedata.normalize("NFKC", x).casefold().split()) for x in fields)
    return hashlib.sha256(text.encode()).hexdigest()


class GoalStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if app not in (0, APPLICATION_ID) or (app == 0 and (tables or version)):
                raise GoalError("Refusing unrelated SQLite database")
            if version not in (0, 1):
                raise GoalError("Unsupported database schema; preserve DB and use compatible code")
            if version == 0:
                db.executescript(f"""
                BEGIN IMMEDIATE;
                CREATE TABLE goals (id TEXT PRIMARY KEY, identity TEXT UNIQUE NOT NULL,
                    player TEXT NOT NULL, payload TEXT NOT NULL, revision INTEGER NOT NULL);
                CREATE TABLE assets (sha256 TEXT PRIMARY KEY, source_url TEXT UNIQUE NOT NULL,
                    path TEXT NOT NULL, goal_id TEXT NOT NULL REFERENCES goals(id));
                PRAGMA application_id={APPLICATION_ID};
                PRAGMA user_version=1;
                COMMIT;
                """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, goal, *, expected_revision=None):
        return self.import_goals([goal], expected_revision=expected_revision)[0]

    def import_goals(self, goals, *, expected_revision=None):
        if not isinstance(goals, list) or not 1 <= len(goals) <= 1000:
            raise GoalError("Import requires 1..1000 goals")
        checked = [validate_goal(g) for g in goals]
        result = []
        try:
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                for g in checked:
                    old = db.execute("SELECT revision FROM goals WHERE id=?", (g["id"],)).fetchone()
                    if old:
                        if expected_revision != old[0] or g["revision"] != old[0]:
                            raise GoalError("Revision conflict; reread before update")
                        g["revision"] += 1
                    elif expected_revision is not None or g["revision"] != 0:
                        raise GoalError("New records require revision zero and no expected revision")
                    g["updated_at"] = now()
                    db.execute("INSERT INTO goals VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET identity=excluded.identity,player=excluded.player,payload=excluded.payload,revision=excluded.revision",
                               (g["id"], identity(g), g["player"], json.dumps(g, ensure_ascii=False, allow_nan=False), g["revision"]))
                    result.append(g)
        except sqlite3.IntegrityError as exc:
            raise GoalError("Duplicate goal identity or asset") from exc
        return result

    def get(self, goal_id):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM goals WHERE id=?", (goal_id,)).fetchone()
        if row is None:
            raise GoalError("Goal not found")
        return validate_goal(load_json(row[0]))

    def list(self, query="", *, verified_only=False):
        with self.connect() as db:
            # Search is literal, not SQL or wildcard input.
            rows = db.execute("SELECT payload FROM goals ORDER BY id").fetchall()
        goals = [validate_goal(load_json(r[0])) for r in rows]
        return [g for g in goals if query.casefold() in " ".join(str(g[k]) for k in ("player", "team", "opponent", "description")).casefold()
                and (not verified_only or g["research_status"] == "verified")]

    def ranked(self):
        # Incomplete ratings rank by known points, never normalize them to a fake /100.
        return sorted(self.list(verified_only=True), key=lambda g: (-score(g["scoring"])["known_points"], g["id"]))

    def export(self, target: Path, fmt="json"):
        target = Path(target)
        goals = self.list()
        target.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            with target.open("x", encoding="utf-8") as f:
                json.dump(goals, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
        elif fmt == "csv":
            fields = ["id", "player", "team", "opponent", "match_date", "minute", "final_score", "research_status", "rights_status", "known_points", "assessed_maximum"]
            with target.open("x", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                for g in goals:
                    row = {k: g[k] for k in fields if k in g}
                    row.update(rights_status=g["rights"]["status"], **{k: score(g["scoring"])[k] for k in ("known_points", "assessed_maximum")})
                    writer.writerow({k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v for k, v in row.items()})
        else:
            raise GoalError("Format must be json/csv")

    def snapshot(self, target: Path):
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Reserve without replacing any existing file. SQLite backup is transaction-consistent.
        with target.open("xb"):
            pass
        with self.connect() as source:
            dest = sqlite3.connect(target)
            try:
                source.backup(dest)
                if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise GoalError("Backup integrity failed")
            finally:
                dest.close()
        with target.open("rb") as handle:
            sha = hashlib.file_digest(handle, "sha256").hexdigest()
        return {"path": str(target), "schema_version": 1, "sha256": sha, "bytes": target.stat().st_size}

    @staticmethod
    def restore(snapshot: Path, destination: Path):
        # Rollback restores to a NEW database; it never overwrites/deletes working data.
        with sqlite3.connect(f"file:{Path(snapshot).resolve().as_posix()}?mode=ro", uri=True) as db:
            if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID or db.execute("PRAGMA user_version").fetchone()[0] != 1 or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise GoalError("Not a valid Goal Scout v1 backup")
        source = GoalStore(snapshot)
        source.snapshot(destination)
        return GoalStore(destination)
