"""Optional language-model query understanding.

The model converts a question into a validated QueryPlan for exact
calculation. It never sees the organization's rows and never produces
numbers for the answer. Conversational questions that are not one
calculable intent (advice, follow-ups, general questions about the
file) return clarify here and are answered by the grounded assistant
layer in app.agents.assistant. Any failure (no key, timeout, invalid
output) falls back to the rule-based parser, and the engine actually
used is reported honestly.
"""
import logging

from app.agents.plan import QueryPlan
from app.agents.rule_parser import parse_question

logger = logging.getLogger("app.analyst")

SYSTEM_PROMPT = """You convert a business question into a query plan.
You never answer the question and never invent numbers.

Intents:
- kpi: one number (revenue, orders, customers, average_order_value);
  use for a named month or category too, e.g. Furniture revenue in
  June 2025 (category="Furniture", time_range="month:2025-06")
- ranking: top/bottom products, categories, or customers by revenue,
  or by quantity (metric="quantity", ascending=true for worst/lowest)
- count_distinct: how many distinct products/customers/categories/orders
  exist, or list them (dimension product/category/customer/order).
  Set asks_stock=true when the user asks about stock or "in my store";
  a sales file has no stock quantity and the answer must say so
- not_sold: products that did not sell, or customers who did not buy,
  in a period (dimension product or customer)
- quantity: total quantity/units sold, or quantity by product/category/
  customer (metric="quantity")
- order_extreme: biggest (extreme="max") or smallest (extreme="min")
  single order
- status_count: how many cancelled/refunded/pending/failed/completed
  orders (set status to that word)
- data_overview: what is in this file, summary of the data
- trend: monthly revenue trend (dimension must be "month")
- comparison: compare a metric between time_range and compare_range
- customer_activity: inactive customers (dimension "customer") or repeat
  customers (metric "customers", dimension "customer")
- explain_change: why revenue changed between two periods
- forecast: forecast/predict revenue (dimension "month",
  forecast_months 1-6, default 3)
- report: generate a report (report_type sales, revenue, customer,
  product, or forecast)
- inventory: store/warehouse stock questions. inventory_view:
  overview ("how much product in warehouse"), low_stock,
  out_of_stock, warehouse (set warehouse_name, e.g. Lahore),
  stock_value, product_stock (set item_name)
- demand: market-demand questions. demand_view: overview,
  product_demand (set item_name, e.g. "market demand of Standing
  Desk"), rising ("which product demand is increasing"), falling,
  finishing_soon ("which product will finish soon"), reorder
  ("what should I reorder / purchase next month")
- clarify: ambiguous questions, business-advice questions ("how can
  I increase sales", "which product should I promote"), general
  conversation, and anything you cannot map confidently to one
  calculable intent. A separate assistant layer answers those from a
  facts packet, so clarify is the right choice there, not a guess

Time ranges: all_time, this_month, last_month, this_year, last_30_days,
last_90_days, month:YYYY-MM for a named month with year, or
month_name:MM for a named month without a year.
Users may write simple or imperfect English ("which product not sale
this monthe" means not_sold, dimension product, this_month; "how much
product in my store" means count_distinct, dimension product,
asks_stock=true). Map those confidently instead of clarifying.
limit is 1-20. Set category only when the question names one category.
If unsure, choose clarify instead of guessing."""


def understand(question, settings, history=None):
    """Return (plan, engine, unsupported_reason)."""
    if settings.llm_api_key and settings.llm_model:
        try:
            plan = _llm_plan(question, settings, history=history)
            return plan, "llm", None
        except Exception:
            logger.warning("language-model parsing failed; "
                           "falling back to rule-based parser")
    plan, reason = parse_question(question)
    return plan, "rule_based", reason


def _llm_plan(question, settings, history=None):
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    model = ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url or None,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
        temperature=0,
    )
    structured = model.with_structured_output(QueryPlan)
    # Recent turns help follow-ups ("and last month?") map to a plan.
    # Only the user's own conversation text is sent, never data rows.
    context = ""
    if history:
        lines = [f"{item.get('role')}: {str(item.get('content'))[:500]}"
                 for item in history[-6:]
                 if item.get("role") in ("user", "assistant")
                 and item.get("content")]
        if lines:
            context = ("Recent conversation:\n" + "\n".join(lines)
                       + "\n\nNew question: ")
    plan = structured.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=context + str(question)),
    ])
    if isinstance(plan, dict):
        plan = QueryPlan.model_validate(plan)
    if not isinstance(plan, QueryPlan):
        raise ValueError("Model did not return a query plan")
    return plan
