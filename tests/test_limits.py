from app import config, db


def test_rate_limit_429(client, auth, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 3)
    remaining = [client.get("/me", headers=auth).headers["X-RateLimit-Remaining"] for _ in range(3)]
    assert remaining == ["2", "1", "0"]
    r = client.get("/me", headers=auth)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    # публічні ендпоінти ліміт не зачіпає
    assert client.get("/health").status_code == 200


def test_request_log_and_usage(client, auth):
    client.get("/categories", headers=auth)
    client.get("/categories/999", headers=auth)   # 404
    client.get("/me")                             # 401, без ключа
    with db.connect() as conn:
        rows = conn.execute("SELECT key_id, path, status FROM request_log ORDER BY id").fetchall()
    assert [(r["path"], r["status"]) for r in rows] == [
        ("/categories", 200), ("/categories/{cat_id}", 404), ("/me", 401)]
    assert rows[-1]["key_id"] is None

    u = client.get("/me/usage", headers=auth).json()
    assert u["total"] == 2
    assert {e["path"]: e["errors"] for e in u["endpoints"]} == {"/categories": 0, "/categories/{cat_id}": 1}


def test_parallel_requests(client, auth):
    """Сторінка шле кілька запитів одночасно: з'єднання з БД не має падати між потоками."""
    from concurrent.futures import ThreadPoolExecutor
    paths = ["/categories", "/transactions", "/budgets?month=2026-12", "/me"] * 5
    with ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(lambda p: client.get(p, headers=auth).status_code, paths))
    assert codes == [200] * len(paths)
