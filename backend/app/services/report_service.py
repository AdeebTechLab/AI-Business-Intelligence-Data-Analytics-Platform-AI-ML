"""Automated business reports with PDF/Excel/CSV export.

A report is a stored snapshot of verified calculations (the dashboard
summary, plus the forecast for forecast reports). Exports are
rendered from that snapshot, so a downloaded file always matches what
the screen showed. Numbers are never invented here.
"""
import csv
import io
import re

from app.core.errors import ApiError
from app.repositories.repositories import Audit, Reports, now
from app.services import analytics_service, forecast_service
from app.services.serializers import report_out

REPORT_TYPES = {
    "sales": "Sales report",
    "revenue": "Revenue report",
    "customer": "Customer report",
    "product": "Product performance report",
    "forecast": "Forecast report",
}


def _money(value):
    return "not available" if value is None else f"{value:,.2f}"


def _table(title, columns, rows):
    return {"title": title, "kind": "table", "columns": columns,
            "rows": rows}


def _insights(report_type, summary, forecast):
    lines = []
    trend = summary["monthly_revenue_trend"]
    if trend:
        best = max(trend, key=lambda item: item["revenue"])
        lines.append(f"Strongest month: {best['month']} with counted "
                     f"revenue {_money(best['revenue'])}.")
        if len(trend) >= 2:
            first, last = trend[0], trend[-1]
            lines.append(f"Monthly revenue moved from "
                         f"{_money(first['revenue'])} in {first['month']} "
                         f"to {_money(last['revenue'])} in "
                         f"{last['month']}.")
    if summary["top_products"] and summary["total_revenue"]:
        top = summary["top_products"][0]
        share = round(top["revenue"] / summary["total_revenue"] * 100, 1)
        lines.append(f"Top product {top['name']} brought "
                     f"{_money(top['revenue'])}, which is {share}% of "
                     "counted revenue in this period.")
    rate = summary["customer_activity"]["repeat_customer_rate"]
    if rate is not None and summary["total_customers"]:
        lines.append(f"Repeat customer rate: {round(rate * 100, 1)}% of "
                     f"{summary['total_customers']} counted customers "
                     "ordered more than once.")
    excluded = summary["calculation_context"]["statuses_excluded"]
    if excluded:
        detail = ", ".join(f"{name} ({count})"
                           for name, count in sorted(excluded.items()))
        lines.append("Rows excluded by the revenue rule: " + detail + ".")
    if report_type == "forecast" and forecast:
        if forecast["status"] == "ok":
            first = forecast["forecast"][0]
            lines.append(
                f"Forecast method: {forecast['method_label']}, chosen "
                "by backtest on held-out months. Next month "
                f"({first['month']}) estimate: {_money(first['value'])} "
                f"(range {_money(first['lower'])} to "
                f"{_money(first['upper'])}). This is an estimate, not "
                "a guaranteed outcome.")
        else:
            lines.append(forecast["message"])
    if not lines:
        lines.append("No counted orders were found for this period, so "
                     "there are no insights to report.")
    return lines


