"""Deterministic execution of a validated query plan.

Reuses the dashboard KPI calculation (same revenue rule as the dashboard:
completed-like statuses only, discount and refund subtracted). The
language model never touches these numbers.
"""
import calendar
from datetime import date, timedelta

import pandas as pd

from app.services.analytics_service import (COMPLETED_STATUSES,
                                            compute_summary,
                                            revenue_series)
from app.services.forecast_service import forecast_from_history
from app.services.data_service import detect_roles

METRIC_LABELS = {"revenue": "Revenue", "orders": "Orders",
                 "customers": "Customers",
                 "average_order_value": "Average order value",
                 "quantity": "Quantity sold"}
DIMENSION_LABELS = {"product": "Product", "category": "Category",
                    "customer": "Customer", "month": "Month",
                    "order": "Order"}
STATUS_SYNONYMS = {
    "cancelled": {"cancelled", "canceled"},
    "refunded": {"refunded", "refund"},
    "pending": {"pending"},
    "failed": {"failed", "failure"},
    "completed": {"completed", "complete"},
    "paid": {"paid"},
    "delivered": {"delivered"},
    "shipped": {"shipped"},
}


def money(value):
    return f"{value:,.2f}"


def _roles(rows, roles):
    columns = list(pd.DataFrame(rows).columns) if rows else []
    if roles is None:
        return detect_roles(columns)
    if columns:
        return {role: (col if col in columns else None)
                for role, col in roles.items()}
    return roles


def _anchor_date(rows, roles):
    """Latest readable date in the data; relative periods anchor to it."""
    if rows and roles.get("date"):
        dates = pd.to_datetime(pd.DataFrame(rows)[roles["date"]],
                               errors="coerce", format="mixed")
        if dates.notna().any():
            return dates.max().date()
    return date.today()


def resolve_range(time_range, anchor):
    """Return (label, date_from, date_to) ISO strings or None for all time."""
    if time_range == "all_time":
        return "All time in this data source", None, None
    if time_range.startswith("month:"):
        year, month = (int(part) for part in time_range[6:].split("-"))
        last = calendar.monthrange(year, month)[1]
        label = date(year, month, 1).strftime("%B %Y")
        return label, f"{year:04d}-{month:02d}-01", \
            f"{year:04d}-{month:02d}-{last:02d}"
    if time_range.startswith("month_name:"):
        month = int(time_range.split(":")[1])
        # Most recent occurrence of that month at or before the latest
        # date in the data; the resolved label is shown in the answer.
        year = anchor.year if month <= anchor.month else anchor.year - 1
        return resolve_range(f"month:{year:04d}-{month:02d}", anchor)
    if time_range in ("this_month", "last_month"):
        year, month = anchor.year, anchor.month
        if time_range == "last_month":
            month -= 1
            if month == 0:
                year, month = year - 1, 12
        return resolve_range(f"month:{year:04d}-{month:02d}", anchor)
    if time_range == "this_year":
        return str(anchor.year), f"{anchor.year}-01-01", anchor.isoformat()
    if time_range in ("last_30_days", "last_90_days"):
        days = int(time_range.split("_")[1])
        start = anchor - timedelta(days=days - 1)
        return f"Last {days} days in this data", start.isoformat(), \
            anchor.isoformat()
    return "All time in this data source", None, None


def _summary(rows, roles, plan_range, anchor, category):
    label, date_from, date_to = resolve_range(plan_range, anchor)
    summary = compute_summary(rows, roles=roles, date_from=date_from,
                              date_to=date_to, category=category)
    return label, summary


def _context(summary, anchor, extra_notes=None):
    ctx = dict(summary["calculation_context"])
    ctx["anchor_date"] = anchor.isoformat()
    ctx["notes"] = list(ctx.get("notes", [])) + list(extra_notes or [])
    return ctx


def _counted_frame(rows, roles, date_from, date_to, category,
                   counted_only=True):
    """Rows + net revenue, same rules as compute_summary.

    With counted_only=False every status stays in the frame (used for
    status questions and distinct-value lists); date and category
    filters still apply.
    """
    df = pd.DataFrame(rows)
    if df.empty:
        return df, pd.Series(dtype=float)
    if roles.get("date") and (date_from or date_to):
        dates = pd.to_datetime(df[roles["date"]], errors="coerce",
                               format="mixed")
        mask = pd.Series(True, index=df.index)
        if date_from:
            mask &= dates >= pd.Timestamp(date_from)
        if date_to:
            mask &= dates < pd.Timestamp(date_to) + pd.offsets.Day(1)
        df = df[mask]
    if category and roles.get("category") and not df.empty:
        mask = df[roles["category"]].astype(str).str.strip().str.lower() \
            == str(category).strip().lower()
        df = df[mask]
    if counted_only and roles.get("status") and not df.empty:
        counted = df[roles["status"]].astype(str).str.strip().str.lower() \
            .isin(COMPLETED_STATUSES)
        df = df[counted]
    net = pd.Series(0.0, index=df.index)
    if roles.get("revenue") and not df.empty:
        net = pd.to_numeric(df[roles["revenue"]], errors="coerce").fillna(0.0)
        for role in ("discount", "refund"):
            if roles.get(role):
                net = net - pd.to_numeric(df[roles[role]],
                                          errors="coerce").fillna(0.0)
    return df, net


def _quantity_values(frame, roles):
    if roles.get("quantity") and not frame.empty:
        return pd.to_numeric(frame[roles["quantity"]],
                             errors="coerce").fillna(0.0)
    return pd.Series(0.0, index=frame.index)


