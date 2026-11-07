"""Small, local file queue. No command execution, remote sync, or automatic approval.

All writers must use this API. The OS lock serializes compliant local writers;
it is not a distributed lock or authentication boundary against other OS users.
"""
from __future__ import annotations

import argparse
import errno
import heapq
import json
import os
import re
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MAX_TASK_BYTES = 64 * 1024
MAX_REPORT_BYTES = 8 * 1024
MAX_MESSAGE_BYTES = 4 * 1024
MAX_DAILY_MESSAGES_BYTES = 256 * 1024
MAX_MESSAGES_BYTES = 5 * 1024 * 1024
STATES = {"TODO", "IN_PROGRESS", "BLOCKED", "REVIEW_REQUIRED", "APPROVED", "DONE"}
AGENTS = {"Atlas", "Vega"}
AUTOMATION_KINDS = {"local_test", "local_review"}
ID_PATTERN = re.compile(r"[A-Z][A-Z0-9]{1,15}-[0-9]{3,9}\Z")


class CoordinationError(ValueError):
    pass


class Conflict(CoordinationError):
    pass


class Busy(CoordinationError):
    pass


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise CoordinationError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_constant(value):
    raise CoordinationError(f"Invalid JSON constant: {value}")


def validate_task(task: dict) -> dict:
    if not isinstance(task, dict):
        raise CoordinationError("Task must be a JSON object")
    for field in ("id", "title", "owner", "status", "created_at", "updated_at"):
        if not isinstance(task.get(field), str) or not task[field].strip():
            raise CoordinationError(f"Missing/invalid {field}")
    if not ID_PATTERN.fullmatch(task["id"]):
        raise CoordinationError("Invalid task ID")
    if task["status"] not in STATES:
        raise CoordinationError("Unknown task state")
    if task["owner"] not in AGENTS:
        raise CoordinationError("Only Atlas/Vega tasks are supported")
    revision = task.get("revision", 0)  # Legacy SYS-001/002 remain readable.
    if type(revision) is not int or revision < 0:
        raise CoordinationError("Invalid revision")
    for field in ("created_at", "updated_at"):
        try:
            datetime.fromisoformat(task[field])
        except ValueError as exc:
            raise CoordinationError(f"Invalid {field}") from exc
    criteria = task.get("acceptance_criteria")
    if not isinstance(criteria, list) or not criteria or any(
        not isinstance(x, str) or not x.strip() for x in criteria
    ):
        raise CoordinationError("Acceptance criteria must be nonempty strings")
    if not isinstance(task.get("history"), list) or any(
        not isinstance(x, dict) for x in task["history"]
    ):
        raise CoordinationError("Invalid history")
    automation = task.get("automation")
    if automation is not None and (
        not isinstance(automation, dict)
        or type(automation.get("enabled")) is not bool
        or automation.get("kind") not in AUTOMATION_KINDS
        or set(automation) - {"enabled", "kind"}
    ):
        raise CoordinationError("Automation must opt in to local_test/local_review only")
    return task


