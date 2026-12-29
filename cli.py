"""
cli.py
Command-line interface for Dialogue-Localisation-Tool.

Usage examples:
    python cli.py parse data/example_dialogue.json
    python cli.py export data/example_dialogue.json output.xlsx
    python cli.py export data/example_dialogue.json output.csv
    python cli.py import data/example_dialogue.json translations.csv
    python cli.py import data/example_dialogue.json translations.csv --output updated.json
    python cli.py stats data/example_dialogue.json
"""

import argparse
import sys
from pathlib import Path

from core.parser   import parse_file, parse_file_with_metadata
from core.exporter import export_file
from core.importer import import_translations


# Helpers

def _print_header(title: str) -> None:
    """Print a formatted section header to the console."""
    print(f"\n{'─' * 50}")
    print(f"  {title}")
    print(f"{'─' * 50}")


def _require_file(path: str, label: str) -> Path:
    """Validate that a file exists; exit with error if missing."""
    p = Path(path)
    if not p.exists():
        print(f"[ERROR] {label} not found: {p}")
        sys.exit(1)
    return p


# Commands

def cmd_parse(args: argparse.Namespace) -> None:
    """Parse a dialogue file and print all lines to the console."""
    source = _require_file(args.source, "Source file")
    lines, meta = parse_file_with_metadata(source)

    if meta:
        _print_header(f"{meta.get('game', 'Unknown')} — {meta.get('scene', '')}")
    else:
        _print_header(f"Parsed: {source.name}")

    for line in lines:
        status_icon = {"untranslated": "○", "in_progress": "◑", "done": "●"}.get(
            line.status.value, "?"
        )
        print(f"  {status_icon} [{line.id}] {line.speaker}: {line.original_text}")
        if line.translated_text:
            print(f"      → {line.translated_text}")

    print(f"\n  Total: {len(lines)} lines\n")


def cmd_export(args: argparse.Namespace) -> None:
    """Export a dialogue file to CSV, Excel, or JSON."""
    source = _require_file(args.source, "Source file")
    output = Path(args.output)

    lines, meta = parse_file_with_metadata(source)
    export_file(lines, output, metadata=meta)

    print(f"[OK] Exported {len(lines)} lines → {output}")


def cmd_import(args: argparse.Namespace) -> None:
    """Merge translations back into the source file."""
    source      = _require_file(args.source,      "Source file")
    translation = _require_file(args.translation, "Translation file")
    output      = Path(args.output) if args.output else None

    lines, report = import_translations(source, translation, output)

    _print_header("Import Report")
    print(f"  {report.summary()}")

    if report.skipped:
        print(f"\n  Skipped IDs ({report.skipped_count}):")
        for id_ in report.skipped:
            print(f"    - {id_}")

    if report.empty:
        print(f"\n  Empty translations ({report.empty_count}):")
        for id_ in report.empty:
            print(f"    - {id_}")

    print()


def cmd_stats(args: argparse.Namespace) -> None:
    """Show translation progress statistics for a dialogue file."""
    source = _require_file(args.source, "Source file")
    lines  = parse_file(source)

    total        = len(lines)
    done         = sum(1 for l in lines if l.status.value == "done")
    in_progress  = sum(1 for l in lines if l.status.value == "in_progress")
    untranslated = sum(1 for l in lines if l.status.value == "untranslated")

    pct = (done / total * 100) if total else 0

    _print_header(f"Stats: {source.name}")
    print(f"  Total lines   : {total}")
    print(f"  ● Done        : {done}")
    print(f"  ◑ In progress : {in_progress}")
    print(f"  ○ Untranslated: {untranslated}")
    print(f"  Progress      : {pct:.1f}%")

    # Visual progress bar
    bar_len   = 30
    filled    = int(bar_len * done / total) if total else 0
    bar       = "█" * filled + "░" * (bar_len - filled)
    print(f"\n  [{bar}] {pct:.1f}%\n")


# Argument parser

def build_parser() -> argparse.ArgumentParser:
    """Create and configure the argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="dialogue-tool",
        description="Dialogue Localisation Tool — parse, export, and import game dialogue.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # parse subcommand
    p_parse = sub.add_parser("parse", help="Parse and display a dialogue file")
    p_parse.add_argument("source", help="Path to .json or .csv dialogue file")

    # export subcommand
    p_export = sub.add_parser("export", help="Export dialogue to CSV, Excel, or JSON")
    p_export.add_argument("source", help="Path to source dialogue file")
    p_export.add_argument("output", help="Output path (.csv / .xlsx / .json)")

    # import subcommand
    p_import = sub.add_parser("import", help="Import translations back into source file")
    p_import.add_argument("source",      help="Path to original source dialogue file")
    p_import.add_argument("translation", help="Path to translated file (.csv or .xlsx)")
    p_import.add_argument("--output", "-o", default=None,
                          help="Output path (default: overwrites source file)")

    # stats subcommand
    p_stats = sub.add_parser("stats", help="Show translation progress statistics")
    p_stats.add_argument("source", help="Path to dialogue file")

    return parser


# Entry point

def cmd_gui(_args=None) -> None:
    """Launch the graphical interface."""
    from ui.main_window import launch
    launch()


def main() -> None:
    """Main entry point for the CLI tool."""
    parser  = build_parser()

    # Add 'gui' subcommand manually because build_parser doesn't include it
    sub = parser._subparsers._actions[-1]
    sub.add_parser("gui", help="Launch the graphical interface")

    args = parser.parse_args()

    commands = {
        "parse":  cmd_parse,
        "export": cmd_export,
        "import": cmd_import,
        "stats":  cmd_stats,
        "gui":    cmd_gui,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()