def grouped_dimension(rows, roles, dimension, date_from=None, date_to=None,
                      category=None, include_zero=False):
    """Revenue, orders, and quantity per dimension value, highest first.

    With include_zero, values present in the source but with no counted
    orders in the period are included with zeros (worst-seller and
    not-sold questions need them visible, not hidden).
    """
    if not roles.get(dimension):
        return []
    frame, net = _counted_frame(rows, roles, date_from, date_to, category)
    items = {}
    if not frame.empty:
        work = frame.assign(_net=net.values,
                            _qty=_quantity_values(frame, roles).values) \
            .dropna(subset=[roles[dimension]])
        if not work.empty:
            agg = work.groupby(roles[dimension]).agg(
                revenue=("_net", "sum"), orders=("_net", "size"),
                quantity=("_qty", "sum"))
            for name, row in agg.iterrows():
                items[str(name)] = {
                    "name": str(name),
                    "revenue": round(float(row.revenue), 2),
                    "orders": int(row.orders),
                    "quantity": _clean_quantity(row.quantity)}
    if include_zero and rows:
        universe = pd.DataFrame(rows)
        if roles[dimension] in universe.columns:
            for value in universe[roles[dimension]].dropna().unique():
                items.setdefault(str(value), {
                    "name": str(value), "revenue": 0.0, "orders": 0,
                    "quantity": 0})
    return sorted(items.values(),
                  key=lambda item: (-item["revenue"], item["name"]))


def _clean_quantity(value):
    number = float(value)
    return int(number) if number == int(number) else round(number, 2)


def grouped_revenue(rows, roles, dimension, date_from=None, date_to=None,
                    category=None):
    """Revenue and orders per dimension value, highest first."""
    if not roles.get("revenue"):
        return []
    return grouped_dimension(rows, roles, dimension, date_from, date_to,
                             category)


def _metric_value(summary, metric):
    return {"revenue": summary["total_revenue"],
            "orders": summary["total_orders"],
            "customers": summary["total_customers"],
            "average_order_value": summary["average_order_value"],
            "quantity": summary.get("total_quantity")}.get(metric)


def _format_metric(metric, value):
    if value is None:
        return "not available"
    if metric in ("revenue", "average_order_value"):
        return money(value)
    return f"{_clean_quantity(value):,}"


def _unavailable(metric, summary):
    reasons = {"revenue": "this data has no revenue/amount column",
               "average_order_value": "this data has no revenue/amount column",
               "customers": "this data has no customer column"}
    return (f"{METRIC_LABELS[metric]} is not available because "
            f"{reasons.get(metric, 'the needed column is missing')}.")


