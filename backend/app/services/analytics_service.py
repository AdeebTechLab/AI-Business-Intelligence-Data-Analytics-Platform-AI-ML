"""Deterministic KPI calculation from stored rows.

Every number here is computed with pandas from the organization's own
uploaded rows. Missing columns produce null metrics plus a note in
calculation_context, never an invented value.
"""
import pandas as pd

from app.core.errors import ApiError
from app.repositories.repositories import DataSources, DatasetRows
from app.services.data_service import detect_roles

COMPLETED_STATUSES = {"completed", "complete", "paid", "delivered",
                      "shipped", "success", "succeeded"}


def _money(value):
    return round(float(value), 2)


def _parse_filter_date(value, field):
    if value is None or value == "":
        return None
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ApiError(422, "invalid_date",
                       f"{field} must be a valid date, for example 2026-01-31.")
    return pd.Timestamp(parsed).normalize()


def compute_summary(rows, roles=None, date_from=None, date_to=None, category=None):
    """Pure calculation over row dicts; unit-tested with hand-checked data."""
    start = _parse_filter_date(date_from, "date_from")
    end = _parse_filter_date(date_to, "date_to")
    if start is not None and end is not None and start > end:
        raise ApiError(422, "invalid_date_range",
                       "date_from must not be after date_to.")
    df = pd.DataFrame(rows)
    columns = list(df.columns)
    if roles is None:
        roles = detect_roles(columns)
    elif columns:
        roles = {role: (col if col in columns else None)
                 for role, col in roles.items()}
    # With zero rows there are no columns to check against; trust the
    # stored profile roles so empty data returns zeros, not nulls.
    notes = []
    rows_in_source = len(df)

    if not df.empty and (start is not None or end is not None):
        if roles.get("date"):
            dates = pd.to_datetime(df[roles["date"]], errors="coerce", format="mixed")
            mask = pd.Series(True, index=df.index)
            if start is not None:
                mask &= dates >= start
            if end is not None:
                mask &= dates < end + pd.offsets.Day(1)
            bad = int(dates.isna().sum())
            if bad:
                notes.append(f"{bad} row(s) have no readable date and were "
                             "left out by the date filter.")
            df = df[mask]
        else:
            notes.append("Date filter was not applied: this data has no date column.")
    if not df.empty and category:
        if roles.get("category"):
            mask = df[roles["category"]].astype(str).str.strip().str.lower() \
                == str(category).strip().lower()
            df = df[mask]
        else:
            notes.append("Category filter was not applied: this data has no "
                         "category column.")

    rows_total = len(df)

    statuses_excluded = {}
    counted = df
    if not df.empty and roles.get("status"):
        status_text = df[roles["status"]].astype(str).str.strip()
        is_counted = status_text.str.lower().isin(COMPLETED_STATUSES)
        excluded = status_text[~is_counted]
        statuses_excluded = {str(k): int(v)
                             for k, v in excluded.value_counts().items()}
        counted = df[is_counted]
    elif not df.empty:
        notes.append("No status column: every row was counted.")
    rows_counted = len(counted)

    revenue_col = roles.get("revenue")
    net = None
    if revenue_col and not counted.empty:
        net = pd.to_numeric(counted[revenue_col], errors="coerce")
        unreadable = int(net.isna().sum())
        if unreadable:
            notes.append(f"{unreadable} counted row(s) have no readable "
                         f"{revenue_col} value and added 0 to revenue.")
        net = net.fillna(0.0)
        for role in ("discount", "refund"):
            if roles.get(role):
                net = net - pd.to_numeric(counted[roles[role]],
                                          errors="coerce").fillna(0.0)
    elif revenue_col:
        net = pd.Series(dtype=float)
    else:
        notes.append("No revenue/amount column was found, so revenue metrics "
                     "are unavailable for this data source.")

    if revenue_col:
        total_revenue = _money(net.sum()) if rows_counted else 0.0
    else:
        total_revenue = None

    if roles.get("order_id") and rows_counted:
        total_orders = int(counted[roles["order_id"]].dropna().nunique())
    else:
        total_orders = rows_counted
        if rows_counted:
            notes.append("No order id column: each counted row is one order.")
    if roles.get("customer"):
        total_customers = int(counted[roles["customer"]].dropna().nunique()) \
            if rows_counted else 0
    else:
        total_customers = None
        notes.append("No customer column: customer metrics are unavailable.")
    if total_revenue is None:
        average_order_value = None
    elif total_orders:
        average_order_value = _money(total_revenue / total_orders)
    else:
        average_order_value = 0.0

    work = counted.copy()
    if net is not None and rows_counted:
        work["_net_revenue"] = net.values

    monthly_trend = []
    if roles.get("date") and net is not None and rows_counted:
        dates = pd.to_datetime(work[roles["date"]], errors="coerce", format="mixed")
        bad = int(dates.isna().sum())
        if bad:
            notes.append(f"{bad} counted row(s) have no readable date and are "
                         "not in the monthly trend.")
        grouped = work.assign(_month=dates.dt.strftime("%Y-%m")) \
            .dropna(subset=["_month"]).groupby("_month")["_net_revenue"].sum()
        monthly_trend = [{"month": m, "revenue": _money(v)}
                         for m, v in sorted(grouped.items())]
    elif net is not None and not roles.get("date"):
        notes.append("No date column: monthly trend is unavailable.")

    def grouped_revenue(role, limit=None):
        if not roles.get(role) or net is None or not rows_counted:
            return []
        frame = work.dropna(subset=[roles[role]])
        if frame.empty:
            return []
        agg = frame.groupby(roles[role]).agg(
            revenue=("_net_revenue", "sum"), rows=("_net_revenue", "size"))
        agg = agg.sort_values("revenue", ascending=False)
        if limit:
            agg = agg.head(limit)
        return [{"name": str(name), "revenue": _money(row.revenue),
                 "orders": int(row.rows)} for name, row in agg.iterrows()]

    top_products = grouped_revenue("product", limit=6)
    if net is not None and not roles.get("product"):
        notes.append("No product column: top products are unavailable.")
    revenue_by_category = grouped_revenue("category")
    if net is not None and not roles.get("category"):
        notes.append("No category column: revenue by category is unavailable.")

    top_customers, repeat_rate = [], None
    if roles.get("customer") and rows_counted:
        frame = work.dropna(subset=[roles["customer"]])
        if not frame.empty:
            if roles.get("order_id"):
                orders_per = frame.groupby(roles["customer"])[roles["order_id"]] \
                    .nunique()
            else:
                orders_per = frame.groupby(roles["customer"]).size()
            if total_customers:
                repeat_rate = round(float((orders_per > 1).sum())
                                    / total_customers, 4)
            if net is not None:
                top_customers = grouped_revenue("customer", limit=5)

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "total_customers": total_customers,
        "average_order_value": average_order_value,
        "monthly_revenue_trend": monthly_trend,
        "top_products": top_products,
        "revenue_by_category": revenue_by_category,
        "customer_activity": {
            "top_customers": top_customers,
            "repeat_customer_rate": repeat_rate,
        },
        "calculation_context": {
            "rows_in_source": rows_in_source,
            "rows_total": rows_total,
            "rows_counted": rows_counted,
            "statuses_excluded": statuses_excluded,
            "columns_used": {role: col for role, col in roles.items() if col},
            "date_range_applied": {
                "date_from": start.date().isoformat() if start is not None else None,
                "date_to": end.date().isoformat() if end is not None else None,
            },
            "category_applied": category or None,
            "notes": notes,
        },
    }


