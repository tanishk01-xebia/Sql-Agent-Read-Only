"""Settings for the database API: file paths and the row limit."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SQL_FILE_PATH = BASE_DIR / "data" / "sample_db.sql"  # source data (SQL script)
DB_PATH = BASE_DIR / "data" / "sample.db"  # SQLite database built from it

MAX_ROWS = 50  # results are capped at this many rows
