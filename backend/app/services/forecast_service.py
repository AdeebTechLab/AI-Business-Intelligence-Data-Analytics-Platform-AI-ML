"""Forecasting baseline and anomaly detection.

Deterministic statistics on the organization's own counted monthly
revenue (same revenue rule as the dashboard). A forecast is an
estimate with a method, a backtest error, and an uncertainty band;
it is never presented as a guaranteed outcome.
"""
import math

import numpy as np

from app.core.errors import ApiError
from app.repositories.repositories import DataSources, DatasetRows
from app.services.analytics_service import compute_summary, revenue_series

MIN_HISTORY_MONTHS = 4
METHOD_LABELS = {
    "naive_last_value": "Last month repeated (naive)",
    "moving_average_3": "3-month moving average",
    "linear_trend": "Linear trend",
}
LIMITATIONS = [
    "This is a statistical estimate from past monthly revenue, not a "
    "guaranteed outcome.",
    "Seasonality, price changes, marketing, and stock problems are not "
    "modelled.",
    "The uncertainty band comes from past forecast errors; real revenue "
    "can fall outside it.",
]


def _predict(method, values, horizon):
    """Forecast `horizon` steps from a list of monthly values."""
    values = [float(v) for v in values]
    if method == "naive_last_value":
        return [values[-1]] * horizon
    if method == "moving_average_3":
        window = values[-3:]
        return [sum(window) / len(window)] * horizon
    # Linear trend by least squares (numpy polyfit, degree 1).
    x = np.arange(len(values), dtype=float)
    slope, intercept = np.polyfit(x, np.array(values, dtype=float), 1)
    return [float(slope * (len(values) + step) + intercept)
            for step in range(horizon)]


def _errors(actual, predicted):
    residuals = [a - p for a, p in zip(actual, predicted)]
    mae = sum(abs(r) for r in residuals) / len(residuals)
    pct = [abs(r) / abs(a) * 100 for a, r in zip(actual, residuals) if a]
    mape = sum(pct) / len(pct) if pct else None
    return residuals, round(mae, 2), (round(mape, 2) if mape is not None
                                      else None)


def _next_months(last_month, count):
    year, month = (int(part) for part in last_month.split("-"))
    out = []
    for _ in range(count):
        month += 1
        if month > 12:
            year, month = year + 1, 1
        out.append(f"{year:04d}-{month:02d}")
    return out


def forecast_from_history(history, months=3):
    """Pure forecast over [{month, revenue}]; unit-tested by hand."""
    if months < 1 or months > 6:
        raise ApiError(422, "invalid_months",
                       "months must be between 1 and 6.")
    values = [float(item["revenue"]) for item in history]
    base = {
        "history": history,
        "history_months": len(values),
        "forecast_months": months,
        "limitations": list(LIMITATIONS),
    }
    if len(values) < MIN_HISTORY_MONTHS:
        return {**base,
                "status": "insufficient_data",
                "forecast": [],
                "method": None,
                "method_label": None,
                "backtest": None,
                "uncertainty": None,
                "message": (
                    f"Forecasting needs at least {MIN_HISTORY_MONTHS} "
                    f"months of counted revenue history; this data source "
                    f"has {len(values)}. No forecast numbers are shown, "
                    "because they would not be reliable.")}

    # Time-aware backtest: train on the earlier months, test on the
    # last up-to-3, never the other way round.
    backtest = None
    residuals = None
    if len(values) >= 6:
        holdout = min(3, len(values) - 3)
        train, actual = values[:-holdout], values[-holdout:]
        methods = {}
        for method in METHOD_LABELS:
            predicted = _predict(method, train, holdout)
            method_residuals, mae, mape = _errors(actual, predicted)
            methods[method] = {"mae": mae, "mape_percent": mape,
                               "label": METHOD_LABELS[method],
                               "_residuals": method_residuals}
        chosen = min(METHOD_LABELS, key=lambda m: methods[m]["mae"])
        residuals = methods[chosen].pop("_residuals")
        for entry in methods.values():
            entry.pop("_residuals", None)
        backtest = {"holdout_months": holdout, "methods": methods,
                    "chosen_method": chosen,
                    "note": "Each method was trained on the earlier "
                            "months and tested on the held-out last "
                            f"{holdout} month(s). The lowest mean "
                            "absolute error (MAE) wins."}
    else:
        # 4-5 months: too short for an honest holdout. Use the moving
        # average and say plainly that no backtest was possible.
        chosen = "moving_average_3"
        diffs = [values[i + 1] - values[i] for i in range(len(values) - 1)]
        residuals = diffs

    raw = _predict(chosen, values, months)
    clipped = any(value < 0 for value in raw)
    sigma = float(np.std(np.array(residuals, dtype=float))) \
        if residuals else 0.0
    band = 1.96 * sigma
    labels = _next_months(history[-1]["month"], months)
    forecast = []
    for label, value in zip(labels, raw):
        point = max(0.0, value)
        forecast.append({
            "month": label,
            "value": round(point, 2),
            "lower": round(max(0.0, point - band), 2),
            "upper": round(point + band, 2),
        })
    notes = []
    if clipped:
        notes.append("The raw trend went below zero; forecast values are "
                     "clipped at 0 because revenue cannot be negative.")
    if backtest is None:
        notes.append("Only "
                     f"{len(values)} months of history, so no holdout "
                     "backtest was possible; the 3-month moving average "
                     "is used and the band comes from month-to-month "
                     "changes. Treat this forecast with extra care.")
    return {**base,
            "status": "ok",
            "forecast": forecast,
            "method": chosen,
            "method_label": METHOD_LABELS[chosen],
            "backtest": backtest,
            "uncertainty": {
                "sigma": round(sigma, 2),
                "band_half_width": round(band, 2),
                "description": "Each forecast point is shown with a "
                               "range of about plus/minus 1.96 times "
                               "the typical past forecast error.",
            },
            "notes": notes,
            "message": None}


