"""Full assistant, PDF upload, inventory, and market-demand tests.

Hand-checked fixtures:
- Inventory: Widget Lahore 4 + Karachi 6 (reorder 10, cost 50),
  Gadget Lahore 0 (reorder 5, cost 20), Sprocket Karachi 30
  (reorder 5, cost 10). Units 40, products 3, stock value
  200+300+0+300 = 800, low stock 2 (both Widget rows), out of
  stock 1. Lahore 4 units / 200 value; Karachi 36 units / 600.
- Demand sales Jan-Jun 2026: Widget qty 10,10,10,20,20,20 (total
  90, avg 15/month, recent 20 vs earlier 10, rising +100%);
  Gadget qty 30,30,30,10,10,10 (total 120, avg 20, recent 10 vs
  earlier 30, falling -66.7%). Next-month estimates (naive last
  value wins the backtest): Widget 20, Gadget 10. Widget stock 10
  covers 10/15 = 0.67 months = 20 days; reorder suggestion
  ceil(20 + 10 buffer - 10 stock) = 20. Gadget stock 0, cover 0
  days, reorder ceil(10 + 5 - 0) = 15.
- Assistant tests mock the model client; no network, no real key.
"""
import io

import pytest
from fastapi.testclient import TestClient

from app.agents.assistant import (build_facts_packet, chat_answer,
                                  unverified_numbers)
from app.agents.plan import QueryPlan, clarify_plan
from app.main import create_app
from app.services.data_service import classify_dataset, detect_roles, \
    parse_upload
from app.services.demand_service import compute_demand
from app.services.inventory_service import compute_inventory
from tests.conftest import auth, make_settings, register
from tests.test_analyst import ask, setup_source
from tests.test_data_sources import upload

INVENTORY_CSV = (
    "product_name,category,warehouse,stock,reorder_level,unit_cost,"
    "supplier\n"
    "Widget,Tools,Lahore Warehouse,4,10,50,Supplier A\n"
    "Widget,Tools,Karachi Warehouse,6,10,50,Supplier A\n"
    "Gadget,Tools,Lahore Warehouse,0,5,20,Supplier B\n"
    "Sprocket,Home,Karachi Warehouse,30,5,10,Supplier B\n"
)

DEMAND_SALES_CSV = (
    "order_id,order_date,status,product,category,customer,amount,"
    "quantity\n"
    + "".join(
        f"{i},2026-{month:02d}-10,completed,{product},Tools,Alice,"
        f"{qty * 10},{qty}\n"
        for i, (month, product, qty) in enumerate(
            [(m, "Widget", q) for m, q in
             enumerate([10, 10, 10, 20, 20, 20], start=1)]
            + [(m, "Gadget", q) for m, q in
               enumerate([30, 30, 30, 10, 10, 10], start=1)],
            start=1))
)


def inventory_rows():
    return [
        {"product_name": "Widget", "category": "Tools",
         "warehouse": "Lahore Warehouse", "stock": 4,
         "reorder_level": 10, "unit_cost": 50},
        {"product_name": "Widget", "category": "Tools",
         "warehouse": "Karachi Warehouse", "stock": 6,
         "reorder_level": 10, "unit_cost": 50},
        {"product_name": "Gadget", "category": "Tools",
         "warehouse": "Lahore Warehouse", "stock": 0,
         "reorder_level": 5, "unit_cost": 20},
        {"product_name": "Sprocket", "category": "Home",
         "warehouse": "Karachi Warehouse", "stock": 30,
         "reorder_level": 5, "unit_cost": 10},
    ]


def demand_sales_rows():
    rows = []
    for product, quantities in (("Widget", [10, 10, 10, 20, 20, 20]),
                                ("Gadget", [30, 30, 30, 10, 10, 10])):
        for month, qty in enumerate(quantities, start=1):
            rows.append({
                "order_date": f"2026-{month:02d}-10",
                "status": "completed", "product": product,
                "quantity": qty, "amount": qty * 10})
    return rows


# --- inventory -------------------------------------------------------

def test_inventory_roles_and_classification():
    roles = detect_roles(["product_name", "quantity_on_hand",
                          "warehouse", "reorder_level", "unit_price",
                          "supplier", "expiry_date"])
    assert roles["stock"] == "quantity_on_hand"
    assert roles["warehouse"] == "warehouse"
    assert roles["reorder_level"] == "reorder_level"
    assert roles["unit_cost"] == "unit_price"
    assert roles["supplier"] == "supplier"
    assert roles["expiry"] == "expiry_date"
    assert classify_dataset(roles) == "inventory"
    mixed = detect_roles(["product", "stock", "amount", "order_date"])
    assert classify_dataset(mixed) == "mixed"
    sales = detect_roles(["product", "amount", "order_date", "status"])
    assert classify_dataset(sales) == "sales"


