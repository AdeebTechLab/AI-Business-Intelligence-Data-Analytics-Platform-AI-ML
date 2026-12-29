"""Phase 7 tests: reports, forecasting baseline, anomaly detection.

Hand-checked forecast fixture: monthly revenue 100, 110, ..., 210
(12 months, +10 each month). A linear trend fits perfectly, so its
backtest error is 0 and the next 3 months are 220, 230, 240.
Naive backtest on last 3 (190, 200, 210 from train ending 180):
errors 10/20/30, MAE 20. Moving average of 160/170/180 = 170:
errors 20/30/40, MAE 30. So linear must win.
"""
import io

import pytest
from openpyxl import load_workbook

from app.agents.rule_parser import parse_question
from app.services.forecast_service import (detect_anomalies,
                                           forecast_from_history)
from tests.conftest import auth, register
from tests.test_data_sources import upload

LINEAR_HISTORY = [{"month": f"2025-{month:02d}",
                   "revenue": 100 + 10 * (month - 1)}
                  for month in range(1, 13)]


def monthly_csv(values, start_year=2025):
    lines = ["order_id,order_date,status,product,category,customer,"
             "amount,discount,refund"]
    for index, value in enumerate(values):
        year = start_year + index // 12
        month = index % 12 + 1
        lines.append(f"{index + 1},{year}-{month:02d}-15,completed,"
                     f"Widget,Tools,Alice,{value},0,0")
    return "\n".join(lines) + "\n"


def setup_source(client, content=None):
    a = register(client).json()["data"]
    source = upload(client, a["access_token"],
                    content=content).json()["data"] \
        if content else upload(client, a["access_token"]).json()["data"]
    return a, source


def ask(client, token, source_id, question):
    return client.post("/api/analytics/query", headers=auth(token),
                       json={"source_id": source_id,
                             "question": question})


# --- forecasting: pure function -------------------------------------------

def test_linear_series_forecast_and_method_selection():
    result = forecast_from_history(LINEAR_HISTORY, months=3)
    assert result["status"] == "ok"
    assert result["method"] == "linear_trend"
    assert [item["value"] for item in result["forecast"]] == \
        [220.0, 230.0, 240.0]
    assert [item["month"] for item in result["forecast"]] == \
        ["2026-01", "2026-02", "2026-03"]
    methods = result["backtest"]["methods"]
    assert methods["linear_trend"]["mae"] == 0.0
    assert methods["naive_last_value"]["mae"] == 20.0
    assert methods["moving_average_3"]["mae"] == 30.0
    assert result["backtest"]["holdout_months"] == 3
    for item in result["forecast"]:
        assert item["lower"] <= item["value"] <= item["upper"]
    assert result["limitations"]


def test_short_history_refuses_without_numbers():
    result = forecast_from_history(LINEAR_HISTORY[:3], months=3)
    assert result["status"] == "insufficient_data"
    assert result["forecast"] == []
    assert result["method"] is None
    assert "at least 4 months" in result["message"]


def test_flat_series_naive_or_average_wins_and_band_present():
    history = [{"month": f"2025-{m:02d}", "revenue": 100}
               for m in range(1, 9)]
    result = forecast_from_history(history, months=2)
    assert result["status"] == "ok"
    assert [item["value"] for item in result["forecast"]] == [100.0, 100.0]
    assert result["uncertainty"]["sigma"] == 0.0


def test_declining_series_never_forecasts_negative():
    history = [{"month": f"2025-{m:02d}", "revenue": 200 - 30 * (m - 1)}
               for m in range(1, 8)]  # 200 ... 20, trend hits below 0
    result = forecast_from_history(history, months=3)
    assert all(item["value"] >= 0 for item in result["forecast"])
    assert all(item["lower"] >= 0 for item in result["forecast"])


def test_forecast_months_out_of_range_rejected():
    from app.core.errors import ApiError
    with pytest.raises(ApiError):
        forecast_from_history(LINEAR_HISTORY, months=7)


# --- anomaly detection: pure function -------------------------------------

