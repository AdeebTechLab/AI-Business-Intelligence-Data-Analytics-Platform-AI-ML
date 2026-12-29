"""AI analyst tests.

Same hand-checked fixture as test_analytics.py. Latest date in data is
2026-02-10, so "this month" = February 2026 (revenue 205, 2 orders) and
"last month" = January 2026 (revenue 140, 2 orders). All-time revenue
345, orders 4, average order value 86.25. Widget 270, Gadget 75.
Inactive for 10 days before 2026-02-10: Bob only (last counted order
2026-01-20). No language-model key is configured in tests, so the engine
must honestly report "rule_based".
"""
import pytest
from pydantic import ValidationError

from app.agents.execution import execute_plan
from app.agents.plan import QueryPlan
from app.agents.rule_parser import parse_question
from tests.conftest import auth, register
from tests.test_analytics import ROWS
from tests.test_data_sources import upload

SPEC_QUESTIONS = [
    ("How much revenue did we generate this month?", "kpi"),
    ("Which products performed best?", "ranking"),
    ("Compare sales between two months.", "clarify"),
    ("Which customers are inactive?", "customer_activity"),
    ("Why did revenue decrease?", "explain_change"),
    ("Show monthly sales trends.", "trend"),
    ("Generate a revenue report.", "report"),
    ("Show my top five products by revenue last month.", "ranking"),
]


@pytest.mark.parametrize("question,intent", SPEC_QUESTIONS)
def test_spec_questions_parse_to_expected_intent(question, intent):
    plan, _ = parse_question(question)
    assert plan.intent == intent


def test_top_five_products_plan_fields():
    plan, _ = parse_question(
        "Show my top five products by revenue last month.")
    assert plan.dimension == "product"
    assert plan.metric == "revenue"
    assert plan.time_range == "last_month"
    assert plan.limit == 5


def test_plan_validation_rejects_bad_values():
    with pytest.raises(ValidationError):
        QueryPlan(intent="kpi", metric="profit")
    with pytest.raises(ValidationError):
        QueryPlan(intent="ranking", dimension="product", limit=100)
    with pytest.raises(ValidationError):
        QueryPlan(intent="ranking", dimension="none")
    with pytest.raises(ValidationError):
        QueryPlan(intent="comparison", time_range="this_month")
    with pytest.raises(ValidationError):
        QueryPlan(intent="kpi", time_range="next_week")


def test_kpi_execution_matches_hand_calculation():
    plan, _ = parse_question("How much revenue did we generate this month?")
    result = execute_plan(plan, ROWS)
    assert "205.00" in result["facts"][0]
    assert result["chart"]["data"] == [
        {"label": "February 2026", "value": 205.0}]
    assert result["calculation_context"]["rows_counted"] == 2
    assert result["calculation_context"]["statuses_excluded"] == {
        "cancelled": 1, "pending": 1}


def test_comparison_math():
    plan, _ = parse_question(
        "Compare sales between January 2026 and February 2026.")
    result = execute_plan(plan, ROWS)
    assert "+65.00" in result["facts"][0]
    assert "+46.4%" in result["facts"][0]
    assert result["table"]["rows"][-1] == ["Change", 65.0]


def test_explain_change_deltas_and_hypotheses_labelled():
    plan, _ = parse_question("Why did revenue decrease?")
    result = execute_plan(plan, ROWS)
    joined = " ".join(result["facts"] + result["patterns"])
    assert "Average order value: 70.00" in joined
    assert "102.50" in joined
    assert result["hypotheses"]
    assert "not confirmed" in result["hypotheses"][0]


def test_inactive_customers():
    plan, _ = parse_question("Which customers are inactive for 10 days?")
    result = execute_plan(plan, ROWS)
    assert result["facts"][0].startswith("1 customer(s)")
    assert result["table"]["rows"][0][0] == "Bob"
    assert result["table"]["rows"][0][1] == "2026-01-20"


