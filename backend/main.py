import os
import sys

# Ensure backend directory is on sys.path regardless of execution root
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

import db_manager
import sql_engine

app = FastAPI(title="Ask Your Database")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


@app.on_event("startup")
def startup():
    db_manager.reset_to_sample()


class QueryRequest(BaseModel):
    question: str


@app.get("/api/schema")
def api_schema():
    return {
        "active_db": db_manager.get_active_label(),
        "is_sample": db_manager.is_sample(),
        **sql_engine.get_schema(),
    }


@app.post("/api/query")
def api_query(req: QueryRequest):
    return sql_engine.answer_question(req.question)


@app.post("/api/upload")
async def api_upload(file: UploadFile = File(...)):
    contents = await file.read()
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File too large (25MB max).")

    filename = file.filename or "uploaded"
    ext = os.path.splitext(filename)[1].lower()

    try:
        if ext in (".db", ".sqlite", ".sqlite3"):
            db_manager.load_sqlite_upload(contents, filename)
        elif ext == ".sql":
            db_manager.load_sql_script_upload(contents, filename)
        elif ext == ".csv":
            db_manager.load_csv_upload(contents, filename)
        else:
            raise HTTPException(
                status_code=400,
                detail="Unsupported file type. Upload a .db/.sqlite, .sql, or .csv file.",
            )
    except db_manager.UploadError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "active_db": db_manager.get_active_label(),
        "is_sample": db_manager.is_sample(),
        **sql_engine.get_schema(),
    }


@app.post("/api/reset")
def api_reset():
    db_manager.reset_to_sample()
    return {
        "active_db": db_manager.get_active_label(),
        "is_sample": db_manager.is_sample(),
        **sql_engine.get_schema(),
    }


FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    def index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