def test_planted_monthly_spike_flagged():
    monthly = [{"month": f"2025-{m:02d}", "revenue": 100}
               for m in range(1, 8)] + [{"month": "2025-08",
                                         "revenue": 500}]
    result = detect_anomalies(monthly, [])
    assert result["status"] == "ok"
    assert len(result["anomalies"]) == 1
    flag = result["anomalies"][0]
    assert flag["period"] == "2025-08" and flag["value"] == 500.0
    assert flag["deviation_percent"] == 400.0
    assert flag["expected_range"]["high"] < 500
    assert "500" in flag["explanation"]


def test_flat_series_no_anomalies():
    monthly = [{"month": f"2025-{m:02d}", "revenue": 100}
               for m in range(1, 9)]
    result = detect_anomalies(monthly, [])
    assert result["status"] == "ok" and result["anomalies"] == []


def test_short_history_anomalies_honest_empty():
    result = detect_anomalies(LINEAR_HISTORY[:2], [])
    assert result["status"] == "insufficient_data"
    assert result["anomalies"] == []
    assert "nothing is flagged" in result["message"]


# --- endpoints --------------------------------------------------------------

def test_forecast_endpoint_and_cross_tenant_404(client):
    values = [100 + 10 * i for i in range(12)]
    a, source = setup_source(client, monthly_csv(values))
    r = client.get("/api/analytics/forecast",
                   params={"source_id": source["id"], "months": 3},
                   headers=auth(a["access_token"]))
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "ok" and data["method"] == "linear_trend"
    assert data["forecast"][0]["value"] == 220.0
    assert data["calculation_context"]["rows_counted"] == 12

    b = register(client, email="b@example.com", org="Org B",
                 name="User B").json()["data"]
    for path in ("/api/analytics/forecast", "/api/analytics/anomalies"):
        r = client.get(path, params={"source_id": source["id"]},
                       headers=auth(b["access_token"]))
        assert r.status_code == 404


def test_forecast_endpoint_insufficient_and_bad_months(client):
    a, source = setup_source(client)  # 2 months of counted revenue
    data = client.get("/api/analytics/forecast",
                      params={"source_id": source["id"]},
                      headers=auth(a["access_token"])).json()["data"]
    assert data["status"] == "insufficient_data"
    assert data["forecast"] == []
    r = client.get("/api/analytics/forecast",
                   params={"source_id": source["id"], "months": 9},
                   headers=auth(a["access_token"]))
    assert r.status_code == 422


def test_anomalies_endpoint_spike(client):
    values = [100] * 7 + [500]
    a, source = setup_source(client, monthly_csv(values))
    data = client.get("/api/analytics/anomalies",
                      params={"source_id": source["id"]},
                      headers=auth(a["access_token"])).json()["data"]
    assert data["status"] == "ok"
    assert [item["period"] for item in data["anomalies"]] == ["2025-08"]


# --- reports ----------------------------------------------------------------

def test_report_create_list_get_and_exports(client, db):
    a, source = setup_source(client)
    r = client.post("/api/reports", headers=auth(a["access_token"]),
                    json={"source_id": source["id"],
                          "report_type": "revenue"})
    assert r.status_code == 201, r.text
    report = r.json()["data"]
    assert report["metrics"]["total_revenue"] == 345.0
    assert report["organization_name"] == "Org A"
    assert report["calculation_context"]["rows_counted"] == 4
    titles = [section["title"] for section in report["sections"]]
    assert "Key numbers" in titles and "Insights" in titles

    listed = client.get("/api/reports",
                        headers=auth(a["access_token"])).json()["data"]
    assert [item["id"] for item in listed] == [report["id"]]
    fetched = client.get(f"/api/reports/{report['id']}",
                         headers=auth(a["access_token"])).json()["data"]
    assert fetched["id"] == report["id"] and fetched["sections"]

    pdf = client.get(f"/api/reports/{report['id']}/export",
                     params={"format": "pdf"},
                     headers=auth(a["access_token"]))
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    assert "attachment" in pdf.headers["content-disposition"]
    assert ".pdf" in pdf.headers["content-disposition"]

    excel = client.get(f"/api/reports/{report['id']}/export",
                       params={"format": "excel"},
                       headers=auth(a["access_token"]))
    assert excel.status_code == 200
    workbook = load_workbook(io.BytesIO(excel.content))
    assert {"Summary", "Monthly revenue", "Top products"} <= \
        set(workbook.sheetnames)
    monthly = list(workbook["Monthly revenue"].iter_rows(values_only=True))
    assert monthly[1] == ("2026-01", 140.0)

    csv_export = client.get(f"/api/reports/{report['id']}/export",
                            params={"format": "csv"},
                            headers=auth(a["access_token"]))
    assert csv_export.status_code == 200
    text = csv_export.content.decode()
    assert "monthly_revenue,2026-01,140.0" in text
    assert "top_products,Widget,270.0,2" in text

    bad = client.get(f"/api/reports/{report['id']}/export",
                     params={"format": "docx"},
                     headers=auth(a["access_token"]))
    assert bad.status_code == 422
    assert db.audit_logs.count_documents({"action": "report.create"}) == 1
    assert db.audit_logs.count_documents({"action": "report.export"}) == 3