def test_inventory_math_hand_checked():
    result = compute_inventory(inventory_rows())
    assert result["available"] is True
    assert result["dataset_kind"] == "inventory"
    assert result["total_products"] == 3
    assert result["total_units_in_stock"] == 40
    assert result["stock_value"] == 800.0
    assert result["low_stock_count"] == 2
    assert result["out_of_stock_count"] == 1
    by_warehouse = {w["name"]: w
                    for w in result["stock_by_warehouse"]}
    assert by_warehouse["Lahore Warehouse"]["units"] == 4
    assert by_warehouse["Lahore Warehouse"]["value"] == 200.0
    assert by_warehouse["Karachi Warehouse"]["units"] == 36
    assert by_warehouse["Karachi Warehouse"]["value"] == 600.0


def test_inventory_default_low_stock_and_sales_honesty():
    rows = [{"product": "Widget", "stock": 5},
            {"product": "Gadget", "stock": 6}]
    result = compute_inventory(rows)
    assert result["low_stock_count"] == 1  # default level 5 disclosed
    assert "5 units" in result["low_stock_rule"]
    assert result["stock_value"] is None
    sales_only = compute_inventory(demand_sales_rows())
    assert sales_only["available"] is False
    assert "no stock column" in sales_only["notes"][0]


# --- demand ----------------------------------------------------------

def test_demand_math_hand_checked():
    demand = compute_demand(demand_sales_rows(), None,
                            inventory_rows(), None)
    assert demand["has_sales"] and demand["has_inventory"]
    assert demand["month_count"] == 6
    by_product = {p["product"]: p for p in demand["products"]}
    widget = by_product["Widget"]
    assert widget["total_quantity_sold"] == 90
    assert widget["average_monthly_demand"] == 15.0
    assert widget["recent_3_month_average"] == 20.0
    assert widget["earlier_monthly_average"] == 10.0
    assert widget["demand_trend"] == "rising"
    assert widget["demand_change_percent"] == 100.0
    assert widget["next_month_demand_estimate"] == 20
    assert widget["current_stock"] == 10
    assert widget["stock_cover_months"] == 0.67
    assert widget["stock_cover_days"] == 20
    assert widget["reorder_suggestion"] == 20
    gadget = by_product["Gadget"]
    assert gadget["average_monthly_demand"] == 20.0
    assert gadget["demand_trend"] == "falling"
    assert gadget["demand_change_percent"] == -66.7
    assert gadget["stock_cover_days"] == 0
    assert gadget["reorder_suggestion"] == 15
    assert demand["rising_products"] == ["Widget"]
    assert demand["falling_products"] == ["Gadget"]
    assert [p["product"] for p in demand["finishing_soon"]] == [
        "Gadget", "Widget"]
    assert demand["total_units_in_stock"] == 40


def test_demand_sales_only_and_inventory_only_honesty():
    sales_only = compute_demand(demand_sales_rows(), None, None, None)
    assert sales_only["has_sales"] is True
    assert sales_only["has_inventory"] is False
    assert sales_only["total_units_in_stock"] is None
    assert all(p["current_stock"] is None
               for p in sales_only["products"])
    assert any("stock cover cannot" in note
               for note in sales_only["notes"])
    inventory_only = compute_demand(None, None, inventory_rows(), None)
    assert inventory_only["has_sales"] is False
    assert inventory_only["has_inventory"] is True
    assert inventory_only["total_units_in_stock"] == 40
    assert any("demand cannot be calculated" in note
               for note in inventory_only["notes"])


# --- PDF upload --------------------------------------------------------

def make_pdf(rows, title=None):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    table = Table(rows)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), (0.9, 0.9, 0.9)),
    ]))
    doc.build([table])
    return buffer.getvalue()


SALES_TABLE = [
    ["order_id", "order_date", "status", "product", "amount",
     "quantity"],
    ["1", "2026-01-05", "completed", "Widget", "100", "2"],
    ["2", "2026-01-20", "paid", "Gadget", "50", "1"],
    ["3", "2026-02-03", "delivered", "Widget", "200", "3"],
]


def test_pdf_table_parse_and_upload(client):
    content = make_pdf(SALES_TABLE)
    file_type, df = parse_upload("sales-report.pdf", content)
    assert file_type == "pdf"
    assert list(df.columns) == SALES_TABLE[0]
    assert len(df) == 3
    a = register(client).json()["data"]
    r = upload(client, a["access_token"], filename="sales-report.pdf",
               content=content)
    assert r.status_code == 201, r.text
    source = r.json()["data"]
    assert source["file_type"] == "pdf"
    assert source["dataset_kind"] == "sales"
    assert source["row_count"] == 3
    summary = client.get(
        f"/api/analytics/summary?source_id={source['id']}",
        headers=auth(a["access_token"])).json()["data"]
    assert summary["total_revenue"] == 350.0
    assert summary["total_orders"] == 3


