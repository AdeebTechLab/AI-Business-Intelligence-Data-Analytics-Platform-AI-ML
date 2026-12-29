"""Store/warehouse inventory analytics from uploaded rows.

Works on any data source whose columns include a stock role (stock,
quantity_on_hand, units_in_stock, ...). Every number is calculated
from the uploaded rows; missing columns produce nulls plus a note,
never an invented value. Low stock means stock at or below the row's
reorder level when the file has one, otherwise at or below the
disclosed default of 5 units. Out of stock (stock <= 0) is counted
separately from low stock.
"""
import pandas as pd

from app.core.errors import ApiError
from app.repositories.repositories import DataSources, DatasetRows
from app.services.data_service import classify_dataset, detect_roles

DEFAULT_LOW_STOCK = 5
MAX_LISTED_ITEMS = 50


def _clean_number(value):
    number = float(value)
    return int(number) if number == int(number) else round(number, 2)


def _roles(rows, roles):
    columns = list(pd.DataFrame(rows).columns) if rows else []
    if roles is None:
        return detect_roles(columns)
    if columns:
        return {role: (col if col in columns else None)
                for role, col in roles.items()}
    return roles


def compute_inventory(rows, roles=None):
    """Pure inventory calculation over row dicts; hand-checkable."""
    roles = _roles(rows, roles)
    kind = classify_dataset(roles)
    notes = []
    base = {
        "available": False,
        "dataset_kind": kind,
        "columns_used": {role: col for role, col in roles.items()
                         if col},
        "notes": notes,
    }
    if not roles.get("stock"):
        notes.append(
            "This data source has no stock column (for example stock, "
            "quantity_on_hand, or units_in_stock), so store/warehouse "
            "inventory cannot be calculated from it. A sales file "
            "records what was sold, not stock on hand.")
        return base
    df = pd.DataFrame(rows)
    if df.empty:
        notes.append("This data source has no rows.")
        return {**base, "available": True, "total_products": 0,
                "total_items": 0, "total_units_in_stock": 0,
                "stock_value": None, "low_stock_count": 0,
                "low_stock_items": [], "out_of_stock_count": 0,
                "out_of_stock_items": [], "stock_by_warehouse": [],
                "products": [],
                "stock_by_category": [],
                "low_stock_rule": _low_stock_rule(roles)}

    stock = pd.to_numeric(df[roles["stock"]], errors="coerce")
    unreadable = int(stock.isna().sum())
    if unreadable:
        notes.append(f"{unreadable} row(s) have no readable "
                     f"{roles['stock']} value and were left out of "
                     "stock totals.")
    work = df.assign(_stock=stock).dropna(subset=["_stock"]).copy()

    if roles.get("reorder_level"):
        reorder = pd.to_numeric(work[roles["reorder_level"]],
                                errors="coerce")
        work["_threshold"] = reorder.fillna(DEFAULT_LOW_STOCK)
        missing = int(reorder.isna().sum())
        if missing:
            notes.append(
                f"{missing} row(s) have no reorder level; the default "
                f"low-stock level of {DEFAULT_LOW_STOCK} units was "
                "used for them.")
    else:
        work["_threshold"] = DEFAULT_LOW_STOCK

    if roles.get("unit_cost"):
        cost = pd.to_numeric(work[roles["unit_cost"]], errors="coerce")
        missing_cost = int(cost.isna().sum())
        if missing_cost:
            notes.append(f"{missing_cost} row(s) have no readable "
                         f"{roles['unit_cost']} value and added 0 to "
                         "stock value.")
        work["_value"] = work["_stock"] * cost.fillna(0.0)
        stock_value = round(float(work["_value"].sum()), 2)
    else:
        work["_value"] = 0.0
        stock_value = None
        notes.append("No unit cost/price column: stock value is "
                     "unavailable for this data source.")

    def item_list(frame):
        items = []
        for _, row in frame.head(MAX_LISTED_ITEMS).iterrows():
            items.append({
                "product": str(row[roles["product"]])
                if roles.get("product") else None,
                "warehouse": str(row[roles["warehouse"]])
                if roles.get("warehouse")
                and pd.notna(row[roles["warehouse"]]) else None,
                "category": str(row[roles["category"]])
                if roles.get("category")
                and pd.notna(row[roles["category"]]) else None,
                "stock": _clean_number(row["_stock"]),
                "reorder_level": _clean_number(row["_threshold"]),
            })
        return items

    low = work[(work["_stock"] > 0)
               & (work["_stock"] <= work["_threshold"])] \
        .sort_values("_stock")
    out = work[work["_stock"] <= 0].sort_values("_stock")

    def grouped(role):
        if not roles.get(role):
            return []
        frame = work.dropna(subset=[roles[role]])
        if frame.empty:
            return []
        agg = frame.groupby(roles[role]).agg(
            units=("_stock", "sum"), item_rows=("_stock", "size"),
            value=("_value", "sum"))
        agg = agg.sort_values("units", ascending=False)
        return [{"name": str(name),
                 "units": _clean_number(row.units),
                 "items": int(row.item_rows),
                 "value": round(float(row.value), 2)
                 if stock_value is not None else None}
                for name, row in agg.iterrows()]

    total_products = int(work[roles["product"]].dropna().nunique()) \
        if roles.get("product") else int(len(work))
    if not roles.get("product"):
        notes.append("No product column: each row is counted as one "
                     "item.")
    return {
        **base,
        "available": True,
        "total_products": total_products,
        "total_items": int(len(work)),
        "total_units_in_stock": _clean_number(work["_stock"].sum()),
        "stock_value": stock_value,
        "low_stock_count": int(len(low)),
        "low_stock_items": item_list(low),
        "out_of_stock_count": int(len(out)),
        "out_of_stock_items": item_list(out),
        "stock_by_warehouse": grouped("warehouse"),
        "products": grouped("product")[:100],
        "stock_by_category": grouped("category"),
        "low_stock_rule": _low_stock_rule(roles),
    }


def _low_stock_rule(roles):
    if roles.get("reorder_level"):
        return ("Low stock: stock above 0 and at or below the row's "
                f"{roles['reorder_level']} (default "
                f"{DEFAULT_LOW_STOCK} when missing). Out of stock: "
                "stock at or below 0.")
    return (f"Low stock: stock above 0 and at or below "
            f"{DEFAULT_LOW_STOCK} units (no reorder-level column in "
            "this file). Out of stock: stock at or below 0.")


def get_inventory(db, org, source_id):
    source = DataSources(db).by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found",
                       "Data source not found.")
    rows = DatasetRows(db).all_rows(org["_id"], source["_id"])
    roles = (source.get("profile") or {}).get("roles")
    result = compute_inventory(rows, roles=roles)
    result["source_id"] = str(source["_id"])
    result["source_name"] = source["name"]
    return result