def _load_source(db, org, source_id):
    source = DataSources(db).by_id(org["_id"], source_id)
    if not source:
        raise ApiError(404, "data_source_not_found",
                       "Data source not found.")
    rows = DatasetRows(db).all_rows(org["_id"], source["_id"])
    roles = (source.get("profile") or {}).get("roles")
    return source, rows, roles


def get_forecast(db, org, source_id, months=3):
    source, rows, roles = _load_source(db, org, source_id)
    monthly, _daily, notes = revenue_series(rows, roles=roles)
    result = forecast_from_history(monthly, months=months)
    summary = compute_summary(rows, roles=roles)
    result["source_id"] = str(source["_id"])
    result["source_name"] = source["name"]
    result["calculation_context"] = summary["calculation_context"]
    if notes:
        result.setdefault("notes", [])
        result["notes"] = notes + result["notes"]
        if result["status"] == "insufficient_data" and notes:
            result["message"] = " ".join(notes) + " " + result["message"]
    return result


def _flag_outliers(series, period_key, period_type, min_points, z_limit):
    """Flag points far from the mean; flat series flag nothing."""
    values = [float(item["revenue"]) for item in series]
    if len(values) < min_points:
        return []
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    std = math.sqrt(variance)
    if std == 0:
        return []
    ordered = sorted(values)
    median = ordered[len(ordered) // 2] if len(ordered) % 2 else \
        (ordered[len(ordered) // 2 - 1] + ordered[len(ordered) // 2]) / 2
    low, high = max(0.0, mean - 2 * std), mean + 2 * std
    flagged = []
    for item, value in zip(series, values):
        z_score = (value - mean) / std
        deviation = None
        if median:
            deviation = round((value - median) / abs(median) * 100, 1)
        # Both checks: statistically far, and materially different
        # from the typical period, so tiny wobbles are not flagged.
        if abs(z_score) >= z_limit and deviation is not None \
                and abs(deviation) >= 30:
            direction = "higher" if value > median else "lower"
            flagged.append({
                "period_type": period_type,
                "period": item[period_key],
                "value": round(value, 2),
                "expected_range": {"low": round(low, 2),
                                   "high": round(high, 2)},
                "typical_value": round(median, 2),
                "deviation_percent": deviation,
                "direction": direction,
                "explanation": (
                    f"Revenue in {item[period_key]} was "
                    f"{round(value, 2):,.2f}, which is "
                    f"{abs(deviation)}% {direction} than the typical "
                    f"{period_type} value of {round(median, 2):,.2f} "
                    f"and outside the usual range "
                    f"({round(low, 2):,.2f} to {round(high, 2):,.2f}). "
                    "Check for a one-off large order, a data entry "
                    "mistake, or a real change in demand."),
            })
    return flagged


def detect_anomalies(monthly, daily):
    """Pure anomaly check over monthly and daily revenue series."""
    anomalies = _flag_outliers(monthly, "month", "month",
                               min_points=5, z_limit=1.8)
    anomalies += _flag_outliers(daily, "date", "day",
                                min_points=14, z_limit=2.5)
    enough = len(monthly) >= 5 or len(daily) >= 14
    return {
        "status": "ok" if enough else "insufficient_data",
        "anomalies": anomalies,
        "months_checked": len(monthly),
        "days_checked": len(daily),
        "message": None if enough else (
            "Anomaly detection needs at least 5 months or 14 days of "
            f"counted revenue; this data source has {len(monthly)} "
            f"month(s) and {len(daily)} day(s), so nothing is flagged "
            "yet."),
        "limitations": [
            "Flags are statistical outliers, not proof of a problem.",
            "A genuine one-off large order will be flagged; check the "
            "underlying rows before acting.",
        ],
    }


def get_anomalies(db, org, source_id):
    source, rows, roles = _load_source(db, org, source_id)
    monthly, daily, notes = revenue_series(rows, roles=roles)
    result = detect_anomalies(monthly, daily)
    summary = compute_summary(rows, roles=roles)
    result["source_id"] = str(source["_id"])
    result["source_name"] = source["name"]
    result["calculation_context"] = summary["calculation_context"]
    if notes and result["status"] == "insufficient_data":
        result["message"] = " ".join(notes) + " " + result["message"]
    return result
