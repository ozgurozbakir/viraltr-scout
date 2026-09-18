from __future__ import annotations

import argparse
import asyncio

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


def main() -> None:
    args = build_parser().parse_args()
    settings = Settings.from_env(dry_run=args.dry_run)
    asyncio.run(run(settings, skip_youtube=args.skip_youtube))


if __name__ == "__main__":
    main()
