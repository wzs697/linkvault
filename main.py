import hashlib
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(docs_url=None, redoc_url=None)
DB_FILE = os.getenv("DB_FILE", "bookmarks.db")
WEB_DIST = Path(__file__).resolve().parent / "web" / "dist"
security = HTTPBearer(auto_error=False)
JWT_SECRET = os.getenv("JWT_SECRET", "linkvault-dev-only-secret-change-me-32b")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 24 * 7


class BookmarkIn(BaseModel):
    title: str
    url: str


class UserIn(BaseModel):
    username: str
    password: str


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, salt: str, stored_hash: str) -> bool:
    if stored_hash.startswith("$2"):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except ValueError:
            return False
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest() == stored_hash


def create_access_token(user_id: int, username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "username": username, "exp": expire}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                token TEXT
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                user_id INTEGER
            )"""
        )
        columns = [row[1] for row in conn.execute("PRAGMA table_info(bookmarks)")]
        if "user_id" not in columns:
            conn.execute("ALTER TABLE bookmarks ADD COLUMN user_id INTEGER")


init_db()


@app.get("/api/hello")
def hello():
    return {"message": "你好，后端"}


@app.post("/api/auth/register")
def register(payload: UserIn):
    password_hash = hash_password(payload.password)
    with sqlite3.connect(DB_FILE) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO users (username, salt, password_hash) VALUES (?, ?, ?)",
                (payload.username, "", password_hash),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="用户名已存在")
    return {
        "id": cur.lastrowid,
        "username": payload.username,
        "token": create_access_token(cur.lastrowid, payload.username),
    }


@app.post("/api/auth/login")
def login(payload: UserIn):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, username, salt, password_hash FROM users WHERE username = ?",
            (payload.username,),
        ).fetchone()
        if row is None or not verify_password(payload.password, row["salt"], row["password_hash"]):
            raise HTTPException(status_code=401, detail="用户名或密码错误")
        if not row["password_hash"].startswith("$2"):
            conn.execute(
                "UPDATE users SET salt = '', password_hash = ? WHERE id = ?",
                (hash_password(payload.password), row["id"]),
            )
    return {
        "id": row["id"],
        "username": row["username"],
        "token": create_access_token(row["id"], row["username"]),
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录")
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="无效的登录凭证")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="无效的登录凭证")
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        user = conn.execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    return dict(user)


@app.get("/api/bookmarks")
def list_bookmarks(user=Depends(get_current_user)):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, title, url FROM bookmarks WHERE user_id = ? ORDER BY id",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/bookmarks")
def add_bookmark(payload: BookmarkIn, user=Depends(get_current_user)):
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute(
            "INSERT INTO bookmarks (title, url, user_id) VALUES (?, ?, ?)",
            (payload.title, payload.url, user["id"]),
        )
        new_id = cur.lastrowid
    return {"id": new_id, "title": payload.title, "url": payload.url}


@app.put("/api/bookmarks/{bookmark_id}")
def update_bookmark(bookmark_id: int, payload: BookmarkIn, user=Depends(get_current_user)):
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute(
            "UPDATE bookmarks SET title = ?, url = ? WHERE id = ? AND user_id = ?",
            (payload.title, payload.url, bookmark_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="书签不存在")
    return {"id": bookmark_id, "title": payload.title, "url": payload.url}


@app.delete("/api/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: int, user=Depends(get_current_user)):
    with sqlite3.connect(DB_FILE) as conn:
        cur = conn.execute(
            "DELETE FROM bookmarks WHERE id = ? AND user_id = ?",
            (bookmark_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="书签不存在")
    return {"ok": True}


@app.get("/docs", include_in_schema=False)
def docs():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title + " - Swagger UI",
        swagger_js_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js",
        swagger_css_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css",
        swagger_favicon_url="",
    )


if (WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def index():
    if (WEB_DIST / "index.html").exists():
        return FileResponse(WEB_DIST / "index.html")
    return {"message": "前端尚未构建，开发时请访问 http://localhost:5173"}