def get_summary(db, org, source_id, date_from=None, date_to=None, category=None):
    source = DataSources(db).by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found", "Data source not found.")
    rows = DatasetRows(db).all_rows(org["_id"], source["_id"])
    roles = (source.get("profile") or {}).get("roles")
    summary = compute_summary(rows, roles=roles, date_from=date_from,
                              date_to=date_to, category=category)
    summary["source_id"] = str(source["_id"])
    summary["source_name"] = source["name"]
    return summary


def revenue_series(rows, roles=None):
    """Counted net revenue per month and per day, same revenue rule.

    Months between the first and last counted month with no counted
    orders are real zeros, so they are filled in; forecasting on a
    series with silent gaps would overstate the trend.
    Returns (monthly, daily, notes) where monthly is
    [{month, revenue}] and daily is [{date, revenue}].
    """
    df = pd.DataFrame(rows)
    columns = list(df.columns)
    if roles is None:
        roles = detect_roles(columns)
    elif columns:
        roles = {role: (col if col in columns else None)
                 for role, col in roles.items()}
    notes = []
    if df.empty or not roles.get("date") or not roles.get("revenue"):
        if not roles.get("date"):
            notes.append("No date column: a time series is unavailable.")
        if not roles.get("revenue"):
            notes.append("No revenue/amount column: a revenue series is "
                         "unavailable.")
        return [], [], notes
    if roles.get("status"):
        counted = df[roles["status"]].astype(str).str.strip().str.lower() \
            .isin(COMPLETED_STATUSES)
        df = df[counted]
    if df.empty:
        return [], [], notes + ["No counted orders in this data source."]
    net = pd.to_numeric(df[roles["revenue"]], errors="coerce").fillna(0.0)
    for role in ("discount", "refund"):
        if roles.get(role):
            net = net - pd.to_numeric(df[roles[role]],
                                      errors="coerce").fillna(0.0)
    dates = pd.to_datetime(df[roles["date"]], errors="coerce", format="mixed")
    work = pd.DataFrame({"date": dates, "net": net.values}).dropna(
        subset=["date"])
    if work.empty:
        return [], [], notes + ["No counted rows have a readable date."]
    daily_grouped = work.groupby(work["date"].dt.strftime("%Y-%m-%d"))["net"] \
        .sum()
    daily = [{"date": day, "revenue": _money(value)}
             for day, value in sorted(daily_grouped.items())]
    monthly_grouped = work.groupby(work["date"].dt.to_period("M"))["net"].sum()
    full_index = pd.period_range(monthly_grouped.index.min(),
                                 monthly_grouped.index.max(), freq="M")
    monthly_grouped = monthly_grouped.reindex(full_index, fill_value=0.0)
    monthly = [{"month": str(period), "revenue": _money(value)}
               for period, value in monthly_grouped.items()]
    return monthly, daily, notes
