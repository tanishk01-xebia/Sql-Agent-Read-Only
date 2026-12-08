"""Offline tests for the database layer (no API calls)."""

import sqlite3

import pytest

from db_api.database import ReadOnlyError, get_schema, run_query


def test_schema_lists_all_tables(connection):
    schema = get_schema(connection)
    for table in ("customers", "invoices", "invoice_items", "products"):
        assert f"CREATE TABLE {table}" in schema
    assert "employees" not in schema


def test_connection_itself_refuses_writes(connection):
    """Even bypassing our SELECT check, SQLite refuses to write."""
    with pytest.raises(sqlite3.OperationalError):
        connection.execute("DELETE FROM customers")
    # even if query_only is switched off, the file is opened in read-only mode
    with pytest.raises(sqlite3.OperationalError):
        connection.executescript("PRAGMA query_only = OFF; DROP TABLE customers;")
    assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 40


def test_run_query_rejects_delete_and_data_is_unchanged(connection):
    before = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    with pytest.raises(ReadOnlyError):
        run_query(connection, "DELETE FROM customers;")
    after = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    assert before == after == 40


def test_results_are_capped_at_50_rows(connection):
    columns, rows, truncated = run_query(connection, "SELECT * FROM invoice_items;")
    assert len(rows) == 50
    assert truncated is True


def test_small_result_is_not_truncated(connection):
    _, rows, truncated = run_query(connection, "SELECT * FROM products;")
    assert len(rows) == 15
    assert truncated is False


def test_sql_error_is_raised_for_retry(connection):
    with pytest.raises(sqlite3.Error):
        run_query(connection, "SELECT no_such_column FROM customers;")
