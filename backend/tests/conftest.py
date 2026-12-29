import mongomock
import pytest
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.database.mongo import create_indexes
from app.main import create_app

def make_settings(**over):
    base = dict(app_env="test", jwt_secret="test-secret-at-least-32-characters-long",
                bcrypt_rounds=4, auth_rate_limit_per_minute=100)
    base.update(over)
    return Settings(**base)

@pytest.fixture()
def db():
    client = mongomock.MongoClient()
    database = client["test_db"]
    create_indexes(database)
    return database

@pytest.fixture()
def client(db):
    app = create_app(db=db, settings=make_settings())
    with TestClient(app) as c:
        yield c

def register(client, email="a@example.com", org="Org A", name="User A",
             password="StrongPass9"):
    return client.post("/api/auth/register", json={
        "name": name, "email": email, "password": password,
        "organization_name": org})

def auth(token, org_id=None):
    h = {"Authorization": f"Bearer {token}"}
    if org_id:
        h["X-Organization-Id"] = org_id
    return h
