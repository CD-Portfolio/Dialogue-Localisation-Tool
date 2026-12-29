"""
tests/test_parser.py

Unit tests for core/parser.py.

Covers:
- JSON parsing (structure, fields, status handling, metadata)
- CSV parsing (required columns, status parsing)
- Convenience helpers (parse_json_string, get_metadata)
- Error handling (invalid input, missing fields, unsupported formats)
"""

import json
import csv
import pytest
from pathlib import Path

from core.parser import parse_file, parse_json_string, get_metadata
from core.models import TranslationStatus


# Test data

SAMPLE_JSON = {
    "metadata": {
        "game": "Kingdom Come: Deliverance",
        "scene": "Skalitz_Intro"
    },
    "lines": [
        {
            "id": "skalitz_001",
            "speaker": "Henry",
            "original_text": "Father, the sword's almost done, isn't it?",
            "context": "Henry talks to his father in the forge."
        },
        {
            "id": "skalitz_002",
            "speaker": "Martin",
            "original_text": "Aye, just needs a proper edge.",
            "translated_text": "Ага, только заточить осталось.",
            "context": "Martin is focused on his work.",
            "status": "done"
        }
    ]
}


@pytest.fixture
def json_file(tmp_path) -> Path:
    """Creates a temporary JSON dialogue file for testing."""
    p = tmp_path / "dialogue.json"
    p.write_text(json.dumps(SAMPLE_JSON), encoding="utf-8")
    return p


@pytest.fixture
def csv_file(tmp_path) -> Path:
    """Creates a temporary CSV dialogue file for testing."""
    p = tmp_path / "dialogue.csv"

    with p.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id", "speaker", "original_text",
                "translated_text", "context", "status"
            ],
        )

        writer.writeheader()

        writer.writerow({
            "id": "skalitz_001",
            "speaker": "Henry",
            "original_text": "Father, the sword's almost done, isn't it?",
            "translated_text": "",
            "context": "Henry talks to his father in the forge.",
            "status": "untranslated"
        })

        writer.writerow({
            "id": "skalitz_002",
            "speaker": "Martin",
            "original_text": "Aye, just needs a proper edge.",
            "translated_text": "Ага, только заточить осталось.",
            "context": "Martin is focused on his work.",
            "status": "done"
        })

    return p


# JSON parsing tests

def test_parse_json_returns_correct_count(json_file):
    """Checks number of parsed lines from JSON."""
    lines = parse_file(json_file)
    assert len(lines) == 2


def test_parse_json_fields(json_file):
    """Checks basic field mapping from JSON to model."""
    lines = parse_file(json_file)
    henry = lines[0]

    assert henry.id == "skalitz_001"
    assert henry.speaker == "Henry"
    assert henry.original_text == "Father, the sword's almost done, isn't it?"
    assert henry.translated_text == ""
    assert henry.status == TranslationStatus.UNTRANSLATED


def test_parse_json_status_done(json_file):
    """Checks parsing of translated entry with DONE status."""
    lines = parse_file(json_file)
    martin = lines[1]

    assert martin.status == TranslationStatus.DONE
    assert martin.translated_text == "Ага, только заточить осталось."


def test_parse_json_string():
    """Checks parsing from raw JSON string."""
    lines = parse_json_string(json.dumps(SAMPLE_JSON))
    assert len(lines) == 2
    assert lines[0].speaker == "Henry"


def test_get_metadata(json_file):
    """Checks metadata extraction from JSON file."""
    meta = get_metadata(json_file)

    assert meta["game"] == "Kingdom Come: Deliverance"
    assert meta["scene"] == "Skalitz_Intro"


def test_get_metadata_csv_returns_empty(csv_file):
    """CSV files should return empty metadata."""
    meta = get_metadata(csv_file)
    assert meta == {}


# CSV parsing tests

def test_parse_csv_returns_correct_count(csv_file):
    """Checks number of parsed lines from CSV."""
    lines = parse_file(csv_file)
    assert len(lines) == 2


def test_parse_csv_fields(csv_file):
    """Checks basic field mapping from CSV to model."""
    lines = parse_file(csv_file)
    henry = lines[0]

    assert henry.id == "skalitz_001"
    assert henry.speaker == "Henry"
    assert henry.status == TranslationStatus.UNTRANSLATED


def test_parse_csv_done_status(csv_file):
    """Checks parsing of DONE status from CSV."""
    lines = parse_file(csv_file)
    martin = lines[1]
    assert martin.status == TranslationStatus.DONE


# Error handling tests

def test_file_not_found():
    """Non-existent file should raise FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        parse_file("/nonexistent/path/dialogue.json")


def test_unsupported_extension(tmp_path):
    """Unsupported file extensions should raise ValueError."""
    bad_file = tmp_path / "dialogue.txt"
    bad_file.write_text("something")

    with pytest.raises(ValueError, match=r"Unsupported format: '\.txt'"):
        parse_file(bad_file)


def test_json_missing_lines_key(tmp_path):
    """JSON without 'lines' should raise KeyError."""
    bad_json = tmp_path / "bad.json"
    bad_json.write_text(json.dumps({"metadata": {}}), encoding="utf-8")

    with pytest.raises(KeyError):
        parse_file(bad_json)


def test_csv_missing_required_column(tmp_path):
    """CSV missing required columns should raise KeyError."""
    bad_csv = tmp_path / "bad.csv"

    with bad_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "speaker"])
        writer.writeheader()
        writer.writerow({"id": "001", "speaker": "Henry"})

    with pytest.raises(KeyError, match="original_text"):
        parse_file(bad_csv)