def execute_plan(plan, rows, roles=None):
    """Run a validated plan. Returns facts; insight text is built later."""
    roles = _roles(rows, roles)
    anchor = _anchor_date(rows, roles)
    label, summary = _summary(rows, roles, plan.time_range, anchor,
                              plan.category)
    notes = []
    if plan.time_range != "all_time" and not roles.get("date"):
        notes.append("The period in your question could not be applied: "
                     "this data has no date column, so all rows were used.")
        label = "All time in this data source (no date column)"
    result = {"intent": plan.intent, "period_label": label,
              "chart": None, "table": None, "facts": [],
              "patterns": [], "hypotheses": [], "next_steps": [],
              "calculation_context": _context(summary, anchor, notes)}

    if plan.intent == "forecast":
        monthly, _daily, series_notes = revenue_series(rows, roles=roles)
        forecast = forecast_from_history(monthly,
                                         months=plan.forecast_months)
        result["period_label"] = (
            f"Next {plan.forecast_months} month(s) after the latest "
            "month in this data")
        result["calculation_context"]["notes"].extend(series_notes)
        if forecast["status"] != "ok":
            result["facts"].append(forecast["message"])
            result["next_steps"].append(
                "Upload data with at least 4 months of counted revenue "
                "history, then ask again.")
            return result
        first = forecast["forecast"][0]
        result["facts"].append(
            f"Revenue forecast for {first['month']}: "
            f"{money(first['value'])} (range {money(first['lower'])} to "
            f"{money(first['upper'])}). Method: "
            f"{forecast['method_label']}, based on "
            f"{forecast['history_months']} months of counted revenue "
            "history.")
        backtest = forecast.get("backtest") or {}
        chosen = (backtest.get("methods") or {}).get(forecast["method"])
        if chosen:
            result["facts"].append(
                "Backtest on held-out months: mean absolute error "
                f"{money(chosen['mae'])}"
                + (f" ({chosen['mape_percent']}%)."
                   if chosen["mape_percent"] is not None else "."))
        result["patterns"].append(
            "History and forecast points are in the chart and table; "
            "the range shows the uncertainty, not a promise.")
        result["hypotheses"].extend(forecast["limitations"])
        result["next_steps"].append(
            "Open Advanced analytics to see the forecast chart with "
            "its uncertainty band, or ask me to generate a forecast "
            "report.")
        result["chart"] = {
            "type": "line", "title": "Monthly revenue and forecast",
            "data": ([{"label": item["month"], "value": item["revenue"]}
                      for item in forecast["history"]]
                     + [{"label": item["month"], "value": item["value"]}
                        for item in forecast["forecast"]])}
        result["table"] = {
            "columns": ["Month", "Estimate", "Low end", "High end"],
            "rows": [[item["month"], item["value"], item["lower"],
                      item["upper"]] for item in forecast["forecast"]]}
        return result

    if plan.intent == "kpi" and plan.metric == "quantity":
        return _quantity(result, plan, rows, roles, anchor, label)
    if plan.intent == "kpi":
        if plan.category and summary["calculation_context"]["rows_total"] == 0:
            result["facts"].append(
                f"No rows in this data source match the category "
                f"\"{plan.category}\" for {label}, so there is nothing "
                "to calculate. Check the category name, or ask "
                "\"What is in this file?\" to see the categories "
                "present.")
            return result
        value = _metric_value(summary, plan.metric)
        if value is None:
            result["facts"].append(_unavailable(plan.metric, summary))
        else:
            result["facts"].append(
                f"{METRIC_LABELS[plan.metric]} for {label}: "
                f"{_format_metric(plan.metric, value)}.")
            result["chart"] = {"type": "kpi",
                               "title": METRIC_LABELS[plan.metric],
                               "data": [{"label": label, "value": value}]}
        result["next_steps"].append(
            "Ask for the monthly trend or top products to see what drives "
            "this number.")
        return result

    if plan.intent == "ranking":
        _, date_from, date_to = resolve_range(plan.time_range, anchor)
        if not roles.get(plan.dimension):
            result["facts"].append(
                f"There is no {plan.dimension} column in this data, so I "
                f"cannot rank {plan.dimension}s.")
            return result
        if plan.metric == "quantity" and not roles.get("quantity"):
            result["facts"].append(
                "This data has no quantity column, so I cannot rank by "
                "quantity sold. Ask for the ranking by revenue instead.")
            return result
        if plan.metric != "quantity" and summary["total_revenue"] is None:
            result["facts"].append(_unavailable("revenue", summary))
            return result
        ranked = grouped_dimension(
            rows, roles, plan.dimension, date_from, date_to, plan.category,
            include_zero=plan.ascending)
        value_key = "quantity" if plan.metric == "quantity" else "revenue"
        ranked.sort(key=lambda item: (item[value_key], item["name"]),
                    reverse=not plan.ascending)
        top = ranked[:plan.limit]
        word = "lowest" if plan.ascending else "top"
        if not top:
            result["facts"].append(
                f"No counted orders were found for {label}, so "
                "there is nothing to rank.")
            return result
        shown = (f"{_clean_quantity(top[0]['quantity']):,} unit(s) sold"
                 if plan.metric == "quantity"
                 else f"{money(top[0]['revenue'])}")
        result["facts"].append(
            f"The {word} {DIMENSION_LABELS[plan.dimension].lower()} by "
            f"{'quantity sold' if plan.metric == 'quantity' else 'revenue'} "
            f"for {label} is {top[0]['name']} with {shown} from "
            f"{top[0]['orders']} counted order row(s).")
        total = summary["total_revenue"]
        if plan.metric != "quantity" and total and not plan.ascending:
            share = round(top[0]["revenue"] / total * 100, 1)
            result["patterns"].append(
                f"{top[0]['name']} alone is {share}% of counted revenue "
                f"in this period.")
        if plan.ascending and any(item["orders"] == 0 for item in top):
            result["patterns"].append(
                "Values with 0 counted orders had no counted sale in "
                "this period; they are included so slow movers are "
                "visible.")
        result["chart"] = {
            "type": "bar",
            "title": (f"Quantity sold by {plan.dimension}"
                      if plan.metric == "quantity"
                      else f"Revenue by {plan.dimension}"),
            "data": [{"label": item["name"], "value": item[value_key]}
                     for item in top]}
        columns = [DIMENSION_LABELS[plan.dimension], "Revenue",
                   "Counted order rows"]
        table_rows = [[item["name"], item["revenue"], item["orders"]]
                      for item in top]
        if roles.get("quantity"):
            columns.insert(2, "Quantity sold")
            table_rows = [[item["name"], item["revenue"],
                           item["quantity"], item["orders"]]
                          for item in top]
        result["table"] = {"columns": columns, "rows": table_rows}
        return result

    if plan.intent == "trend":
        trend = summary["monthly_revenue_trend"]
        if summary["total_revenue"] is None:
            result["facts"].append(_unavailable("revenue", summary))
            return result
        if not trend:
            result["facts"].append(
                "A monthly trend needs a date column and counted orders; "
                "one of those is missing in this data.")
            return result
        best = max(trend, key=lambda item: item["revenue"])
        result["facts"].append(
            f"Counted revenue by month is in the chart. The strongest "
            f"month is {best['month']} with {money(best['revenue'])}.")
        if len(trend) >= 2:
            first, last = trend[0], trend[-1]
            direction = "higher" if last["revenue"] > first["revenue"] \
                else "lower" if last["revenue"] < first["revenue"] else "the same"
            result["patterns"].append(
                f"The latest month ({last['month']}, "
                f"{money(last['revenue'])}) is {direction} than the first "
                f"month shown ({first['month']}, {money(first['revenue'])}).")
        result["chart"] = {"type": "line", "title": "Monthly revenue",
                           "data": [{"label": item["month"],
                                     "value": item["revenue"]}
                                    for item in trend]}
        result["table"] = {"columns": ["Month", "Revenue"],
                           "rows": [[item["month"], item["revenue"]]
                                    for item in trend]}
        return result

    if plan.intent in ("comparison", "explain_change"):
        compare_label, compare = _summary(rows, roles, plan.compare_range,
                                          anchor, plan.category)
        result["compare_label"] = compare_label
        current_value = _metric_value(summary, plan.metric)
        compare_value = _metric_value(compare, plan.metric)
        if current_value is None or compare_value is None:
            result["facts"].append(_unavailable(plan.metric, summary))
            return result
        delta = round(current_value - compare_value, 2)
        percent = None
        if compare_value:
            percent = round(delta / abs(compare_value) * 100, 1)
        result["facts"].append(
            f"{METRIC_LABELS[plan.metric]} in {label}: "
            f"{_format_metric(plan.metric, current_value)}. "
            f"In {compare_label}: "
            f"{_format_metric(plan.metric, compare_value)}. "
            f"Change: {'+' if delta > 0 else ''}"
            f"{_format_metric(plan.metric, delta)}"
            + (f" ({'+' if percent and percent > 0 else ''}{percent}%)."
               if percent is not None else "."))
        result["chart"] = {"type": "bar",
                           "title": METRIC_LABELS[plan.metric],
                           "data": [{"label": compare_label,
                                     "value": compare_value},
                                    {"label": label, "value": current_value}]}
        result["table"] = {
            "columns": ["Period", METRIC_LABELS[plan.metric]],
            "rows": [[compare_label, compare_value], [label, current_value],
                     ["Change", delta]]}
        if plan.intent == "explain_change":
            _explain_change(result, rows, roles, plan, anchor,
                            summary, compare, label, compare_label)
        return result

    if plan.intent == "count_distinct":
        return _count_distinct(result, plan, rows, roles, anchor, label)
    if plan.intent == "not_sold":
        return _not_sold(result, plan, rows, roles, anchor, label)
    if plan.intent == "quantity":
        return _quantity(result, plan, rows, roles, anchor, label)
    if plan.intent == "order_extreme":
        return _order_extreme(result, plan, rows, roles, anchor, label)
    if plan.intent == "status_count":
        return _status_count(result, plan, rows, roles, anchor, label)
    if plan.intent == "data_overview":
        return _data_overview(result, plan, rows, roles, anchor, summary)
    if plan.intent == "inventory":
        from app.services.inventory_service import compute_inventory
        return format_inventory_result(
            result, plan, compute_inventory(rows, roles=roles))
    if plan.intent == "demand":
        from app.services.demand_service import compute_demand
        from app.services.data_service import classify_dataset
        kind = classify_dataset(roles)
        demand = compute_demand(
            sales_rows=rows if kind in ("sales", "mixed") else None,
            sales_roles=roles,
            inventory_rows=rows if kind in ("inventory", "mixed")
            else None,
            inventory_roles=roles)
        return format_demand_result(result, plan, demand)

    if plan.intent == "customer_activity":
        return _customer_activity(result, plan, rows, roles, anchor,
                                  summary, label)

    result["facts"].append("I could not answer that from this data source.")
    return result


