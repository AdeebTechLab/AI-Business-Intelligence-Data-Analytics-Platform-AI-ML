# AI analyst evaluation set

Checked 2026-12-23 against the hand-checked test fixture in
`backend/tests/test_analytics.py` (6 rows; latest date 2026-02-10, so
"this month" = February 2026 and "last month" = January 2026; counted
revenue 345, orders 4, average order value 86.25). Engine: rule-based
(no language-model key configured). Every expected number below was
calculated by hand from the fixture before running the analyst, and the
same cases are covered by `backend/tests/test_analyst.py`.

| # | Question | Expected intent | Expected answer check | Result |
| --- | --- | --- | --- | --- |
| 1 | How much revenue did we generate this month? | kpi | Revenue February 2026 = 205.00 | Pass |
| 2 | Show my top five products by revenue last month. | ranking | Widget first, 90.00 in January 2026 | Pass |
| 3 | Which products performed best? | ranking | Widget 270.00, Gadget 75.00 | Pass |
| 4 | Compare sales between January 2026 and February 2026. | comparison | 140.00 to 205.00, change +65.00 (+46.4%) | Pass |
| 5 | Which customers are inactive? | customer_activity | 0 inactive in last 90 days of the data | Pass |
| 6 | Which customers are inactive for 10 days? | customer_activity | 1 customer: Bob, last counted order 2026-01-20 | Pass |
| 7 | Why did revenue decrease? | explain_change | Honest delta: revenue rose +65.00; AOV 70.00 to 102.50; hypotheses labelled | Pass |
| 8 | Show monthly sales trends. | trend | 2026-01 = 140.00, 2026-02 = 205.00 | Pass |
| 9 | Generate a revenue report. | report | Saved revenue report created; counted revenue 345.00; report_id returned | Pass |
| 10 | How many orders did we get? | kpi | 4 counted orders | Pass |
| 11 | What is our average order value? | kpi | 86.25 | Pass |
| 12 | Show top categories by revenue. | ranking | Home 180.00 first, Tools 165.00 | Pass |
| 13 | Forecast revenue for next month | forecast | Honest refusal: fixture has 2 months, forecast needs at least 4; no forecast numbers | Pass |
| 14 | How is business? | clarify | Focused clarification with example questions, no numbers | Pass |

| 15 | Forecast next 3 months revenue (12-month linear fixture 100..210) | forecast | Linear trend chosen by backtest (MAE 0 vs naive 20, moving average 30); estimates 220.00, 230.00, 240.00 with uncertainty range | Pass |
| 16 | Predict sales for next month | forecast | forecast_months = 1 | Pass |
| 17 | Create a customer report | report | Customer report saved, report_id returned | Pass |

Wider coverage added 2026-12-23 after a real user asked "which product
not sale this monthe" and "how much product in my store" and received a
clarification. Cases 18-29 use the wider hand-checked fixture in
`backend/tests/test_analyst.py` (same rows plus a quantity column and a
third product, Sprocket, present only on a cancelled row; counted
revenue 345, quantity sold 7, Widget 295 / qty 6, Gadget 50 / qty 1).

| # | Question | Expected intent | Expected answer check | Result |
| --- | --- | --- | --- | --- |
| 18 | which product not sale this monthe | not_sold | Gadget and Sprocket did not sell in February 2026; Gadget last counted order 2026-01-20, Sprocket never | Pass |
| 19 | how much product in my store | count_distinct | Honest stock note (sales file has no stock quantity), then 3 distinct products with revenue and quantity sold | Pass |
| 20 | How many customers / categories? List all products | count_distinct | 3 customers, 2 categories, product list Widget/Gadget/Sprocket | Pass |
| 21 | Which customers did not buy this month? | not_sold | Bob only | Pass |
| 22 | Which are the worst selling products? | ranking (ascending) | Sprocket 0.00 first, then Gadget 50.00 | Pass |
| 23 | Total quantity sold / Quantity by product / Best product by quantity | quantity / ranking | 7 units total; Widget 6 units first | Pass |
| 24 | Biggest order / Smallest order | order_extreme | 180.00 Alice Widget; 25.00 Carol Widget | Pass |
| 25 | How many cancelled orders? Cancelled amount | status_count | 1 cancelled order, amount 999.00; pending 1 / 80.00; refunded 0 | Pass |
| 26 | What is in this file? | data_overview | 6 rows, 10 columns, 2026-01-05 to 2026-02-10, 3 products, 3 customers, 2 categories, counted revenue 345.00 | Pass |
| 27 | Tools revenue in January 2026 | kpi | Category + named month filter: 140.00 | Pass |
| 28 | How many orders in February? | kpi | Bare month name resolves to February 2026: 2 orders | Pass |
| 29 | Revenue by category / by customer | ranking | Home 180.00 first; Alice 270.00 first | Pass |

