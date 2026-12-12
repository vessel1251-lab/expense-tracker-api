"""Бюджети на місяць і звіти. Усі суми рахуються з урахуванням валюти:
кожна транзакція переводиться за курсом НБУ на дату цієї транзакції."""
import calendar
import re
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from ..auth import require_api_key
from ..db import get_db
from ..rates import convert, get_rates
from ..schemas import BudgetIn, BudgetOut
from .currency import currency_code

router = APIRouter(tags=["budgets & reports"])

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def month_bounds(month: str) -> tuple[str, str]:
    """'2026-12' -> ('2026-12-01', '2026-12-31')."""
    if not MONTH_RE.match(month):
        raise HTTPException(422, "month must be YYYY-MM")
    y, m = map(int, month.split("-"))
    return f"{month}-01", f"{month}-{calendar.monthrange(y, m)[1]:02d}"


def converted_rows(conn, key_id: int, date_from: str, date_to: str, currency: str) -> list[dict]:
    """Транзакції за період, кожна з полем `value` – сума у валюті звіту."""
    rows = conn.execute(
        """SELECT t.amount, t.currency, t.date, c.id AS category_id, c.name AS category, c.kind
           FROM transactions t JOIN categories c ON c.id = t.category_id
           WHERE t.key_id = ? AND t.date BETWEEN ? AND ?""",
        (key_id, date_from, date_to),
    ).fetchall()
    rates_by_day: dict[str, dict] = {}
    out = []
    for r in rows:
        r = dict(r)
        if r["currency"] == currency:  # та сама валюта – курс не потрібен
            r["value"] = r["amount"]
        else:
            if r["date"] not in rates_by_day:  # курси на кожну дату беремо один раз
                rates_by_day[r["date"]] = get_rates(conn, date.fromisoformat(r["date"]))[0]
            r["value"] = convert(rates_by_day[r["date"]], r["amount"], r["currency"], currency)
        out.append(r)
    return out


def _summary(rows: list[dict]) -> list[dict]:
    totals: dict[int, dict] = {}
    for r in rows:
        t = totals.setdefault(r["category_id"], {"category_id": r["category_id"], "category": r["category"],
                                                 "kind": r["kind"], "total": 0.0, "count": 0})
        t["total"] += r["value"]
        t["count"] += 1
    result = sorted(totals.values(), key=lambda t: -t["total"])
    for t in result:
        t["total"] = round(t["total"], 2)
    return result


# ---------- Бюджети ----------

@router.get("/budgets", response_model=list[BudgetOut], summary="Бюджети за місяць і скільки вже витрачено")
def list_budgets(month: str = Query(default_factory=lambda: date.today().strftime("%Y-%m"), examples=["2026-12"]),
                 key=Depends(require_api_key), conn=Depends(get_db)):
    start, end = month_bounds(month)
    spent = defaultdict(float)
    for r in converted_rows(conn, key["id"], start, end, "UAH"):
        if r["kind"] == "expense":
            spent[r["category_id"]] += r["value"]
    rows = conn.execute(
        """SELECT b.id, b.category_id, c.name AS category, b.month, b.amount
           FROM budgets b JOIN categories c ON c.id = b.category_id
           WHERE b.key_id = ? AND b.month = ? ORDER BY c.name""", (key["id"], month))
    out = []
    for b in rows:
        s = round(spent[b["category_id"]], 2)
        out.append({**dict(b), "spent": s, "remaining": round(b["amount"] - s, 2), "exceeded": s > b["amount"]})
    return out


@router.put("/budgets", response_model=BudgetOut, summary="Встановити бюджет (створює або оновлює)")
def set_budget(body: BudgetIn, key=Depends(require_api_key), conn=Depends(get_db)):
    cat = conn.execute("SELECT kind FROM categories WHERE id = ? AND key_id = ?",
                       (body.category_id, key["id"])).fetchone()
    if cat is None:
        raise HTTPException(422, "category_id does not exist")
    if cat["kind"] != "expense":
        raise HTTPException(422, "Budgets can be set only for expense categories")
    # UPSERT: якщо бюджет на цю категорію і місяць уже є – оновлюємо суму.
    conn.execute(
        """INSERT INTO budgets (key_id, category_id, month, amount) VALUES (?, ?, ?, ?)
           ON CONFLICT (key_id, category_id, month) DO UPDATE SET amount = excluded.amount""",
        (key["id"], body.category_id, body.month, body.amount))
    conn.commit()
    return next(b for b in list_budgets(body.month, key, conn) if b["category_id"] == body.category_id)


@router.delete("/budgets/{budget_id}", status_code=204, summary="Видалити бюджет")
def delete_budget(budget_id: int, key=Depends(require_api_key), conn=Depends(get_db)):
    cur = conn.execute("DELETE FROM budgets WHERE id = ? AND key_id = ?", (budget_id, key["id"]))
    conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Budget not found")
    return Response(status_code=204)


# ---------- Звіти ----------

@router.get("/reports/monthly", summary="Підсумок за місяць: доходи, витрати, баланс")
def monthly_report(month: str = Query(default_factory=lambda: date.today().strftime("%Y-%m"), examples=["2026-12"]),
                   currency: str = "UAH", key=Depends(require_api_key), conn=Depends(get_db)):
    currency = currency_code(currency)
    start, end = month_bounds(month)
    rows = converted_rows(conn, key["id"], start, end, currency)
    income = sum(r["value"] for r in rows if r["kind"] == "income")
    expense = sum(r["value"] for r in rows if r["kind"] == "expense")
    return {
        "month": month, "currency": currency,
        "income": round(income, 2), "expense": round(expense, 2), "balance": round(income - expense, 2),
        "transactions": len(rows),
        "by_category": _summary(rows),
    }


@router.get("/reports/categories", summary="Суми за категоріями за довільний період")
def categories_report(date_from: date, date_to: date, currency: str = "UAH",
                      kind: str = Query("expense", pattern="^(expense|income)$"),
                      key=Depends(require_api_key), conn=Depends(get_db)):
    if date_from > date_to:
        raise HTTPException(422, "date_from must be <= date_to")
    currency = currency_code(currency)
    rows = [r for r in converted_rows(conn, key["id"], date_from.isoformat(), date_to.isoformat(), currency)
            if r["kind"] == kind]
    items = _summary(rows)
    total = round(sum(i["total"] for i in items), 2)
    for i in items:
        i["share"] = round(i["total"] / total * 100, 1) if total else 0.0  # частка у відсотках
    return {"date_from": date_from, "date_to": date_to, "currency": currency, "kind": kind,
            "total": total, "items": items}
