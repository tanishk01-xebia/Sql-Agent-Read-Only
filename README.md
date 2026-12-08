# Sql-Agent-Read-Only
Read only SQL Query agent. The agent never opens the database itself: it gets the schema and query results from a small database API.

## Run
```
pip install -r requirements.txt
uvicorn db_api.api:app --port 8001      # 1. database API (terminal 1)
streamlit run frontEnd.py            # 2. web UI (terminal 2)
```
Set `GROQ_API_KEY` in `.env`. Set `API_URL` there too if the API is not at `http://127.0.0.1:8001`.

## API
- `GET /health`
- `GET /schema` returns the CREATE TABLE statements
- `POST /query` with `{"sql": "SELECT ..."}` returns `columns`, `rows`, `truncated`. Only SELECT/WITH on a read-only connection (403 for writes, 400 for bad SQL).
