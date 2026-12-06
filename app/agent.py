"""The agent: question -> schema lookup -> SQL from the LLM -> run read-only -> retry on errors."""

import sqlite3
from dataclasses import dataclass, field

from app import sql_generator
from app.config import MAX_ATTEMPTS, MAX_ROWS
from app.database import ReadOnlyError, build_database, connect_read_only, format_table, get_schema, run_query

EXIT_WORDS = ("exit", "quit")


@dataclass
class AgentResult:
    status: str  # "ok", "not_allowed", "not_available" or "failed"
    message: str = ""
    sql: str = ""  # the last SQL the agent ran
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    truncated: bool = False
    attempts: int = 0


def answer_question(connection: sqlite3.Connection, question: str) -> AgentResult:
    """Answer one question. Retries up to MAX_ATTEMPTS times when the SQL fails."""
    schema = get_schema(connection)  # always look up the schema before writing a query
    messages = sql_generator.start_conversation(question, schema)
    last_error = ""
    sql = ""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            sql = sql_generator.generate_sql(messages)
        except sql_generator.ModelReplyError as error:
            # empty or cut-off reply: counts as a failed attempt, then retry
            last_error = str(error)
            print(f"  attempt {attempt} failed: {last_error}")
            sql_generator.add_error_feedback(messages, "", last_error)
            continue

        if sql.upper().startswith(sql_generator.NOT_ALLOWED):
            return AgentResult("not_allowed", "This agent is read-only. It cannot insert, update or delete data.", attempts=attempt)
        if sql.upper().startswith(sql_generator.NOT_AVAILABLE):
            return AgentResult("not_available", "Sorry, that data is not available in this database.", attempts=attempt)

        try:
            columns, rows, truncated = run_query(connection, sql)
            return AgentResult("ok", sql=sql, columns=columns, rows=rows, truncated=truncated, attempts=attempt)
        except ReadOnlyError as error:
            # A write attempt is refused, never retried.
            return AgentResult("not_allowed", f"Refused: {error}", sql=sql, attempts=attempt)
        except sqlite3.Error as error:
            last_error = str(error)
            print(f"  attempt {attempt} failed: {last_error}")
            sql_generator.add_error_feedback(messages, sql, last_error)

    return AgentResult(
        "failed",
        f"Could not answer after {MAX_ATTEMPTS} attempts. Last error: {last_error}",
        sql=sql,
        attempts=MAX_ATTEMPTS,
    )


def print_result(result: AgentResult) -> None:
    if result.sql:
        print(f"\nSQL ran:\n{result.sql}")
    if result.status == "ok":
        print("\nResult:")
        print(format_table(result.columns, result.rows))
        note = f" (showing the first {MAX_ROWS}; more rows exist)" if result.truncated else ""
        print(f"({len(result.rows)} row{'s' if len(result.rows) != 1 else ''}{note})")
    else:
        print(f"\n{result.message}")


def run_agent() -> None:
    build_database()
    connection = connect_read_only()

    print("=== SQL Query Agent ===")
    print('Hi there! I can answer questions about the database in natural language. I will generate SQL queries to get the answer, but I cannot modify the database (insert, update or delete).\n')

    while True:
        question = input("You: ").strip()
        if question.lower() in EXIT_WORDS:
            print("Bye!")
            break
        if not question:
            continue
        try:
            print_result(answer_question(connection, question))
        except Exception as error:  # API or network problems: keep the loop alive
            print(f"\nError: {error}")
        print()

    connection.close()
