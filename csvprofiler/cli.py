"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional, Sequence

from . import __version__
from .core import analyze_file
from .profile import CsvReadError
from .render import render_text
from .report import build_report

PROG = "csvprofiler"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Profile a CSV file: column types, empty rates, duplicates and data-quality findings.",
        epilog="Example: csvprofiler profile sales.csv --out report.html",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command")

    profile = sub.add_parser("profile", help="profile one CSV file")
    profile.add_argument("file", help="path to the CSV file")
    profile.add_argument("-o", "--out", help="write a self-contained HTML dashboard to this path")
    profile.add_argument(
        "--json",
        action="store_true",
        help="print the full result as JSON instead of the text summary",
    )
    profile.add_argument("--top", type=int, default=5, help="most-common values to keep per column (default 5)")
    profile.add_argument("--sample", type=int, default=10, help="rows to show in the report sample (default 10)")
    profile.add_argument("--quiet", action="store_true", help="print nothing on success")
    profile.set_defaults(handler=run_profile)
    return parser


def run_profile(args: argparse.Namespace) -> int:
    if args.top < 1:
        print("error: --top must be at least 1", file=sys.stderr)
        return 2
    if args.sample < 0:
        print("error: --sample cannot be negative", file=sys.stderr)
        return 2

    try:
        analysis = analyze_file(args.file, max_top=args.top, sample_size=args.sample)
    except CsvReadError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"error: no such file: {args.file}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(analysis.to_dict(), indent=2, ensure_ascii=False))
    elif not args.quiet:
        print(render_text(analysis))

    if args.out:
        html = build_report(analysis)
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(html)
        except OSError as error:
            print(f"error: cannot write report: {error}", file=sys.stderr)
            return 2
        if not args.quiet and not args.json:
            print()
            print(f"HTML report written to {args.out} ({len(html):,} bytes)")

    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    args_list: List[str] = list(sys.argv[1:] if argv is None else argv)

    # Allow `csvprofiler data.csv` as a shortcut for `csvprofiler profile data.csv`.
    if args_list and args_list[0] not in ("profile", "-h", "--help", "--version"):
        if not args_list[0].startswith("-"):
            args_list.insert(0, "profile")

    parser = build_parser()
    args = parser.parse_args(args_list)
    if not getattr(args, "command", None):
        parser.print_help()
        return 2
    handler = getattr(args, "handler", None)
    if handler is None:  # pragma: no cover - every subcommand sets one
        parser.print_help()
        return 2
    return handler(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
