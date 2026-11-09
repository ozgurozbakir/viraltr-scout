from __future__ import annotations

import argparse
import asyncio
import os

from .config import Settings
from .pipeline import run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ViralTR Scout")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not send Telegram messages; print finalists instead.",
    )
    parser.add_argument(
        "--skip-youtube",
        action="store_true",
        help="Collect, gate and score sources without spending YouTube quota.",
    )
    return parser


def report_notification_status(summary: dict, *, environ: dict | None = None) -> str:
    """Expose the Telegram outcome to GitHub Actions without failing the scan.

    A Telegram problem leaves the run green (the local worker only syncs artifacts of successful runs),
    but it is never silent: a warning annotation, the job summary and the ``telegram_status`` step output
    all carry it. A real scan error still raises and fails the step.
    """
    environ = os.environ if environ is None else environ
    status = str((summary.get("telegram") or {}).get("status") or "DISABLED")
    output = environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"telegram_status={status}\n")
    step_summary = environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as handle:
            handle.write(f"### Telegram: {status}\n")
            for message in (summary.get("telegram") or {}).get("messages") or []:
                handle.write(f"- {message.get('kind')}: {message.get('status')} {message.get('error') or ''}\n")
    if environ.get("GITHUB_ACTIONS") == "true" and status in ("FAILED", "UNCERTAIN"):
        print(f"::warning title=Telegram {status}::Scan finished and data was kept; Telegram delivery is {status}. "
              "UNCERTAIN means the message may have arrived; check the chat before re-sending.")
    return status


def main() -> None:
    args = build_parser().parse_args()
    settings = Settings.from_env(dry_run=args.dry_run)
    summary = asyncio.run(run(settings, skip_youtube=args.skip_youtube))
    report_notification_status(summary)


if __name__ == "__main__":
    main()
