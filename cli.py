"""
cli.py

Command-line interface for Dialogue-Localisation-Tool.

Provides commands:
- parse   : display dialogue file in terminal
- export  : export to CSV / XLSX / JSON
- import  : merge translations back into source file
- stats   : show translation progress
"""

import argparse
import sys
from pathlib import Path

from core.parser import parse_file, get_metadata
from core.exporter import export_file
from core.importer import import_translations


# Utility functions

def _print_header(title: str) -> None:
    """Prints a simple section header in CLI output."""
    print(f"\n{'─' * 50}")
    print(f"  {title}")
    print(f"{'─' * 50}")


def _require_file(path: str, label: str) -> Path:
    """Validates that a file exists; exits CLI if not found."""
    p = Path(path)
    if not p.exists():
        print(f"[ERROR] {label} not found: {p}")
        sys.exit(1)
    return p


# CLI commands

def cmd_parse(args: argparse.Namespace) -> None:
    """Reads a dialogue file and prints formatted output."""
    source = _require_file(args.source, "Source file")
    lines = parse_file(source)

    meta = get_metadata(source)

    if meta:
        _print_header(f"{meta.get('game', 'Unknown')} — {meta.get('scene', '')}")
    else:
        _print_header(f"Parsed: {source.name}")

    status_icons = {
        "untranslated": "○",
        "in_progress": "◑",
        "done": "●",
    }

    for line in lines:
        icon = status_icons.get(line.status.value, "?")
        print(f"  {icon} [{line.id}] {line.speaker}: {line.original_text}")

        if line.translated_text:
            print(f"      → {line.translated_text}")

    print(f"\n  Total: {len(lines)} lines\n")


def cmd_export(args: argparse.Namespace) -> None:
    """Exports dialogue file into selected format."""
    source = _require_file(args.source, "Source file")
    output = Path(args.output)

    lines = parse_file(source)
    export_file(lines, output)

    print(f"[OK] Exported {len(lines)} lines → {output}")


def cmd_import(args: argparse.Namespace) -> None:
    """Imports translations and merges them into source file."""
    source = _require_file(args.source, "Source file")
    translation = _require_file(args.translation, "Translation file")
    output = Path(args.output) if args.output else None

    lines, report = import_translations(source, translation, output)

    _print_header("Import Report")
    print(report.summary())

    if report.skipped:
        print(f"\nSkipped ({report.skipped_count}):")
        for id_ in report.skipped:
            print(f"  - {id_}")

    if report.empty:
        print(f"\nEmpty translations ({report.empty_count}):")
        for id_ in report.empty:
            print(f"  - {id_}")

    print()


def cmd_stats(args: argparse.Namespace) -> None:
    """Displays translation progress statistics."""
    source = _require_file(args.source, "Source file")
    lines = parse_file(source)

    total = len(lines)
    done = sum(1 for l in lines if l.status.value == "done")
    in_progress = sum(1 for l in lines if l.status.value == "in_progress")
    untranslated = sum(1 for l in lines if l.status.value == "untranslated")

    percent = (done / total * 100) if total else 0

    _print_header(f"Stats: {source.name}")
    print(f"  Total lines   : {total}")
    print(f"  Done          : {done}")
    print(f"  In progress   : {in_progress}")
    print(f"  Untranslated  : {untranslated}")
    print(f"  Progress      : {percent:.1f}%")

    # Simple progress bar
    bar_length = 30
    filled = int(bar_length * done / total) if total else 0
    bar = "█" * filled + "░" * (bar_length - filled)

    print(f"\n  [{bar}] {percent:.1f}%\n")


# Argument parser

def build_parser() -> argparse.ArgumentParser:
    """Builds CLI argument structure."""
    parser = argparse.ArgumentParser(
        prog="dialogue-tool",
        description="Dialogue Localisation Tool — parse, export, and import game dialogue.",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # parse command
    p_parse = sub.add_parser("parse", help="Display dialogue file")
    p_parse.add_argument("source")

    # export command
    p_export = sub.add_parser("export", help="Export dialogue file")
    p_export.add_argument("source")
    p_export.add_argument("output")

    # import command
    p_import = sub.add_parser("import", help="Import translations")
    p_import.add_argument("source")
    p_import.add_argument("translation")
    p_import.add_argument("--output", "-o", default=None)

    # stats command
    p_stats = sub.add_parser("stats", help="Show progress stats")
    p_stats.add_argument("source")

    return parser


# Entry point

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    commands = {
        "parse": cmd_parse,
        "export": cmd_export,
        "import": cmd_import,
        "stats": cmd_stats,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()