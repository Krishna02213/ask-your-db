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

Type a plain English question, get back the SQL that answers it and the live
results — running against a seeded sample e-commerce SQLite database
(customers, orders, order_items, products).

## How it works

1. On startup, the schema is extracted directly from the SQLite DB (no
   hardcoded schema).
2. Your question + the schema + a few example question→SQL pairs are sent to
   an LLM (Groq, Llama 3.1) with strict rules: SELECT-only, no invented
   columns, 100-row default limit.
3. The generated SQL is validated with `sqlglot` — it's rejected if it isn't
   a SELECT, if it references tables/columns that don't exist, or if it
   contains any write/DDL statement.
4. It's executed against a **read-only** SQLite connection.
5. If execution fails, the error is fed back to the LLM once for a
   self-correction attempt before giving up.

## Setup

```bash
cd backend
pip install -r requirements.txt
```

Get a free Groq API key at https://console.groq.com/keys, then:

```bash
export GROQ_API_KEY="your-key-here"
```

(On Windows: `set GROQ_API_KEY=your-key-here`)

The app defaults to `openai/gpt-oss-120b` (Groq's current general-purpose
recommendation after they deprecated the Llama 3.x chat models). If Groq
changes their lineup again and you get a `model_decommissioned` error,
check https://console.groq.com/docs/models for the current model ID and
override it without touching code:

```bash
export GROQ_MODEL="whatever-model-id-groq-lists-now"
```

## Run

```bash
cd backend
uvicorn main:app --reload --port 8000
```

The sample database is seeded automatically on first run (`backend/app.db`).
Open **http://localhost:8000** — the frontend is served directly by the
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

## Project structure

```
backend/
  main.py          FastAPI app, serves API + frontend
  sql_engine.py     Schema extraction, prompt building, LLM call, validation, execution
  seed.py           Creates and seeds the sample SQLite database
  requirements.txt
frontend/
  index.html        Single-file UI (HTML/CSS/JS + GSAP), no build step
```

## Notes

- To use a different LLM provider, swap out `call_llm()` in
  `sql_engine.py` — the rest of the pipeline (validation, execution,
  self-correction) is provider-agnostic.
- To point at a different database, replace `app.db` and adjust `DIALECT`
  in `sql_engine.py` if it's not SQLite (e.g. `"postgres"`).
- Only `SELECT` statements are ever executed — inserts, updates, deletes,
  and DDL are rejected before they reach the database.
