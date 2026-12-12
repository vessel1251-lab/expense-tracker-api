"""Точка входу: створення FastAPI-застосунку і службові ендпоінти."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from . import config, db
from .auth import require_api_key
from .routers import categories, currency, reports, transactions
from .version import git_commit


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()  # створюємо таблиці при старті, якщо їх ще немає
    yield


app = FastAPI(
    title="Expense Tracker API",
    description="Облік витрат і доходів з конвертацією валют за офіційним курсом НБУ.",
    version=config.APP_VERSION,
    lifespan=lifespan,
)


# ---------- Службові ендпоінти (публічні, без ключа) ----------

@app.get("/health", tags=["service"], summary="Чи працює сервіс")
def health():
    return {"status": "ok"}


@app.get("/version", tags=["service"], summary="Версія застосунку і git-коміт")
def version():
    return {"version": config.APP_VERSION, "git_commit": git_commit()}


# ---------- Захищені ендпоінти (потрібен X-API-Key) ----------

@app.get("/me", tags=["account"], summary="Інформація про поточний ключ")
def me(key=Depends(require_api_key)):
    return {"key_id": key["id"], "name": key["name"]}


app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(reports.router)
app.include_router(currency.router)
