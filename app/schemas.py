"""Pydantic-моделі: що API приймає (In/Update) і що повертає (Out).
FastAPI сам перевіряє вхідні дані за цими моделями і повертає 422 при помилці."""
from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Kind = Literal["expense", "income"]
Currency = str  # ISO 4217, наприклад UAH, USD, EUR


def _upper_currency(v: str) -> str:
    v = v.strip().upper()
    if len(v) != 3 or not v.isalpha():
        raise ValueError("currency must be a 3-letter ISO code, e.g. UAH")
    return v


# ---------- Категорії ----------

class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    kind: Kind = "expense"


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    kind: Kind | None = None


class CategoryOut(BaseModel):
    id: int
    name: str
    kind: Kind


# ---------- Транзакції ----------

class TransactionIn(BaseModel):
    category_id: int
    amount: float = Field(gt=0)
    currency: Currency = "UAH"
    date: Date
    note: str = Field(default="", max_length=200)

    _cur = field_validator("currency")(_upper_currency)


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    amount: float | None = Field(default=None, gt=0)
    currency: Currency | None = None
    date: Date | None = None
    note: str | None = Field(default=None, max_length=200)

    @field_validator("currency")
    @classmethod
    def _cur(cls, v):
        return None if v is None else _upper_currency(v)


class TransactionOut(BaseModel):
    id: int
    category_id: int
    category: str
    kind: Kind
    amount: float
    currency: str
    date: Date
    note: str


# ---------- Бюджети ----------

Month = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", examples=["2026-12"])


class BudgetIn(BaseModel):
    category_id: int
    month: str = Month
    amount: float = Field(gt=0, description="Ліміт витрат у гривнях")


class BudgetOut(BaseModel):
    id: int
    category_id: int
    category: str
    month: str
    amount: float
    spent: float        # уже витрачено за місяць, UAH (за курсом НБУ на дату кожної витрати)
    remaining: float
    exceeded: bool
