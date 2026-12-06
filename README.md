---
title: Ask Your Database
emoji: 💬
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Ask Your Database

[![Container CI](https://github.com/Krishna02213/ask-your-db/actions/workflows/ci.yml/badge.svg)](https://github.com/Krishna02213/ask-your-db/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Type a plain English question, get back the SQL that answers it and the live
results — running against a seeded sample e-commerce SQLite database
(customers, orders, order_items, products).

<!--
  TODO: replace this with an actual screen recording. A 10-15 second GIF of
  typing a question and watching the SQL + results appear will do more for
  this README than anything else on this list. Tools like screentogif (Windows),
  Kap (Mac), or peek (Linux) work well; keep it under ~5MB so it renders inline.

  ![demo](docs/demo.gif)
-->

## How it works

1. On startup, the schema is extracted directly from the SQLite DB (no
hardcoded schema).
2. Your question + the schema + a few example question→SQL pairs are sent to
an LLM (Groq, Llama 3.1) with strict rules: SELECT-only, no invented
columns, and a 100-row default limit.
3. The generated SQL is validated with `sqlglot` — it's rejected if it isn't
a SELECT, if it references tables/columns that don't exist, or if it
contains any write/DDL statement (including ones smuggled inside a CTE or
stacked after a semicolon).
4. It's executed against a **read-only** SQLite connection, so even if a
write statement somehow got past validation, SQLite itself refuses it.
5. If execution fails, the error is fed back to the LLM once for a
self-correction attempt before giving up.

## Setup

```
cd backend
pip install -r requirements.txt
```

Get a free Groq API key at <https://console.groq.com/keys>, then:

```
export GROQ_API_KEY="your-key-here"
```

(On Windows: `set GROQ_API_KEY=your-key-here`)

The app defaults to `openai/gpt-oss-120b` (Groq's current general-purpose
recommendation after they deprecated the Llama 3.x chat models). If Groq
changes their lineup again and you get a `model_decommissioned` error,
check <https://console.groq.com/docs/models> for the current model ID and
override it without touching code:

```
export GROQ_MODEL="whatever-model-id-groq-lists-now"
```

## Run

```
cd backend
uvicorn main:app --reload --port 8000
```

The sample database is seeded automatically on first run (`backend/app.db`).
Open **<http://localhost:8000>** — the frontend is served directly by the
backend, so there's nothing else to start.

## Using your own database

Click the pill in the top-left corner ("Sample database") to open the upload
panel. You can drop in:

- **A SQLite file** (`.db` / `.sqlite` / `.sqlite3`) — used as-is.
- **A `.sql` script** — schema + optional `INSERT` seed data, run against a
fresh database.
- **A `.csv` file** — turned into a single table, columns inferred from the
header row.

Once uploaded, questions are answered against your data instead of the
sample store. Click "Reset to sample database" to switch back. Uploaded
databases are stored at `backend/uploaded_dbs/active.db` and get overwritten
by the next upload — this is a single-user local tool, not built for
concurrent multi-tenant use.

## Try asking

- "who are my top 5 customers by spend?"
- "how many orders were placed in the last 7 days?"
- "which products are low on stock?"
- "show revenue by category"
- "list customers from Bhopal who signed up this year"

## Testing

Run the SQL validation and execution tests from the repository root. The
tests use the seeded SQLite database and do not need a Groq API key.

```bash
python -m pip install -r backend/requirements.txt
python -m unittest discover -s tests -v
```

## CI and container publishing

GitHub Actions builds the Docker image on pull requests and pushes to `main`.
It runs the tests inside the image, smoke-tests the web UI and SQLite schema
endpoint, and fails on fixable high or critical vulnerabilities reported by
Trivy. Successful pushes to `main` publish that same image to
`ghcr.io/krishna02213/ask-your-db:<commit-sha>`.

## Project structure

```
backend/
  main.py          FastAPI app, serves API + frontend
  sql_engine.py     Schema extraction, prompt building, LLM call, validation, execution
  db_manager.py     Tracks/loads the active database (sample vs. uploaded)
  seed.py           Creates and seeds the sample SQLite database
  requirements.txt
frontend/
  index.html        Single-file UI (HTML/CSS/JS + GSAP), no build step
tests/
  test_sql_engine.py  Validation and execution safety tests
```

## Notes

- To use a different LLM provider, swap out `call_llm()` in
`sql_engine.py` — the rest of the pipeline (validation, execution,
self-correction) is provider-agnostic.
- To point at a different database, replace `app.db` and adjust `DIALECT` in `sql_engine.py` if it's not SQLite (e.g. `"postgres"`).
- Only `SELECT` statements are ever executed — inserts, updates, deletes,
and DDL are rejected before they reach the database, and the connection
itself is opened read-only as a second line of defense.

## License

MIT — see [LICENSE](LICENSE).
