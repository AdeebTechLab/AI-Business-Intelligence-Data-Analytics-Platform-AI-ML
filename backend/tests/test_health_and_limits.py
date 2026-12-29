import mongomock
from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError
from app.main import create_app
from tests.conftest import make_settings

def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["data"] == {"status": "ok", "database": "ok", "phase": 9}

class BrokenDb:
    def command(self, *a, **k):
        raise PyMongoError("down")
    def __getattr__(self, name):
        raise PyMongoError("down")

def test_health_degraded_when_database_down():
    app = create_app(db=BrokenDb(), settings=make_settings())
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/health")
    assert r.status_code == 503
    assert r.json()["data"]["status"] == "degraded"
    assert r.json()["data"]["database"] == "unavailable"

def test_auth_rate_limit():
    db = mongomock.MongoClient()["test_db"]
    app = create_app(db=db, settings=make_settings(auth_rate_limit_per_minute=3))
    with TestClient(app) as c:
        codes = [c.post("/api/auth/login", json={
            "email": "x@example.com", "password": "WrongPass9"}).status_code
            for _ in range(4)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429