def _sections(report_type, summary, forecast):
    kpis = _table("Key numbers", ["Metric", "Value"], [
        ["Total revenue", summary["total_revenue"]],
        ["Total orders", summary["total_orders"]],
        ["Total customers", summary["total_customers"]],
        ["Average order value", summary["average_order_value"]],
    ])
    monthly = _table("Monthly revenue", ["Month", "Revenue"],
                     [[item["month"], item["revenue"]]
                      for item in summary["monthly_revenue_trend"]])
    products = _table("Top products", ["Product", "Revenue", "Order rows"],
                      [[item["name"], item["revenue"], item["orders"]]
                       for item in summary["top_products"]])
    categories = _table("Revenue by category",
                        ["Category", "Revenue", "Order rows"],
                        [[item["name"], item["revenue"], item["orders"]]
                         for item in summary["revenue_by_category"]])
    customers = _table(
        "Top customers", ["Customer", "Revenue", "Order rows"],
        [[item["name"], item["revenue"], item["orders"]]
         for item in summary["customer_activity"]["top_customers"]])
    insights = {"title": "Insights", "kind": "text",
                "lines": _insights(report_type, summary, forecast)}
    if report_type == "sales":
        return [kpis, monthly, products, categories, insights]
    if report_type == "revenue":
        return [kpis, monthly, categories, insights]
    if report_type == "customer":
        repeat = summary["customer_activity"]["repeat_customer_rate"]
        customer_kpis = _table("Customer numbers", ["Metric", "Value"], [
            ["Total customers", summary["total_customers"]],
            ["Repeat customer rate",
             None if repeat is None else round(repeat * 100, 1)],
            ["Total orders", summary["total_orders"]],
            ["Average order value", summary["average_order_value"]],
        ])
        return [customer_kpis, customers, monthly, insights]
    if report_type == "product":
        return [kpis, products, categories, insights]
    # forecast
    sections = [kpis, monthly]
    if forecast and forecast["status"] == "ok":
        sections.append(_table(
            "Revenue forecast (estimate, not a guarantee)",
            ["Month", "Estimate", "Low end of range", "High end of range"],
            [[item["month"], item["value"], item["lower"], item["upper"]]
             for item in forecast["forecast"]]))
        backtest = forecast.get("backtest") or {}
        methods = backtest.get("methods") or {}
        if methods:
            sections.append(_table(
                "Backtest error by method (lower is better)",
                ["Method", "Mean absolute error", "Mean absolute % error"],
                [[entry["label"], entry["mae"], entry["mape_percent"]]
                 for entry in methods.values()]))
    sections.append(insights)
    return sections


def create_report(db, user, org, source_id, report_type,
                  date_from=None, date_to=None, forecast_months=3):
    if report_type not in REPORT_TYPES:
        raise ApiError(422, "invalid_report_type",
                       "report_type must be one of: "
                       + ", ".join(sorted(REPORT_TYPES)) + ".")
    summary = analytics_service.get_summary(
        db, org, source_id, date_from=date_from, date_to=date_to)
    forecast = None
    if report_type == "forecast":
        forecast = forecast_service.get_forecast(
            db, org, source_id, months=forecast_months)
    period_label = "All time in this data source"
    if date_from or date_to:
        period_label = f"{date_from or 'start'} to {date_to or 'latest'}"
    doc = {
        "organization_id": org["_id"],
        "organization_name": org["name"],
        "created_by": user["_id"],
        "source_id": summary["source_id"],
        "source_name": summary["source_name"],
        "report_type": report_type,
        "title": f"{REPORT_TYPES[report_type]} — {summary['source_name']}",
        "period": {"date_from": date_from, "date_to": date_to,
                   "label": period_label},
        "metrics": {
            "total_revenue": summary["total_revenue"],
            "total_orders": summary["total_orders"],
            "total_customers": summary["total_customers"],
            "average_order_value": summary["average_order_value"],
            "repeat_customer_rate":
                summary["customer_activity"]["repeat_customer_rate"],
        },
        "monthly_revenue_trend": summary["monthly_revenue_trend"],
        "top_products": summary["top_products"],
        "sections": _sections(report_type, summary, forecast),
        "forecast": ({key: forecast[key] for key in
                      ("status", "method", "method_label", "history",
                       "forecast", "backtest", "uncertainty",
                       "limitations", "message")}
                     if forecast else None),
        "calculation_context": summary["calculation_context"],
        "created_at": now(),
    }
    doc["_id"] = Reports(db).insert(doc)
    Audit(db).log("report.create", actor_user_id=user["_id"],
                  organization_id=org["_id"], target=str(doc["_id"]))
    return report_out(doc, full=True)


def list_reports(db, org):
    return [report_out(doc) for doc in Reports(db).for_org(org["_id"])]


def get_report(db, org, report_id):
    doc = Reports(db).by_id(org["_id"], report_id)
    if not doc:
        raise ApiError(404, "report_not_found", "Report not found.")
    return doc


