"""Робота з базою SQLite: підключення і створення таблиць."""
import sqlite3
from typing import Iterator

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Ключі API. Зберігаємо лише SHA-256-хеш: навіть якщо базу вкрадуть,
-- самих ключів там немає.
CREATE TABLE IF NOT EXISTS api_keys (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    key_hash   TEXT NOT NULL UNIQUE,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Категорії належать конкретному ключу: кожен ключ бачить лише свої дані.
CREATE TABLE IF NOT EXISTS categories (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id INTEGER NOT NULL REFERENCES api_keys(id),
    name   TEXT NOT NULL,
    kind   TEXT NOT NULL CHECK (kind IN ('expense', 'income')),
    UNIQUE (key_id, name)
);

CREATE TABLE IF NOT EXISTS transactions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id      INTEGER NOT NULL REFERENCES api_keys(id),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    amount      REAL NOT NULL CHECK (amount > 0),
    currency    TEXT NOT NULL,
    date        TEXT NOT NULL,          -- YYYY-MM-DD
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_tx_key_date ON transactions (key_id, date);

-- Кеш офіційних курсів НБУ: скільки гривень коштує 1 одиниця валюти на дату.
-- Минулі курси не змінюються, тож один раз отриманий курс більше не запитуємо.
CREATE TABLE IF NOT EXISTS rates (
    date TEXT NOT NULL,
    cc   TEXT NOT NULL,
    rate REAL NOT NULL,
    PRIMARY KEY (date, cc)
);

-- Місячний бюджет (ліміт витрат у гривнях) на категорію.
CREATE TABLE IF NOT EXISTS budgets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id      INTEGER NOT NULL REFERENCES api_keys(id),
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    month       TEXT NOT NULL,          -- YYYY-MM
    amount      REAL NOT NULL CHECK (amount > 0),
    UNIQUE (key_id, category_id, month)
);

-- Журнал усіх запитів (і для статистики, і для rate limit).
-- ts – unix-час у секундах, key_id = NULL для запитів без дійсного ключа.
CREATE TABLE IF NOT EXISTS request_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    key_id      INTEGER,
    method      TEXT NOT NULL,
    path        TEXT NOT NULL,
    status      INTEGER NOT NULL,
    duration_ms REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_log_key_ts ON request_log (key_id, ts);
"""


def connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI може створити з'єднання (залежність get_db) в одному
    # потоці пулу, а виконати обробник в іншому. Кожен запит має власне з'єднання і
    # користується ним послідовно, тож це безпечно. timeout – чекати, якщо базу пише інший запит.
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row          # рядки можна читати як словники
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite за замовчуванням не перевіряє FK
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def get_db() -> Iterator[sqlite3.Connection]:
    """Залежність FastAPI: окреме підключення на кожен запит, закривається після відповіді."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
