"""Market demand and stock-cover analysis.

Joins sales history (units sold per product per month) with current
inventory (stock on hand per product, across warehouses) when both
are available in the organization, or from one mixed file. With only
sales, demand is answered and stock is honestly unavailable; with
only inventory, stock is answered and demand is honestly unavailable
because there is no sales history. Demand is never invented.

Definitions, disclosed in every result:
- Average monthly demand = counted units sold / number of calendar
  months from the first to the last counted sale (gap months count
  as zero-demand months).
- Recent demand = average monthly units in the last 3 months of the
  data; earlier demand = average over the months before that. Trend
  is rising/falling when the change is beyond +/-10%, else stable.
- Next-month demand forecast reuses the revenue forecasting baseline
  (backtested naive / moving-average / linear trend) on the quantity
  series when at least 4 months exist; otherwise the recent average
  is shown and labelled as an average, not a forecast. Either way it
  is an estimate, never a guarantee.
- Stock cover = current stock / average monthly demand, in months
  and approximate days (30 days per month).
- Reorder suggestion = max(0, ceil(next-month demand estimate +
  reorder-level buffer - current stock)). A suggestion to consider,
  not a purchase order.
"""
import math

import pandas as pd

from app.core.errors import ApiError
from app.repositories.repositories import DataSources, DatasetRows
from app.services.analytics_service import COMPLETED_STATUSES
from app.services.data_service import classify_dataset, detect_roles
from app.services.forecast_service import forecast_from_history
from app.services.inventory_service import compute_inventory

MAX_PRODUCTS = 50
DAYS_PER_MONTH = 30


def _norm_name(value):
    return " ".join(str(value).strip().lower().split())


def _roles(rows, roles):
    columns = list(pd.DataFrame(rows).columns) if rows else []
    if roles is None:
        return detect_roles(columns)
    if columns:
        return {role: (col if col in columns else None)
                for role, col in roles.items()}
    return roles


def _sales_by_product(rows, roles):
    """{norm_name: {name, monthly: {YYYY-MM: qty}, total_qty}} plus
    the ordered list of calendar months covered, or ({}, [])."""
    if not rows or not roles.get("product") \
            or not roles.get("quantity") or not roles.get("date"):
        return {}, []
    df = pd.DataFrame(rows)
    if roles.get("status"):
        counted = df[roles["status"]].astype(str).str.strip() \
            .str.lower().isin(COMPLETED_STATUSES)
        df = df[counted]
    if df.empty:
        return {}, []
    dates = pd.to_datetime(df[roles["date"]], errors="coerce",
                           format="mixed")
    qty = pd.to_numeric(df[roles["quantity"]], errors="coerce") \
        .fillna(0.0)
    work = pd.DataFrame({
        "product": df[roles["product"]].astype(str).str.strip(),
        "month": dates.dt.strftime("%Y-%m"),
        "qty": qty.values,
    }).dropna(subset=["month"])
    work = work[work["product"].str.lower() != "nan"]
    if work.empty:
        return {}, []
    periods = pd.period_range(work["month"].min(), work["month"].max(),
                              freq="M")
    months = [str(period) for period in periods]
    products = {}
    for (product, month), group in work.groupby(["product", "month"]):
        entry = products.setdefault(
            _norm_name(product),
            {"name": product, "monthly": {}, "total_quantity": 0.0})
        entry["monthly"][month] = entry["monthly"].get(month, 0.0) \
            + float(group["qty"].sum())
        entry["total_quantity"] += float(group["qty"].sum())
    return products, months


def _stock_by_product(rows, roles):
    """{norm_name: {name, stock, reorder_buffer, warehouses}}."""
    if not rows or not roles.get("stock") or not roles.get("product"):
        return {}
    df = pd.DataFrame(rows)
    stock = pd.to_numeric(df[roles["stock"]], errors="coerce")
    work = df.assign(_stock=stock).dropna(subset=["_stock"])
    products = {}
    for _, row in work.iterrows():
        name = str(row[roles["product"]]).strip()
        if not name or name.lower() == "nan":
            continue
        entry = products.setdefault(
            _norm_name(name),
            {"name": name, "stock": 0.0, "reorder_buffer": 0.0,
             "warehouses": {}})
        entry["stock"] += float(row["_stock"])
        if roles.get("reorder_level"):
            level = pd.to_numeric(
                pd.Series([row[roles["reorder_level"]]]),
                errors="coerce").iloc[0]
            if pd.notna(level):
                entry["reorder_buffer"] = max(entry["reorder_buffer"],
                                              float(level))
        if roles.get("warehouse") and pd.notna(row[roles["warehouse"]]):
            warehouse = str(row[roles["warehouse"]]).strip()
            entry["warehouses"][warehouse] = \
                entry["warehouses"].get(warehouse, 0.0) \
                + float(row["_stock"])
    return products