def _explain_change(result, rows, roles, plan, anchor, summary, compare,
                    label, compare_label):
    for metric in ("orders", "average_order_value", "customers"):
        current = _metric_value(summary, metric)
        before = _metric_value(compare, metric)
        if current is None or before is None:
            continue
        result["facts"].append(
            f"{METRIC_LABELS[metric]}: {_format_metric(metric, before)} "
            f"in {compare_label}, {_format_metric(metric, current)} "
            f"in {label}.")
    _, cur_from, cur_to = resolve_range(plan.time_range, anchor)
    _, cmp_from, cmp_to = resolve_range(plan.compare_range, anchor)
    for dimension in ("product", "category"):
        current = {item["name"]: item["revenue"] for item in
                   grouped_revenue(rows, roles, dimension, cur_from, cur_to,
                                   plan.category)}
        before = {item["name"]: item["revenue"] for item in
                  grouped_revenue(rows, roles, dimension, cmp_from, cmp_to,
                                  plan.category)}
        if not current and not before:
            continue
        deltas = sorted(
            ((name, round(current.get(name, 0) - before.get(name, 0), 2))
             for name in set(current) | set(before)),
            key=lambda item: item[1])
        biggest_drop, biggest_rise = deltas[0], deltas[-1]
        if biggest_drop[1] < 0:
            result["patterns"].append(
                f"Biggest {dimension} drop: {biggest_drop[0]} "
                f"({money(biggest_drop[1])}).")
        if biggest_rise[1] > 0:
            result["patterns"].append(
                f"Biggest {dimension} rise: {biggest_rise[0]} "
                f"(+{money(biggest_rise[1])}).")
    result["hypotheses"].append(
        "The data shows what changed, not why. Possible reasons include "
        "fewer orders, smaller orders, price or discount changes, stock "
        "problems, or seasonal demand. These are possibilities to check, "
        "not confirmed causes.")
    result["next_steps"].append(
        "Check the products and categories with the biggest drops, and "
        "compare order counts before changing prices or marketing.")


def _customer_activity(result, plan, rows, roles, anchor, summary, label):
    if plan.metric == "customers":
        activity = summary["customer_activity"]
        rate = activity["repeat_customer_rate"]
        if summary["total_customers"] is None:
            result["facts"].append(_unavailable("customers", summary))
            return result
        if rate is not None:
            result["facts"].append(
                f"Repeat customer rate for {label}: "
                f"{round(rate * 100, 1)}% of {summary['total_customers']} "
                "counted customers ordered more than once.")
        top = activity["top_customers"][:plan.limit]
        if top:
            result["chart"] = {"type": "bar", "title": "Top customers",
                               "data": [{"label": item["name"],
                                         "value": item["revenue"]}
                                        for item in top]}
            result["table"] = {
                "columns": ["Customer", "Revenue", "Counted order rows"],
                "rows": [[item["name"], item["revenue"], item["orders"]]
                         for item in top]}
        return result

    # Inactive customers: last counted order before the cutoff.
    if not roles.get("customer") or not roles.get("date"):
        missing = "customer" if not roles.get("customer") else "date"
        result["facts"].append(
            f"I cannot find inactive customers: this data has no "
            f"{missing} column.")
        return result
    frame, net = _counted_frame(rows, roles, None, None, plan.category)
    if frame.empty:
        result["facts"].append("There are no counted orders in this data, "
                               "so customer activity cannot be measured.")
        return result
    work = frame.assign(
        _net=net.values,
        _date=pd.to_datetime(frame[roles["date"]], errors="coerce",
                             format="mixed")).dropna(
        subset=[roles["customer"], "_date"])
    if work.empty:
        result["facts"].append("No counted orders have both a customer "
                               "and a readable date.")
        return result
    cutoff = anchor - timedelta(days=plan.inactive_days)
    grouped = work.groupby(roles["customer"]).agg(
        last_order=("_date", "max"), orders=("_date", "size"),
        revenue=("_net", "sum"))
    inactive = grouped[grouped["last_order"].dt.date < cutoff] \
        .sort_values("last_order")
    result["facts"].append(
        f"{len(inactive)} customer(s) had no counted order in the last "
        f"{plan.inactive_days} days of this data (latest date in data: "
        f"{anchor.isoformat()}; cutoff: {cutoff.isoformat()}).")
    rows_out = [[str(name), row.last_order.date().isoformat(),
                 (anchor - row.last_order.date()).days, int(row.orders),
                 round(float(row.revenue), 2)]
                for name, row in inactive.head(20).iterrows()]
    if rows_out:
        result["table"] = {
            "columns": ["Customer", "Last counted order", "Days since",
                        "Counted order rows", "Revenue"],
            "rows": rows_out}
        result["next_steps"].append(
            "Contact the longest-inactive customers first, starting with "
            "those who spent the most before going quiet.")
    return result


def _distinct_values(rows, roles, dimension):
    if not rows or not roles.get(dimension):
        return []
    frame = pd.DataFrame(rows)
    if roles[dimension] not in frame.columns:
        return []
    return sorted({str(value) for value in
                   frame[roles[dimension]].dropna().unique()})