def _filename(report, extension):
    slug = re.sub(r"[^a-z0-9]+", "-", report["title"].lower()).strip("-")
    stamp = report["created_at"].strftime("%Y%m%d") \
        if report.get("created_at") else "report"
    return f"{slug or 'report'}-{stamp}.{extension}"


def _cell(value):
    if value is None:
        return "not available"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def safe_cell(value):
    """Stop spreadsheet formula injection in CSV/Excel exports.

    Uploaded product or customer names are untrusted text. A cell whose
    text starts with =, +, -, @ (or a tab/return before one of those)
    can run as a formula when the file is opened in a spreadsheet, so
    prefix it with a single quote, which spreadsheets show as plain
    text. Real numbers are left untouched.
    """
    if isinstance(value, str):
        stripped = value.lstrip("\t\r\n ")
        if stripped[:1] in ("=", "+", "-", "@"):
            return "'" + value
    return value


def _safe_row(row):
    return [safe_cell(value) for value in row]


def export_csv(report):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(_safe_row(["section", "label", "revenue", "orders_or_note"]))
    for item in report.get("monthly_revenue_trend", []):
        writer.writerow(_safe_row(["monthly_revenue", item["month"],
                         item["revenue"], ""]))
    for item in report.get("top_products", []):
        writer.writerow(_safe_row(["top_products", item["name"], item["revenue"],
                         item["orders"]]))
    forecast = report.get("forecast") or {}
    for item in forecast.get("forecast") or []:
        writer.writerow(_safe_row(["forecast_estimate", item["month"], item["value"],
                         f"range {item['lower']} to {item['upper']}"]))
    return buffer.getvalue().encode("utf-8")


