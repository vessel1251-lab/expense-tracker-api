"""CRUD транзакцій (витрат і доходів) з фільтрами."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from ..auth import require_api_key
from ..db import get_db
from ..schemas import Kind, TransactionIn, TransactionOut, TransactionUpdate

router = APIRouter(prefix="/transactions", tags=["transactions"])

SELECT = """
SELECT t.id, t.category_id, c.name AS category, c.kind, t.amount, t.currency, t.date, t.note
FROM transactions t JOIN categories c ON c.id = t.category_id
"""


def _check_category(conn, key_id: int, cat_id: int) -> None:
    ok = conn.execute("SELECT 1 FROM categories WHERE id = ? AND key_id = ?", (cat_id, key_id)).fetchone()
    if not ok:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "category_id does not exist")


def _get_owned(conn, key_id: int, tx_id: int) -> dict:
    row = conn.execute(SELECT + " WHERE t.id = ? AND t.key_id = ?", (tx_id, key_id)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return dict(row)


@router.get("", response_model=list[TransactionOut], summary="Список транзакцій з фільтрами")
def list_transactions(
    date_from: date | None = None,
    date_to: date | None = None,
    category_id: int | None = None,
    kind: Kind | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    key=Depends(require_api_key), conn=Depends(get_db),
):
    # Умови збираємо списком, значення передаємо параметрами (?) – захист від SQL-ін'єкцій.
    where, args = ["t.key_id = ?"], [key["id"]]
    if date_from:
        where.append("t.date >= ?"); args.append(date_from.isoformat())
    if date_to:
        where.append("t.date <= ?"); args.append(date_to.isoformat())
    if category_id:
        where.append("t.category_id = ?"); args.append(category_id)
    if kind:
        where.append("c.kind = ?"); args.append(kind)
    sql = SELECT + " WHERE " + " AND ".join(where) + " ORDER BY t.date DESC, t.id DESC LIMIT ? OFFSET ?"
    return [dict(r) for r in conn.execute(sql, (*args, limit, offset))]


@router.post("", response_model=TransactionOut, status_code=201, summary="Додати транзакцію")
def create_transaction(body: TransactionIn, key=Depends(require_api_key), conn=Depends(get_db)):
    _check_category(conn, key["id"], body.category_id)
    cur = conn.execute(
        "INSERT INTO transactions (key_id, category_id, amount, currency, date, note) VALUES (?, ?, ?, ?, ?, ?)",
        (key["id"], body.category_id, round(body.amount, 2), body.currency, body.date.isoformat(), body.note),
    )
    conn.commit()
    return _get_owned(conn, key["id"], cur.lastrowid)


@router.get("/{tx_id}", response_model=TransactionOut, summary="Одна транзакція")
def get_transaction(tx_id: int, key=Depends(require_api_key), conn=Depends(get_db)):
    return _get_owned(conn, key["id"], tx_id)


@router.patch("/{tx_id}", response_model=TransactionOut, summary="Змінити транзакцію")
def update_transaction(tx_id: int, body: TransactionUpdate,
                       key=Depends(require_api_key), conn=Depends(get_db)):
    row = _get_owned(conn, key["id"], tx_id)
    changes = body.model_dump(exclude_none=True)
    if "category_id" in changes:
        _check_category(conn, key["id"], changes["category_id"])
    row.update(changes)
    conn.execute(
        "UPDATE transactions SET category_id = ?, amount = ?, currency = ?, date = ?, note = ? WHERE id = ?",
        (row["category_id"], round(row["amount"], 2), row["currency"], str(row["date"]), row["note"], tx_id),
    )
    conn.commit()
    return _get_owned(conn, key["id"], tx_id)


@router.delete("/{tx_id}", status_code=204, summary="Видалити транзакцію")
def delete_transaction(tx_id: int, key=Depends(require_api_key), conn=Depends(get_db)):
    _get_owned(conn, key["id"], tx_id)
    conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    conn.commit()
    return Response(status_code=204)
