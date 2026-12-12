"""Офіційні курси валют НБУ з кешуванням у базі.

Логіка отримання курсу на дату:
  1. є в кеші (таблиця rates) → беремо звідти, у НБУ не ходимо;
  2. немає → запит до API НБУ, результат зберігаємо в кеш;
  3. НБУ недоступний або курсу ще немає (майбутня дата) → останній збережений
     курс на більш ранню дату (source = "fallback");
  4. і в кеші нічого → 503 Service Unavailable.
"""
import logging
import sqlite3
from datetime import date

import httpx
from fastapi import HTTPException, status

from . import config

log = logging.getLogger(__name__)


def fetch_nbu(day: date) -> dict[str, float]:
    """Запит до API НБУ. Повертає {"USD": 45.25, ...} або порожній словник."""
    r = httpx.get(config.NBU_URL, params={"date": day.strftime("%Y%m%d"), "json": ""}, timeout=10)
    r.raise_for_status()
    return {item["cc"]: float(item["rate"]) for item in r.json()}


def _from_cache(conn: sqlite3.Connection, day: str) -> dict[str, float]:
    rows = conn.execute("SELECT cc, rate FROM rates WHERE date = ?", (day,))
    return {r["cc"]: r["rate"] for r in rows}


def get_rates(conn: sqlite3.Connection, day: date) -> tuple[dict[str, float], str, str]:
    """Повертає (курси, фактична дата курсу, джерело: cache | nbu | fallback)."""
    iso = day.isoformat()
    cached = _from_cache(conn, iso)
    if cached:
        return {**cached, "UAH": 1.0}, iso, "cache"

    try:
        fresh = fetch_nbu(day)
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("NBU request failed for %s: %s", iso, e)
        fresh = {}

    if fresh:
        conn.executemany("INSERT OR REPLACE INTO rates (date, cc, rate) VALUES (?, ?, ?)",
                         [(iso, cc, rate) for cc, rate in fresh.items()])
        conn.commit()
        return {**fresh, "UAH": 1.0}, iso, "nbu"

    # Запасний варіант: найсвіжіший курс, що вже є в кеші, не пізніше потрібної дати.
    row = conn.execute("SELECT MAX(date) FROM rates WHERE date <= ?", (iso,)).fetchone()
    if row[0]:
        return {**_from_cache(conn, row[0]), "UAH": 1.0}, row[0], "fallback"

    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                        "Exchange rates are unavailable: NBU API did not respond and cache is empty")


def to_uah(rates: dict[str, float], amount: float, currency: str) -> float:
    if currency not in rates:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown currency: {currency}")
    return amount * rates[currency]


def convert(rates: dict[str, float], amount: float, src: str, dst: str) -> float:
    """Крос-курс через гривню: USD→EUR = USD→UAH→EUR."""
    return to_uah(rates, amount, src) / to_uah(rates, 1, dst)