def export_excel(report):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    workbook = Workbook()
    bold = Font(bold=True)
    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    summary_sheet.append(_safe_row([report["title"]]))
    summary_sheet["A1"].font = Font(bold=True, size=14)
    summary_sheet.append(_safe_row(["Organization", report.get("organization_name")]))
    summary_sheet.append(_safe_row(["Data source", report.get("source_name")]))
    summary_sheet.append(_safe_row(["Period", report["period"]["label"]]))
    summary_sheet.append(_safe_row(["Generated",
                          report["created_at"].isoformat()
                          if report.get("created_at") else ""]))
    summary_sheet.append(_safe_row([]))
    summary_sheet.append(_safe_row(["Metric", "Value"]))
    for cell in summary_sheet[summary_sheet.max_row]:
        cell.font = bold
    for name, value in report["metrics"].items():
        summary_sheet.append(_safe_row([name.replace("_", " ").title(), value]))

    monthly_sheet = workbook.create_sheet("Monthly revenue")
    monthly_sheet.append(_safe_row(["Month", "Revenue"]))
    for item in report.get("monthly_revenue_trend", []):
        monthly_sheet.append(_safe_row([item["month"], item["revenue"]]))

    products_sheet = workbook.create_sheet("Top products")
    products_sheet.append(_safe_row(["Product", "Revenue", "Order rows"]))
    for item in report.get("top_products", []):
        products_sheet.append(_safe_row([item["name"], item["revenue"],
                               item["orders"]]))

    sections_sheet = workbook.create_sheet("Report sections")
    for section in report.get("sections", []):
        sections_sheet.append(_safe_row([section["title"]]))
        sections_sheet.cell(row=sections_sheet.max_row,
                            column=1).font = bold
        if section["kind"] == "table":
            sections_sheet.append(_safe_row(section["columns"]))
            for row in section["rows"]:
                sections_sheet.append(_safe_row(row))
        else:
            for line in section.get("lines", []):
                sections_sheet.append(_safe_row([line]))
        sections_sheet.append(_safe_row([]))

    context_sheet = workbook.create_sheet("Calculation context")
    context = report.get("calculation_context") or {}
    for key in ("rows_in_source", "rows_total", "rows_counted"):
        context_sheet.append(_safe_row([key, context.get(key)]))
    for name, count in (context.get("statuses_excluded") or {}).items():
        context_sheet.append(_safe_row([f"excluded status: {name}", count]))
    for note in context.get("notes") or []:
        context_sheet.append(_safe_row(["note", note]))

    for sheet in workbook.worksheets:
        sheet.column_dimensions["A"].width = 42
        sheet.column_dimensions["B"].width = 22
        sheet.column_dimensions["C"].width = 22
        sheet.column_dimensions["D"].width = 22
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_pdf(report):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    styles = getSampleStyleSheet()
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=report["title"], author="AI Business Intelligence & Data Analytics Platform")
    story = [Paragraph("AI Business Intelligence & Data Analytics Platform", styles["Normal"]),
             Spacer(1, 3 * mm),
             Paragraph(report["title"], styles["Title"])]
    generated = report["created_at"].strftime("%d %B %Y, %H:%M UTC") \
        if report.get("created_at") else "unknown"
    meta = [
        ["Organization", report.get("organization_name") or ""],
        ["Data source", report.get("source_name") or ""],
        ["Reporting period", report["period"]["label"]],
        ["Generated", generated],
    ]
    story.append(Table(meta, colWidths=[42 * mm, 118 * mm],
                       style=TableStyle([
                           ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                           ("FONTSIZE", (0, 0), (-1, -1), 10),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                       ])))
    story.append(Spacer(1, 6 * mm))

    header_style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f1f5f9")]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ])
    for section in report.get("sections", []):
        story.append(Paragraph(section["title"], styles["Heading2"]))
        if section["kind"] == "table":
            if section["rows"]:
                data = [section["columns"]] + [
                    [_cell(value) for value in row]
                    for row in section["rows"]]
                width = 160 * mm / len(section["columns"])
                story.append(Table(data, colWidths=[width] *
                                   len(section["columns"]),
                                   style=header_style, repeatRows=1))
            else:
                story.append(Paragraph(
                    "No data for this section in the selected period.",
                    styles["BodyText"]))
        else:
            for line in section.get("lines", []):
                story.append(Paragraph(line, styles["BodyText"]))
                story.append(Spacer(1, 2 * mm))
        story.append(Spacer(1, 5 * mm))

    context = report.get("calculation_context") or {}
    story.append(Paragraph("Calculation context", styles["Heading2"]))
    context_lines = [
        f"Rows in source: {context.get('rows_in_source')}; rows in "
        f"period: {context.get('rows_total')}; rows counted: "
        f"{context.get('rows_counted')}.",
        "Revenue counts only completed-like statuses (completed, paid, "
        "delivered, shipped, success); discount and refund columns are "
        "subtracted when present.",
    ]
    excluded = context.get("statuses_excluded") or {}
    if excluded:
        context_lines.append("Excluded statuses: " + ", ".join(
            f"{name} ({count})" for name, count in sorted(excluded.items()))
            + ".")
    context_lines.extend(context.get("notes") or [])
    for line in context_lines:
        story.append(Paragraph(line, styles["BodyText"]))
        story.append(Spacer(1, 2 * mm))
    document.build(story)
    return buffer.getvalue()


EXPORTERS = {
    "pdf": (export_pdf, "application/pdf"),
    "excel": (export_excel,
              "application/vnd.openxmlformats-officedocument."
              "spreadsheetml.sheet"),
    "csv": (export_csv, "text/csv"),
}


def export_report(db, user, org, report_id, export_format):
    export_format = str(export_format or "").strip().lower()
    if export_format not in EXPORTERS:
        raise ApiError(422, "invalid_export_format",
                       "format must be pdf, excel, or csv.")
    report = get_report(db, org, report_id)
    builder, media_type = EXPORTERS[export_format]
    content = builder(report)
    Audit(db).log("report.export", actor_user_id=user["_id"],
                  organization_id=org["_id"], target=str(report["_id"]))
    extension = "xlsx" if export_format == "excel" else export_format
    return content, media_type, _filename(report, extension)
