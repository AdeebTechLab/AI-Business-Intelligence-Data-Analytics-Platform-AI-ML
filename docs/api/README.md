# API notes

Endpoints are listed in the project README.
The live OpenAPI page is served by the backend at /docs.

Data sources: upload, list, detail with profile and
20-row preview, delete, and the KPI summary endpoint. The summary accepts
source_id plus optional date_from, date_to, and category filters, and
always returns a calculation_context explaining exactly what was counted.

AI analyst: POST /api/analytics/query takes source_id, question
(500 characters maximum), and an optional conversation_id. It returns
the answer text (verified findings, observed patterns, labelled
hypotheses, suggested next steps), intent, validated plan, chart JSON,
table, calculation context, the engine used (llm or rule_based), and
conversation/message ids. GET /api/conversations lists the caller's
conversations in the current organization; GET
/api/conversations/{id}/messages returns one conversation with its
messages. Another organization's source or conversation returns 404.

Forecast and reports: GET /api/analytics/forecast?source_id&months=1-6
returns history, forecast points with an uncertainty band, the method
chosen by time-aware backtest (naive last value, 3-month moving
average, linear trend) with MAE/MAPE per method, limitations, and the
calculation context; under 4 months of history it returns
insufficient_data with no forecast numbers. GET
/api/analytics/anomalies?source_id flags monthly/daily revenue
outliers with value, expected range, deviation percent, and a plain
explanation. Reports: POST /api/reports {source_id, report_type
sales|revenue|customer|product|forecast, date_from?, date_to?,
forecast_months?} stores a snapshot report; GET /api/reports and
GET /api/reports/{id} read it back (organization-scoped, other
organizations get 404); GET /api/reports/{id}/export?format=pdf|excel|csv
downloads the file with a Content-Disposition filename.
