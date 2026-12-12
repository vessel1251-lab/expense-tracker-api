"""Точка входу: створення FastAPI-застосунку і службові ендпоінти."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import config, db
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
