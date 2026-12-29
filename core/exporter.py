"""
core/exporter.py
Export a list of DialogueLine objects to CSV, Excel (.xlsx), or JSON.
"""

import csv
import json
from pathlib import Path
from typing import List

from core.models import DialogueLine


# Column order for all export formats                                  #

EXPORT_COLUMNS = [
    "id",
    "speaker",
    "original_text",
    "translated_text",
    "context",
    "status",
]


# Public API                                                           #

def export_file(
    lines: List[DialogueLine], path: str | Path, *, metadata: dict | None = None
) -> None:
    """
    Auto-detect format by extension and export DialogueLine list.
    Pass metadata to preserve the source JSON block. Spreadsheets use only the lines.

    Supported formats:
        .csv   — flat spreadsheet, UTF-8 with BOM (opens correctly in Excel)
        .xlsx  — Excel workbook with formatting
        .json  — native JSON format (round-trip safe)

    Raises:
        ValueError — if the extension is not supported
    """
    path = Path(path)
    ext = path.suffix.lower()

    if ext == ".csv":
        _export_csv(lines, path)
    elif ext == ".xlsx":
        _export_xlsx(lines, path)
    elif ext == ".json":
        _export_json(lines, path, metadata)
    else:
        raise ValueError(
            f"Unsupported export format: '{ext}'. Expected .csv, .xlsx or .json"
        )

# CSV exporter                                                         #


def _export_csv(lines: List[DialogueLine], path: Path) -> None:
    """
    Write lines to a UTF-8-BOM CSV file.
    UTF-8-BOM ensures the file opens without mojibake in Microsoft Excel.
    """
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_COLUMNS)
        writer.writeheader()
        for line in lines:
            writer.writerow(line.to_dict())

# Excel exporter                                                       #

def _export_xlsx(lines: List[DialogueLine], path: Path) -> None:
    """
    Write lines to a formatted Excel workbook.
    Requires openpyxl (listed in requirements.txt).
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        raise ImportError(
            "openpyxl is required for Excel export. "
            "Install it with: pip install openpyxl"
        )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Dialogue"

    # ── Header row styling ──────────────────────────────────────── #
    HEADER_FILL  = PatternFill("solid", fgColor="2E3A59")   # dark navy
    HEADER_FONT  = Font(bold=True, color="FFFFFF", name="Calibri", size=11)
    HEADER_ALIGN = Alignment(horizontal="center", vertical="center")

    for col_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name.upper())
        cell.font  = HEADER_FONT
        cell.fill  = HEADER_FILL
        cell.alignment = HEADER_ALIGN

    # ── Status colour map ───────────────────────────────────────── #
    STATUS_FILLS = {
        "untranslated": PatternFill("solid", fgColor="FFE0E0"),  # light red
        "in_progress":  PatternFill("solid", fgColor="FFF4CC"),  # light yellow
        "done":         PatternFill("solid", fgColor="D6F5D6"),  # light green
    }

    WRAP = Alignment(wrap_text=True, vertical="top")

    # ── Data rows ───────────────────────────────────────────────── #
    for row_idx, line in enumerate(lines, start=2):
        row_data = line.to_dict()
        status   = row_data.get("status", "untranslated")
        row_fill = STATUS_FILLS.get(status)

        for col_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=row_data[col_name])
            cell.alignment = WRAP
            if row_fill:
                cell.fill = row_fill

    # ── Column widths ───────────────────────────────────────────── #
    COLUMN_WIDTHS = {
        "id":               16,
        "speaker":          14,
        "original_text":    45,
        "translated_text":  45,
        "context":          40,
        "status":           14,
    }
    for col_idx, col_name in enumerate(EXPORT_COLUMNS, start=1):
        ws.column_dimensions[
            openpyxl.utils.get_column_letter(col_idx)
        ].width = COLUMN_WIDTHS[col_name]

    # ── Freeze header row ───────────────────────────────────────── #
    ws.freeze_panes = "A2"

    wb.save(path)

# JSON exporter (round-trip)                                           #

def _export_json(lines: List[DialogueLine], path: Path, metadata: dict | None) -> None:
    data = {}
    if metadata is not None:
        data["metadata"] = metadata
    data["lines"] = [line.to_dict() for line in lines]
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
