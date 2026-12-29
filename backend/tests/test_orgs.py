from tests.conftest import auth, register

def test_create_and_current_organization(client):
    token = register(client).json()["data"]["access_token"]
    r = client.post("/api/organizations", headers=auth(token), json={"name": "Second Org"})
    assert r.status_code == 201
    current = client.get("/api/organizations/current", headers=auth(token))
    assert current.status_code == 200
    assert current.json()["data"]["name"] == "Org A"
    assert current.json()["data"]["your_role"] == "org_admin"
    # Selecting the second org works because the user is a member of it.
    second_id = r.json()["data"]["id"]
    sel = client.get("/api/organizations/current", headers=auth(token, second_id))
    assert sel.json()["data"]["name"] == "Second Org"

def test_admin_can_add_member_manager_cannot(client):
    a = register(client).json()["data"]
    register(client, email="b@example.com", org="Org B", name="User B")
    register(client, email="c@example.com", org="Org C", name="User C")
    org_a = a["user"]["organization"]["id"]
    # Admin adds B as manager.
    r = client.post("/api/organizations/members", headers=auth(a["access_token"]),
                    json={"email": "b@example.com", "role": "manager"})
    assert r.status_code == 201, r.text
    # B logs in and, acting inside Org A, tries to add C: forbidden.
    b_token = client.post("/api/auth/login", json={
        "email": "b@example.com", "password": "StrongPass9"}).json()["data"]["access_token"]
    r = client.post("/api/organizations/members", headers=auth(b_token, org_a),
                    json={"email": "c@example.com", "role": "analyst"})
    assert r.status_code == 403
    # Admin adding an unknown email gets a clear 404; duplicate gets 409.
    r = client.post("/api/organizations/members", headers=auth(a["access_token"]),
                    json={"email": "ghost@example.com", "role": "analyst"})
    assert r.status_code == 404
    r = client.post("/api/organizations/members", headers=auth(a["access_token"]),
                    json={"email": "b@example.com", "role": "analyst"})
    assert r.status_code == 409

def test_cross_tenant_isolation(client):
    a = register(client).json()["data"]
    b = register(client, email="b@example.com", org="Org B", name="User B").json()["data"]
    org_a = a["user"]["organization"]["id"]
    # B asks for Org A members by header: rejected, nothing leaked.
    r = client.get("/api/organizations/members", headers=auth(b["access_token"], org_a))
    assert r.status_code == 403
    assert "a@example.com" not in r.text
    # B's own member list contains only B.
    r = client.get("/api/organizations/members", headers=auth(b["access_token"]))
    emails = [m["email"] for m in r.json()["data"]]
    assert emails == ["b@example.com"]
    # B cannot read Org A as current organization either.
    r = client.get("/api/organizations/current", headers=auth(b["access_token"], org_a))
    assert r.status_code == 403
