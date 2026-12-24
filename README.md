# Dialogue Localisation Tool

Python-based localisation tool for game dialogue files. Supports JSON/CSV parsing, translation workflow, and Excel/CSV export.

## Features
- Parse dialogue files in JSON and CSV formats
- Translation workflow for game dialogue lines
- Export results to Excel and CSV
- Command-line interface in cli.py and application entry point in main.py
- Modular structure with core logic, UI and tests separated

## Project Structure
- core/ - parsing and localisation logic
- ui/ - user interface code
- data/ - sample or working data
- tests/ - automated tests
- cli.py - command-line interface
- main.py - application entry point

## Getting Started
Install dependencies:
pip install -r requirements.txt

Run the application:
python main.py

Run the CLI:
python cli.py --help

## License
MIT
