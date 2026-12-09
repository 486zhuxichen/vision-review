"""FastAPI endpoints for local evaluation datasets and their review history."""

from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictStr

from .metrics import MAX_BYTES, dataset_id, read_runs

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "manta_20k.csv"
DEFAULT_DB = ROOT / "data" / "reviews.sqlite3"
DIST = ROOT / "frontend" / "dist"


class Review(BaseModel):
    method: StrictStr
    reason: StrictStr


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                imported_at TEXT NOT NULL,
                row_count INTEGER NOT NULL,
                method_count INTEGER NOT NULL,
                rows_json TEXT NOT NULL,
                methods_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES datasets(id),
                method TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS reviews_by_dataset ON reviews(dataset_id, id);
        """)


def load_dataset(db: sqlite3.Connection, key: str) -> dict:
    record = db.execute("SELECT * FROM datasets WHERE id = ?", (key,)).fetchone()
    if record is None:
        raise HTTPException(404, "找不到这份评测数据，请重新导入。")
    reviews = db.execute(
        """SELECT id, method, reason, created_at FROM reviews
           WHERE dataset_id = ? ORDER BY id DESC""",
        (key,),
    )
    return {
        "id": key,
        "filename": record["filename"],
        "row_count": record["row_count"],
        "methods": json.loads(record["methods_json"]),
        "rows": json.loads(record["rows_json"]),
        "reviews": [dict(review) for review in reviews],
    }


def import_csv(path: Path, filename: str, content: bytes) -> dict:
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "CSV 文件大小不能超过 1 MiB。")
    try:
        rows, methods = read_runs(content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    key = dataset_id(rows)
    with closing(connect(path)) as db, db:
        db.execute(
            """INSERT INTO datasets
               (id, filename, imported_at, row_count, method_count, rows_json, methods_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET imported_at = excluded.imported_at""",
            (key, filename, datetime.now(timezone.utc).isoformat(), len(rows), len(methods),
             json.dumps(rows), json.dumps(methods)),
        )
        return load_dataset(db, key)


def create_app(database_path: str | Path | None = None) -> FastAPI:
    path = Path(database_path) if database_path is not None else DEFAULT_DB

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        initialize(path)
        yield

    app = FastAPI(title="工业视觉模型验收台", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        detail = "请选择一个 CSV 文件。" if request.url.path == "/api/import" else "请填写方案和选型理由。"
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.get("/api/sample")
    def sample():
        return import_csv(path, SAMPLE.name, SAMPLE.read_bytes())

    @app.get("/api/template")
    def template():
        return FileResponse(SAMPLE, media_type="text/csv", filename=SAMPLE.name)

    @app.post("/api/import")
    def upload(file: UploadFile):
        filename = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
        if not filename.lower().endswith(".csv") or len(filename) > 255 or not filename.isprintable():
            raise HTTPException(422, "请选择扩展名为 .csv 且文件名不超过 255 个字符的文件。")
        return import_csv(path, filename, file.file.read(MAX_BYTES + 1))

    @app.get("/api/datasets")
    def datasets():
        with closing(connect(path)) as db:
            records = db.execute("""
                SELECT id, filename, row_count, method_count,
                       (SELECT COUNT(*) FROM reviews WHERE dataset_id = datasets.id) AS review_count
                FROM datasets ORDER BY imported_at DESC, rowid DESC
            """)
            return [dict(record) for record in records]

    @app.get("/api/datasets/{key}")
    def dataset(key: str):
        with closing(connect(path)) as db:
            return load_dataset(db, key)

    @app.post("/api/datasets/{key}/reviews", status_code=201)
    def review(key: str, body: Review):
        reason = body.reason.strip()
        method = body.method.strip()
        if not 1 <= len(reason) <= 500 or "\x00" in reason:
            raise HTTPException(422, "选型理由应为 1 到 500 个字符。")
        with closing(connect(path)) as db, db:
            record = db.execute("SELECT methods_json FROM datasets WHERE id = ?", (key,)).fetchone()
            if record is None:
                raise HTTPException(404, "找不到这份评测数据，请重新导入。")
            if method not in {item["method"] for item in json.loads(record["methods_json"])}:
                raise HTTPException(422, "请选择当前评测数据中的方案。")
            created_at = datetime.now(timezone.utc).isoformat()
            cursor = db.execute(
                "INSERT INTO reviews(dataset_id, method, reason, created_at) VALUES (?, ?, ?, ?)",
                (key, method, reason, created_at),
            )
            return {"id": cursor.lastrowid, "method": method, "reason": reason, "created_at": created_at}

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
    return app


app = create_app()
