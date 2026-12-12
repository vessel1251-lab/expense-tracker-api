from app import config


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_version(client):
    body = client.get("/version").json()
    assert body["version"] == config.APP_VERSION
    assert body["git_commit"]  # хеш або "unknown", але не порожньо


def test_endpoint_map(client):
    body = client.get("/endpoints").json()
    public = {e["path"] for e in body["endpoints"] if not e["auth"]}
    assert public == {"/health", "/version", "/endpoints"}
    assert body["protected"] >= 10          # вимога курсової: не менше 10 ендпоінтів
