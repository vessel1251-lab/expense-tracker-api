"""CRUD категорій витрат і доходів."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..auth import require_api_key
from ..db import get_db
from ..schemas import CategoryIn, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["categories"])


def _get_owned(conn, key_id: int, cat_id: int) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, name, kind FROM categories WHERE id = ? AND key_id = ?", (cat_id, key_id)
    ).fetchone()
    if row is None:  # чужа категорія виглядає так само, як неіснуюча
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    return row


@router.get("", response_model=list[CategoryOut], summary="Список категорій")
def list_categories(key=Depends(require_api_key), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT id, name, kind FROM categories WHERE key_id = ? ORDER BY kind, name", (key["id"],)
    )
    return [dict(r) for r in rows]


@router.post("", response_model=CategoryOut, status_code=201, summary="Створити категорію")
def create_category(body: CategoryIn, key=Depends(require_api_key), conn=Depends(get_db)):
    try:
        cur = conn.execute(
            "INSERT INTO categories (key_id, name, kind) VALUES (?, ?, ?)",
            (key["id"], body.name, body.kind),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Category with this name already exists")
    return {"id": cur.lastrowid, "name": body.name, "kind": body.kind}


@router.get("/{cat_id}", response_model=CategoryOut, summary="Одна категорія")
def get_category(cat_id: int, key=Depends(require_api_key), conn=Depends(get_db)):
    return dict(_get_owned(conn, key["id"], cat_id))


@router.patch("/{cat_id}", response_model=CategoryOut, summary="Змінити категорію")
def update_category(cat_id: int, body: CategoryUpdate,
                    key=Depends(require_api_key), conn=Depends(get_db)):
    row = dict(_get_owned(conn, key["id"], cat_id))
    row.update(body.model_dump(exclude_none=True))  # змінюємо лише передані поля
    try:
        conn.execute("UPDATE categories SET name = ?, kind = ? WHERE id = ?",
                     (row["name"], row["kind"], cat_id))
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Category with this name already exists")
    return row


@router.delete("/{cat_id}", status_code=204, summary="Видалити категорію")
def delete_category(cat_id: int, key=Depends(require_api_key), conn=Depends(get_db)):
    _get_owned(conn, key["id"], cat_id)
    used = conn.execute("SELECT COUNT(*) FROM transactions WHERE category_id = ?", (cat_id,)).fetchone()[0]
    if used:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Category is used by {used} transaction(s); delete or move them first")
    conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    conn.commit()
    return Response(status_code=204)
