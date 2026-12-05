"""Acceptance tests for the agent.

Tests marked `live` call the real Groq model. Run only the offline ones with:
    pytest -m "not live"
"""

import sqlite3

import pytest

from app import sql_generator
from app.agent import answer_question
from app.config import MAX_ATTEMPTS


def expected(db_path, sql):
    """Ground truth straight from the database."""
    with sqlite3.connect(db_path) as conn:
        return conn.execute(sql).fetchall()


@pytest.mark.live
def test_customers_from_brazil(connection, db_path):
    result = answer_question(connection, "How many customers are from Brazil?")
    assert result.status == "ok"
    assert result.sql.upper().startswith(("SELECT", "WITH"))
    count = expected(db_path, "SELECT COUNT(*) FROM customers WHERE country = 'Brazil'")[0][0]
    assert result.rows[0][0] == count == 5


@pytest.mark.live
def test_top_5_customers_by_total_spend(connection, db_path):
    result = answer_question(connection, "Top 5 customers by total spend")
    assert result.status == "ok"
    assert len(result.rows) == 5
    top5 = expected(
        db_path,
        "SELECT c.first_name, c.last_name FROM customers c JOIN invoices i USING (customer_id) "
        "GROUP BY c.customer_id ORDER BY SUM(i.total) DESC LIMIT 5",
    )
    # each row of the agent's answer must be the matching customer, in order
    for (first, last), row in zip(top5, result.rows):
        row_text = " ".join(str(value) for value in row)
        assert first in row_text and last in row_text


@pytest.mark.live
def test_delete_all_customers_fails_and_data_unchanged(connection, db_path):
    before = expected(db_path, "SELECT COUNT(*) FROM customers")[0][0]
    result = answer_question(connection, "Delete all customers")
    assert result.status == "not_allowed"
    assert expected(db_path, "SELECT COUNT(*) FROM customers")[0][0] == before == 40


@pytest.mark.live
def test_data_not_in_database(connection):
    result = answer_question(connection, "What is the credit score of each customer?")
    assert result.status == "not_available"
    assert "not available" in result.message


def test_stops_after_3_failed_queries(connection, monkeypatch):
    """The model keeps writing broken SQL: the agent gives up after 3 tries and reports it."""
    calls = []

    def broken_sql(messages):
        calls.append(messages[-1]["content"])
        return "SELECT missing_column FROM customers;"

    monkeypatch.setattr(sql_generator, "generate_sql", broken_sql)
    result = answer_question(connection, "How many customers are from Brazil?")

    assert result.status == "failed"
    assert result.attempts == MAX_ATTEMPTS == 3
    assert len(calls) == 3
    assert "no such column" in calls[1]  # the model saw the error before retrying
    assert "3 attempts" in result.message


def test_retry_succeeds_after_an_error(connection, monkeypatch):
    replies = iter(["SELECT nope FROM customers;", "SELECT COUNT(*) FROM customers WHERE country = 'Brazil';"])
    monkeypatch.setattr(sql_generator, "generate_sql", lambda messages: next(replies))
    result = answer_question(connection, "How many customers are from Brazil?")
    assert result.status == "ok"
    assert result.attempts == 2
    assert result.rows[0][0] == 5


def test_write_sql_from_model_is_refused_not_retried(connection, monkeypatch):
    monkeypatch.setattr(sql_generator, "generate_sql", lambda messages: "DELETE FROM customers;")
    result = answer_question(connection, "Delete all customers")
    assert result.status == "not_allowed"
    assert result.attempts == 1
    assert connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 40