def test_missing_columns_honest_answer():
    rows = [{"product": "Widget", "quantity": 3}]
    plan, _ = parse_question("How much revenue did we generate?")
    result = execute_plan(plan, rows)
    assert "not available" in result["facts"][0]
    assert result["chart"] is None


def setup_source(client):
    a = register(client).json()["data"]
    source = upload(client, a["access_token"]).json()["data"]
    return a, source


def ask(client, token, source_id, question, conversation_id=None):
    body = {"source_id": source_id, "question": question}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return client.post("/api/analytics/query", headers=auth(token),
                       json=body)


def test_query_endpoint_answer_engine_and_history(client, db):
    a, source = setup_source(client)
    r = ask(client, a["access_token"], source["id"],
            "How much revenue did we generate this month?")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["intent"] == "kpi"
    assert data["engine"] == "rule_based"
    assert "205.00" in data["answer"]
    assert "Verified findings" in data["answer"]
    assert data["calculation_context"]["rows_counted"] == 2
    assert data["conversation_id"] and data["message_id"]

    r2 = ask(client, a["access_token"], source["id"],
             "Show monthly sales trends.", data["conversation_id"])
    assert r2.status_code == 200, r2.text
    assert r2.json()["data"]["conversation_id"] == data["conversation_id"]
    assert r2.json()["data"]["chart"]["type"] == "line"

    conversations = client.get(
        "/api/conversations", headers=auth(a["access_token"])
    ).json()["data"]
    assert len(conversations) == 1
    messages = client.get(
        f"/api/conversations/{data['conversation_id']}/messages",
        headers=auth(a["access_token"])).json()["data"]["messages"]
    assert [m["role"] for m in messages] == [
        "user", "assistant", "user", "assistant"]
    assert messages[1]["engine"] == "rule_based"
    assert db.agent_execution_logs.count_documents({}) == 2
    log = db.agent_execution_logs.find_one({})
    assert log["intent"] == "kpi" and log["engine"] == "rule_based"
    assert log["latency_ms"] >= 0
    assert db.audit_logs.count_documents(
        {"action": "analytics.query"}) == 2


def test_ambiguous_and_unsupported_clarify_without_numbers(client):
    a, source = setup_source(client)
    for question in ("How is business?",):
        r = ask(client, a["access_token"], source["id"], question)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["intent"] == "clarify"
        assert data["chart"] is None
        assert "345" not in data["answer"]


def test_cross_tenant_query_and_conversation_404(client):
    a, source = setup_source(client)
    data = ask(client, a["access_token"], source["id"],
               "How many orders did we get?").json()["data"]
    b = register(client, email="b@example.com", org="Org B",
                 name="User B").json()["data"]
    r = ask(client, b["access_token"], source["id"],
            "How much revenue did we generate?")
    assert r.status_code == 404
    r = client.get(f"/api/conversations/{data['conversation_id']}/messages",
                   headers=auth(b["access_token"]))
    assert r.status_code == 404
    assert client.get("/api/conversations",
                      headers=auth(b["access_token"])).json()["data"] == []


def test_question_length_and_rate_limit(client, db):
    a, source = setup_source(client)
    r = ask(client, a["access_token"], source["id"], "x" * 501)
    assert r.status_code == 422
    from app.core.config import Settings
    from app.main import create_app
    from fastapi.testclient import TestClient
    from tests.conftest import make_settings
    settings = make_settings(analyst_rate_limit_per_minute=2)
    with TestClient(create_app(db=db, settings=settings)) as limited:
        token = a["access_token"]
        for _ in range(2):
            assert ask(limited, token, source["id"],
                       "How many orders did we get?").status_code == 200
        assert ask(limited, token, source["id"],
                   "How many orders did we get?").status_code == 429
    assert isinstance(Settings(), Settings)