def _clean(value):
    if value is None:
        return None
    number = float(value)
    return int(number) if number == int(number) else round(number, 2)


def _next_month_estimate(series):
    """(estimate, method_label) for next month's demand."""
    if len(series) >= 4:
        history = [{"month": month, "revenue": qty}
                   for month, qty in series]
        forecast = forecast_from_history(history, months=1)
        if forecast["status"] == "ok" and forecast["forecast"]:
            return forecast["forecast"][0]["value"], \
                forecast["method_label"] + " forecast (estimate)"
    recent = [qty for _month, qty in series[-3:]]
    average = sum(recent) / len(recent) if recent else 0.0
    return round(average, 2), \
        "recent monthly average (not enough history to forecast)"


def compute_demand(sales_rows=None, sales_roles=None,
                   inventory_rows=None, inventory_roles=None):
    """Pure demand + stock-cover calculation; hand-checkable."""
    sales_roles = _roles(sales_rows or [], sales_roles)
    inventory_roles = _roles(inventory_rows or [], inventory_roles)
    sales, months = _sales_by_product(sales_rows or [], sales_roles)
    stock = _stock_by_product(inventory_rows or [], inventory_roles)
    has_sales = bool(sales and months)
    has_inventory = bool(inventory_roles.get("stock"))
    inventory = compute_inventory(inventory_rows or [],
                                  roles=inventory_roles) \
        if has_inventory else None
    notes = []
    if not has_sales:
        notes.append(
            "No sales history with product, quantity, and date "
            "columns is available, so market demand cannot be "
            "calculated. Upload a sales file to see demand; it is "
            "never invented from stock alone.")
    if not has_inventory:
        notes.append(
            "No inventory file with a stock column is available, so "
            "warehouse stock and stock cover cannot be calculated. "
            "Upload a store/warehouse file to join stock with "
            "demand.")

    month_count = len(months)
    recent_months = months[-3:]
    earlier_months = months[:-3]
    products = []
    for key in set(sales) | set(stock):
        sale = sales.get(key)
        held = stock.get(key)
        name = (sale or held)["name"]
        series = [(month, sale["monthly"].get(month, 0.0))
                  for month in months] if sale else []
        total_qty = sale["total_quantity"] if sale else 0.0
        avg_monthly = total_qty / month_count if month_count else 0.0
        recent_avg = (sum(sale["monthly"].get(m, 0.0)
                          for m in recent_months) / len(recent_months)
                      if sale and recent_months else 0.0)
        earlier_avg = (sum(sale["monthly"].get(m, 0.0)
                           for m in earlier_months) / len(earlier_months)
                       if sale and earlier_months else None)
        if not sale or earlier_avg is None:
            trend, change_percent = "unknown", None
        elif earlier_avg == 0:
            trend = "rising" if recent_avg > 0 else "stable"
            change_percent = None
        else:
            change_percent = round(
                (recent_avg - earlier_avg) / earlier_avg * 100, 1)
            trend = "rising" if change_percent > 10 else \
                "falling" if change_percent < -10 else "stable"
        estimate, estimate_method = (None, None)
        if sale:
            estimate, estimate_method = _next_month_estimate(series)
        current_stock = held["stock"] if held else None
        cover_months = cover_days = None
        if current_stock is not None and avg_monthly > 0:
            cover_months = round(current_stock / avg_monthly, 2)
            cover_days = int(round(cover_months * DAYS_PER_MONTH))
        reorder_suggestion = None
        if current_stock is not None and estimate is not None:
            buffer = held["reorder_buffer"] if held else 0.0
            reorder_suggestion = max(
                0, math.ceil(estimate + buffer - current_stock))
        products.append({
            "product": name,
            "total_quantity_sold": _clean(total_qty) if sale else None,
            "average_monthly_demand": round(avg_monthly, 2)
            if sale else None,
            "recent_3_month_average": round(recent_avg, 2)
            if sale else None,
            "earlier_monthly_average": round(earlier_avg, 2)
            if earlier_avg is not None else None,
            "demand_trend": trend,
            "demand_change_percent": change_percent,
            "next_month_demand_estimate": _clean(estimate),
            "estimate_method": estimate_method,
            "current_stock": _clean(current_stock),
            "stock_by_warehouse": {
                warehouse: _clean(units)
                for warehouse, units in
                (held["warehouses"].items() if held else [])},
            "stock_cover_months": cover_months,
            "stock_cover_days": cover_days,
            "reorder_suggestion": reorder_suggestion,
        })
    products.sort(key=lambda item: (
        -(item["average_monthly_demand"] or 0), item["product"]))
    rising = [p for p in products if p["demand_trend"] == "rising"]
    falling = [p for p in products if p["demand_trend"] == "falling"]
    finishing = sorted(
        [p for p in products
         if p["stock_cover_months"] is not None
         and p["stock_cover_months"] <= 1],
        key=lambda item: item["stock_cover_months"])
    reorder = [p for p in products
               if (p["reorder_suggestion"] or 0) > 0]
    return {
        "has_sales": has_sales,
        "has_inventory": has_inventory,
        "months_covered": months,
        "month_count": month_count,
        "products": products[:MAX_PRODUCTS],
        "rising_products": [p["product"] for p in rising],
        "falling_products": [p["product"] for p in falling],
        "finishing_soon": finishing[:MAX_PRODUCTS],
        "reorder_suggestions": reorder[:MAX_PRODUCTS],
        "total_units_in_stock": inventory["total_units_in_stock"]
        if inventory and inventory["available"] else None,
        "stock_by_warehouse": inventory["stock_by_warehouse"]
        if inventory and inventory["available"] else [],
        "inventory": inventory,
        "definitions": (
            "Average monthly demand = counted units sold / calendar "
            "months covered. Recent = last 3 months vs earlier "
            "months; rising/falling beyond +/-10%. Stock cover = "
            "stock / average monthly demand (days use 30-day "
            "months). Reorder suggestion = next-month demand "
            "estimate + reorder-level buffer - current stock, "
            "minimum 0; a suggestion, not a purchase order."),
        "notes": notes,
    }


