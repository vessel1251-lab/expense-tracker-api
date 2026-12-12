from app import config


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_version(client):
    body = client.get("/version").json()
    assert body["version"] == config.APP_VERSION
    assert body["author"] == config.AUTHOR and body["group"] == config.GROUP
    assert body["git_commit"]  # хеш або "unknown", але не порожньо


def test_endpoint_map(client):
    body = client.get("/endpoints").json()
    public = {e["path"] for e in body["endpoints"] if not e["auth"]}
    assert public == {"/health", "/version", "/endpoints"}
    assert body["protected"] >= 10          # вимога курсової: не менше 10 ендпоінтів


def test_cors_preflight(client):
    origin = "https://vasyl-kurliatovych.politechlinux.webuniverseua.com"
    r = client.options("/categories", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "x-api-key"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin
    bad = client.options("/categories", headers={"Origin": "https://evil.example",
                                                 "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers
