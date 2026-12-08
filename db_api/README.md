# Database API

The only part of the project that knows about the database. It builds `data/sample.db` from `data/sample_db.sql` on first start and serves it read-only.

Run from the project root:
```
pip install -r db_api/requirements.txt
uvicorn db_api.api:app --port 8001
```
Endpoints: `GET /health`, `GET /schema`, `POST /query` with `{"sql": "SELECT ..."}`.