Intent accuracy on this set: 29/29 on the calculable questions,
plus the assistant, inventory, and demand cases below. Numerical correctness: every number
above matches the hand calculation. Cross-organization questions return
404 and leak nothing (covered by tests). Latency is recorded per query
in the `agent_execution_logs` collection.

Limits: the analyst answers questions the uploaded columns can support
(revenue, orders, customers, products, categories, quantity, statuses,
periods, comparisons, forecast, reports, and file overview). It cannot
answer what the file does not contain, such as stock on hand, costs, or
profit without those columns, and says so instead of guessing. The
rule-based engine will ask for clarification on wording it does not
recognise;
with an LLM key configured, understanding widens but calculation stays
deterministic, so numbers cannot change.

Full assistant, PDF, inventory, and market demand added 2026-12-23
(user: "work like a full ai assistant not few questions", "csv and
exel and pdf upload full work like a company store or wherehouse",
"how much product in wherehouse and market demand"). Assistant cases
use a mocked model client (no network, no real key); numbers must
come from the deterministic facts packet. Inventory fixture: Widget
Lahore 4 + Karachi 6 (reorder 10, cost 50), Gadget Lahore 0, Sprocket
Karachi 30; units 40, value 800, low 2, out 1. Demand fixture:
Widget qty 10,10,10,20,20,20 and Gadget 30,30,30,10,10,10 over
Jan-Jun 2026. Covered by `backend/tests/test_assistant_inventory.py`
(25 tests; full suite 139 passed).

| # | Question / case | Expected behaviour | Result |
| --- | --- | --- | --- |
| 30 | How can I increase sales? (mocked LLM) | Full assistant answer, engine `llm_assistant`, facts cite packet revenue 345.00, suggestions labelled | Pass |
| 31 | How much revenue this month? then "and last month?" | Follow-up uses stored history; 205.00 then 140.00, chart kept from exact result | Pass |
| 32 | What is the weather today? (mocked LLM) | System instruction redirects off-topic questions to the data/business; no weather answer | Pass |
| 33 | Model invents 999,999 | Numeric guard retries once; corrected answer published. If retry still invents, those sentences are stripped | Pass |
| 34 | How can I increase sales? (no LLM key) | Honest rule-based clarify listing calculable questions + note that an LLM key enables full assistant conversation | Pass |
| 35 | PDF with sales table upload | Table extracted (pdfplumber), profiled like CSV; summary revenue 350.00, orders 3 | Pass |
| 36 | Corrupt PDF / PDF letter with no table | 422 rejected; no-table message gives guidance, nothing guessed | Pass |
| 37 | how much product in wherehouse | Inventory overview: total stock 40 units, value 800.00, low 2, out 1, stock by warehouse | Pass |
| 38 | Which products are low stock? / stock in Lahore warehouse / out of stock / total stock value | 2 low items; Lahore 4 units; 1 out; 800.00 | Pass |
| 39 | market demand of Widget | Avg 15 units/month, recent 20 vs earlier 10, rising +100%, next-month estimate 20, stock 10, cover 20 days, reorder suggestion 20 | Pass |
| 40 | which product demand is increasing / will finish soon / what should I reorder | Rising: Widget. Finishing within a month: Gadget (0 days), Widget (20 days). Reorder suggestions labelled, not orders | Pass |
| 41 | Stock question on sales-only file; demand on inventory-only file | Honest unavailable notes; demand answers from sales alone, stock answers from inventory alone; nothing invented | Pass |
| 42 | Other organization's conversation/inventory/demand | 404, history and joined sources never cross tenants | Pass |

Updated limits: the full assistant needs an LLM key for conversation
and advice; without one, calculable questions still answer. PDF
upload needs a real table (scanned PDFs are rejected). Demand joins
sales and inventory by product name, so spelling must match.
