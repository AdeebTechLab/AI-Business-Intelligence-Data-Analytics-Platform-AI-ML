"""File upload, validation, profiling, and org-scoped storage.

Uploaded rows are stored in MongoDB (dataset_rows). Nothing is invented:
every profile value is measured from the uploaded file itself.
"""
import io
import math
import re
from datetime import date, datetime

import pandas as pd

from app.core.errors import ApiError
from app.repositories.repositories import Audit, DataSources, DatasetRows, now
from app.services.serializers import data_source_out

# Column roles, in priority order. Specific roles (refund/discount) come
# before the general revenue role so "refund_amount" is never read as revenue.
ROLE_PATTERNS = [
    ("refund", ["refund", "refund_amount", "refunded_amount", "returns_amount"]),
    ("discount", ["discount", "discount_amount", "discounts"]),
    # Store/warehouse inventory roles come before the general sales
    # roles, so "quantity_on_hand" is stock (not quantity sold),
    # "unit_price" is a unit cost (not revenue), and "expiry_date" is
    # not read as the order date.
    ("expiry", ["expiry", "expiry_date", "expiration_date", "expire_date",
                "best_before"]),
    ("stock", ["stock", "stock_quantity", "quantity_on_hand", "qty_on_hand",
               "on_hand", "inventory", "inventory_quantity",
               "units_in_stock", "current_stock", "available_stock",
               "stock_level", "stock_qty", "closing_stock"]),
    ("warehouse", ["warehouse", "warehouse_name", "store", "store_name",
                   "location", "branch", "godown", "warehouse_location"]),
    ("reorder_level", ["reorder_level", "reorder_point", "min_stock",
                       "minimum_stock", "low_stock_level", "reorder_qty",
                       "reorder_quantity"]),
    ("unit_cost", ["unit_cost", "cost_price", "purchase_price",
                   "unit_price", "price", "cost"]),
    ("supplier", ["supplier", "supplier_name", "vendor", "vendor_name"]),
    ("status", ["status", "order_status", "payment_status", "state"]),
    ("date", ["date", "order_date", "transaction_date", "created_at",
              "sale_date", "purchase_date", "timestamp"]),
    ("order_id", ["order_id", "orderid", "order_number", "order_no",
                  "invoice_id", "invoice_number", "transaction_id"]),
    ("customer", ["customer", "customer_id", "customer_name", "customer_email",
                  "client", "client_name", "buyer", "buyer_name"]),
    ("product", ["product", "product_name", "product_id", "item", "item_name", "sku"]),
    ("category", ["category", "product_category", "department", "segment"]),
    ("quantity", ["quantity", "qty", "units", "units_sold", "count"]),
    ("revenue", ["revenue", "total_revenue", "net_revenue", "amount",
                 "total_amount", "net_amount", "gross_amount", "order_total",
                 "sales", "total_sales", "total", "price_total"]),
]
ALL_ROLES = [role for role, _ in ROLE_PATTERNS]


