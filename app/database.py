"""Database helpers: build the SQLite file, open it READ-ONLY, read the schema, run queries."""

import sqlite3
from pathlib import Path

from app.config import DB_PATH, MAX_ROWS, SQL_FILE_PATH


class ReadOnlyError(Exception):
    """Raised when a query tries to change the database."""


def build_database(db_path: Path = DB_PATH, sql_path: Path = SQL_FILE_PATH, force: bool = False) -> None:
    """Create the SQLite database file from the .sql script (only if it doesn't exist yet)."""
    if db_path.exists() and not force:
        return
    db_path.unlink(missing_ok=True)
    with sqlite3.connect(db_path) as connection:
        connection.executescript(sql_path.read_text(encoding="utf-8"))
    connection.close()


def connect_read_only(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open the database in read-only mode.

    mode=ro makes SQLite itself refuse every write (INSERT, UPDATE, DELETE, DROP, ...),
    so safety does not depend on the prompt or on our own checks.
    """
    connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    connection.execute("PRAGMA query_only = ON")  # second layer of protection
    return connection


def get_schema(connection: sqlite3.Connection) -> str:
    """Look up the CREATE TABLE statements so the model knows the tables and columns."""
    rows = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND sql IS NOT NULL ORDER BY name"
    ).fetchall()
    return "\n\n".join(row[0] + ";" for row in rows)


def is_select(sql: str) -> bool:
    """True if the query starts with SELECT or WITH."""
    words = sql.strip().split(None, 1)
    return bool(words) and words[0].upper() in ("SELECT", "WITH")


def run_query(connection: sqlite3.Connection, sql: str, max_rows: int = MAX_ROWS):
    """Run a query and return (columns, rows, truncated). At most max_rows rows are returned.

    Raises ReadOnlyError for anything that is not a SELECT, or that the read-only
    connection refuses. Raises sqlite3.Error for other SQL errors (bad column, syntax...).
    """
    if not is_select(sql):
        raise ReadOnlyError("Only read-only SELECT queries are allowed.")
    try:
        cursor = connection.execute(sql)
    except sqlite3.OperationalError as error:
        if "readonly" in str(error).lower() or "read-only" in str(error).lower():
            raise ReadOnlyError(str(error)) from error
        raise
    columns = [description[0] for description in cursor.description]
    rows = cursor.fetchmany(max_rows + 1)  # one extra row tells us if there were more
    truncated = len(rows) > max_rows
    return columns, rows[:max_rows], truncated


def format_table(columns: list[str], rows: list[tuple]) -> str:
    """Turn query results into a simple text table."""
    if not rows:
        return "(no rows found)"
    text_rows = [[("" if value is None else str(value)) for value in row] for row in rows]
    widths = [max(len(col), *(len(r[i]) for r in text_rows)) for i, col in enumerate(columns)]

    def line(values):
        return " | ".join(value.ljust(width) for value, width in zip(values, widths))

    separator = "-+-".join("-" * width for width in widths)
    body = "\n".join(line(r) for r in text_rows)
    return f"{line(columns)}\n{separator}\n{body}"