def _count_distinct(result, plan, rows, roles, anchor, label):
    dimension = plan.dimension
    if not roles.get(dimension):
        result["facts"].append(
            f"There is no {dimension} column in this data, so I cannot "
            f"count {dimension}s.")
        return result
    _, date_from, date_to = resolve_range(plan.time_range, anchor)
    whole_file = plan.time_range == "all_time" and not plan.category
    if whole_file:
        values = _distinct_values(rows, roles, dimension)
        scope = "in this file"
    else:
        frame, _net = _counted_frame(rows, roles, date_from, date_to,
                                      plan.category)
        values = sorted({str(value) for value in
                         frame[roles[dimension]].dropna().unique()}) \
            if not frame.empty else []
        scope = f"with counted orders in {label}"
    if plan.asks_stock and roles.get("stock"):
        from app.services.inventory_service import compute_inventory
        return format_inventory_result(
            result, plan, compute_inventory(rows, roles=roles))
    if plan.asks_stock:
        result["facts"].append(
            "This sales file does not contain stock or inventory "
            "quantity, so I cannot tell you how much is in the store "
            "now. What I can tell you from the file is below: the "
            f"{dimension}s present and how much of each was sold.")
    result["facts"].append(
        f"There are {len(values)} distinct {dimension}(s) {scope}.")
    if dimension == "order":
        result["chart"] = {"type": "kpi", "title": "Distinct orders",
                           "data": [{"label": label,
                                     "value": len(values)}]}
        return result
    items = grouped_dimension(rows, roles, dimension, date_from, date_to,
                              plan.category, include_zero=whole_file)
    if whole_file:
        items = [item for item in items if item["name"] in values]
    shown = items[:20]
    if shown:
        result["chart"] = {
            "type": "bar",
            "title": f"Revenue by {dimension}",
            "data": [{"label": item["name"], "value": item["revenue"]}
                     for item in shown[:10]]}
        columns = [DIMENSION_LABELS[dimension], "Revenue",
                   "Counted order rows"]
        table_rows = [[item["name"], item["revenue"], item["orders"]]
                      for item in shown]
        if roles.get("quantity"):
            columns.insert(2, "Quantity sold")
            table_rows = [[item["name"], item["revenue"],
                           item["quantity"], item["orders"]]
                          for item in shown]
        result["table"] = {"columns": columns, "rows": table_rows}
        if len(items) > len(shown):
            result["patterns"].append(
                f"The table shows the first {len(shown)} of "
                f"{len(items)} {dimension}s by revenue.")
    result["next_steps"].append(
        f"Ask which {dimension}s did not sell this month, or for the "
        "worst sellers, to see the slow movers.")
    return result


def _not_sold(result, plan, rows, roles, anchor, label):
    dimension = plan.dimension
    if not roles.get(dimension):
        result["facts"].append(
            f"There is no {dimension} column in this data, so I cannot "
            f"check which {dimension}s had no sale.")
        return result
    _, date_from, date_to = resolve_range(plan.time_range, anchor)
    universe = _distinct_values(rows, roles, dimension)
    frame, _net = _counted_frame(rows, roles, date_from, date_to,
                                  plan.category)
    active = {str(value) for value in
              frame[roles[dimension]].dropna().unique()} \
        if not frame.empty else set()
    missing = [value for value in universe if value not in active]
    verb = "sell" if dimension == "product" else "buy"
    period = ("in this data at all" if plan.time_range == "all_time"
              else f"in {label}")
    if not missing:
        result["facts"].append(
            f"Every {dimension} in this file had at least one counted "
            f"order {period} ({len(universe)} {dimension}(s) checked).")
        return result
    result["facts"].append(
        f"{len(missing)} of {len(universe)} {dimension}(s) did not "
        f"{verb} {period}: {', '.join(missing[:10])}"
        + (" and more in the table." if len(missing) > 10 else "."))
    # Last counted activity and lifetime revenue for each missing value.
    all_items = {item["name"]: item for item in
                 grouped_dimension(rows, roles, dimension)}
    last_dates = {}
    if roles.get("date"):
        counted, _n = _counted_frame(rows, roles, None, None, None)
        if not counted.empty:
            work = counted.assign(_date=pd.to_datetime(
                counted[roles["date"]], errors="coerce",
                format="mixed")).dropna(subset=[roles[dimension], "_date"])
            for name, group in work.groupby(roles[dimension]):
                last_dates[str(name)] = group["_date"].max().date() \
                    .isoformat()
    result["table"] = {
        "columns": [DIMENSION_LABELS[dimension],
                    "Last counted order", "Lifetime revenue",
                    "Quantity sold (all time)"],
        "rows": [[name, last_dates.get(name, "Never"),
                  all_items.get(name, {}).get("revenue", 0.0),
                  all_items.get(name, {}).get("quantity", 0)]
                 for name in missing[:20]]}
    result["patterns"].append(
        "Only counted orders (completed, paid, delivered, shipped) "
        "count as a sale here; cancelled, refunded, and pending rows "
        "do not.")
    result["next_steps"].append(
        "Check price, stock, and visibility for these before the next "
        "order cycle.")
    return result


