from __future__ import annotations

import argparse
import json
from pathlib import Path

from .model import GoalError, load_json, production_gate, score
from .storage import Budget, archive_records, budget_report, inventory
from .store import GoalStore
from .studio import export_edit_plan


def main(argv=None):
    p = argparse.ArgumentParser(description="Local Goal Scout; no download/publish commands")
    p.add_argument("--db", type=Path, default=Path("data/goal_scout/goals.sqlite3"))
    sub = p.add_subparsers(dest="command", required=True)
    for cmd in ("import", "update"):
        q = sub.add_parser(cmd)
        q.add_argument("file", type=Path)
        if cmd == "update":
            q.add_argument("--expected-revision", type=int, required=True)
    q = sub.add_parser("get"); q.add_argument("id")
    q = sub.add_parser("list"); q.add_argument("--query", default=""); q.add_argument("--verified", action="store_true")
    sub.add_parser("rank")
    q = sub.add_parser("export"); q.add_argument("target", type=Path); q.add_argument("--format", choices=["json", "csv"], default="json")
    q = sub.add_parser("backup"); q.add_argument("target", type=Path)
    q = sub.add_parser("restore"); q.add_argument("snapshot", type=Path); q.add_argument("destination", type=Path)
    q = sub.add_parser("archive"); q.add_argument("target", type=Path)
    q = sub.add_parser("storage"); q.add_argument("--root", type=Path, default=Path("data/goal_scout")); q.add_argument("--cache-mib", type=int, default=5120); q.add_argument("--temp-mib", type=int, default=2048)
    q = sub.add_parser("plan"); q.add_argument("id"); q.add_argument("content", type=Path); q.add_argument("target", type=Path); q.add_argument("--route", choices=["original_graphics", "licensed_footage"], default="original_graphics"); q.add_argument("--footage-file", type=Path)
    args = p.parse_args(argv)
    try:
        if args.command == "storage":
            result = inventory(args.root) | {"budget": budget_report(Budget(args.cache_mib*1024**2, args.temp_mib*1024**2))}
        elif args.command == "restore":
            GoalStore.restore(args.snapshot, args.destination)
            result = {"restored_to": str(args.destination), "source_preserved": True}
        else:
            store = GoalStore(args.db)
            if args.command in {"import", "update"}:
                if args.file.stat().st_size > 8*1024**2:
                    raise GoalError("Import exceeds 8 MiB")
                data = load_json(args.file.read_text(encoding="utf-8"))
                result = store.import_goals(data if isinstance(data, list) else [data], expected_revision=getattr(args, "expected_revision", None))
            elif args.command == "get": result = store.get(args.id)
            elif args.command == "list": result = store.list(args.query, verified_only=args.verified)
            elif args.command == "rank": result = [{"id": g["id"], "player": g["player"], **score(g["scoring"])} for g in store.ranked()]
            elif args.command == "export": store.export(args.target, args.format); result = {"exported": str(args.target)}
            elif args.command == "backup": result = store.snapshot(args.target)
            elif args.command == "archive": result = archive_records(args.target, store.list())
            elif args.command == "plan":
                record = None
                if args.route == "licensed_footage":
                    if not args.footage_file:
                        raise GoalError("--footage-file is required for licensed_footage")
                    from .footage import load_footage_sources
                    eligible = [r for r in load_footage_sources(args.footage_file.read_text(encoding="utf-8"))
                                if r["goal_id"] == args.id and r["production_eligibility"] == "PRODUCTION_ELIGIBLE"]
                    record = eligible[0] if eligible else None
                export_edit_plan(store.get(args.id), load_json(args.content.read_text(encoding="utf-8")), args.target, args.route,
                                 footage_record=record)
                result = {"plan": str(args.target), "auto_run": False}
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (GoalError, OSError, KeyError, TypeError) as exc:
        p.exit(2, f"Goal Scout: {exc}\n")


if __name__ == "__main__":
    main()
