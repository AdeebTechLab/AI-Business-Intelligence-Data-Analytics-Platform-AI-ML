"""Analytics unit tests. Expected values below are computed by hand.

Fixture rows (net = amount - discount - refund, completed-like only):
 1 2026-01-05 completed Widget Tools Alice 100-10-0  =  90 counted
 2 2026-01-20 paid      Gadget Tools Bob    50-0-0  =  50 counted
 3 2026-02-03 delivered Widget Home  Alice 200-0-20 = 180 counted
 4 2026-02-04 cancelled Widget Tools Carol 999       excluded
 5 2026-02-05 pending   Gadget Home  Bob    80       excluded
 6 2026-02-10 shipped   Gadget Tools Carol  30-5-0  =  25 counted
Revenue 90+50+180+25 = 345. Orders 4. Customers Alice/Bob/Carol = 3.
Average order value 345/4 = 86.25. January 140, February 205.
Widget 270, Gadget 75. Tools 165, Home 180. Alice repeats: 1 of 3.
"""
import pytest

from app.core.errors import ApiError
from app.services.analytics_service import compute_summary
from app.services.data_service import detect_roles

ROWS = [
    {"order_id": 1, "order_date": "2026-01-05", "status": "completed",
     "product": "Widget", "category": "Tools", "customer": "Alice",
     "amount": 100, "discount": 10, "refund": 0},
    {"order_id": 2, "order_date": "2026-01-20", "status": "paid",
     "product": "Gadget", "category": "Tools", "customer": "Bob",
     "amount": 50, "discount": 0, "refund": 0},
    {"order_id": 3, "order_date": "2026-02-03", "status": "delivered",
     "product": "Widget", "category": "Home", "customer": "Alice",
     "amount": 200, "discount": 0, "refund": 20},
    {"order_id": 4, "order_date": "2026-02-04", "status": "cancelled",
     "product": "Widget", "category": "Tools", "customer": "Carol",
     "amount": 999, "discount": 0, "refund": 0},
    {"order_id": 5, "order_date": "2026-02-05", "status": "pending",
     "product": "Gadget", "category": "Home", "customer": "Bob",
     "amount": 80, "discount": 0, "refund": 0},
    {"order_id": 6, "order_date": "2026-02-10", "status": "shipped",
     "product": "Gadget", "category": "Tools", "customer": "Carol",
     "amount": 30, "discount": 5, "refund": 0},
]


def test_kpi_math_matches_hand_calculation():
    s = compute_summary(ROWS)
    assert s["total_revenue"] == 345.0
    assert s["total_orders"] == 4
    assert s["total_customers"] == 3
    assert s["average_order_value"] == 86.25
    assert s["monthly_revenue_trend"] == [
        {"month": "2026-01", "revenue": 140.0},
        {"month": "2026-02", "revenue": 205.0}]
    assert s["top_products"][0] == {"name": "Widget", "revenue": 270.0, "orders": 2}
    assert s["top_products"][1] == {"name": "Gadget", "revenue": 75.0, "orders": 2}
    by_cat = {c["name"]: c["revenue"] for c in s["revenue_by_category"]}
    assert by_cat == {"Home": 180.0, "Tools": 165.0}
    assert s["customer_activity"]["repeat_customer_rate"] == round(1 / 3, 4)
    assert s["customer_activity"]["top_customers"][0]["name"] == "Alice"
    ctx = s["calculation_context"]
    assert ctx["rows_total"] == 6 and ctx["rows_counted"] == 4
    assert ctx["statuses_excluded"] == {"cancelled": 1, "pending": 1}
    assert ctx["columns_used"]["revenue"] == "amount"


def test_top_products_shows_six():
    rows = [{"product": f"Product {i}", "category": f"Category {i}",
             "amount": 100 - i, "status": "completed"} for i in range(8)]
    s = compute_summary(rows)
    assert [p["name"] for p in s["top_products"]] == [
        f"Product {i}" for i in range(6)]
    # Categories stay complete in the summary; the dashboard shows top 6.
    assert len(s["revenue_by_category"]) == 8


def test_date_filter():
    s = compute_summary(ROWS, date_from="2026-01-01", date_to="2026-01-31")
    assert s["total_revenue"] == 140.0
    assert s["total_orders"] == 2
    assert s["calculation_context"]["date_range_applied"] == {
        "date_from": "2026-01-01", "date_to": "2026-01-31"}


def test_category_filter_case_insensitive():
    s = compute_summary(ROWS, category="tools")
    assert s["total_revenue"] == 165.0
    assert s["calculation_context"]["rows_total"] == 4
    assert s["calculation_context"]["rows_counted"] == 3


def test_status_filter_is_case_insensitive_and_unknown_excluded():
    rows = [{"status": "PAID", "amount": 10},
            {"status": "Processing", "amount": 70},
            {"status": "refunded", "amount": 5}]
    s = compute_summary(rows)
    assert s["total_revenue"] == 10.0
    assert s["calculation_context"]["statuses_excluded"] == {
        "Processing": 1, "refunded": 1}


def test_no_status_column_counts_every_row_with_note():
    s = compute_summary([{"amount": 10}, {"amount": 15}])
    assert s["total_revenue"] == 25.0
    assert any("No status column" in n
               for n in s["calculation_context"]["notes"])


def test_missing_revenue_column_gives_null_not_invented():
    s = compute_summary([{"product": "Widget", "customer": "Alice"}])
    assert s["total_revenue"] is None
    assert s["average_order_value"] is None
    assert s["total_customers"] == 1
    assert any("No revenue" in n for n in s["calculation_context"]["notes"])


def test_missing_customer_column_gives_null():
    s = compute_summary([{"amount": 10, "status": "paid"}])
    assert s["total_customers"] is None
    assert s["customer_activity"]["repeat_customer_rate"] is None


def test_empty_rows_return_zeros_not_crash():
    s = compute_summary([], roles={"revenue": "amount", "customer": "customer",
                                  "date": "order_date", "product": "product",
                                  "category": "category"})
    assert s["total_revenue"] == 0.0
    assert s["total_orders"] == 0
    assert s["total_customers"] == 0
    assert s["average_order_value"] == 0.0
    assert s["monthly_revenue_trend"] == []
    assert s["top_products"] == []


def test_filter_matching_nothing_returns_zeros():
    s = compute_summary(ROWS, category="Garden")
    assert s["total_revenue"] == 0.0
    assert s["total_orders"] == 0
    assert s["average_order_value"] == 0.0
    assert s["calculation_context"]["rows_total"] == 0


def test_invalid_date_range_rejected():
    with pytest.raises(ApiError):
        compute_summary(ROWS, date_from="2026-02-01", date_to="2026-01-01")
    with pytest.raises(ApiError):
        compute_summary(ROWS, date_from="not-a-date")


def test_role_detection_prefers_specific_columns():
    roles = detect_roles(["order_id", "order_date", "customer_name",
                          "product_name", "category", "quantity",
                          "total_amount", "discount_amount",
                          "refund_amount", "payment_status", "unit_price"])
    assert roles["revenue"] == "total_amount"
    assert roles["discount"] == "discount_amount"
    assert roles["refund"] == "refund_amount"
    assert roles["status"] == "payment_status"
    assert roles["customer"] == "customer_name"
    assert roles["date"] == "order_date"
