"""Точка входу: створення FastAPI-застосунку, журнал запитів і службові ендпоінти."""
import logging
import sqlite3
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from . import config, db
from .auth import require_api_key
from .routers import categories, currency, reports, transactions
from .version import git_commit

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()  # створюємо таблиці при старті, якщо їх ще немає
    yield


app = FastAPI(
    title="Expense Tracker API",
    description="Облік витрат і доходів з конвертацією валют за офіційним курсом НБУ.\n\n"
                "Усі ендпоінти, крім /health і /version, потребують заголовка `X-API-Key`.",
    version=config.APP_VERSION,
    lifespan=lifespan,
)

# CORS: браузер спершу шле preflight-запит OPTIONS (без ключа), щоб дізнатися, чи можна
# надіслати заголовок X-API-Key з іншого домену. Відповідає на нього цей middleware.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["X-API-Key", "Content-Type"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Записує кожен запит у request_log і додає заголовки X-RateLimit-*."""
    start = time.time()
    response = await call_next(request)
    # шаблон маршруту (/transactions/{tx_id}) зручніший для статистики, ніж конкретний URL
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    key_id = getattr(request.state, "key_id", None)
    try:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO request_log (ts, key_id, method, path, status, duration_ms) VALUES (?, ?, ?, ?, ?, ?)",
                (start, key_id, request.method, path, response.status_code, round((time.time() - start) * 1000, 1)),
            )
    except sqlite3.Error as e:  # збій журналу не повинен ламати відповідь клієнту
        log.error("request_log write failed: %s", e)
    if key_id is not None:
        response.headers["X-RateLimit-Limit"] = str(config.RATE_LIMIT_PER_MINUTE)
        response.headers["X-RateLimit-Remaining"] = str(getattr(request.state, "rate_remaining", 0))
    return response


# ---------- Службові ендпоінти (публічні, без ключа) ----------

@app.get("/health", tags=["service"], summary="Чи працює сервіс")
def health():
    return {"status": "ok"}


@app.get("/version", tags=["service"], summary="Версія застосунку, git-коміт, автор і група")
def version():
    return {"version": config.APP_VERSION, "git_commit": git_commit(),
            "author": config.AUTHOR, "group": config.GROUP}


@app.get("/endpoints", tags=["service"], summary="Карта ендпоінтів")
def endpoints():
    """Збирається автоматично зі списку маршрутів застосунку, тож завжди актуальна."""
    out = []
    for r in app.routes:
        if not hasattr(r, "methods") or r.path.startswith(("/docs", "/redoc", "/openapi")):
            continue
        # ендпоінт захищений, якщо серед його залежностей є require_api_key
        deps = {d.call for d in getattr(r, "dependant").dependencies}
        for m in sorted(r.methods - {"HEAD"}):
            out.append({"method": m, "path": r.path, "summary": r.summary, "auth": require_api_key in deps})
    return {"count": len(out), "protected": sum(e["auth"] for e in out), "endpoints": out}


# ---------- Захищені ендпоінти (потрібен X-API-Key) ----------

@app.get("/me", tags=["account"], summary="Інформація про поточний ключ")
def me(key=Depends(require_api_key)):
    return {"key_id": key["id"], "name": key["name"], "rate_limit_per_minute": config.RATE_LIMIT_PER_MINUTE}


@app.get("/me/usage", tags=["account"], summary="Статистика запитів цього ключа за 24 години")
def usage(key=Depends(require_api_key), conn=Depends(db.get_db)):
    since = time.time() - 24 * 3600
    rows = conn.execute(
        """SELECT method, path, COUNT(*) AS count, ROUND(AVG(duration_ms), 1) AS avg_ms,
                  SUM(status >= 400) AS errors
           FROM request_log WHERE key_id = ? AND ts > ?
           GROUP BY method, path ORDER BY count DESC""", (key["id"], since)).fetchall()
    return {"period_hours": 24, "total": sum(r["count"] for r in rows), "endpoints": [dict(r) for r in rows]}


app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(reports.router)
app.include_router(currency.router)
