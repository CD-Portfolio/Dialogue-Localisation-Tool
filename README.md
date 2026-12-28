# Dialogue Localisation Tool

A small Python tool for localising game dialogue by hand. It reads dialogue
lines from a JSON or CSV file, lets a translator work on them in a spreadsheet
or in the built-in desktop GUI, and merges the finished translations back into
the source file by line id. Each line carries a speaker, the original text, a
translated text, a context note for the translator, and a status
(`untranslated`, `in_progress`, or `done`), so progress can be tracked line by
line.

This is a student project by Khasan Khodjaev, a Software Engineering student
at Sungkyunkwan University (SKKU). It is a working tool for small dialogue
files, not a full localisation platform - see [Limitations](#limitations).

## Features

- Parse dialogue files in JSON (native format) and CSV formats
- Export lines to CSV, formatted Excel (.xlsx), or JSON for translators
- Import translations back from CSV or Excel, matched by line id, with a
  report of updated, skipped, and empty lines
- Show translation progress statistics (counts per status and percent done)
- Desktop GUI (tkinter) with a line table, status filter, search, an edit
  panel, dark and light themes, and autosave every 30 seconds
- Command-line interface with `parse`, `export`, `import`, `stats`, and `gui`
  subcommands

## Screenshots

![Desktop GUI with the bundled example dialogue loaded](docs/screenshot.png)

The desktop GUI in dark theme with `data/example_dialogue.json` loaded:
line table with per-line status, filter and progress sidebar, and the edit
panel for the selected line.

## Architecture

The core logic is kept separate from the two front ends (CLI and GUI), so both
use the same parser, exporter, and importer.

```
Dialogue-Localisation-Tool/
- cli.py                  command-line interface (argparse)
- core/
  - models.py             DialogueLine dataclass and TranslationStatus enum
  - parser.py             JSON and CSV input -> list of DialogueLine
  - exporter.py           list of DialogueLine -> CSV, XLSX, or JSON
  - importer.py           merge a translated CSV/XLSX back into the source
- ui/
  - main_window.py        tkinter GUI (table, filters, edit panel, autosave)
- data/
  - example_dialogue.json sample dialogue file with 8 lines
- tests/
  - test_parser.py        parser tests
  - test_exporter.py      exporter tests
- requirements.txt        openpyxl and pytest
```

How the pieces fit together:

- `core/models.py` defines the single data model. A `DialogueLine` has six
  fields: `id`, `speaker`, `original_text`, `translated_text`, `context`, and
  `status`. Everything else in the project converts to or from this model.
- `core/parser.py` detects the format from the file extension. JSON input
  must contain a `lines` list and may contain an optional `metadata` block
  (for example game and scene names, shown by the CLI and GUI). CSV input
  requires the columns `id`, `speaker`, and `original_text`;
  `translated_text`, `context`, and `status` are optional.
- `core/exporter.py` writes the six model fields as columns in a fixed order:
  `id, speaker, original_text, translated_text, context, status`. CSV output
  is UTF-8 with a BOM so it opens correctly in Excel. The Excel output has a
  styled header row, rows tinted by status (red for untranslated, yellow for
  in progress, green for done), wrapped text, set column widths, and a frozen
  header row. JSON output writes the native `lines` structure.
- `core/importer.py` loads a translated CSV or XLSX file, matches rows to
  source lines by `id`, and updates only `translated_text` and `status`. If a
  row has translated text but no valid status, the line is marked `done`. The
  result is saved as JSON (preserving the source metadata) or CSV, and an
  import report counts updated, skipped (id missing from the translation
  file), and empty (id present but no translated text) lines.
- `cli.py` is a thin argparse wrapper over the core functions.
- `ui/main_window.py` is a tkinter application over the same core functions.
  It can open several dialogue files, filter and search lines, edit a
  translation and its status, export to CSV or XLSX, import translations,
  and autosaves unsaved files every 30 seconds. Hotkeys: Ctrl+O open,
  Ctrl+S save, Ctrl+Return save the selected line edit, Ctrl+D toggle theme.

The intended workflow is a round trip:

1. Keep the source dialogue in JSON (or CSV).
2. Export it to XLSX or CSV and give that file to a translator.
3. Import the filled-in file back; translations are merged by line id.
4. Check progress with the `stats` command or in the GUI.

## Requirements and installation

- Python 3.10 or newer (the code uses `str | Path` type syntax)
- openpyxl, for Excel export and import
- tkinter, for the GUI only (included with most Python installations)
- pytest, only for running the tests

Install the dependencies from the repository root:

```bash
pip install -r requirements.txt
```

## Running it

All commands below are run from the repository root.

Show the CLI help:

```bash
python cli.py --help
```

Parse and print a dialogue file:

```bash
python cli.py parse data/example_dialogue.json
```

Show translation progress:

```bash
python cli.py stats data/example_dialogue.json
```

Export to CSV, Excel, or JSON (format is chosen by the output extension):

```bash
python cli.py export data/example_dialogue.json output.csv
python cli.py export data/example_dialogue.json output.xlsx
python cli.py export data/example_dialogue.json output.json
```

Import translations back into the source file. Without `--output` the source
file is overwritten, so passing an output path is recommended:

```bash
python cli.py import data/example_dialogue.json translations.csv --output updated.json
```

Launch the GUI (either command works):

```bash
python cli.py gui
python ui/main_window.py
```

## Example input and output

The sample file `data/example_dialogue.json` contains 8 lines from one scene.
Trimmed to the first two lines, it looks like this:

```json
{
  "lines": [
    {
      "id": "skalitz_001",
      "speaker": "Henry",
      "original_text": "Father, the sword's almost done, isn't it?",
      "translated_text": "Отец, меч почти закончен, не так ли?",
      "context": "Henry talks to his blacksmith father Martin in their home at Skalitz, early morning.",
      "status": "done"
    },
    {
      "id": "skalitz_002",
      "speaker": "Martin",
      "original_text": "Aye, just needs a proper edge. Hand me the whetstone.",
      "translated_text": "",
      "context": "Martin is focused on his work, not looking up.",
      "status": "in_progress"
    }
  ]
}
```

Running `python cli.py stats data/example_dialogue.json` on the full sample
file prints:

```
  Total lines   : 8
  ● Done        : 1
  ◑ In progress : 1
  ○ Untranslated: 6
  Progress      : 12.5%
```

followed by a text progress bar.

Running `python cli.py export data/example_dialogue.json output.csv` prints
`[OK] Exported 8 lines` with the output path, and the CSV file starts with
these rows (the file itself begins with a UTF-8 BOM):

```csv
id,speaker,original_text,translated_text,context,status
skalitz_001,Henry,"Father, the sword's almost done, isn't it?","Отец, меч почти закончен, не так ли?","Henry talks to his blacksmith father Martin in their home at Skalitz, early morning.",done
skalitz_002,Martin,"Aye, just needs a proper edge. Hand me the whetstone.",,"Martin is focused on his work, not looking up.",in_progress
```

Exporting to `output.xlsx` instead produces a workbook with one sheet named
`Dialogue`, uppercase column headers (`ID`, `SPEAKER`, `ORIGINAL_TEXT`,
`TRANSLATED_TEXT`, `CONTEXT`, `STATUS`), one row per line tinted by status,
and the header row frozen.

For the import step, suppose the translator returns a `translations.csv` with
one filled row and one empty row:

```csv
id,translated_text,status
skalitz_002,"Да, нужно только заточить. Подай точильный камень.",
skalitz_003,,
```

Running the import command against the sample file reports 1 of 8 lines
updated, 6 skipped (their ids are not in the translation file), and 1 empty
(`skalitz_003`), and lists the skipped and empty ids. In the updated JSON,
`skalitz_002` now holds the new translation and its status has become `done`
because the row had text but no status.

## Tests

Run the test suite from the repository root:

```bash
python -m pytest tests/
```

The suite covers the parser (JSON and CSV parsing, metadata handling, error
cases) and the exporter (CSV, XLSX, and JSON output, Cyrillic text, error
cases). There are no tests yet for the importer, the CLI, or the GUI.

Current result: 23 of 24 tests pass. The one failure is
`test_unsupported_extension` in `tests/test_parser.py`: the parser does raise
`ValueError` for an unsupported extension as intended, but the test expects
the message "Unsupported file format" while the parser's message is
"Unsupported format: '.txt'", so the message check fails. The behaviour is
correct; the expected string in the test is out of date.

## Limitations

- Dialogue is a flat list of lines. There is no support for branching,
  choices, conditions, or speaker graphs.
- Each line holds exactly one `translated_text`, so one file covers one
  target language. There is no language-pair configuration.
- Translation is fully manual. There is no machine translation, translation
  memory, glossary, or checks for placeholders, line length, or spelling.
- Source files can only be parsed from JSON and CSV. Excel files can be
  exported and imported as translation files, but an .xlsx file cannot be
  opened as the source dialogue.
- Import merges only `translated_text` and `status`, matched by `id`. Edits
  to other columns in the spreadsheet are ignored, and import output can only
  be JSON or CSV. Without `--output`, import overwrites the source file.
- Exporting to JSON writes only the `lines` block and drops any `metadata`
  from the source file (import, by contrast, preserves metadata). The GUI
  save uses the same exporter, so saving a JSON file in the GUI also drops
  its metadata.
- Line ids are assumed to be unique and are not checked for duplicates.
- Status handling differs by format: an invalid status value in JSON raises
  an error, while in CSV it silently falls back to `untranslated`. CSV
  parsing also strips surrounding whitespace from every field and lowercases
  the header names.
- The whole file is loaded into memory as a list, which suits small dialogue
  files rather than very large string tables.
- The GUI needs a display and tkinter, names Windows fonts (Segoe UI and
  Consolas) with fallback elsewhere, and has no automated tests.

## Related projects

Companion projects in the same dialogue-tools series:

- [Dialogue QA Evaluator](https://github.com/CD-Portfolio/dialogue-qa-evaluator)
- [Dialogue Tree Visualizer](https://github.com/CD-Portfolio/Dialogue-Tree-Visualizer)

## AI assistance

This project was built with AI assistance: AI tools helped write and review
parts of the code, tests, and documentation. The design, testing, and final
code are the author's responsibility.

## License

MIT. See the `LICENSE` file.
