"""
core/parser.py

Parses dialogue files into a list of DialogueLine objects.

Supported formats:
- JSON (native project format with metadata + lines)
- CSV (external tools / spreadsheet export)
"""

import csv
import json
from pathlib import Path
from typing import List

from core.models import DialogueLine, TranslationStatus


# Public API

def parse_file(path: str | Path) -> List[DialogueLine]:
    """
    Parses a file into DialogueLine objects.

    Format is detected by file extension.

    Supported:
    - .json
    - .csv

    Raises:
        FileNotFoundError — file does not exist
        ValueError        — unsupported extension
        KeyError          — invalid or incomplete structure
    """
    lines, _ = parse_file_with_metadata(path)
    return lines


def parse_file_with_metadata(path: str | Path) -> tuple[List[DialogueLine], dict | None]:
    """Read lines and optional project metadata together. CSV has no metadata."""
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    ext = path.suffix.lower()

    if ext == ".json":
        return _parse_json(path)
    if ext == ".csv":
        return _parse_csv(path), None

    raise ValueError(f"Unsupported format: '{ext}'")


# JSON parsing

def _parse_json(path: Path) -> tuple[List[DialogueLine], dict | None]:
    """
    Parses native JSON dialogue format.

    Expected structure:
    {
        "metadata": {...},
        "lines": [ ... ]
    }
    """
    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    raw_lines = data.get("lines")
    if raw_lines is None:
        raise KeyError("Missing required 'lines' field in JSON")

    lines: List[DialogueLine] = []

    for i, entry in enumerate(raw_lines):
        try:
            lines.append(DialogueLine.from_dict(entry))
        except KeyError as e:
            raise KeyError(
                f"Invalid line structure at index {i} in {path.name}"
            ) from e

    return lines, data.get("metadata")


# CSV parsing

_REQUIRED_CSV_COLUMNS = {"id", "speaker", "original_text"}


def _parse_csv(path: Path) -> List[DialogueLine]:
    """
    Parses flat CSV dialogue export.

    Required columns:
    - id
    - speaker
    - original_text

    Optional:
    - translated_text
    - context
    - status
    """
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        if not reader.fieldnames:
            raise ValueError(f"Empty CSV file: {path.name}")

        columns = {c.strip().lower() for c in reader.fieldnames}
        missing = _REQUIRED_CSV_COLUMNS - columns

        if missing:
            raise KeyError(f"Missing columns: {missing}")

        lines: List[DialogueLine] = []

        for i, row in enumerate(reader):
            row = {k.strip().lower(): (v.strip() if v else "") for k, v in row.items()}

            status_raw = row.get("status", TranslationStatus.UNTRANSLATED.value)

            try:
                status = TranslationStatus(status_raw)
            except ValueError:
                status = TranslationStatus.UNTRANSLATED

            try:
                lines.append(
                    DialogueLine(
                        id=row["id"],
                        speaker=row["speaker"],
                        original_text=row["original_text"],
                        translated_text=row.get("translated_text", ""),
                        context=row.get("context", ""),
                        status=status,
                    )
                )
            except KeyError as e:
                raise KeyError(
                    f"Incomplete row {i + 2} in {path.name}"
                ) from e

    return lines


# Helpers

def parse_json_string(json_str: str) -> List[DialogueLine]:
    """
    Parses JSON string into DialogueLine list.

    Intended for tests or in-memory usage.
    """
    data = json.loads(json_str)
    return [DialogueLine.from_dict(x) for x in data.get("lines", [])]


def get_metadata(path: str | Path) -> dict:
    """
    Returns metadata block from JSON file.

    CSV files always return empty dict.
    """
    path = Path(path)

    if path.suffix.lower() != ".json":
        return {}

    with path.open(encoding="utf-8") as f:
        return json.load(f).get("metadata", {})