@contextmanager
def file_lock(path: Path, timeout: float = 2.0):
    """One byte, persistent file; OS releases its lock even after process death."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"\0")
            handle.flush()
        deadline = time.monotonic() + timeout
        acquired = False
        while not acquired:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise Busy("Coordination writer is busy; retry later") from exc
                time.sleep(0.02)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class TaskStore:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def _path(self, relative: str) -> Path:
        path = self.root / relative
        if not path.resolve().is_relative_to(self.root):
            raise CoordinationError("Path escapes coordination root")
        return path

    def _task_path(self, task_id: str) -> Path:
        if not isinstance(task_id, str) or not ID_PATTERN.fullmatch(task_id):
            raise CoordinationError("Invalid task ID")
        return self._path(f"tasks/{task_id}.json")

    def _lock(self):
        return file_lock(self._path("state/coordination.lock"))

    def read(self, task_id: str) -> dict:
        path = self._task_path(task_id)
        with path.open("rb") as f:
            data = f.read(MAX_TASK_BYTES + 1)
        if len(data) > MAX_TASK_BYTES:
            raise CoordinationError("Task exceeds 64 KiB")
        try:
            task = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_pairs,
                              parse_constant=_bad_constant)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise CoordinationError(f"Invalid task JSON: {task_id}") from exc
        validate_task(task)
        if task["id"] != task_id:
            raise CoordinationError("Task ID does not match filename")
        return task

    def list(self) -> list[dict]:
        directory = self._path("tasks")
        if not directory.exists():
            return []
        paths = sorted(directory.glob("*.json"))
        if len(paths) > 500:
            raise CoordinationError("More than 500 active tasks; review/archive explicitly")
        return [self.read(p.stem) for p in paths]

    def ready(self, actor: str) -> list[dict]:
        self._actor(actor)
        tasks = self.list()
        if any(t["owner"] == actor and t["status"] == "IN_PROGRESS" for t in tasks):
            return []
        return [task for task in tasks if task["owner"] == actor
                and task["status"] == "TODO"
                and (task.get("automation") or {}).get("enabled") is True]

    def _write(self, task: dict) -> None:
        validate_task(task)
        data = (json.dumps(task, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
        if len(data) > MAX_TASK_BYTES:
            raise CoordinationError("Task exceeds 64 KiB; archive history explicitly")
        path = self._task_path(task["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        # A failed replace preserves the original and leaves a visible .pending
        # file for inspection. No source/user files are automatically removed.
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".",
                                         suffix=".pending", delete=False) as f:
            temporary = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)

    def _message(self, actor: str, task_id: str, event: str,
                 summary: str, phase: str = "RECORDED", operation_id: str | None = None) -> dict:
        self._actor(actor)
        self._task_path(task_id)
        if any(not isinstance(v, str) or not v.strip() for v in (event, summary)):
            raise CoordinationError("Message event and summary are required")
        record = {"id": uuid.uuid4().hex, "operation_id": operation_id,
                  "at": datetime.now(timezone.utc).isoformat(), "actor": actor,
                  "task_id": task_id, "event": event, "phase": phase, "summary": summary}
        encoded = (json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
        if len(encoded) > MAX_MESSAGE_BYTES:
            raise CoordinationError("Message exceeds 4 KiB")
        return record

    def _append_messages(self, records: list[dict]) -> None:
        """Called under the same process lock as task updates."""
        for record in records:
            self._actor(record["actor"])
        now = datetime.now(timezone.utc).date().isoformat()
        groups = {}
        for record in records:
            name = f"messages/{now}-{record['actor']}.jsonl"
            groups.setdefault(name, bytearray()).extend(
                (json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))
        directory = self._path("messages")
        existing = sum(p.stat().st_size for p in directory.glob("*.jsonl"))
        if existing + sum(map(len, groups.values())) > MAX_MESSAGES_BYTES:
            raise CoordinationError("Message budget full; archive/review explicitly, no files deleted")
        for relative, data in groups.items():
            path = self._path(relative)
            size = path.stat().st_size if path.exists() else 0
            if size + len(data) > MAX_DAILY_MESSAGES_BYTES:
                raise CoordinationError("Daily message budget full; review before more mutations")
        for relative, data in groups.items():
            path = self._path(relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("ab") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())

    def _commit(self, task: dict, actor: str, event: str) -> None:
        """Audit intent first; never hide an ambiguous storage failure as success."""
        operation = uuid.uuid4().hex
        detail = f"revision={task.get('revision', 0)}; status={task['status']}"
        intent = self._message(actor, task["id"], event, detail, "INTENT", operation)
        completed = self._message(actor, task["id"], event, detail, "COMMITTED", operation)
        # Reserve budget for both entries before changing the task. The lock
        # prevents another compliant writer from consuming the reservation.
        directory = self._path("messages")
        required = sum(len((json.dumps(x, ensure_ascii=False) + "\n").encode()) for x in (intent, completed))
        total = sum(p.stat().st_size for p in directory.glob("*.jsonl"))
        daily = self._path(f"messages/{datetime.now(timezone.utc).date().isoformat()}-{actor}.jsonl")
        if total + required > MAX_MESSAGES_BYTES or (daily.stat().st_size if daily.exists() else 0) + required > MAX_DAILY_MESSAGES_BYTES:
            raise CoordinationError("Audit budget full; task was not changed")
        self._append_messages([intent])
        try:
            self._write(task)
        except Exception:
            failed = self._message(actor, task["id"], event, "Task write failed; inspect state", "FAILED", operation)
            try:
                self._append_messages([failed])
            except (OSError, CoordinationError):
                pass
            raise
        try:
            self._append_messages([completed])
        except (OSError, CoordinationError) as exc:
            raise CoordinationError("Task saved but completion audit failed; reread state, do not rerun") from exc

    def post_message(self, task_id: str, *, actor: str, event: str, summary: str) -> dict:
        """Record file changes/tests/handoffs; never runs the message as code."""
        with self._lock():
            self.read(task_id)
            record = self._message(actor, task_id, event, summary)
            self._append_messages([record])
            return record

    def messages(self, limit: int = 20) -> list[dict]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise CoordinationError("Message limit must be 1..100")
        result = []
        sequence = 0
        # Read under the lock so a partially appended line is never presented
        # as a complete message by compliant local writers/readers.
        with self._lock():
            for path in sorted(self._path("messages").glob("*.jsonl")):
                path = self._path(path.relative_to(self.root).as_posix())
                with path.open("rb") as f:
                    while line := f.readline(MAX_MESSAGE_BYTES + 1):
                        if len(line) > MAX_MESSAGE_BYTES or not line.endswith(b"\n"):
                            raise CoordinationError("Incomplete/oversized message; inspect journal")
                        try:
                            record = json.loads(line, object_pairs_hook=_pairs, parse_constant=_bad_constant)
                        except (ValueError, UnicodeError) as exc:
                            raise CoordinationError("Invalid message journal") from exc
                        if (not isinstance(record, dict) or record.get("actor") not in AGENTS
                                or not isinstance(record.get("at"), str)):
                            raise CoordinationError("Invalid message record")
                        sequence += 1
                        item = (record["at"], sequence, record)
                        if len(result) < limit:
                            heapq.heappush(result, item)
                        else:
                            heapq.heappushpop(result, item)
        return [item[2] for item in sorted(result)]

    @staticmethod
    def _actor(actor: str):
        if actor not in AGENTS:
            raise CoordinationError("Actor must be Atlas or Vega")

    @staticmethod
    def _revision(task: dict, expected: int):
        if type(expected) is not int or task.get("revision", 0) != expected:
            raise Conflict("Stale revision; reread task before acting")

    @staticmethod
    def _event(task: dict, actor: str, event: str):
        task["revision"] = task.get("revision", 0) + 1
        task["updated_at"] = datetime.now(timezone.utc).isoformat()
        task["history"].append({"date": task["updated_at"], "actor": actor, "event": event})

    def create(self, task_id: str, *, title: str, owner: str,
               criteria: list[str], actor: str = "Atlas",
               automation_kind: str | None = None) -> dict:
        self._actor(actor)
        self._actor(owner)
        with self._lock():
            if self._task_path(task_id).exists():
                raise Conflict("Task already exists")
            now = datetime.now(timezone.utc).isoformat()
            task = {"id": task_id, "title": title, "owner": owner, "status": "TODO",
                    "revision": 0, "created_at": now, "updated_at": now,
                    "acceptance_criteria": criteria,
                    "history": [{"date": now, "actor": actor, "event": "Created"}]}
            if automation_kind is not None:
                task["automation"] = {"enabled": True, "kind": automation_kind}
            self._commit(task, actor, "CREATE")
            return task

    def claim(self, task_id: str, *, actor: str, expected_revision: int) -> dict:
        self._actor(actor)
        with self._lock():
            task = self.read(task_id)
            self._revision(task, expected_revision)
            if task["owner"] != actor or task["status"] not in {"TODO", "BLOCKED"}:
                raise Conflict("Task is not available to this actor")
            if any(t["owner"] == actor and t["status"] == "IN_PROGRESS" for t in self.list()):
                raise Conflict("Actor already has an active task; finish it before claiming another")
            task["status"] = "IN_PROGRESS"
            task["execution_id"] = uuid.uuid4().hex
            self._event(task, actor, "Claimed")
            self._commit(task, actor, "CLAIM")
            return task

    def finish(self, task_id: str, *, actor: str, expected_revision: int,
               execution_id: str, summary: str, blocked: bool = False) -> dict:
        """Submit a small report, never approve work or mark it DONE."""
        self._actor(actor)
        if not isinstance(summary, str) or not summary.strip():
            raise CoordinationError("A nonempty report is required")
        if type(blocked) is not bool:
            raise CoordinationError("blocked must be boolean")
        with self._lock():
            task = self.read(task_id)
            self._revision(task, expected_revision)
            if (task["status"] != "IN_PROGRESS" or task["owner"] != actor
                    or not execution_id or task.get("execution_id") != execution_id):
                raise Conflict("Execution does not own this task")
            state = "BLOCKED" if blocked else "REVIEW_REQUIRED"
            report = (f"# {task_id} — {actor}\n\nExecution: {execution_id}\n"
                      f"\nResult: {state}\n\n{summary.strip()}\n").encode("utf-8")
            if len(report) > MAX_REPORT_BYTES:
                raise CoordinationError("Report exceeds 8 KiB")
            relative = f"reports/{task_id}-{execution_id}-{expected_revision + 1}.md"
            path = self._path(relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                if path.read_bytes() != report:
                    raise Conflict("Existing report differs; inspect failed submission")
            else:
                with path.open("xb") as f:
                    f.write(report)
                    f.flush()
                    os.fsync(f.fileno())
            task["status"] = state
            task["report_path"] = relative
            self._event(task, actor, f"Submitted {state}: {relative}")
            self._commit(task, actor, state)
            return task

    def adopt(self, task_id: str, *, actor: str, expected_revision: int) -> dict:
        """Give an existing manual IN_PROGRESS task its first execution ID."""
        self._actor(actor)
        with self._lock():
            task = self.read(task_id)
            self._revision(task, expected_revision)
            if (task["status"] != "IN_PROGRESS" or task["owner"] != actor
                    or task.get("execution_id")):
                raise Conflict("Only an unclaimed manual task can be adopted by its owner")
            if any(t["id"] != task_id and t["owner"] == actor and t["status"] == "IN_PROGRESS"
                   for t in self.list()):
                raise Conflict("Actor has another active task; resolve manual ownership first")
            task["execution_id"] = uuid.uuid4().hex
            self._event(task, actor, "Manual task adopted")
            self._commit(task, actor, "ADOPT")
            return task

    def request_changes(self, task_id: str, *, actor: str,
                        expected_revision: int, reason: str) -> dict:
        self._actor(actor)
        if not isinstance(reason, str) or not reason.strip() or len(reason.encode()) > 2048:
            raise CoordinationError("Provide a short review reason")
        with self._lock():
            task = self.read(task_id)
            self._revision(task, expected_revision)
            if task["status"] != "REVIEW_REQUIRED" or actor == task["owner"]:
                raise Conflict("Only the other agent can request changes to a submitted task")
            task["status"] = "TODO"
            task.pop("execution_id", None)
            self._event(task, actor, "Changes requested: " + reason.strip())
            self._commit(task, actor, "REQUEST_CHANGES")
            return task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("coordination"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    ready = sub.add_parser("ready")
    ready.add_argument("--actor", required=True, choices=sorted(AGENTS))
    messages = sub.add_parser("messages")
    messages.add_argument("--limit", type=int, default=20)
    message = sub.add_parser("message")
    message.add_argument("id")
    message.add_argument("--actor", required=True, choices=sorted(AGENTS))
    message.add_argument("--event", required=True)
    message.add_argument("--summary", required=True)
    show = sub.add_parser("show")
    show.add_argument("id")
    create = sub.add_parser("create")
    create.add_argument("id")
    create.add_argument("--owner", required=True, choices=sorted(AGENTS))
    create.add_argument("--title", required=True)
    create.add_argument("--criterion", action="append", required=True)
    create.add_argument("--automation-kind", choices=sorted(AUTOMATION_KINDS))
    for name in ("claim", "adopt", "submit", "block", "request-changes"):
        p = sub.add_parser(name)
        p.add_argument("id")
        p.add_argument("--actor", required=True, choices=sorted(AGENTS))
        p.add_argument("--revision", required=True, type=int)
        if name in {"submit", "block"}:
            p.add_argument("--execution-id", required=True)
            p.add_argument("--summary", required=True)
        elif name == "request-changes":
            p.add_argument("--reason", required=True)
    args = parser.parse_args()
    store = TaskStore(args.root)
    try:
        if args.command == "ready":
            result = [{k: t.get(k, 0 if k == "revision" else None)
                       for k in ("id", "owner", "status", "revision", "automation")}
                      for t in store.ready(args.actor)]
        elif args.command == "messages":
            result = store.messages(args.limit)
        elif args.command == "message":
            result = store.post_message(args.id, actor=args.actor, event=args.event, summary=args.summary)
        elif args.command == "list":
            result = [{k: t.get(k, 0 if k == "revision" else None)
                       for k in ("id", "owner", "status", "revision")} for t in store.list()]
        elif args.command == "show":
            result = store.read(args.id)
        elif args.command == "create":
            result = store.create(args.id, title=args.title, owner=args.owner,
                                  criteria=args.criterion, automation_kind=args.automation_kind)
        elif args.command in {"claim", "adopt"}:
            result = getattr(store, args.command)(args.id, actor=args.actor, expected_revision=args.revision)
        elif args.command == "request-changes":
            result = store.request_changes(args.id, actor=args.actor,
                                           expected_revision=args.revision, reason=args.reason)
        else:
            result = store.finish(args.id, actor=args.actor, expected_revision=args.revision,
                                  execution_id=args.execution_id, summary=args.summary,
                                  blocked=args.command == "block")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (CoordinationError, OSError) as exc:
        parser.exit(2, f"coordination: {exc}\n")


if __name__ == "__main__":
    main()
