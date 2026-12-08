"""Offline tests for sql_generator (the Groq client is replaced by a fake stream)."""

from types import SimpleNamespace

import pytest

from app import sql_generator
from app.agent import answer_question


def fake_stream(texts, finish_reason="stop", empty_chunk=True):
    """Build stream chunks shaped like Groq's: delta.content + finish_reason."""
    chunks = []
    if empty_chunk:
        chunks.append(SimpleNamespace(choices=[]))  # metadata-only chunk
    for i, text in enumerate(texts):
        last = i == len(texts) - 1
        delta = SimpleNamespace(content=text)
        chunks.append(SimpleNamespace(choices=[SimpleNamespace(delta=delta, finish_reason=finish_reason if last else None)]))
    return chunks


def use_fake_client(monkeypatch, *streams):
    replies = iter(streams)
    create = lambda **kwargs: next(replies)
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(sql_generator, "client", fake)


@pytest.mark.parametrize(
    "reply, expected",
    [
        ("SELECT 1;", "SELECT 1;"),
        ("```sql\nSELECT 1;\n```", "SELECT 1;"),
        ("Here is the query:\n```sql\nSELECT 1;\n```\nHope it helps.", "SELECT 1;"),
        ("```\nSELECT 1;```", "SELECT 1;"),
        ("  NOT_AVAILABLE  ", "NOT_AVAILABLE"),
    ],
)
def test_clean_sql(reply, expected):
    assert sql_generator.clean_sql(reply) == expected


def test_generate_sql_joins_stream_and_skips_empty_chunks(monkeypatch):
    use_fake_client(monkeypatch, fake_stream(["SELECT COUNT(*) ", "FROM customers;"]))
    assert sql_generator.generate_sql([]) == "SELECT COUNT(*) FROM customers;"


def test_cut_off_reply_raises(monkeypatch):
    use_fake_client(monkeypatch, fake_stream(["SELECT COUNT("], finish_reason="length"))
    with pytest.raises(sql_generator.ModelReplyError, match="ran out of tokens"):
        sql_generator.generate_sql([])


def test_empty_reply_raises(monkeypatch):
    use_fake_client(monkeypatch, fake_stream([""]))
    with pytest.raises(sql_generator.ModelReplyError, match="empty"):
        sql_generator.generate_sql([])


def test_agent_retries_after_empty_reply(monkeypatch):
    """An empty reply is retried, not reported as a failure."""
    from app import agent

    use_fake_client(
        monkeypatch,
        fake_stream([""], finish_reason="length"),
        fake_stream(["SELECT COUNT(*) FROM customers WHERE country = 'Brazil';"]),
    )
    monkeypatch.setattr(agent, "get_schema", lambda: "CREATE TABLE customers (country TEXT);")
    monkeypatch.setattr(agent, "run_query", lambda sql: (["count"], [(5,)], False))
    result = answer_question("How many customers are from Brazil?", [])
    assert result.status == "ok"
    assert result.attempts == 2
    assert result.rows[0][0] == 5
