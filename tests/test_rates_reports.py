import httpx
import pytest

from app import rates as rates_mod
from tests.test_crud import make_cat, make_tx

FAKE = {"USD": 40.0, "EUR": 50.0}


@pytest.fixture
def nbu(monkeypatch):
    """Підміняємо запит до НБУ: тести не залежать від інтернету. Рахуємо виклики."""
    calls = []

    def fake(day):
        calls.append(day.isoformat())
        if day.year > 2030:   # майбутня дата – НБУ повертає порожній список
            return {}
        return dict(FAKE)

    monkeypatch.setattr(rates_mod, "fetch_nbu", fake)
    return calls


def test_rates_and_cache(client, auth, nbu):
    r = client.get("/rates", params={"date": "2026-12-01", "currencies": "usd,eur"}, headers=auth).json()
    assert r == {"base": "UAH", "date": "2026-12-01", "source": "nbu", "rates": {"EUR": 50.0, "USD": 40.0}}
    r2 = client.get("/rates", params={"date": "2026-12-01"}, headers=auth).json()
    assert r2["source"] == "cache" and len(nbu) == 1      # другий раз у НБУ не ходили


def test_fallback_and_503(client, auth, nbu, monkeypatch):
    client.get("/rates", params={"date": "2026-12-01"}, headers=auth)
    r = client.get("/rates", params={"date": "2031-01-01"}, headers=auth).json()
    assert r["source"] == "fallback" and r["date"] == "2026-12-01"

    def down(day):
        raise httpx.ConnectError("no network")
    monkeypatch.setattr(rates_mod, "fetch_nbu", down)
    assert client.get("/rates", params={"date": "2020-01-01"}, headers=auth).status_code == 503


def test_convert(client, auth, nbu):
    r = client.get("/convert", params={"amount": 100, "from": "USD", "to": "EUR", "date": "2026-12-01"},
                   headers=auth).json()
    assert r["result"] == 80.0 and r["rate"] == 0.8
    r = client.get("/convert", params={"amount": 10, "from": "usd"}, headers=auth).json()
    assert r["to"] == "UAH" and r["result"] == 400.0
    assert client.get("/convert", params={"amount": 1, "from": "XXX"}, headers=auth).status_code == 422
    assert client.get("/convert", params={"amount": 1, "from": "US"}, headers=auth).status_code == 422


def test_monthly_report_converts_currency(client, auth, nbu):
    food = make_cat(client, auth, "Їжа")
    salary = make_cat(client, auth, "Зарплата", "income")
    make_tx(client, auth, food, amount=400, date="2026-12-02")
    make_tx(client, auth, food, amount=10, currency="USD", date="2026-12-03")   # = 400 UAH
    make_tx(client, auth, salary, amount=1000, currency="EUR", date="2026-12-01")  # = 50000 UAH
    make_tx(client, auth, food, amount=999, date="2026-11-30")  # інший місяць

    r = client.get("/reports/monthly", params={"month": "2026-12"}, headers=auth).json()
    assert (r["income"], r["expense"], r["balance"], r["transactions"]) == (50000, 800, 49200, 3)
    r = client.get("/reports/monthly", params={"month": "2026-12", "currency": "USD"}, headers=auth).json()
    assert r["expense"] == 20.0
    assert client.get("/reports/monthly", params={"month": "2026-13"}, headers=auth).status_code == 422


def test_categories_report(client, auth, nbu):
    food, taxi = make_cat(client, auth, "Їжа"), make_cat(client, auth, "Таксі")
    make_tx(client, auth, food, amount=300, date="2026-12-02")
    make_tx(client, auth, taxi, amount=100, date="2026-12-02")
    r = client.get("/reports/categories", headers=auth,
                   params={"date_from": "2026-12-01", "date_to": "2026-12-31"}).json()
    assert r["total"] == 400
    assert [(i["category"], i["share"]) for i in r["items"]] == [("Їжа", 75.0), ("Таксі", 25.0)]


def test_budgets(client, auth, nbu):
    food = make_cat(client, auth, "Їжа")
    salary = make_cat(client, auth, "Зарплата", "income")
    make_tx(client, auth, food, amount=30, currency="USD", date="2026-12-05")   # 1200 UAH

    b = client.put("/budgets", json={"category_id": food, "month": "2026-12", "amount": 1000}, headers=auth).json()
    assert (b["spent"], b["remaining"], b["exceeded"]) == (1200, -200, True)
    b = client.put("/budgets", json={"category_id": food, "month": "2026-12", "amount": 2000}, headers=auth).json()
    assert b["exceeded"] is False                      # повторний PUT оновив, а не продублював
    assert len(client.get("/budgets", params={"month": "2026-12"}, headers=auth).json()) == 1

    bad = client.put("/budgets", json={"category_id": salary, "month": "2026-12", "amount": 5}, headers=auth)
    assert bad.status_code == 422
    assert client.put("/budgets", json={"category_id": food, "month": "26-12", "amount": 5},
                      headers=auth).status_code == 422
    assert client.delete(f"/budgets/{b['id']}", headers=auth).status_code == 204
    assert client.delete(f"/budgets/{b['id']}", headers=auth).status_code == 404
