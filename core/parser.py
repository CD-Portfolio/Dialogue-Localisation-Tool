"""
core/parser.py
Parse JSON and CSV dialogue files into a list of DialogueLine objects.
"""

import csv
import json
from pathlib import Path
from typing import List

from core.models import DialogueLine, TranslationStatus


# ------------------------------------------------------------------ #
# Public API                                                           #
# ------------------------------------------------------------------ #

def parse_file(path: str | Path) -> List[DialogueLine]:
    """
    Auto-detect format by extension and parse into DialogueLine list.

    Supported formats:
        .json  —  our native format  (metadata + lines array)
        .csv   —  flat spreadsheet export / external CAT tool output

    Raises:
        FileNotFoundError  — if the file does not exist
        ValueError         — if the extension is not supported
        KeyError           — if a required field is missing in the file
    """
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    ext = path.suffix.lower()

    if ext == ".json":
        return _parse_json(path)
    elif ext == ".csv":
        return _parse_csv(path)
    else:
        raise ValueError(
            f"Unsupported file format: '{ext}'. Expected .json or .csv"
        )


# ------------------------------------------------------------------ #
# JSON parser                                                          #
# ------------------------------------------------------------------ #

def _parse_json(path: Path) -> List[DialogueLine]:
    """
    Parse our native JSON format:

    {
        "metadata": { ... },   <- optional
        "lines": [
            {
                "id":           "skalitz_001",
                "speaker":      "Henry",
                "original_text": "...",
                "translated_text": "",   <- optional
                "context":      "...",   <- optional
                "status":       "untranslated"  <- optional
            },
            ...
        ]
    }
    """
    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    raw_lines = data.get("lines")
    if raw_lines is None:
        raise KeyError(
            "JSON file is missing the required 'lines' array. "
            "Check the file format matches the expected structure."
        )

    lines: List[DialogueLine] = []
    for i, entry in enumerate(raw_lines):
        try:
            line = DialogueLine.from_dict(entry)
        except KeyError as e:
            raise KeyError(
                f"Missing required field {e} in line #{i} of {path.name}"
            ) from e
        lines.append(line)

    return lines


# ------------------------------------------------------------------ #
# CSV parser                                                           #
# ------------------------------------------------------------------ #

# Expected CSV columns (case-insensitive, order does not matter)
_REQUIRED_CSV_COLUMNS = {"id", "speaker", "original_text"}
_OPTIONAL_CSV_COLUMNS = {"translated_text", "context", "status"}


def _parse_csv(path: Path) -> List[DialogueLine]:
    """
    Parse a flat CSV file with the following columns:

        id, speaker, original_text[, translated_text, context, status]

    The header row is required. Extra columns are silently ignored.
    """
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)

        # Normalise header names to lowercase for comparison
        if reader.fieldnames is None:
            raise ValueError(f"CSV file appears to be empty: {path.name}")

        actual_columns = {col.strip().lower() for col in reader.fieldnames}
        missing = _REQUIRED_CSV_COLUMNS - actual_columns
        if missing:
            raise KeyError(
                f"CSV is missing required column(s): {missing}. "
                f"Found columns: {actual_columns}"
            )

        lines: List[DialogueLine] = []
        for i, row in enumerate(reader):
            # Normalise keys to lowercase and strip whitespace
            row = {k.strip().lower(): v.strip() for k, v in row.items()}

            try:
                status_raw = row.get("status", TranslationStatus.UNTRANSLATED.value)
                # Guard against invalid status values in the CSV
                try:
                    status = TranslationStatus(status_raw)
                except ValueError:
                    status = TranslationStatus.UNTRANSLATED

                line = DialogueLine(
                    id              = row["id"],
                    speaker         = row["speaker"],
                    original_text   = row["original_text"],
                    translated_text = row.get("translated_text", ""),
                    context         = row.get("context", ""),
                    status          = status,
                )
            except KeyError as e:
                raise KeyError(
                    f"Missing required field {e} in CSV row #{i + 2} "  # +2: 1-based + header row
                    f"of {path.name}"
                ) from e

            lines.append(line)

    return lines


# ------------------------------------------------------------------ #
# Convenience helpers                                                  #
# ------------------------------------------------------------------ #

def parse_json_string(json_str: str) -> List[DialogueLine]:
    """
    Parse a raw JSON string instead of a file.
    Useful for unit tests and in-memory operations.
    """
    data = json.loads(json_str)
    raw_lines = data.get("lines", [])
    return [DialogueLine.from_dict(entry) for entry in raw_lines]


def get_metadata(path: str | Path) -> dict:
    """
    Extract the metadata block from a JSON dialogue file.
    Returns an empty dict if there is no metadata or the file is CSV.
    """
    path = Path(path)
    if path.suffix.lower() != ".json":
        return {}
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    return data.get("metadata", {})