def test_pdf_corrupt_and_no_table_rejected(client):
    a = register(client).json()["data"]
    r = upload(client, a["access_token"], filename="broken.pdf",
               content=b"%PDF-1.4 this is not really a pdf")
    assert r.status_code == 422
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 720, "Dear customer, thank you for your "
                             "business this year.")
    page.drawString(72, 700, "We hope to see you again soon at our "
                             "store.")
    page.save()
    r = upload(client, a["access_token"], filename="letter.pdf",
               content=buffer.getvalue())
    assert r.status_code == 422
    assert "No table found in this PDF" in r.text


# --- inventory / demand endpoints and analyst --------------------------

def setup_store(client):
    a = register(client).json()["data"]
    sales = upload(client, a["access_token"], filename="sales.csv",
                   content=DEMAND_SALES_CSV).json()["data"]
    inventory = upload(client, a["access_token"],
                       filename="warehouse.csv",
                       content=INVENTORY_CSV).json()["data"]
    return a, sales, inventory


def test_inventory_and_demand_endpoints_join_org_sources(client):
    a, sales, inventory = setup_store(client)
    assert inventory["dataset_kind"] == "inventory"
    result = client.get(
        f"/api/analytics/inventory?source_id={inventory['id']}",
        headers=auth(a["access_token"])).json()["data"]
    assert result["total_units_in_stock"] == 40
    assert result["stock_value"] == 800.0
    # Demand asked from the inventory source joins the sales source.
    demand = client.get(
        f"/api/analytics/demand?source_id={inventory['id']}",
        headers=auth(a["access_token"])).json()["data"]
    assert demand["has_sales"] and demand["has_inventory"]
    assert demand["sales_source_name"] == "sales"
    assert demand["inventory_source_name"] == "warehouse"
    widget = next(p for p in demand["products"]
                  if p["product"] == "Widget")
    assert widget["stock_cover_days"] == 20
    # Tenant isolation: another org cannot read either endpoint.
    b = register(client, email="b@example.com", org="Org B",
                 name="User B").json()["data"]
    for path in ("inventory", "demand"):
        r = client.get(
            f"/api/analytics/{path}?source_id={inventory['id']}",
            headers=auth(b["access_token"]))
        assert r.status_code == 404


@pytest.mark.parametrize("question,check", [
    ("how much product in wherehouse", "Total stock: 40"),
    ("Which products are low stock?", "2 item(s) are low"),
    ("stock in Lahore warehouse", "Lahore Warehouse: 4"),
    ("out of stock products", "1 item(s) are out of stock"),
    ("total stock value", "800.00"),
    ("market demand of Widget", "average 15"),
    ("which product demand is increasing", "Widget"),
    ("which product will finish soon", "finish within"),
    ("what should I reorder next month", "reorder suggestion"),
    ("how much product in my store", "Total stock: 40"),
])
def test_analyst_stock_and_demand_questions(client, question, check):
    a, _sales, inventory = setup_store(client)
    r = ask(client, a["access_token"], inventory["id"], question)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert check in data["answer"], data["answer"]
    assert data["engine"] == "rule_based"


def test_analyst_stock_question_on_sales_only_is_honest(client):
    a, source = setup_source(client)
    r = ask(client, a["access_token"], source["id"],
            "how much product in warehouse")
    data = r.json()["data"]
    assert "no stock column" in data["answer"]
    sales = upload(client, a["access_token"], filename="demand.csv",
                   content=DEMAND_SALES_CSV).json()["data"]
    r = ask(client, a["access_token"], sales["id"],
            "market demand of Widget")
    data = r.json()["data"]
    assert "Market demand for Widget" in data["answer"]
    assert "Current stock is not available" in data["answer"]


# --- full assistant (mocked model) -------------------------------------

class FakeChat:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.replies.pop(0)


def assistant_client(db, monkeypatch, fake, plan=None):
    monkeypatch.setattr(
        "app.agents.assistant._chat_client",
        lambda settings: fake)
    monkeypatch.setattr(
        "app.agents.llm_parser._llm_plan",
        lambda question, settings, history=None:
        plan or clarify_plan())
    settings = make_settings(
        llm_api_key="fake-test-key",
        llm_model="llama-3.3-70b-versatile",
        llm_base_url="https://api.groq.com/openai/v1")
    return TestClient(create_app(db=db, settings=settings))