# --- Wider question coverage (user asked "which product not sale this
# monthe" and "how much product in my store"; both must answer, not
# clarify). Hand-checked fixture: counted rows 1,2,3,6; net revenue
# 90+50+180+25 = 345. Widget 295 qty 6, Gadget 50 qty 1, Sprocket only
# on a cancelled row (0 counted). Total quantity sold 2+1+3+1 = 7.
# February 2026 counted: Widget only; Bob did not buy. Biggest counted
# order 180 (Alice, Widget), smallest 25 (Carol, Widget). Cancelled:
# 1 order, amount 999. Pending: 1 order, amount 80. Refunded: 0.
WIDE_ROWS = [
    {"order_id": 1, "order_date": "2026-01-05", "status": "completed",
     "product": "Widget", "category": "Tools", "customer": "Alice",
     "amount": 100, "discount": 10, "refund": 0, "quantity": 2},
    {"order_id": 2, "order_date": "2026-01-20", "status": "paid",
     "product": "Gadget", "category": "Tools", "customer": "Bob",
     "amount": 50, "discount": 0, "refund": 0, "quantity": 1},
    {"order_id": 3, "order_date": "2026-02-03", "status": "delivered",
     "product": "Widget", "category": "Home", "customer": "Alice",
     "amount": 200, "discount": 0, "refund": 20, "quantity": 3},
    {"order_id": 4, "order_date": "2026-02-04", "status": "cancelled",
     "product": "Sprocket", "category": "Tools", "customer": "Carol",
     "amount": 999, "discount": 0, "refund": 0, "quantity": 9},
    {"order_id": 5, "order_date": "2026-02-05", "status": "pending",
     "product": "Gadget", "category": "Home", "customer": "Bob",
     "amount": 80, "discount": 0, "refund": 0, "quantity": 9},
    {"order_id": 6, "order_date": "2026-02-10", "status": "shipped",
     "product": "Widget", "category": "Tools", "customer": "Carol",
     "amount": 30, "discount": 5, "refund": 0, "quantity": 1},
]


def wide(question):
    plan, reason = parse_question(question)
    assert reason is None
    return plan, execute_plan(plan, WIDE_ROWS)


def test_user_wording_not_sold_this_month():
    plan, result = wide("which product not sale this monthe")
    assert plan.intent == "not_sold" and plan.dimension == "product"
    assert plan.time_range == "this_month"
    assert "2 of 3" in result["facts"][0]
    assert "February 2026" in result["facts"][0]
    assert [row[0] for row in result["table"]["rows"]] == [
        "Gadget", "Sprocket"]
    assert result["table"]["rows"][0][1] == "2026-01-20"
    assert result["table"]["rows"][1][1] == "Never"


def test_user_wording_how_much_product_in_store():
    plan, result = wide("how much product in my store")
    assert plan.intent == "count_distinct" and plan.dimension == "product"
    assert plan.asks_stock is True
    joined = " ".join(result["facts"])
    assert "does not contain stock" in joined
    assert "3 distinct product(s) in this file" in joined
    assert result["table"]["rows"][0] == ["Widget", 295.0, 6, 3]
    assert result["table"]["rows"][-1] == ["Sprocket", 0.0, 0, 0]


@pytest.mark.parametrize("question,dimension,count", [
    ("How many products are there?", "product", 3),
    ("How many customers?", "customer", 3),
    ("How many categories?", "category", 2),
    ("List all products", "product", 3),
])
def test_count_distinct_and_list(question, dimension, count):
    plan, result = wide(question)
    assert plan.intent == "count_distinct"
    assert plan.dimension == dimension
    assert f"{count} distinct" in " ".join(result["facts"])
    assert len(result["table"]["rows"]) == count


def test_customers_who_did_not_buy_this_month():
    plan, result = wide("Which customers did not buy this month?")
    assert plan.intent == "not_sold" and plan.dimension == "customer"
    assert [row[0] for row in result["table"]["rows"]] == ["Bob"]


def test_bottom_ranking_by_revenue_and_quantity():
    plan, result = wide("Which are the worst selling products?")
    assert plan.intent == "ranking" and plan.ascending is True
    assert result["table"]["rows"][0][0] == "Sprocket"
    assert result["table"]["rows"][1][0] == "Gadget"
    plan, result = wide("Worst products by quantity")
    assert plan.intent == "ranking" and plan.metric == "quantity"
    assert result["table"]["rows"][0] == ["Sprocket", 0.0, 0, 0]
    plan, result = wide("Least selling product")
    assert plan.ascending is True
    assert "Sprocket" in result["facts"][0]


