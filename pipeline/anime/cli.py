"""Command-line interface for the daily anime pipeline."""

from __future__ import annotations

import argparse
import sys

from pipeline.anime.pipeline import run_pipeline
from pipeline.anime.settings import load_settings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Daily AI anime / animation video pipeline")
    parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Hold publishing (default: DRY_RUN env or true)",
    )
    parser.add_argument("--topic-override", default=None, help="Skip trend pick and use this topic")
    parser.add_argument("--config", default=None, help="Optional path to settings/anime_pipeline.yaml")
    parser.add_argument(
        "--run-date",
        default=None,
        help="ISO date (YYYY-MM-DD) in IST used for the weekly schedule; default is today in Asia/Kolkata",
    )
    parser.add_argument(
        "--allow-gap-day-upload",
        action="store_true",
        default=False,
        help="Explicit override that permits uploads on Tue/Thu/Fri/Sat. Off by default.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(
        config_path=args.config,
        dry_run=args.dry_run,
        topic_override=args.topic_override,
        allow_gap_day_upload=True if args.allow_gap_day_upload else None,
        run_date=args.run_date,
    )
    try:
        run_pipeline(settings=settings)
    except Exception as exc:  # noqa: BLE001
        print(f"Anime pipeline failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