def safe_filename(filename):
    """Keep only the plain file name from an upload.

    Browsers and tools can send paths like ../../evil.csv or
    C:\\folder\\evil.csv. We never write uploads to disk, but the stored
    name is shown back and used for labels, so drop every directory
    part and control character before it is stored anywhere.
    """
    name = str(filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    return name.strip(".")


def _norm_header(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def detect_roles(columns):
    """Map each role to at most one column, by header name.

    Exact header matches win first; then a contains match is tried, so
    "total_amount_usd" can still be revenue while "unit_price" cannot.
    """
    normalized = {col: _norm_header(col) for col in columns}
    roles = {role: None for role in ALL_ROLES}
    used = set()
    for exact in (True, False):
        for role, patterns in ROLE_PATTERNS:
            if roles[role] is not None:
                continue
            for col in columns:
                if col in used:
                    continue
                head = normalized[col]
                hit = head in patterns if exact else any(
                    head == p or head.startswith(p + "_") or head.endswith("_" + p)
                    for p in patterns)
                if hit:
                    roles[role] = col
                    used.add(col)
                    break
    return roles


def _clean_columns(df):
    seen, names = {}, []
    for i, raw in enumerate(df.columns):
        name = " ".join(str(raw).split()) or f"column_{i + 1}"
        if name.lower().startswith("unnamed"):
            name = f"column_{i + 1}"
        base, n = name, 2
        while name in seen:
            name = f"{base}_{n}"
            n += 1
        seen[name] = True
        names.append(name)
    df.columns = names
    return df


def classify_dataset(roles):
    """Sales, inventory, or mixed, from detected column roles.

    A stock column means the file describes a store/warehouse. Sales
    signals (revenue, orders, customers, order status) alongside stock
    make it mixed; stock without sales signals is inventory. Anything
    else keeps the original sales behaviour.
    """
    has_stock = bool(roles.get("stock"))
    has_sales = any(roles.get(role) for role in
                    ("revenue", "order_id", "customer", "status"))
    if has_stock and has_sales:
        return "mixed"
    if has_stock:
        return "inventory"
    return "sales"


def _pdf_cell(value):
    """Clean one extracted PDF cell; numbers become real numbers."""
    if value is None:
        return None
    text = " ".join(str(value).split()).strip()
    if not text:
        return None
    numeric = text.replace(",", "").strip()
    try:
        number = float(numeric)
    except ValueError:
        return text
    return int(number) if number == int(number) else number


def _table_to_frame(table):
    rows = [[_pdf_cell(cell) for cell in row] for row in table]
    rows = [row for row in rows
            if any(cell is not None for cell in row)]
    if len(rows) < 2:
        return None
    width = max(len(row) for row in rows)
    if width < 2:
        return None
    rows = [row + [None] * (width - len(row)) for row in rows]
    header = [str(cell) if cell is not None else ""
              for cell in rows[0]]
    # A header row should mostly be words, not numbers; otherwise this
    # is probably a layout grid, not a data table.
    word_cells = sum(1 for cell in rows[0]
                     if isinstance(cell, str) and cell)
    if word_cells < max(1, width // 2):
        return None
    return pd.DataFrame(rows[1:], columns=header)


def _parse_pdf(content):
    """Extract the best table from a PDF into a DataFrame.

    Uses pdfplumber table detection first, then a conservative
    text-line fallback (columns separated by wide gaps). A PDF with no
    readable table gets an honest error with guidance, never a guess.
    """
    if not content.startswith(b"%PDF"):
        raise ApiError(422, "invalid_file",
                       "This does not look like a real PDF file.")
    try:
        import pdfplumber
        tables, text_lines = [], []
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    frame = _table_to_frame(table)
                    if frame is not None and len(frame) > 0:
                        tables.append(frame)
                text = page.extract_text() or ""
                text_lines.extend(text.splitlines())
    except ApiError:
        raise
    except Exception:
        raise ApiError(422, "invalid_file",
                       "We could not read this PDF file. Check that it "
                       "is not corrupted or password protected, then "
                       "try again.")
    if tables:
        # The best table is the one with the most data cells.
        return max(tables, key=lambda f: len(f) * max(1, f.shape[1]))
    # Fallback: aligned text lines, e.g. a simple printed report where
    # columns are separated by two or more spaces.
    split_rows = [re.split(r"\s{2,}|\t", line.strip())
                  for line in text_lines if line.strip()]
    split_rows = [[cell.strip() for cell in row if cell.strip()]
                  for row in split_rows]
    split_rows = [row for row in split_rows if len(row) >= 2]
    if len(split_rows) >= 3:
        width = max(len(row) for row in split_rows)
        consistent = [row for row in split_rows
                      if len(row) >= width - 1]
        if len(consistent) >= 3:
            frame = _table_to_frame(consistent)
            if frame is not None and len(frame) > 0:
                return frame
    raise ApiError(
        422, "no_table_in_pdf",
        "No table found in this PDF. Upload a PDF with a clear table "
        "(a header row plus data rows, like a sales or stock report), "
        "or export the data as CSV or Excel and upload that instead.")


def parse_upload(filename, content):
    """Validate and parse an uploaded CSV/XLSX/PDF file into a DataFrame."""
    name = safe_filename(filename)
    lower = name.lower()
    if not content:
        raise ApiError(422, "empty_file", "The uploaded file is empty.")
    if lower.endswith(".csv"):
        file_type = "csv"
        if b"\x00" in content:
            raise ApiError(422, "invalid_file",
                           "This does not look like a text CSV file.")
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ApiError(422, "invalid_file",
                           "CSV files must be UTF-8 text. Please re-export the file.")
        if not text.strip():
            raise ApiError(422, "empty_file", "The uploaded file is empty.")
        try:
            df = pd.read_csv(io.StringIO(text))
        except Exception:
            raise ApiError(422, "invalid_file",
                           "We could not read this CSV file. Check its format and try again.")
    elif lower.endswith(".xlsx"):
        file_type = "xlsx"
        if not content.startswith(b"PK\x03\x04"):
            raise ApiError(422, "invalid_file",
                           "This does not look like a real Excel (.xlsx) file.")
        try:
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        except Exception:
            raise ApiError(422, "invalid_file",
                           "We could not read this Excel file. Check its format and try again.")
    elif lower.endswith(".pdf"):
        file_type = "pdf"
        df = _parse_pdf(content)
    else:
        raise ApiError(422, "unsupported_file_type",
                       "Only CSV (.csv), Excel (.xlsx), and PDF (.pdf) "
                       "files are supported.")
    df = _clean_columns(df)
    df = df.dropna(how="all").reset_index(drop=True)
    if df.shape[1] == 0:
        raise ApiError(422, "empty_file", "The file has no columns.")
    if df.shape[0] == 0:
        raise ApiError(422, "empty_file",
                       "The file has a header but no data rows.")
    return file_type, df


def _is_missing(value):
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def json_safe(value):
    """Convert a cell to a JSON/Mongo-safe value; dates become ISO strings."""
    if _is_missing(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat() if value == value.normalize() \
            else value.isoformat()
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time().isoformat() == "00:00:00" \
            else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return value
    if hasattr(value, "item"):  # numpy scalar
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return value.strip()
    return value


def _column_type(series):
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    if pd.api.types.is_numeric_dtype(series) or \
            pd.to_numeric(non_null, errors="coerce").notna().mean() >= 0.9:
        return "number"
    parsed = pd.to_datetime(non_null, errors="coerce", format="mixed")
    if parsed.notna().mean() >= 0.9:
        return "date"
    return "text"


def profile_dataframe(df):
    roles = detect_roles(list(df.columns))
    role_by_column = {col: role for role, col in roles.items() if col}
    columns = []
    for col in df.columns:
        series = df[col]
        col_type = _column_type(series)
        missing = int(series.isna().sum())
        entry = {
            "name": col,
            "type": col_type,
            "role": role_by_column.get(col),
            "missing_count": missing,
            "missing_percent": round(100.0 * missing / len(df), 2) if len(df) else 0.0,
        }
        if col_type == "number":
            numeric = pd.to_numeric(series, errors="coerce").dropna()
            if not numeric.empty:
                entry["numeric"] = {
                    "min": float(numeric.min()),
                    "max": float(numeric.max()),
                    "mean": round(float(numeric.mean()), 4),
                }
        elif col_type == "date":
            parsed = pd.to_datetime(series, errors="coerce", format="mixed").dropna()
            if not parsed.empty:
                entry["date_range"] = {
                    "min": parsed.min().date().isoformat(),
                    "max": parsed.max().date().isoformat(),
                }
        else:
            counts = series.dropna().astype(str).value_counts().head(5)
            entry["top_values"] = [
                {"value": str(v), "count": int(c)} for v, c in counts.items()]
        columns.append(entry)
    return {
        "columns": columns,
        "roles": roles,
        "dataset_kind": classify_dataset(roles),
        "duplicate_row_count": int(df.duplicated().sum()),
    }


def dataframe_to_rows(df, profile):
    """Rows as JSON-safe dicts; date columns normalized to ISO strings."""
    date_columns = [c["name"] for c in profile["columns"] if c["type"] == "date"]
    work = df.copy()
    for col in date_columns:
        parsed = pd.to_datetime(work[col], errors="coerce", format="mixed")
        work[col] = [None if pd.isna(v) else v.date().isoformat() for v in parsed]
    return [{col: json_safe(row[col]) for col in work.columns}
            for _, row in work.iterrows()]


def upload_data_source(db, settings, user, org, membership, filename, content, name=None):
    if membership["role"] not in ("org_admin", "analyst"):
        raise ApiError(403, "forbidden",
                       "Only an organization admin or analyst can upload data.")
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ApiError(413, "file_too_large",
                       f"The file is larger than the {settings.max_upload_mb} MB limit.")
    filename = safe_filename(filename)
    file_type, df = parse_upload(filename, content)
    if len(df) > settings.max_dataset_rows:
        raise ApiError(
            422, "too_many_rows",
            f"This file has {len(df)} rows. The limit is "
            f"{settings.max_dataset_rows} rows per data source.")
    profile = profile_dataframe(df)
    rows = dataframe_to_rows(df, profile)
    display_name = " ".join((name or "").split()) or \
        re.sub(r"\.(csv|xlsx|pdf)$", "", filename, flags=re.I)
    sources, dataset_rows = DataSources(db), DatasetRows(db)
    source_id = sources.insert({
        "organization_id": org["_id"],
        "name": display_name,
        "original_filename": filename,
        "file_type": file_type,
        "dataset_kind": profile["dataset_kind"],
        "row_count": len(rows),
        "column_count": int(df.shape[1]),
        "profile": profile,
        "uploaded_by": user["_id"],
        "status": "ready",
        "created_at": now(),
        "updated_at": now(),
    })
    try:
        dataset_rows.insert_many(org["_id"], source_id, rows)
    except Exception:
        dataset_rows.delete_for_source(org["_id"], source_id)
        sources.delete(org["_id"], source_id)
        raise
    Audit(db).log("data_source.upload", actor_user_id=user["_id"],
                  organization_id=org["_id"], target=str(source_id))
    return data_source_out(sources.by_id(org["_id"], source_id))


def list_data_sources(db, org):
    return [data_source_out(s) for s in DataSources(db).for_org(org["_id"])]


def get_data_source(db, org, source_id):
    source = DataSources(db).by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found", "Data source not found.")
    out = data_source_out(source, include_profile=True)
    out["preview_rows"] = DatasetRows(db).preview(org["_id"], source["_id"], 20)
    return out


def delete_data_source(db, user, org, membership, source_id):
    if membership["role"] != "org_admin":
        raise ApiError(403, "forbidden",
                       "Only an organization admin can delete a data source.")
    sources, dataset_rows = DataSources(db), DatasetRows(db)
    source = sources.by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found", "Data source not found.")
    removed = dataset_rows.delete_for_source(org["_id"], source["_id"])
    sources.delete(org["_id"], source["_id"])
    Audit(db).log("data_source.delete", actor_user_id=user["_id"],
                  organization_id=org["_id"], target=str(source["_id"]))
    return {"deleted": True, "id": str(source["_id"]), "rows_deleted": removed}