def _quantity(result, plan, rows, roles, anchor, label):
    if not roles.get("quantity"):
        result["facts"].append(
            "This data has no quantity column, so quantity sold cannot "
            "be calculated. I can still answer orders and revenue "
            "questions from the columns present.")
        return result
    _, date_from, date_to = resolve_range(plan.time_range, anchor)
    frame, _net = _counted_frame(rows, roles, date_from, date_to,
                                  plan.category)
    total = _clean_quantity(_quantity_values(frame, roles).sum()) \
        if not frame.empty else 0
    if plan.dimension in ("none", "month", "order"):
        result["facts"].append(
            f"Total quantity sold for {label}: {total:,} unit(s) across "
            f"{len(frame)} counted order row(s).")
        result["chart"] = {"type": "kpi", "title": "Quantity sold",
                           "data": [{"label": label, "value": total}]}
        return result
    if not roles.get(plan.dimension):
        result["facts"].append(
            f"There is no {plan.dimension} column in this data, so I "
            f"cannot split quantity by {plan.dimension}. Total quantity "
            f"sold for {label} is {total:,} unit(s).")
        return result
    items = grouped_dimension(rows, roles, plan.dimension, date_from,
                              date_to, plan.category,
                              include_zero=plan.ascending)
    items.sort(key=lambda item: (item["quantity"], item["name"]),
               reverse=not plan.ascending)
    if not items:
        result["facts"].append(
            f"No counted orders were found for {label}, so quantity "
            "sold is 0.")
        return result
    result["facts"].append(
        f"Total quantity sold for {label}: {total:,} unit(s). "
        f"{'Lowest' if plan.ascending else 'Highest'} by quantity: "
        f"{items[0]['name']} with {items[0]['quantity']:,} unit(s).")
    shown = items[:20]
    result["chart"] = {
        "type": "bar", "title": f"Quantity sold by {plan.dimension}",
        "data": [{"label": item["name"], "value": item["quantity"]}
                 for item in shown[:10]]}
    result["table"] = {
        "columns": [DIMENSION_LABELS[plan.dimension], "Quantity sold",
                    "Revenue", "Counted order rows"],
        "rows": [[item["name"], item["quantity"], item["revenue"],
                  item["orders"]] for item in shown]}
    return result


def _order_extreme(result, plan, rows, roles, anchor, label):
    if not roles.get("revenue"):
        result["facts"].append(_unavailable("revenue", {}))
        return result
    _, date_from, date_to = resolve_range(plan.time_range, anchor)
    frame, net = _counted_frame(rows, roles, date_from, date_to,
                                 plan.category)
    if frame.empty:
        result["facts"].append(
            f"No counted orders were found for {label}.")
        return result
    work = frame.assign(_net=net.values)
    index = work["_net"].idxmax() if plan.extreme == "max" \
        else work["_net"].idxmin()
    row = work.loc[index]
    word = "biggest" if plan.extreme == "max" else "smallest"
    details = []
    for role, name in (("order_id", "order"), ("customer", "customer"),
                       ("product", "product"), ("category", "category"),
                       ("date", "date"), ("status", "status")):
        if roles.get(role) and pd.notna(row.get(roles[role])):
            details.append(f"{name} {row[roles[role]]}")
    result["facts"].append(
        f"The {word} counted order for {label} is "
        f"{money(float(row['_net']))} (net of discount and refund)"
        + (f": {', '.join(details)}." if details else "."))
    result["chart"] = {"type": "kpi",
                       "title": f"{word.title()} order",
                       "data": [{"label": label,
                                 "value": round(float(row['_net']), 2)}]}
    result["table"] = {
        "columns": ["Field", "Value"],
        "rows": [["Net amount", round(float(row['_net']), 2)]]
        + [[name.title(), str(row[roles[role]])]
           for role, name in (("order_id", "order"),
                              ("customer", "customer"),
                              ("product", "product"),
                              ("category", "category"),
                              ("date", "date"), ("status", "status"))
           if roles.get(role) and pd.notna(row.get(roles[role]))]}
    return result


def _status_count(result, plan, rows, roles, anchor, label):
    if not roles.get("status"):
        result["facts"].append(
            "This data has no status column, so order statuses cannot "
            "be counted.")
        return result
    _, date_from, date_to = resolve_range(plan.time_range, anchor)
    frame, _net = _counted_frame(rows, roles, date_from, date_to,
                                  plan.category, counted_only=False)
    if frame.empty:
        result["facts"].append(f"No rows were found for {label}.")
        return result
    status_text = frame[roles["status"]].astype(str).str.strip().str.lower()
    wanted = STATUS_SYNONYMS.get(plan.status, {plan.status})
    matched = frame[status_text.isin(wanted)]
    if roles.get("order_id") and not matched.empty:
        count = int(matched[roles["order_id"]].dropna().nunique())
        count_label = "distinct order(s)"
    else:
        count = len(matched)
        count_label = "order row(s)"
    fact = (f"There are {count} {plan.status} {count_label} "
            f"for {label}.")
    if roles.get("revenue") and not matched.empty:
        gross = pd.to_numeric(matched[roles["revenue"]],
                              errors="coerce").fillna(0.0).sum()
        fact += (f" The amount on those orders is {money(gross)} "
                 "(amount column total, before discount and refund).")
    result["facts"].append(fact)
    breakdown = status_text.value_counts()
    result["table"] = {
        "columns": ["Status", "Order rows"],
        "rows": [[str(name), int(count)]
                 for name, count in breakdown.items()]}
    result["chart"] = {
        "type": "bar", "title": "Orders by status",
        "data": [{"label": str(name), "value": int(count)}
                 for name, count in breakdown.items()]}
    if plan.status in ("cancelled", "refunded", "pending", "failed"):
        result["patterns"].append(
            f"{plan.status.title()} orders are excluded from counted "
            "revenue on the dashboard and in analyst answers.")
    return result


def _data_overview(result, plan, rows, roles, anchor, summary):
    frame = pd.DataFrame(rows)
    columns = list(frame.columns)
    result["period_label"] = "Whole data source"
    date_text = "no date column"
    if roles.get("date") and not frame.empty:
        dates = pd.to_datetime(frame[roles["date"]], errors="coerce",
                               format="mixed")
        if dates.notna().any():
            date_text = (f"{dates.min().date().isoformat()} to "
                         f"{dates.max().date().isoformat()}")
    counts = {}
    for dimension in ("product", "customer", "category"):
        counts[dimension] = len(_distinct_values(rows, roles, dimension))
    revenue = summary["total_revenue"]
    result["facts"].append(
        f"This file has {len(rows)} row(s) and {len(columns)} "
        f"column(s): {', '.join(columns)}. Date range: {date_text}.")
    result["facts"].append(
        f"It contains {counts['product']} product(s), "
        f"{counts['customer']} customer(s), and {counts['category']} "
        f"category(ies). Counted revenue is "
        + ("not available (no revenue column)." if revenue is None
           else f"{money(revenue)} from {summary['total_orders']} "
                "counted order(s)."))
    table_rows = [["Rows", len(rows)], ["Columns", len(columns)],
                  ["Date range", date_text],
                  ["Products", counts["product"]],
                  ["Customers", counts["customer"]],
                  ["Categories", counts["category"]],
                  ["Counted orders", summary["total_orders"]],
                  ["Counted revenue", revenue]]
    if roles.get("status") and not frame.empty:
        breakdown = frame[roles["status"]].astype(str).str.strip() \
            .str.lower().value_counts()
        for name, count in breakdown.items():
            table_rows.append([f"Status: {name}", int(count)])
    result["table"] = {"columns": ["Item", "Value"], "rows": table_rows}
    if summary["monthly_revenue_trend"]:
        result["chart"] = {
            "type": "line", "title": "Monthly revenue",
            "data": [{"label": item["month"], "value": item["revenue"]}
                     for item in summary["monthly_revenue_trend"]]}
    result["next_steps"].append(
        "Ask about revenue, top or worst products, quantity sold, "
        "cancelled orders, or a forecast — all calculated from this "
        "same file.")
    return result


