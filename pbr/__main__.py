"""Command-line entry point: python -m pbr."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser.

    Later tasks add subcommands here (simulate, serve, report, forecast).
    """
    parser = argparse.ArgumentParser(
        prog="pbr",
        description="AlgaLife PBR tools: simulations, sensor readings, and reports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = sys.argv[1:] if argv is None else argv
    if not args:
        parser.print_help()
        return 0
    parser.parse_args(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())