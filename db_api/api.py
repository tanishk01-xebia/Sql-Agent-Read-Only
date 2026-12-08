"""Database API: the only part of the project that touches the database.

Run with:  uvicorn db_api.api:app --port 8001
Endpoints:
  GET  /health  -> {"status": "ok"}
  GET  /schema  -> {"schema": "<CREATE TABLE statements>"}
  POST /query   -> body {"sql": "SELECT ..."}  ->  {"columns": [...], "rows": [[...]], "truncated": bool}
Queries run on a read-only connection and only SELECT / WITH statements are accepted.
"""

import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from db_api.database import ReadOnlyError, build_database, connect_read_only, get_schema, run_query


@asynccontextmanager
async def lifespan(app: FastAPI):
    build_database()  # creates the database on first start
    yield


app = FastAPI(title="SQL Agent Database API", lifespan=lifespan)


class QueryRequest(BaseModel):
    sql: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/schema")
def schema() -> dict:
    connection = connect_read_only()
    try:
        return {"schema": get_schema(connection)}
    finally:
        connection.close()


@app.post("/query")
def query(request: QueryRequest) -> dict:
    # A new connection per request: SQLite connections can't be shared between threads.
    connection = connect_read_only()
    try:
        columns, rows, truncated = run_query(connection, request.sql)
    except ReadOnlyError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except sqlite3.Error as error:
        raise HTTPException(status_code=400, detail=str(error))
    finally:
        connection.close()
    return {"columns": columns, "rows": [list(row) for row in rows], "truncated": truncated}