def _fmt_units(value):
    if value is None:
        return "not available"
    return f"{value:,}" if isinstance(value, int) else f"{value:,.2f}"


def format_inventory_result(result, plan, inventory):
    """Answer text/table/chart for a store/warehouse question."""
    result["period_label"] = "Current stock in this data"
    if not inventory.get("available"):
        result["facts"].extend(inventory.get("notes") or [
            "This data source has no stock column, so warehouse "
            "stock cannot be calculated from it."])
        result["next_steps"].append(
            "Upload a store/warehouse file with product and stock "
            "columns (for example product_name, stock, warehouse, "
            "reorder_level, unit_cost) and ask again.")
        return result
    view = getattr(plan, "inventory_view", "overview")
    warehouses = inventory["stock_by_warehouse"]
    if view == "warehouse" and getattr(plan, "warehouse_name", None):
        wanted = plan.warehouse_name.strip().lower()
        match = [w for w in warehouses
                 if wanted in w["name"].lower()
                 or w["name"].lower() in wanted]
        if not match:
            names = ", ".join(w["name"] for w in warehouses) \
                or "none in this file"
            result["facts"].append(
                f"No warehouse matching '{plan.warehouse_name}' was "
                f"found. Warehouses in this data: {names}.")
            return result
        for entry in match:
            result["facts"].append(
                f"{entry['name']}: {_fmt_units(entry['units'])} "
                f"unit(s) in stock across {entry['items']} item "
                "row(s)"
                + (f", stock value {money(entry['value'])}."
                   if entry["value"] is not None else "."))
        result["table"] = {
            "columns": ["Warehouse", "Units in stock", "Item rows"],
            "rows": [[w["name"], w["units"], w["items"]]
                     for w in match]}
        return result
    if view == "low_stock":
        items = inventory["low_stock_items"]
        result["facts"].append(
            f"{inventory['low_stock_count']} item(s) are low on "
            f"stock. {inventory['low_stock_rule']}")
        if items:
            result["table"] = {
                "columns": ["Product", "Warehouse", "Stock",
                            "Reorder level"],
                "rows": [[i["product"], i["warehouse"], i["stock"],
                          i["reorder_level"]] for i in items]}
        result["next_steps"].append(
            "Ask what you should reorder to see suggested quantities "
            "based on market demand.")
        return result
    if view == "out_of_stock":
        items = inventory["out_of_stock_items"]
        result["facts"].append(
            f"{inventory['out_of_stock_count']} item(s) are out of "
            "stock (stock at or below 0).")
        if items:
            result["table"] = {
                "columns": ["Product", "Warehouse", "Stock"],
                "rows": [[i["product"], i["warehouse"], i["stock"]]
                         for i in items]}
        return result
    if view == "stock_value":
        if inventory["stock_value"] is None:
            result["facts"].append(
                "Stock value is not available: this file has no unit "
                "cost/price column, so stock cannot be valued.")
        else:
            result["facts"].append(
                f"Total stock value: {money(inventory['stock_value'])}"
                f" ({_fmt_units(inventory['total_units_in_stock'])} "
                "unit(s) at their unit cost/price).")
        return result
    if view == "product_stock" and getattr(plan, "item_name", None):
        wanted = plan.item_name.strip().lower()
        match = [entry for entry in inventory.get("products", [])
                 if wanted in entry["name"].lower()
                 or entry["name"].lower() in wanted]
        if not match:
            names = ", ".join(entry["name"] for entry in
                              inventory.get("products", [])[:10])
            result["facts"].append(
                f"No product matching '{plan.item_name}' was found "
                f"in stock data. Products include: {names}.")
            return result
        for entry in match:
            result["facts"].append(
                f"{entry['name']}: {_fmt_units(entry['units'])} "
                "unit(s) in stock"
                + (f", stock value {money(entry['value'])}."
                   if entry["value"] is not None else "."))
        result["table"] = {
            "columns": ["Product", "Units in stock", "Item rows",
                        "Stock value"],
            "rows": [[e["name"], e["units"], e["items"], e["value"]]
                     for e in match]}
        return result
    # Overview (also "how much product in warehouse / in my store").
    result["facts"].append(
        f"Total stock: {_fmt_units(inventory['total_units_in_stock'])}"
        f" unit(s) of {inventory['total_products']} product(s) "
        f"across {inventory['total_items']} item row(s).")
    if inventory["stock_value"] is not None:
        result["facts"].append(
            f"Stock value: {money(inventory['stock_value'])}.")
    result["facts"].append(
        f"Low stock: {inventory['low_stock_count']} item(s). "
        f"Out of stock: {inventory['out_of_stock_count']} item(s). "
        f"{inventory['low_stock_rule']}")
    if warehouses:
        result["chart"] = {
            "type": "bar", "title": "Units in stock by warehouse",
            "data": [{"label": w["name"], "value": float(w["units"])}
                     for w in warehouses[:10]]}
        result["table"] = {
            "columns": ["Warehouse", "Units in stock", "Item rows",
                        "Stock value"],
            "rows": [[w["name"], w["units"], w["items"], w["value"]]
                     for w in warehouses]}
    result["next_steps"].append(
        "Ask which products are low stock, or what you should "
        "reorder based on market demand.")
    return result


