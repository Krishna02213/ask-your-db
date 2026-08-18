"""
Core engine: schema extraction, prompt construction, LLM call, SQL validation,
and safe execution against SQLite.
"""
import os
import sqlite3
import json
import urllib.request
import urllib.error
import sqlglot
from sqlglot import exp

import db_manager

# Auto-load .env file if present
for _env_file in [os.path.join(os.path.dirname(__file__), ".env"), os.path.join(os.path.dirname(__file__), "..", ".env")]:
    if os.path.exists(_env_file):
        with open(_env_file, "r", encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
                    if _k and _k not in os.environ:
                        os.environ[_k] = _v

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

DIALECT = "sqlite"


# ---------------------------------------------------------------------------
# Schema extraction
# ---------------------------------------------------------------------------

def get_schema() -> dict:
    """Extract table/column/foreign-key info directly from the live DB."""
    conn = sqlite3.connect(db_manager.get_active_path())
    cur = conn.cursor()

    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    tables = [r[0] for r in cur.fetchall()]

    schema = {"tables": {}}
    for table in tables:
        cur.execute(f"PRAGMA table_info({table})")
        columns = [
            {"name": row[1], "type": row[2], "pk": bool(row[5])}
            for row in cur.fetchall()
        ]
        cur.execute(f"PRAGMA foreign_key_list({table})")
        fks = [
            {"column": row[3], "references_table": row[2], "references_column": row[4]}
            for row in cur.fetchall()
        ]
        schema["tables"][table] = {"columns": columns, "foreign_keys": fks}

    conn.close()
    return schema


def schema_to_prompt_text(schema: dict) -> str:
    lines = []
    for table, info in schema["tables"].items():
        col_descs = []
        for c in info["columns"]:
            marker = " (PK)" if c["pk"] else ""
            col_descs.append(f"{c['name']} {c['type']}{marker}")
        lines.append(f"TABLE {table} ({', '.join(col_descs)})")
        for fk in info["foreign_keys"]:
            lines.append(
                f"  FOREIGN KEY {table}.{fk['column']} -> {fk['references_table']}.{fk['references_column']}"
            )
    return "\n".join(lines)


def _allowed_columns(schema: dict) -> dict:
    """Map table_name -> set of column names, for validation."""
    return {
        table: {c["name"] for c in info["columns"]}
        for table, info in schema["tables"].items()
    }


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_TEMPLATE = """You are a SQL query generator. You will be given a database schema and a user's natural language question.

RULES:
- Output ONLY a valid SQL query. No explanations, no markdown, no code fences.
- Only generate SELECT statements. Never generate INSERT, UPDATE, DELETE, DROP, ALTER, or TRUNCATE.
- If the question is ambiguous or cannot be answered with the given schema, output exactly:
  ERROR: <short reason>
- Use only tables and columns that exist in the schema below. Never invent column names.
- Use the {dialect} SQL dialect.
- Prefer explicit column names over SELECT *.
- Use appropriate JOINs based on foreign key relationships in the schema.
- Limit results to 100 rows unless the user specifies otherwise, using LIMIT.

SCHEMA:
{schema_text}

EXAMPLES:
Q: "Show me all customers who spent more than $500 last month"
A: SELECT c.name, SUM(oi.quantity * oi.unit_price) as total_spent FROM customers c JOIN orders o ON c.id = o.customer_id JOIN order_items oi ON o.id = oi.order_id WHERE o.order_date >= date('now', '-1 month') GROUP BY c.id HAVING total_spent > 500;

Q: "How many orders were placed today?"
A: SELECT COUNT(*) FROM orders WHERE date(order_date) = date('now');

USER QUESTION:
{user_question}
"""


def build_system_prompt(user_question: str, schema: dict) -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(
        dialect=DIALECT,
        schema_text=schema_to_prompt_text(schema),
        user_question=user_question,
    )


# ---------------------------------------------------------------------------
# LLM call (Groq, OpenAI-compatible chat completions endpoint)
# ---------------------------------------------------------------------------

def call_llm(prompt: str) -> str:
    if not GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Add it to your environment or .env file."
        )

    payload = json.dumps(
        {
            "model": GROQ_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 500,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        GROQ_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "User-Agent": "Mozilla/5.0 (compatible; AskYourDatabase/1.0)",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Groq API error: {e.code} {e.read().decode('utf-8')}")

    text = body["choices"][0]["message"]["content"].strip()
    # Strip accidental markdown fences just in case
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("sql"):
            text = text[3:].strip()
    return text.strip()


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class ValidationError(Exception):
    pass


def validate_sql(sql: str, schema: dict) -> None:
    """Raises ValidationError if the SQL is unsafe or references unknown
    tables/columns. Only SELECT statements are allowed."""

    if sql.strip().upper().startswith("ERROR"):
        raise ValidationError(sql.strip())

    try:
        parsed = sqlglot.parse_one(sql, read=DIALECT)
    except Exception as e:
        raise ValidationError(f"Could not parse generated SQL: {e}")

    if not isinstance(parsed, exp.Select):
        raise ValidationError("Only SELECT statements are permitted.")

    # Block any dangerous statement types appearing anywhere (e.g. CTEs wrapping DML)
    forbidden = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Alter, exp.Create)
    for node in parsed.walk():
        n = node[0] if isinstance(node, tuple) else node
        if isinstance(n, forbidden):
            raise ValidationError("Only read-only SELECT queries are permitted.")

    allowed = _allowed_columns(schema)
    allowed_tables = set(allowed.keys())

    used_tables = set()
    for t in parsed.find_all(exp.Table):
        used_tables.add(t.name)

    unknown_tables = used_tables - allowed_tables
    if unknown_tables:
        raise ValidationError(f"Unknown table(s) referenced: {', '.join(unknown_tables)}")

    # Best-effort column check (skips '*' and aggregate expressions without a clear column)
    known_columns = set()
    for cols in allowed.values():
        known_columns |= cols

    # Aliases defined by the query itself (e.g. `SUM(...) as total_spent`) are
    # valid to reference later, e.g. in ORDER BY / HAVING.
    defined_aliases = set()
    for select_expr in parsed.expressions:
        alias = select_expr.alias if hasattr(select_expr, "alias") else None
        if alias:
            defined_aliases.add(alias)

    for col in parsed.find_all(exp.Column):
        col_name = col.name
        if not col_name or col_name == "*":
            continue
        if col_name in known_columns or col_name in defined_aliases:
            continue
        raise ValidationError(f"Unknown column referenced: {col_name}")

    if not parsed.args.get("limit"):
        parsed = parsed.limit(100)

    return parsed.sql(dialect=DIALECT)


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

def execute_sql(sql: str):
    conn = sqlite3.connect(f"file:{db_manager.get_active_path()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    columns = [d[0] for d in cur.description] if cur.description else []
    result = [dict(row) for row in rows]
    conn.close()
    return columns, result


# ---------------------------------------------------------------------------
# Orchestration: generate -> validate -> execute -> self-correct once on failure
# ---------------------------------------------------------------------------

def answer_question(question: str) -> dict:
    schema = get_schema()
    prompt = build_system_prompt(question, schema)

    try:
        raw_sql = call_llm(prompt)
    except RuntimeError as e:
        return {"sql": None, "columns": [], "rows": [], "error": str(e)}

    try:
        safe_sql = validate_sql(raw_sql, schema)
    except ValidationError as e:
        return {"sql": raw_sql, "columns": [], "rows": [], "error": str(e)}

    try:
        columns, rows = execute_sql(safe_sql)
        return {"sql": safe_sql, "columns": columns, "rows": rows, "error": None}
    except sqlite3.Error as e:
        # Self-correction attempt: feed the error back to the LLM once.
        correction_prompt = (
            prompt
            + f"\n\nThe query you generated:\n{raw_sql}\n\nfailed with this error:\n{e}\n\n"
            "Fix the query. Output ONLY the corrected SQL, no explanation."
        )
        try:
            corrected_sql = call_llm(correction_prompt)
            safe_corrected = validate_sql(corrected_sql, schema)
            columns, rows = execute_sql(safe_corrected)
            return {"sql": safe_corrected, "columns": columns, "rows": rows, "error": None}
        except Exception as e2:
            return {
                "sql": raw_sql,
                "columns": [],
                "rows": [],
                "error": f"Query failed after retry: {e2}",
            }
