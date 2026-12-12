"""Автентифікація за ключем API у заголовку X-API-Key і обмеження частоти запитів."""
import hashlib
import secrets
import sqlite3
import time

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from . import config
from .db import get_db

# auto_error=False: відсутній заголовок обробляємо самі, щоб повернути 401, а не 403.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(conn: sqlite3.Connection, name: str) -> str:
    """Генерує новий ключ, зберігає його хеш і повертає сам ключ (показується один раз)."""
    key = "etk_" + secrets.token_urlsafe(32)
    conn.execute("INSERT INTO api_keys (name, key_hash) VALUES (?, ?)", (name, hash_key(key)))
    conn.commit()
    return key


def require_api_key(
    request: Request,
    key: str | None = Security(api_key_header),
    conn: sqlite3.Connection = Depends(get_db),
) -> sqlite3.Row:
    """Залежність для захищених ендпоінтів.
    1) немає ключа або він невірний/вимкнений -> 401;
    2) за останні 60 секунд ключ уже зробив RATE_LIMIT_PER_MINUTE запитів -> 429."""
    if not key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header")
    row = conn.execute(
        "SELECT id, name FROM api_keys WHERE key_hash = ? AND active = 1", (hash_key(key),)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")

    # middleware запише key_id у журнал після відповіді
    request.state.key_id = row["id"]

    # Ковзне вікно: рахуємо запити цього ключа в журналі за останню хвилину.
    limit = config.RATE_LIMIT_PER_MINUTE
    now = time.time()
    used, oldest = conn.execute(
        "SELECT COUNT(*), MIN(ts) FROM request_log WHERE key_id = ? AND ts > ?", (row["id"], now - 60)
    ).fetchone()
    if used >= limit:
        retry = max(1, int(oldest + 60 - now) + 1)  # коли звільниться найстаріший слот
        request.state.rate_remaining = 0
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, f"Rate limit exceeded: {limit} requests per minute",
            headers={"Retry-After": str(retry)},
        )
    request.state.rate_remaining = limit - used - 1
    return row
