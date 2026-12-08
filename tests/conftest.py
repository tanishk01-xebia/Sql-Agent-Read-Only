import pytest

from db_api.database import build_database, connect_read_only


@pytest.fixture
def db_path(tmp_path):
    """A fresh copy of the sample database for each test."""
    path = tmp_path / "sample.db"
    build_database(db_path=path, force=True)
    return path


@pytest.fixture
def connection(db_path):
    conn = connect_read_only(db_path)
    yield conn
    conn.close()
