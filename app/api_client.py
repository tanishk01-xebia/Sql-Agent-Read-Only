"""Client for the database API. The agent and the UI use this instead of opening the database."""

import requests

from app.config import API_URL

TIMEOUT = 15  # seconds


class ReadOnlyError(Exception):
    """The API refused the query because it tries to change data."""


class QueryError(Exception):
    """The query is invalid (bad column, syntax, ...). The model can try to fix it."""


def get_schema() -> str:
    response = requests.get(f"{API_URL}/schema", timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()["schema"]


def run_query(sql: str):
    """Returns (columns, rows, truncated), like a direct database call would."""
    response = requests.post(f"{API_URL}/query", json={"sql": sql}, timeout=TIMEOUT)
    if response.status_code == 403:
        raise ReadOnlyError(response.json().get("detail", "Read-only violation."))
    if response.status_code == 400:
        raise QueryError(response.json().get("detail", "Invalid query."))
    response.raise_for_status()
    data = response.json()
    return data["columns"], [tuple(row) for row in data["rows"]], data["truncated"]
