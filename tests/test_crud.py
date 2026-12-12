from app import db
from app.auth import create_key


def make_cat(client, auth, name="Їжа", kind="expense"):
    r = client.post("/categories", json={"name": name, "kind": kind}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def make_tx(client, auth, cat_id, amount=100, currency="UAH", date="2026-12-01", note=""):
    r = client.post("/transactions", headers=auth, json={
        "category_id": cat_id, "amount": amount, "currency": currency, "date": date, "note": note})
    assert r.status_code == 201, r.text
    return r.json()


# ---------- Категорії ----------

def test_category_crud(client, auth):
    cid = make_cat(client, auth)
    assert client.get(f"/categories/{cid}", headers=auth).json()["name"] == "Їжа"
    r = client.patch(f"/categories/{cid}", json={"name": "Продукти"}, headers=auth)
    assert r.json() == {"id": cid, "name": "Продукти", "kind": "expense"}
    assert len(client.get("/categories", headers=auth).json()) == 1
    assert client.delete(f"/categories/{cid}", headers=auth).status_code == 204
    assert client.get(f"/categories/{cid}", headers=auth).status_code == 404


def test_category_duplicate_409(client, auth):
    make_cat(client, auth)
    r = client.post("/categories", json={"name": "Їжа"}, headers=auth)
    assert r.status_code == 409


def test_category_bad_kind_422(client, auth):
    r = client.post("/categories", json={"name": "X", "kind": "other"}, headers=auth)
    assert r.status_code == 422


def test_category_in_use_cannot_delete(client, auth):
    cid = make_cat(client, auth)
    make_tx(client, auth, cid)
    assert client.delete(f"/categories/{cid}", headers=auth).status_code == 409


def test_keys_isolated(client, auth):
    cid = make_cat(client, auth)
    with db.connect() as conn:
        other = {"X-API-Key": create_key(conn, "other")}
    assert client.get(f"/categories/{cid}", headers=other).status_code == 404
    assert client.get("/categories", headers=other).json() == []


# ---------- Транзакції ----------

def test_transaction_crud(client, auth):
    cid = make_cat(client, auth)
    tx = make_tx(client, auth, cid, amount=250.456, currency="usd", note="обід")
    assert tx["amount"] == 250.46 and tx["currency"] == "USD" and tx["category"] == "Їжа"
    r = client.patch(f"/transactions/{tx['id']}", json={"amount": 300}, headers=auth)
    assert r.json()["amount"] == 300 and r.json()["note"] == "обід"
    assert client.delete(f"/transactions/{tx['id']}", headers=auth).status_code == 204
    assert client.get(f"/transactions/{tx['id']}", headers=auth).status_code == 404


def test_transaction_validation(client, auth):
    cid = make_cat(client, auth)
    bad = [
        {"category_id": cid, "amount": -5, "date": "2026-12-01"},      # від'ємна сума
        {"category_id": cid, "amount": 5, "date": "не дата"},           # погана дата
        {"category_id": cid, "amount": 5, "date": "2026-12-01", "currency": "US"},
        {"category_id": 9999, "amount": 5, "date": "2026-12-01"},       # неіснуюча категорія
    ]
    for body in bad:
        assert client.post("/transactions", json=body, headers=auth).status_code == 422, body


def test_transaction_filters(client, auth):
    food = make_cat(client, auth, "Їжа")
    salary = make_cat(client, auth, "Зарплата", "income")
    make_tx(client, auth, food, date="2026-11-15")
    make_tx(client, auth, food, date="2026-12-05")
    make_tx(client, auth, salary, amount=20000, date="2026-12-01")

    def ids(**params):
        return len(client.get("/transactions", params=params, headers=auth).json())

    assert ids() == 3
    assert ids(date_from="2026-12-01") == 2
    assert ids(date_from="2026-12-01", date_to="2026-12-31", kind="expense") == 1
    assert ids(category_id=salary) == 1
    assert ids(limit=1) == 1
