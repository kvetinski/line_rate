#!/usr/bin/env python3
"""Command-line interface for LineRate benchmark evidence."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from benchmark_evidence import (
    EvidenceError,
    finalize_run,
    publish_run,
    validate_run,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Finalize, validate, or publish a LineRate evidence run."
    )
    subparsers = parser.add_subparsers(dest="command")

    finalize_parser = subparsers.add_parser(
        "finalize", help="derive summaries, chart, and checksums"
    )
    finalize_parser.add_argument("run", help="run directory")

    validate_parser = subparsers.add_parser(
        "validate", help="validate a completed evidence run"
    )
    validate_parser.add_argument("run", help="run directory")
    validate_parser.add_argument(
        "--publication",
        action="store_true",
        help="enforce strict publication-quality requirements",
    )

    validate_parser.add_argument(
        "--featured", action="store_true",
        help="require the predeclared Go/Rust worker comparison",
    )

    publish_parser = subparsers.add_parser(
        "publish", help="validate and atomically promote a run"
    )
    publish_parser.add_argument("run", help="run directory")
    publish_parser.add_argument(
        "--destination",
        default="results/published",
        help="publication directory (default: results/published)",
    )

    args = parser.parse_args()
    if args.command is None:
        parser.print_help(sys.stderr)
        return 2

    try:
        if args.command == "finalize":
            manifest = finalize_run(Path(args.run))
            print("status={}".format(manifest["status"]))
            print("run={}".format(Path(args.run)))
            return 0
        if args.command == "validate":
            errors = validate_run(
                Path(args.run), publication=args.publication, featured=args.featured
            )
            if errors:
                for error in errors:
                    print("error={}".format(error), file=sys.stderr)
                return 1
            print("status=ok")
            print("run={}".format(Path(args.run)))
            return 0
        if args.command == "publish":
            target = publish_run(Path(args.run), Path(args.destination))
            print("status=published")
            print("run={}".format(target))
            return 0
    except EvidenceError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
