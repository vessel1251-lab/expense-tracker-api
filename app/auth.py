"""Автентифікація за ключем API у заголовку X-API-Key."""
import hashlib
import secrets
import sqlite3

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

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
    key: str | None = Security(api_key_header),
    conn: sqlite3.Connection = Depends(get_db),
) -> sqlite3.Row:
    """Залежність для захищених ендпоінтів: повертає запис ключа або кидає 401."""
    if not key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header")
    row = conn.execute(
        "SELECT id, name FROM api_keys WHERE key_hash = ? AND active = 1", (hash_key(key),)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    return row
