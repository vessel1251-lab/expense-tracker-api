import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.auth import create_key


@pytest.fixture
def client(tmp_path, monkeypatch):
    # кожен тест працює з власною порожньою базою
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    """Заголовки з дійсним ключем API для захищених ендпоінтів."""
    with db.connect() as conn:
        key = create_key(conn, "test")
    return {"X-API-Key": key}
