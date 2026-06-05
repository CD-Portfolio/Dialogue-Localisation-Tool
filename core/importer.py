"""
core/importer.py

Import translated content back into source dialogue files.

Workflow:
1. Load original source file (JSON or CSV)
2. Load translated file (CSV or Excel)
3. Match entries by 'id'
4. Merge translations into source data
5. Save updated result back to disk
"""

import csv
import json
from pathlib import Path
from typing import Dict, List, Tuple

from core.models import DialogueLine, TranslationStatus
from core.parser import parse_file


# Public API

def import_translations(
    source_path:      str | Path,
    translation_path: str | Path,
    output_path:      str | Path | None = None,
) -> Tuple[List[DialogueLine], "ImportReport"]:
    """
    Main entry point for importing translations.

    Reads source and translation files, merges data by ID,
    and saves the result to disk.

    If output_path is not provided, overwrites the source file.
    """

    source_path      = Path(source_path)
    translation_path = Path(translation_path)
    output_path      = Path(output_path) if output_path else source_path

    # Load original dialogue data
    source_lines = parse_file(source_path)

    # Load translations depending on file type
    ext = translation_path.suffix.lower()
    if ext == ".csv":
        translated_map = _load_csv_translations(translation_path)
    elif ext == ".xlsx":
        translated_map = _load_xlsx_translations(translation_path)
    else:
        raise ValueError(
            f"Unsupported translation format: '{ext}'. Use .csv or .xlsx"
        )

    # Merge translated data into source
    updated_lines, report = _merge(source_lines, translated_map)

    # Save result
    _save(updated_lines, source_path, output_path)

    return updated_lines, report


# Translation loaders

def _load_csv_translations(path: Path) -> Dict[str, dict]:
    """
    Load translations from CSV into a dictionary keyed by 'id'.

    Only relevant fields are kept for merging.
    """
    result: Dict[str, dict] = {}

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        if not reader.fieldnames:
            raise ValueError(f"Empty CSV file: {path.name}")

        headers = [c.strip().lower() for c in reader.fieldnames]

        if "id" not in headers:
            raise KeyError(
                f"Missing required 'id' column. Found: {headers}"
            )

        for row in reader:
            normalized = {k.strip().lower(): v.strip() for k, v in row.items()}
            row_id = normalized.get("id")

            if row_id:
                result[row_id] = normalized

    return result


def _load_xlsx_translations(path: Path) -> Dict[str, dict]:
    """
    Load translations from Excel file into a dictionary keyed by 'id'.

    Assumes first row contains headers.
    """
    try:
        import openpyxl
    except ImportError:
        raise ImportError(
            "openpyxl is required for .xlsx import"
        )

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValueError(f"Empty Excel file: {path.name}")

    headers = [str(h).strip().lower() if h else "" for h in rows[0]]

    if "id" not in headers:
        raise KeyError(
            f"Missing required 'id' column. Found: {headers}"
        )

    result: Dict[str, dict] = {}

    for row in rows[1:]:
        row_dict = {
            headers[i]: (str(v).strip() if v is not None else "")
            for i, v in enumerate(row)
        }

        row_id = row_dict.get("id")

        if row_id:
            result[row_id] = row_dict

    wb.close()
    return result


# Merge logic

def _merge(
    source_lines:   List[DialogueLine],
    translated_map: Dict[str, dict],
) -> Tuple[List[DialogueLine], "ImportReport"]:
    """
    Merge translation data into source dialogue lines.

    Rules:
    - Match entries by 'id'
    - Update only translated_text and status
    - If translated_text exists:
        - use provided status if valid
        - otherwise mark as DONE
    - If no translation exists: keep original line unchanged
    """

    report = ImportReport(total=len(source_lines))
    updated: List[DialogueLine] = []

    for line in source_lines:
        translation = translated_map.get(line.id)

        if translation is None:
            report.skipped.append(line.id)
            updated.append(line)
            continue

        new_text = translation.get("translated_text", "").strip()
        new_status = translation.get("status", "").strip()

        if new_text:
            line.translated_text = new_text

            try:
                line.status = TranslationStatus(new_status)
            except ValueError:
                line.status = TranslationStatus.DONE

            report.updated.append(line.id)
        else:
            report.empty.append(line.id)

        updated.append(line)

    return updated, report


# Save helpers

def _save(
    lines:       List[DialogueLine],
    source_path: Path,
    output_path: Path,
) -> None:
    """
    Save updated dialogue lines to disk.

    Output format is determined by file extension.
    """

    ext = output_path.suffix.lower()

    if ext == ".json":
        _save_json(lines, source_path, output_path)
    elif ext == ".csv":
        _save_csv(lines, output_path)
    else:
        raise ValueError(f"Unsupported output format: '{ext}'")


def _save_json(
    lines:       List[DialogueLine],
    source_path: Path,
    output_path: Path,
) -> None:
    """
    Save data back to JSON.

    Preserves original metadata if present in source file.
    """

    metadata = {}

    if source_path.suffix.lower() == ".json" and source_path.exists():
        with source_path.open(encoding="utf-8") as f:
            original = json.load(f)
            metadata = original.get("metadata", {})

    data = {
        "metadata": metadata,
        "lines": [line.to_dict() for line in lines],
    }

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _save_csv(lines: List[DialogueLine], output_path: Path) -> None:
    """
    Save data to CSV using exporter column schema.
    """
    from core.exporter import EXPORT_COLUMNS

    with output_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_COLUMNS)
        writer.writeheader()

        for line in lines:
            writer.writerow(line.to_dict())


# Import report

class ImportReport:
    """
    Tracks results of an import operation.

    Stores counts of:
    - updated entries
    - skipped entries (missing in translation file)
    - empty translations
    """

    def __init__(self, total: int) -> None:
        self.total:   int       = total
        self.updated: List[str] = []
        self.skipped: List[str] = []
        self.empty:   List[str] = []

    @property
    def updated_count(self) -> int:
        return len(self.updated)

    @property
    def skipped_count(self) -> int:
        return len(self.skipped)

    @property
    def empty_count(self) -> int:
        return len(self.empty)

    def summary(self) -> str:
        return (
            f"Import complete — "
            f"{self.updated_count}/{self.total} updated, "
            f"{self.skipped_count} skipped, "
            f"{self.empty_count} empty."
        )

    def __repr__(self) -> str:
        return (
            f"ImportReport(total={self.total}, "
            f"updated={self.updated_count}, "
            f"skipped={self.skipped_count}, "
            f"empty={self.empty_count})"
        )
