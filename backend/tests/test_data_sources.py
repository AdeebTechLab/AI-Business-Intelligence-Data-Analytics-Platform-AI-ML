"""Data source integration tests, plus upload -> summary end to end.

Same hand-checked fixture as test_analytics.py: revenue 345, orders 4.
"""
import io

import pandas as pd
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import auth, make_settings, register

CSV = (
    "order_id,order_date,status,product,category,customer,amount,discount,refund\n"
    "1,2026-01-05,completed,Widget,Tools,Alice,100,10,0\n"
    "2,2026-01-20,paid,Gadget,Tools,Bob,50,0,0\n"
    "3,2026-02-03,delivered,Widget,Home,Alice,200,0,20\n"
    "4,2026-02-04,cancelled,Widget,Tools,Carol,999,0,0\n"
    "5,2026-02-05,pending,Gadget,Home,Bob,80,0,0\n"
    "6,2026-02-10,shipped,Gadget,Tools,Carol,30,5,0\n"
)


def upload(client, token, org_id=None, filename="sales.csv", content=CSV):
    if isinstance(content, str):
        content = content.encode()
    return client.post(
        "/api/data-sources/upload", headers=auth(token, org_id),
        files={"file": (filename, content, "application/octet-stream")})


def add_member(client, admin, email, role):
    register(client, email=email, org="Other Org", name="Member User")
    r = client.post("/api/organizations/members",
                    headers=auth(admin["access_token"]),
                    json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    token = client.post("/api/auth/login", json={
        "email": email, "password": "StrongPass9"}).json()["data"]["access_token"]
    return token, admin["user"]["organization"]["id"]


def test_upload_csv_profile_preview_and_summary(client, db):
    a = register(client).json()["data"]
    r = upload(client, a["access_token"])
    assert r.status_code == 201, r.text
    source = r.json()["data"]
    assert source["row_count"] == 6 and source["column_count"] == 9
    assert source["file_type"] == "csv" and source["status"] == "ready"
    assert source["roles"]["revenue"] == "amount"

    detail = client.get(f"/api/data-sources/{source['id']}",
                        headers=auth(a["access_token"])).json()["data"]
    assert len(detail["preview_rows"]) == 6
    assert detail["preview_rows"][0]["order_date"] == "2026-01-05"
    amount_col = next(c for c in detail["profile"]["columns"]
                      if c["name"] == "amount")
    assert amount_col["type"] == "number"
    assert amount_col["numeric"]["max"] == 999.0
    status_col = next(c for c in detail["profile"]["columns"]
                      if c["name"] == "status")
    assert status_col["top_values"][0]["count"] == 1

    summary = client.get("/api/analytics/summary",
                         params={"source_id": source["id"]},
                         headers=auth(a["access_token"]))
    assert summary.status_code == 200, summary.text
    data = summary.json()["data"]
    assert data["total_revenue"] == 345.0
    assert data["total_orders"] == 4
    assert data["calculation_context"]["rows_counted"] == 4
    assert db.audit_logs.find_one({"action": "data_source.upload"}) is not None


def test_upload_xlsx(client):
    a = register(client).json()["data"]
    buffer = io.BytesIO()
    pd.DataFrame([{"order_date": "2026-03-01", "status": "paid",
                   "product": "Widget", "customer": "Alice",
                   "amount": 40}]).to_excel(buffer, index=False)
    r = upload(client, a["access_token"], filename="sales.xlsx",
               content=buffer.getvalue())
    assert r.status_code == 201, r.text
    source_id = r.json()["data"]["id"]
    summary = client.get("/api/analytics/summary",
                         params={"source_id": source_id},
                         headers=auth(a["access_token"])).json()["data"]
    assert summary["total_revenue"] == 40.0


def test_manager_cannot_upload_but_can_view_summary(client):
    a = register(client).json()["data"]
    source_id = upload(client, a["access_token"]).json()["data"]["id"]
    manager_token, org_a = add_member(client, a, "m@example.com", "manager")
    r = upload(client, manager_token, org_id=org_a)
    assert r.status_code == 403
    r = client.get("/api/analytics/summary", params={"source_id": source_id},
                   headers=auth(manager_token, org_a))
    assert r.status_code == 200
    assert r.json()["data"]["total_revenue"] == 345.0


def test_analyst_can_upload_but_cannot_delete(client):
    a = register(client).json()["data"]
    analyst_token, org_a = add_member(client, a, "an@example.com", "analyst")
    r = upload(client, analyst_token, org_id=org_a)
    assert r.status_code == 201, r.text
    source_id = r.json()["data"]["id"]
    r = client.delete(f"/api/data-sources/{source_id}",
                      headers=auth(analyst_token, org_a))
    assert r.status_code == 403


def test_cross_tenant_isolation(client):
    a = register(client).json()["data"]
    b = register(client, email="b@example.com", org="Org B",
                 name="User B").json()["data"]
    source_id = upload(client, a["access_token"]).json()["data"]["id"]
    # B's list is empty; direct access looks like "not found", nothing leaks.
    assert client.get("/api/data-sources",
                      headers=auth(b["access_token"])).json()["data"] == []
    for method, url, kwargs in [
            ("get", f"/api/data-sources/{source_id}", {}),
            ("delete", f"/api/data-sources/{source_id}", {}),
            ("get", "/api/analytics/summary",
             {"params": {"source_id": source_id}})]:
        r = getattr(client, method)(url, headers=auth(b["access_token"]), **kwargs)
        assert r.status_code == 404, (method, url, r.text)
        assert "Widget" not in r.text


def test_delete_removes_rows_and_audits(client, db):
    a = register(client).json()["data"]
    source_id = upload(client, a["access_token"]).json()["data"]["id"]
    assert db.dataset_rows.count_documents({}) == 6
    r = client.delete(f"/api/data-sources/{source_id}",
                      headers=auth(a["access_token"]))
    assert r.status_code == 200
    assert r.json()["data"]["rows_deleted"] == 6
    assert db.dataset_rows.count_documents({}) == 0
    assert db.data_sources.count_documents({}) == 0
    assert db.audit_logs.find_one({"action": "data_source.delete"}) is not None
    r = client.get(f"/api/data-sources/{source_id}",
                   headers=auth(a["access_token"]))
    assert r.status_code == 404


def test_bad_files_rejected_with_clear_errors(client):
    a = register(client).json()["data"]
    cases = [
        ("notes.txt", b"hello", "unsupported_file_type"),
        ("empty.csv", b"", "empty_file"),
        ("header.csv", b"a,b\n", "empty_file"),
        ("fake.xlsx", b"not a real excel file", "invalid_file"),
        ("binary.csv", b"a,b\n\x00\x01,2\n", "invalid_file"),
    ]
    for filename, content, code in cases:
        r = upload(client, a["access_token"], filename=filename, content=content)
        assert r.status_code == 422, (filename, r.text)
        assert r.json()["error"]["code"] == code, filename


def test_file_size_and_row_limits(db):
    app = create_app(db=db, settings=make_settings(max_upload_mb=1,
                                                   max_dataset_rows=3))
    with TestClient(app) as client:
        a = register(client).json()["data"]
        r = upload(client, a["access_token"])  # 6 rows > limit of 3
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "too_many_rows"
        big = "amount\n" + "1\n" * 600_000  # over 1 MB
        r = upload(client, a["access_token"], filename="big.csv", content=big)
        assert r.status_code == 413
        assert r.json()["error"]["code"] == "file_too_large"


def test_profile_counts_missing_and_duplicates(client):
    a = register(client).json()["data"]
    csv = ("product,customer,amount\n"
           "Widget,Alice,10\nWidget,Alice,10\nGadget,,20\n")
    source_id = upload(client, a["access_token"],
                       content=csv).json()["data"]["id"]
    detail = client.get(f"/api/data-sources/{source_id}",
                        headers=auth(a["access_token"])).json()["data"]
    assert detail["profile"]["duplicate_row_count"] == 1
    customer = next(c for c in detail["profile"]["columns"]
                    if c["name"] == "customer")
    assert customer["missing_count"] == 1
    assert customer["missing_percent"] == round(100 / 3, 2)