def test_report_types_and_forecast_report(client):
    values = [100 + 10 * i for i in range(12)]
    a, source = setup_source(client, monthly_csv(values))
    for report_type in ("sales", "customer", "product", "forecast"):
        r = client.post("/api/reports", headers=auth(a["access_token"]),
                        json={"source_id": source["id"],
                              "report_type": report_type})
        assert r.status_code == 201, (report_type, r.text)
        if report_type == "forecast":
            data = r.json()["data"]
            assert data["forecast"]["status"] == "ok"
            assert data["forecast"]["forecast"][0]["value"] == 220.0
    bad = client.post("/api/reports", headers=auth(a["access_token"]),
                      json={"source_id": source["id"],
                            "report_type": "everything"})
    assert bad.status_code == 422


def test_report_cross_tenant_404(client):
    a, source = setup_source(client)
    report = client.post("/api/reports", headers=auth(a["access_token"]),
                         json={"source_id": source["id"],
                               "report_type": "sales"}).json()["data"]
    b = register(client, email="b@example.com", org="Org B",
                 name="User B").json()["data"]
    assert client.get(f"/api/reports/{report['id']}",
                      headers=auth(b["access_token"])).status_code == 404
    assert client.get(f"/api/reports/{report['id']}/export",
                      params={"format": "pdf"},
                      headers=auth(b["access_token"])).status_code == 404
    assert client.get("/api/reports",
                      headers=auth(b["access_token"])).json()["data"] == []
    assert client.post("/api/reports", headers=auth(b["access_token"]),
                       json={"source_id": source["id"],
                             "report_type": "sales"}).status_code == 404


# --- analyst integration ------------------------------------------------------

@pytest.mark.parametrize("question,intent,months,report_type", [
    ("Forecast next 3 months revenue", "forecast", 3, "revenue"),
    ("Predict sales for next month", "forecast", 1, "revenue"),
    ("Forecast revenue for the next six months", "forecast", 6, "revenue"),
    ("Generate a revenue report", "report", 3, "revenue"),
    ("Create a customer report", "report", 3, "customer"),
    ("Generate a forecast report", "report", 3, "forecast"),
])
def test_new_intents_parse(question, intent, months, report_type):
    plan, _ = parse_question(question)
    assert plan.intent == intent
    assert plan.forecast_months == months
    assert plan.report_type == report_type


def test_analyst_forecast_answer_with_band_and_method(client):
    values = [100 + 10 * i for i in range(12)]
    a, source = setup_source(client, monthly_csv(values))
    r = ask(client, a["access_token"], source["id"],
            "Forecast next 3 months revenue")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["intent"] == "forecast"
    assert "220.00" in data["answer"]
    assert "Linear trend" in data["answer"]
    assert "not a guaranteed outcome" in data["answer"]
    assert data["table"]["rows"][0][0] == "2026-01"


def test_analyst_forecast_insufficient_history_honest(client):
    a, source = setup_source(client)
    data = ask(client, a["access_token"], source["id"],
               "Forecast revenue for next month").json()["data"]
    assert data["intent"] == "forecast"
    assert "at least 4 months" in data["answer"]
    assert data["chart"] is None


def test_analyst_report_creates_saved_report(client, db):
    a, source = setup_source(client)
    data = ask(client, a["access_token"], source["id"],
               "Generate a revenue report").json()["data"]
    assert data["intent"] == "report"
    assert data["report_id"]
    assert "345.00" in data["answer"]
    assert db.reports.count_documents({}) == 1
    fetched = client.get(f"/api/reports/{data['report_id']}",
                         headers=auth(a["access_token"]))
    assert fetched.status_code == 200
