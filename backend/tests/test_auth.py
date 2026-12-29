import pytest
from app.core.config import DEV_SECRET, Settings
from app.security.passwords import hash_password, verify_password
from tests.conftest import auth, register

def test_register_login_me(client):
    r = register(client)
    assert r.status_code == 201, r.text
    data = r.json()["data"]
    assert data["user"]["role"] == "org_admin"
    assert data["user"]["organization"]["name"] == "Org A"
    token = data["access_token"]
    me = client.get("/api/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "a@example.com"
    login = client.post("/api/auth/login", json={
        "email": "a@example.com", "password": "StrongPass9"})
    assert login.status_code == 200
    assert login.json()["data"]["access_token"]

def test_wrong_password_and_unknown_email(client):
    register(client)
    for email in ("a@example.com", "nobody@example.com"):
        r = client.post("/api/auth/login", json={"email": email, "password": "WrongPass9"})
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "invalid_credentials"

def test_duplicate_email_rejected(client):
    assert register(client).status_code == 201
    r = register(client, org="Other Org")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"

@pytest.mark.parametrize("password", ["short1A", "alllowercase9", "ALLUPPER9", "NoDigitsHere"])
def test_weak_password_rejected(client, password):
    r = register(client, password=password)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"

def test_logout_kills_token(client):
    token = register(client).json()["data"]["access_token"]
    assert client.get("/api/auth/me", headers=auth(token)).status_code == 200
    assert client.post("/api/auth/logout", headers=auth(token)).status_code == 200
    r = client.get("/api/auth/me", headers=auth(token))
    assert r.status_code == 401
    # A fresh login still works and issues a working token.
    login = client.post("/api/auth/login", json={
        "email": "a@example.com", "password": "StrongPass9"})
    new_token = login.json()["data"]["access_token"]
    assert client.get("/api/auth/me", headers=auth(new_token)).status_code == 200

def test_patch_profile_name(client):
    token = register(client).json()["data"]["access_token"]
    r = client.patch("/api/auth/me", headers=auth(token), json={"name": "New Name"})
    assert r.status_code == 200
    assert r.json()["data"]["name"] == "New Name"

def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=auth("not-a-token")).status_code == 401

def test_password_hashing_round_trip():
    h = hash_password("StrongPass9", rounds=4)
    assert h != "StrongPass9"
    assert verify_password("StrongPass9", h)
    assert not verify_password("WrongPass9", h)

def test_production_refuses_default_secret():
    with pytest.raises(RuntimeError):
        Settings(app_env="production", jwt_secret=DEV_SECRET).validate()
    with pytest.raises(RuntimeError):
        Settings(app_env="production", jwt_secret="short").validate()

def test_audit_entries_written(client, db):
    register(client)
    client.post("/api/auth/login", json={"email": "a@example.com", "password": "StrongPass9"})
    actions = [d["action"] for d in db.audit_logs.find()]
    assert "auth.register" in actions
    assert "organization.create" in actions
    assert "auth.login" in actions