def _source_rows(db, org, source):
    rows = DatasetRows(db).all_rows(org["_id"], source["_id"])
    roles = (source.get("profile") or {}).get("roles")
    return rows, roles


def _kind(source, roles):
    return source.get("dataset_kind") or classify_dataset(roles or {})


def get_demand(db, org, source_id):
    """Demand for the selected source, joined with the organization's
    latest complementary source (sales <-> inventory) when needed."""
    source = DataSources(db).by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found",
                       "Data source not found.")
    rows, roles = _source_rows(db, org, source)
    kind = _kind(source, roles)
    sales_rows = sales_roles = inventory_rows = inventory_roles = None
    sales_source = inventory_source = None
    if kind in ("sales", "mixed"):
        sales_rows, sales_roles, sales_source = rows, roles, source
    if kind in ("inventory", "mixed"):
        inventory_rows, inventory_roles, inventory_source = \
            rows, roles, source
    if sales_rows is None or inventory_rows is None:
        for other in DataSources(db).for_org(org["_id"]):
            if str(other["_id"]) == str(source["_id"]):
                continue
            other_rows, other_roles = _source_rows(db, org, other)
            other_kind = _kind(other, other_roles)
            if sales_rows is None and other_kind in ("sales", "mixed"):
                sales_rows, sales_roles, sales_source = \
                    other_rows, other_roles, other
            if inventory_rows is None and other_kind in (
                    "inventory", "mixed"):
                inventory_rows, inventory_roles, inventory_source = \
                    other_rows, other_roles, other
            if sales_rows is not None and inventory_rows is not None:
                break
    result = compute_demand(sales_rows, sales_roles,
                            inventory_rows, inventory_roles)
    result["source_id"] = str(source["_id"])
    result["source_name"] = source["name"]
    result["dataset_kind"] = kind
    result["sales_source_name"] = sales_source["name"] \
        if sales_source else None
    result["inventory_source_name"] = inventory_source["name"] \
        if inventory_source else None
    if sales_source is not None and inventory_source is not None \
            and str(sales_source["_id"]) != str(inventory_source["_id"]):
        result["notes"].append(
            f"Demand comes from '{sales_source['name']}' and stock "
            f"from '{inventory_source['name']}', matched by product "
            "name.")
    return result