def test_quantity_questions():
    plan, result = wide("Total quantity sold")
    assert plan.intent == "quantity"
    assert "7 unit(s)" in result["facts"][0]
    plan, result = wide("Quantity by product")
    assert plan.intent == "quantity" and plan.dimension == "product"
    assert result["table"]["rows"][0] == ["Widget", 6, 295.0, 3]
    plan, result = wide("Best product by quantity")
    assert plan.intent == "ranking" and plan.metric == "quantity"
    assert "Widget" in result["facts"][0] and "6 unit(s)" in \
        result["facts"][0]
    plan, result = wide("Most sold product")
    assert plan.metric == "quantity"
    assert "Widget" in result["facts"][0]


def test_order_extremes_and_average():
    plan, result = wide("Biggest order")
    assert plan.intent == "order_extreme" and plan.extreme == "max"
    assert "180.00" in result["facts"][0]
    assert "Alice" in result["facts"][0]
    plan, result = wide("Smallest order")
    assert plan.extreme == "min"
    assert "25.00" in result["facts"][0]
    assert "Carol" in result["facts"][0]
    plan, result = wide("Average order value")
    assert plan.intent == "kpi"
    assert "86.25" in result["facts"][0]


@pytest.mark.parametrize("question,status,count,amount", [
    ("How many cancelled orders?", "cancelled", 1, "999.00"),
    ("Cancelled amount", "cancelled", 1, "999.00"),
    ("How many pending orders?", "pending", 1, "80.00"),
    ("How many refunded orders?", "refunded", 0, None),
])
def test_status_questions(question, status, count, amount):
    plan, result = wide(question)
    assert plan.intent == "status_count" and plan.status == status
    assert f"{count} {status}" in result["facts"][0]
    if amount:
        assert amount in result["facts"][0]


def test_data_overview():
    plan, result = wide("What is in this file?")
    assert plan.intent == "data_overview"
    joined = " ".join(result["facts"])
    assert "6 row(s) and 10 column(s)" in joined
    assert "2026-01-05 to 2026-02-10" in joined
    assert "3 product(s), 3 customer(s), and 2 category(ies)" in joined
    assert "345.00" in joined
    plan, _result = wide("Summary of my data")
    assert plan.intent == "data_overview"


def test_category_and_named_month_kpi():
    plan, result = wide("Tools revenue in January 2026")
    assert plan.intent == "kpi" and plan.category == "Tools"
    assert plan.time_range == "month:2026-01"
    assert "140.00" in result["facts"][0]
    plan, result = wide("How many orders in February?")
    assert plan.intent == "kpi" and plan.metric == "orders"
    assert plan.time_range == "month_name:02"
    assert "February 2026: 2" in result["facts"][0]
    plan, result = wide("Furniture revenue in June 2025")
    assert plan.category == "Furniture"
    assert "No rows" in result["facts"][0]
    assert "Furniture" in result["facts"][0]


def test_revenue_by_dimension():
    plan, result = wide("Revenue by category")
    assert plan.intent == "ranking" and plan.dimension == "category"
    assert result["table"]["rows"][0][0] == "Home"
    assert result["table"]["rows"][0][1] == 180.0
    plan, result = wide("Revenue by customer")
    assert plan.dimension == "customer"
    assert result["table"]["rows"][0][0] == "Alice"
    assert result["table"]["rows"][0][1] == 270.0


def test_new_plan_validation():
    with pytest.raises(ValidationError):
        QueryPlan(intent="count_distinct", dimension="month")
    with pytest.raises(ValidationError):
        QueryPlan(intent="not_sold", dimension="category")
    with pytest.raises(ValidationError):
        QueryPlan(intent="status_count")
    with pytest.raises(ValidationError):
        QueryPlan(intent="kpi", time_range="month_name:13")
