"""The agent: question -> schema lookup -> SQL from the LLM -> run read-only -> retry on errors."""

from dataclasses import dataclass, field

from app import sql_generator
from app.api_client import QueryError, ReadOnlyError, get_schema, run_query
from app.config import MAX_ATTEMPTS

MAX_CONSECUTIVE_ERRORS = 3  # the chat stops after this many errored answers in a row


@dataclass
class AgentResult:
    status: str  # "ok", "not_allowed", "not_available" or "failed"
    message: str = ""
    sql: str = ""  # the last SQL the agent ran
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    truncated: bool = False
    attempts: int = 0


DEFAULT_NOT_ALLOWED = "This agent is read-only. It can't change data, and it only shows readable details, not ID columns."
DEFAULT_NOT_AVAILABLE = "Sorry, that information isn't available in this database."


def refusal_message(reply: str, keyword: str, default: str) -> str:
    """The friendly text the model wrote after NOT_ALLOWED / NOT_AVAILABLE, or a default if it wrote none."""
    text = reply[len(keyword):].lstrip(" :-\n").strip()
    return text or default


def remember(chat: list, question: str, reply: str) -> None:
    """Add this question and the model's reply to the conversation."""
    chat.append({"role": "user", "content": f"Question: {question}"})
    chat.append({"role": "assistant", "content": reply})


def answer_question(question: str, chat: list) -> AgentResult:
    """Answer one question. Retries up to MAX_ATTEMPTS times when the SQL fails.

    chat is the running list of user/assistant messages of this conversation. It is sent to
    the model as context (so "and only for Brazil?" works) and this function adds the new
    question and the model's reply to it.
    """
    schema = get_schema()  # always look up the schema (via the API) before writing a query
    messages = sql_generator.start_conversation(question, schema, chat)
    last_error = ""
    sql = ""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            sql = sql_generator.generate_sql(messages)
        except sql_generator.ModelReplyError as error:
            # empty or cut-off reply: counts as a failed attempt, then retry
            last_error = str(error)
            sql_generator.add_error_feedback(messages, "", last_error)
            continue

        if sql.upper().startswith(sql_generator.NOT_ALLOWED):
            remember(chat, question, sql)
            message = refusal_message(sql, sql_generator.NOT_ALLOWED, DEFAULT_NOT_ALLOWED)
            return AgentResult("not_allowed", message, attempts=attempt)
        if sql.upper().startswith(sql_generator.NOT_AVAILABLE):
            remember(chat, question, sql)
            message = refusal_message(sql, sql_generator.NOT_AVAILABLE, DEFAULT_NOT_AVAILABLE)
            return AgentResult("not_available", message, attempts=attempt)

        try:
            columns, rows, truncated = run_query(sql)
            remember(chat, question, sql)
            return AgentResult("ok", sql=sql, columns=columns, rows=rows, truncated=truncated, attempts=attempt)
        except ReadOnlyError as error:
            # A write attempt is refused, never retried.
            return AgentResult("not_allowed", f"Refused: {error}", sql=sql, attempts=attempt)
        except QueryError as error:
            last_error = str(error)
            sql_generator.add_error_feedback(messages, sql, last_error)

    return AgentResult(
        "failed",
        f"Could not answer after {MAX_ATTEMPTS} attempts. Last error: {last_error}",
        sql=sql,
        attempts=MAX_ATTEMPTS,
    )
