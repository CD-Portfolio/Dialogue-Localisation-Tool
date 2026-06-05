"""
tests/test_exporter.py

Tests for core/exporter.py.

Cover:
- CSV export correctness (structure, encoding, content)
- XLSX export correctness (structure, cells, headers)
- JSON export correctness (round-trip structure)
- Basic error handling for unsupported formats
"""

import csv
import json
import pytest
from pathlib import Path

from core.exporter import export_file, EXPORT_COLUMNS
from core.models import DialogueLine, TranslationStatus


# Test data

@pytest.fixture
def sample_lines() -> list[DialogueLine]:
    """
    Provides a small, representative dataset of dialogue lines.

    Used across all export tests for consistency.
    """
    return [
        DialogueLine(
            id="skalitz_001",
            speaker="Henry",
            original_text="Father, the sword's almost done, isn't it?",
            translated_text="",
            context="Henry talks to his father in the forge.",
            status=TranslationStatus.UNTRANSLATED,
        ),
        DialogueLine(
            id="skalitz_002",
            speaker="Martin",
            original_text="Aye, just needs a proper edge.",
            translated_text="Ага, только заточить осталось.",
            context="Martin is focused on his work.",
            status=TranslationStatus.DONE,
        ),
        DialogueLine(
            id="skalitz_003",
            speaker="Theresa",
            original_text="Henry! Are you helping your father or just standing around again?",
            translated_text="Генри! Ты помогаешь отцу или снова просто стоишь?",
            context="Theresa calls from the doorway.",
            status=TranslationStatus.IN_PROGRESS,
        ),
    ]


# CSV export tests

def test_export_csv_creates_file(tmp_path, sample_lines):
    """Checks that CSV file is created."""
    out = tmp_path / "output.csv"
    export_file(sample_lines, out)
    assert out.exists()


def test_export_csv_row_count(tmp_path, sample_lines):
    """Checks that number of rows matches input data."""
    out = tmp_path / "output.csv"
    export_file(sample_lines, out)

    with out.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 3


def test_export_csv_columns(tmp_path, sample_lines):
    """Checks that CSV headers match expected schema."""
    out = tmp_path / "output.csv"
    export_file(sample_lines, out)

    with out.open(encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        assert set(reader.fieldnames) == set(EXPORT_COLUMNS)


def test_export_csv_content(tmp_path, sample_lines):
    """Checks correctness of exported field values."""
    out = tmp_path / "output.csv"
    export_file(sample_lines, out)

    with out.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    assert rows[0]["speaker"] == "Henry"
    assert rows[1]["translated_text"] == "Ага, только заточить осталось."
    assert rows[1]["status"] == "done"


def test_export_csv_cyrillic_preserved(tmp_path, sample_lines):
    """Checks that Cyrillic text is preserved in CSV output."""
    out = tmp_path / "output.csv"
    export_file(sample_lines, out)

    with out.open(encoding="utf-8-sig") as f:
        content = f.read()

    assert "Ага, только заточить осталось." in content


# XLSX export tests

def test_export_xlsx_creates_file(tmp_path, sample_lines):
    """Checks that XLSX file is created."""
    pytest.importorskip("openpyxl")

    out = tmp_path / "output.xlsx"
    export_file(sample_lines, out)

    assert out.exists()


def test_export_xlsx_content(tmp_path, sample_lines):
    """Checks content of generated Excel file."""
    openpyxl = pytest.importorskip("openpyxl")

    out = tmp_path / "output.xlsx"
    export_file(sample_lines, out)

    wb = openpyxl.load_workbook(out)
    ws = wb.active

    assert ws.cell(row=2, column=2).value == "Henry"
    assert ws.cell(row=3, column=4).value == "Ага, только заточить осталось."


def test_export_xlsx_header_row(tmp_path, sample_lines):
    """Checks Excel header row correctness."""
    openpyxl = pytest.importorskip("openpyxl")

    out = tmp_path / "output.xlsx"
    export_file(sample_lines, out)

    wb = openpyxl.load_workbook(out)
    ws = wb.active

    headers = [ws.cell(row=1, column=i).value for i in range(1, 7)]
    assert headers == [col.upper() for col in EXPORT_COLUMNS]


# JSON export tests

def test_export_json_creates_file(tmp_path, sample_lines):
    """Checks that JSON file is created."""
    out = tmp_path / "output.json"
    export_file(sample_lines, out)
    assert out.exists()


def test_export_json_content(tmp_path, sample_lines):
    """Checks structure and content of exported JSON."""
    out = tmp_path / "output.json"
    export_file(sample_lines, out)

    with out.open(encoding="utf-8") as f:
        data = json.load(f)

    assert len(data["lines"]) == 3
    assert data["lines"][0]["speaker"] == "Henry"
    assert data["lines"][1]["status"] == "done"


# Error handling tests

def test_unsupported_format(tmp_path, sample_lines):
    """Checks that unsupported formats raise ValueError."""
    with pytest.raises(ValueError, match="Unsupported export format"):
        export_file(sample_lines, tmp_path / "output.txt")