def _demand_table(products):
    return {
        "columns": ["Product", "Avg monthly demand", "Trend",
                    "Next month estimate", "Current stock",
                    "Stock cover (days)", "Reorder suggestion"],
        "rows": [[p["product"], p["average_monthly_demand"],
                  p["demand_trend"],
                  p["next_month_demand_estimate"],
                  p["current_stock"], p["stock_cover_days"],
                  p["reorder_suggestion"]] for p in products]}


def format_demand_result(result, plan, demand):
    """Answer text/table/chart for a market-demand question."""
    result["period_label"] = "Market demand from sales history"
    view = getattr(plan, "demand_view", "overview")
    products = demand["products"]
    if view == "product_demand" and getattr(plan, "item_name", None):
        wanted = plan.item_name.strip().lower()
        match = [p for p in products
                 if wanted in p["product"].lower()
                 or p["product"].lower() in wanted]
        if not demand["has_sales"]:
            result["facts"].extend(demand["notes"])
            return result
        if not match:
            names = ", ".join(p["product"] for p in products[:10])
            result["facts"].append(
                f"No product matching '{plan.item_name}' was found "
                f"in the sales data. Products include: {names}.")
            return result
        for p in match:
            change = (f" ({p['demand_change_percent']:+.1f}% recent "
                      "vs earlier)"
                      if p["demand_change_percent"] is not None
                      else "")
            result["facts"].append(
                f"Market demand for {p['product']}: average "
                f"{_fmt_units(p['average_monthly_demand'])} unit(s) "
                f"per month over {demand['month_count']} month(s); "
                f"recent 3-month average "
                f"{_fmt_units(p['recent_3_month_average'])}; trend "
                f"{p['demand_trend']}{change}.")
            result["facts"].append(
                f"Next-month demand estimate: "
                f"{_fmt_units(p['next_month_demand_estimate'])} "
                f"unit(s) ({p['estimate_method']}). This is an "
                "estimate, not a guarantee.")
            if p["current_stock"] is not None:
                cover = (f" Stock cover about "
                         f"{p['stock_cover_days']} day(s)."
                         if p["stock_cover_days"] is not None
                         else "")
                result["facts"].append(
                    f"Current stock: "
                    f"{_fmt_units(p['current_stock'])} unit(s)."
                    f"{cover} Reorder suggestion: "
                    f"{p['reorder_suggestion']} unit(s) "
                    "(suggestion, not a purchase order).")
            else:
                result["facts"].append(
                    "Current stock is not available: no inventory "
                    "file with a stock column was joined.")
        result["table"] = _demand_table(match)
        return result
    if not demand["has_sales"]:
        result["facts"].extend(demand["notes"])
        if demand["total_units_in_stock"] is not None:
            result["facts"].append(
                "Stock on hand is "
                f"{_fmt_units(demand['total_units_in_stock'])} "
                "unit(s); demand needs sales history.")
        return result
    if view in ("rising", "falling"):
        names = demand["rising_products"] if view == "rising" \
            else demand["falling_products"]
        chosen = [p for p in products if p["product"] in names]
        result["facts"].append(
            f"{len(names)} product(s) have {view} demand (recent "
            "3-month average vs earlier months, beyond +/-10%): "
            + (", ".join(names) if names else "none") + ".")
        if chosen:
            result["table"] = _demand_table(chosen)
        return result
    if view == "finishing_soon":
        finishing = demand["finishing_soon"]
        if not demand["has_inventory"]:
            result["facts"].append(
                "Stock cover cannot be calculated: no inventory "
                "file with a stock column is available to join "
                "with demand.")
            return result
        result["facts"].append(
            f"{len(finishing)} product(s) will finish within about "
            "one month at their average monthly demand.")
        if finishing:
            result["table"] = _demand_table(finishing)
            first = finishing[0]
            result["patterns"].append(
                f"Soonest: {first['product']} with "
                f"{_fmt_units(first['current_stock'])} unit(s) in "
                f"stock, about {first['stock_cover_days']} day(s) "
                "of cover.")
        return result
    if view == "reorder":
        suggestions = demand["reorder_suggestions"]
        if not demand["has_inventory"]:
            result["facts"].append(
                "Reorder quantities need current stock. No "
                "inventory file with a stock column is available, "
                "so only demand can be shown.")
            if products:
                result["table"] = _demand_table(products[:10])
            return result
        result["facts"].append(
            f"{len(suggestions)} product(s) have a reorder "
            "suggestion for next month (next-month demand estimate "
            "+ reorder-level buffer - current stock). These are "
            "suggestions to consider, not purchase orders.")
        if suggestions:
            result["table"] = _demand_table(suggestions)
        return result
    # Overview: top demand products + trend summary.
    result["facts"].append(
        f"Market demand over {demand['month_count']} month(s) of "
        "sales history, by average units sold per month.")
    if products:
        top = products[0]
        result["facts"].append(
            f"Highest demand: {top['product']} at "
            f"{_fmt_units(top['average_monthly_demand'])} unit(s) "
            "per month on average.")
        result["chart"] = {
            "type": "bar", "title": "Average monthly demand (units)",
            "data": [{"label": p["product"],
                      "value": float(p["average_monthly_demand"] or 0)}
                     for p in products[:10]]}
        result["table"] = _demand_table(products[:10])
    if demand["rising_products"]:
        result["patterns"].append(
            "Rising demand: "
            + ", ".join(demand["rising_products"]) + ".")
    if demand["falling_products"]:
        result["patterns"].append(
            "Falling demand: "
            + ", ".join(demand["falling_products"]) + ".")
    if demand["total_units_in_stock"] is not None:
        result["facts"].append(
            "Total stock in warehouse/store: "
            f"{_fmt_units(demand['total_units_in_stock'])} unit(s).")
    else:
        result["patterns"].append(
            "Warehouse stock is not available: upload an inventory "
            "file to join stock cover with demand.")
    result["next_steps"].append(
        "Ask which product will finish soon, or what you should "
        "reorder next month.")
    return result
