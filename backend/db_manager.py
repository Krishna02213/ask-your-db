"""
Tracks which SQLite database is currently "active" for the app to query —
either the seeded sample database, or one the user uploaded.
"""
import os
import sqlite3
import csv
import io
import re

BASE_DIR = os.path.dirname(__file__)
SAMPLE_DB_PATH = os.path.join(BASE_DIR, "app.db")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploaded_dbs")
os.makedirs(UPLOADS_DIR, exist_ok=True)

# In-memory pointer to the active DB. Fine for a single-user local tool;
# for multi-user you'd key this by session.
_state = {"path": SAMPLE_DB_PATH, "label": "Sample database", "is_sample": True}


def get_active_path() -> str:
    return _state["path"]


def get_active_label() -> str:
    return _state["label"]


def is_sample() -> bool:
    return _state["is_sample"]


def reset_to_sample():
    from seed import seed_database
    if not os.path.exists(SAMPLE_DB_PATH):
        seed_database()
    _state.update({"path": SAMPLE_DB_PATH, "label": "Sample database", "is_sample": True})


def _safe_identifier(name: str) -> str:
    """Turn an arbitrary filename/header into a safe SQL identifier."""
    name = os.path.splitext(name)[0]
    name = re.sub(r"[^a-zA-Z0-9_]", "_", name).strip("_")
    if not name or not name[0].isalpha():
        name = f"t_{name}" if name else "table1"
    return name.lower()


class UploadError(Exception):
    pass


def _validate_sqlite_file(path: str):
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cur.fetchall()
        conn.close()
    except sqlite3.Error as e:
        raise UploadError(f"Not a valid SQLite database: {e}")
    if not tables:
        raise UploadError("This database has no tables.")


def load_sqlite_upload(file_bytes: bytes, filename: str) -> str:
    dest = os.path.join(UPLOADS_DIR, "active.db")
    with open(dest, "wb") as f:
        f.write(file_bytes)
    _validate_sqlite_file(dest)
    _state.update({"path": dest, "label": filename, "is_sample": False})
    return dest


def load_sql_script_upload(file_bytes: bytes, filename: str) -> str:
    dest = os.path.join(UPLOADS_DIR, "active.db")
    if os.path.exists(dest):
        os.remove(dest)
    script = file_bytes.decode("utf-8", errors="replace")

    # Block anything that isn't schema/data setup — this is meant to load a
    # schema (+ optional seed data), not to be a general SQL execution hole.
    forbidden = re.compile(r"\bATTACH\b|\bPRAGMA\s+writable_schema\b", re.IGNORECASE)
    if forbidden.search(script):
        raise UploadError("Script contains disallowed statements.")

    conn = sqlite3.connect(dest)
    try:
        conn.executescript(script)
        conn.commit()
    except sqlite3.Error as e:
        conn.close()
        os.remove(dest)
        raise UploadError(f"Failed to run SQL script: {e}")
    conn.close()

    _validate_sqlite_file(dest)
    _state.update({"path": dest, "label": filename, "is_sample": False})
    return dest


def load_csv_upload(file_bytes: bytes, filename: str) -> str:
    dest = os.path.join(UPLOADS_DIR, "active.db")
    if os.path.exists(dest):
        os.remove(dest)

    text = file_bytes.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if len(rows) < 2:
        raise UploadError("CSV needs a header row and at least one data row.")

    header = [_safe_identifier(h) or f"col{i}" for i, h in enumerate(rows[0])]
    # de-duplicate column names
    seen = {}
    for i, h in enumerate(header):
        if h in seen:
            seen[h] += 1
            header[i] = f"{h}_{seen[h]}"
        else:
            seen[h] = 0

    table_name = _safe_identifier(filename) or "uploaded_data"

    conn = sqlite3.connect(dest)
    cur = conn.cursor()
    col_defs = ", ".join(f'"{c}" TEXT' for c in header)
    cur.execute(f'CREATE TABLE "{table_name}" ({col_defs})')

    placeholders = ", ".join(["?"] * len(header))
    data_rows = [r for r in rows[1:] if any(cell.strip() for cell in r)]
    # pad/truncate rows to match header length defensively
    normalized = [
        (r + [""] * len(header))[: len(header)] for r in data_rows
    ]
    cur.executemany(f'INSERT INTO "{table_name}" VALUES ({placeholders})', normalized)
    conn.commit()
    conn.close()

    _state.update({"path": dest, "label": filename, "is_sample": False})
    return dest