def test_assistant_advice_grounded_in_packet(client, db, monkeypatch):
    a, source = setup_source(client)
    fake = FakeChat([
        "Facts\nTotal revenue is 345.00 from 4 orders.\n\n"
        "Suggestions\nPromote the Widget and watch slow products."])
    with assistant_client(db, monkeypatch, fake) as chat:
        r = ask(chat, a["access_token"], source["id"],
                "How can I increase sales?")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["engine"] == "llm_assistant"
    assert "345.00" in data["answer"]
    system = fake.calls[0][0]["content"]
    assert "ONLY the facts packet" in system
    assert "off-topic" in system
    packet_message = fake.calls[0][1]["content"]
    assert "345" in packet_message
    assert "market_demand" in packet_message


def test_assistant_follow_up_uses_history(client, db, monkeypatch):
    a, source = setup_source(client)
    fake = FakeChat([
        "Facts\nRevenue this month is 205.00.",
        "Facts\nLast month revenue was 140.00, so this month is "
        "higher."])
    plans = [QueryPlan(intent="kpi", metric="revenue",
                       time_range="this_month"), clarify_plan()]
    monkeypatch.setattr(
        "app.agents.assistant._chat_client",
        lambda settings: fake)
    monkeypatch.setattr(
        "app.agents.llm_parser._llm_plan",
        lambda question, settings, history=None: plans.pop(0))
    settings = make_settings(llm_api_key="fake-test-key",
                             llm_model="llama-3.3-70b-versatile")
    with TestClient(create_app(db=db, settings=settings)) as chat:
        first = ask(chat, a["access_token"], source["id"],
                    "How much revenue this month?").json()["data"]
        assert first["engine"] == "llm_assistant"
        assert first["chart"] is not None  # exact result kept
        second = ask(chat, a["access_token"], source["id"],
                     "and last month?",
                     first["conversation_id"]).json()["data"]
    assert "140.00" in second["answer"]
    history_text = " ".join(m["content"]
                            for m in fake.calls[1])
    assert "How much revenue this month?" in history_text
    assert "205.00" in history_text


def test_assistant_off_topic_redirect_instruction(client, db,
                                                  monkeypatch):
    a, source = setup_source(client)
    fake = FakeChat([
        "I can only help with this data source and business "
        "questions about it. Ask me about revenue or products."])
    with assistant_client(db, monkeypatch, fake) as chat:
        r = ask(chat, a["access_token"], source["id"],
                "What is the weather today?")
    data = r.json()["data"]
    assert "only help with this data" in data["answer"]
    assert "politely say you can only help" in \
        fake.calls[0][0]["content"]


def test_numeric_guard_retry_and_strip():
    packet = build_facts_packet(demand_sales_rows())
    assert unverified_numbers("Profit was 999,999 last year",
                              packet) == ["999,999"]
    assert unverified_numbers("Sold 90 units in 2026", packet) == []
    settings = make_settings(llm_api_key="fake-test-key",
                             llm_model="test-model")
    fake = FakeChat(["Profit was 999,999.",
                     "Total quantity sold was 210 units."])
    answer, guard = chat_answer("profit?", settings, packet,
                                client=fake)
    assert guard["retried"] is True
    assert "999" not in answer
    fake = FakeChat(["Profit was 999,999. Demand is rising.",
                     "Profit was 888,888. Demand is rising."])
    answer, guard = chat_answer("profit?", settings, packet,
                                client=fake)
    assert guard["stripped"] is True
    assert "888" not in answer and "999" not in answer
    assert "Demand is rising" in answer


def test_no_llm_advice_fallback_is_honest(client):
    a, source = setup_source(client)
    r = ask(client, a["access_token"], source["id"],
            "How can I increase sales?")
    data = r.json()["data"]
    assert data["engine"] == "rule_based"
    assert data["intent"] == "clarify"
    assert "Add an LLM key" in data["answer"]
    assert "full assistant conversation" in data["answer"]


def test_assistant_history_tenant_isolation(client, db, monkeypatch):
    a, source = setup_source(client)
    fake = FakeChat(["Facts\nRevenue is 345.00."])
    with assistant_client(db, monkeypatch, fake) as chat:
        first = ask(chat, a["access_token"], source["id"],
                    "How is revenue?").json()["data"]
        b = register(chat, email="b@example.com", org="Org B",
                     name="User B").json()["data"]
        b_source = upload(chat, b["access_token"]).json()["data"]
        r = ask(chat, b["access_token"], b_source["id"],
                "and last month?", first["conversation_id"])
        assert r.status_code == 404
