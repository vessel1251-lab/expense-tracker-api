from app import config


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_version(client):
    body = client.get("/version").json()
    assert body["version"] == config.APP_VERSION
    assert body["git_commit"]  # хеш або "unknown", але не порожньо
