from app import db


def test_no_key_401(client):
    r = client.get("/me")
    assert r.status_code == 401


def test_wrong_key_401(client):
    r = client.get("/me", headers={"X-API-Key": "etk_wrong"})
    assert r.status_code == 401


def test_valid_key(client, auth):
    r = client.get("/me", headers=auth)
    assert r.status_code == 200
    assert r.json()["name"] == "test"


def test_revoked_key_401(client, auth):
    with db.connect() as conn:
        conn.execute("UPDATE api_keys SET active = 0")
    assert client.get("/me", headers=auth).status_code == 401


def test_key_stored_as_hash(client, auth):
    with db.connect() as conn:
        stored = conn.execute("SELECT key_hash FROM api_keys").fetchone()[0]
    assert stored != auth["X-API-Key"] and len(stored) == 64


def test_service_endpoints_public(client):
    assert client.get("/health").status_code == 200
    assert client.get("/version").status_code == 200
