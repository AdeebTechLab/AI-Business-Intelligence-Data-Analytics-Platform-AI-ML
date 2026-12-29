"""The validated query plan: the only thing query understanding produces.

Both engines (rule-based parser, optional language model) must return a
QueryPlan. Invalid plans never reach execution; they become a clarification
question instead of a guessed answer.
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

Intent = Literal["kpi", "ranking", "trend", "comparison",
                 "customer_activity", "explain_change", "forecast",
                 "report", "count_distinct", "not_sold", "quantity",
                 "order_extreme", "status_count", "data_overview",
                 "inventory", "demand", "clarify", "reject"]
ReportType = Literal["sales", "revenue", "customer", "product", "forecast"]
Metric = Literal["revenue", "orders", "customers", "average_order_value",
                 "quantity"]
Dimension = Literal["product", "category", "customer", "month", "order",
                    "none"]
StatusName = Literal["cancelled", "refunded", "pending", "failed",
                     "completed", "paid", "delivered", "shipped"]
Extreme = Literal["max", "min"]
InventoryView = Literal["overview", "low_stock", "out_of_stock",
                        "warehouse", "stock_value", "product_stock"]
DemandView = Literal["overview", "product_demand", "rising",
                     "falling", "finishing_soon", "reorder"]

TIME_RANGE_PATTERN = re.compile(
    r"^(all_time|this_month|last_month|this_year|last_30_days|"
    r"last_90_days|month:\d{4}-(0[1-9]|1[0-2])|"
    r"month_name:(0[1-9]|1[0-2]))$")


class QueryPlan(BaseModel):
    """Structured understanding of one business question."""

    intent: Intent
    metric: Metric = "revenue"
    dimension: Dimension = "none"
    time_range: str = "all_time"
    compare_range: Optional[str] = None
    limit: int = Field(default=5, ge=1, le=20)
    category: Optional[str] = None
    ascending: bool = False
    inactive_days: int = Field(default=90, ge=1, le=3650)
    forecast_months: int = Field(default=3, ge=1, le=6)
    report_type: ReportType = "revenue"
    # Order status asked about, for status_count questions.
    status: Optional[StatusName] = None
    # Biggest ("max") or smallest ("min") single order.
    extreme: Extreme = "max"
    # The user asked about stock in the store. A sales file records what
    # was sold, not stock on hand, so the answer must say so honestly.
    asks_stock: bool = False
    # Store/warehouse inventory question shape.
    inventory_view: InventoryView = "overview"
    # Market-demand question shape.
    demand_view: DemandView = "overview"
    # Named warehouse/store ("stock in Lahore warehouse") or product
    # ("market demand of Standing Desk"), matched case-insensitively.
    warehouse_name: Optional[str] = None
    item_name: Optional[str] = None

    @field_validator("time_range", "compare_range")
    @classmethod
    def _check_range(cls, value):
        if value is None:
            return value
        value = str(value).strip().lower()
        if not TIME_RANGE_PATTERN.match(value):
            raise ValueError(f"Unsupported time range: {value}")
        return value

    @field_validator("category", "warehouse_name", "item_name")
    @classmethod
    def _clean_category(cls, value):
        if value is None:
            return None
        value = " ".join(str(value).split()).strip(" .?!")
        return value or None

    @model_validator(mode="after")
    def _check_combination(self):
        if self.intent == "ranking" and self.dimension not in (
                "product", "category", "customer"):
            raise ValueError("Ranking needs a product, category, or "
                             "customer dimension.")
        if self.intent == "trend" and self.dimension != "month":
            raise ValueError("Trend needs the month dimension.")
        if self.intent == "comparison":
            if not self.compare_range:
                raise ValueError("Comparison needs a second period.")
            if self.compare_range == self.time_range:
                raise ValueError("Comparison periods must be different.")
        if self.intent == "customer_activity" and self.dimension != "customer":
            raise ValueError("Customer activity needs the customer dimension.")
        if self.intent == "count_distinct" and self.dimension not in (
                "product", "category", "customer", "order"):
            raise ValueError("Counting distinct values needs a product, "
                             "category, customer, or order dimension.")
        if self.intent == "not_sold" and self.dimension not in (
                "product", "customer"):
            raise ValueError("Not-sold questions need a product or "
                             "customer dimension.")
        if self.intent == "quantity" and self.dimension not in (
                "product", "category", "customer", "none"):
            raise ValueError("Quantity questions need a product, "
                             "category, customer, or no dimension.")
        if self.intent == "status_count" and not self.status:
            raise ValueError("Status questions need a status name.")
        return self


def clarify_plan():
    return QueryPlan(intent="clarify")
