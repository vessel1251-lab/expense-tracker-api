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
