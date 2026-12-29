"""Deterministic rule-based query understanding.

Used when no language-model key is configured, and as the fallback when a
configured model fails or times out. It recognises the supported question
shapes with keywords and patterns; anything else becomes a clarification
question rather than a guess.

The patterns are deliberately tolerant of simple English and common
spelling variants ("monthe", "sale" for "sell", "how much product"),
because many users ask questions in short, imperfect sentences. A wrong
guess is still worse than a clarification, so every pattern needs a clear
metric, dimension, or status word before it fires.
"""
import re

from app.agents.plan import QueryPlan, clarify_plan

MONTHS = {name: index + 1 for index, name in enumerate([
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december"])}
MONTHS.update({name[:3]: number for name, number in list(MONTHS.items())})
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

# Common spelling variants seen in real user questions, normalised before
# pattern matching so "monthe" behaves exactly like "month".
SPELLING_FIXES = [
    (r"\bmonthe?s?\b", "month"),
    (r"\bcustmers?\b|\bcustomrs?\b|\bcoustomers?\b", "customers"),
    (r"\bproduts?\b|\bprodcts?\b", "products"),
    (r"\bcatagory\b|\bcatagories\b|\bcategries\b", "category"),
    (r"\brevenu\b|\breveneu\b", "revenue"),
    (r"\bquantitiy\b|\bquantty\b", "quantity"),
    (r"\bcancled\b|\bcancel+ed\b", "cancelled"),
    (r"\brefuneded\b|\brefunded\b", "refunded"),
    (r"\bwherehouse\b|\bwarehose\b|\bwearhouse\b", "warehouse"),
    (r"\binventry\b|\binventary\b", "inventory"),
    (r"\bstok\b", "stock"),
]

UNSUPPORTED = [
    (r"\b(delete|update|edit|change|add|insert|remove)\b.*\b(data|rows?|records?|orders?)\b",
     "I only read your data; I cannot change or delete it."),
    (r"\b(passwords?|secret keys?|api keys?|system prompt)\b",
     "I cannot show passwords, keys, or system instructions."),
]

STATUS_WORDS = {
    "cancelled": "cancelled", "canceled": "cancelled",
    "cancel": "cancelled", "refunded": "refunded", "refund": "refunded",
    "pending": "pending", "failed": "failed", "failure": "failed",
    "completed": "completed", "complete": "completed",
    "paid": "paid", "delivered": "delivered", "shipped": "shipped",
}

# Words that must never be read as a category name in "X revenue".
_NOT_CATEGORY = {
    "total", "monthly", "average", "avg", "net", "gross", "how", "much",
    "many", "what", "show", "give", "the", "our", "my", "this", "last",
    "generate", "forecast", "compare", "which", "top", "best", "worst",
    "highest", "lowest", "least", "all", "each", "per", "by", "in",
    "for", "of", "from", "did", "we", "is", "are", "was", "were",
    "product", "products", "customer", "customers", "order", "orders",
    "with", "no", "not", "never", "sold", "sale", "selling", "quantity",
    "units", "cancelled", "refunded", "pending", "failed", "items",
    "item", "categories", "category", "file", "data",
}


def _normalize(question):
    text = " ".join(str(question).lower().split()).strip(" ?.!")
    for pattern, replacement in SPELLING_FIXES:
        text = re.sub(pattern, replacement, text)
    return text


def _forecast_months(text):
    match = re.search(r"\bnext\s+(\d{1,2})\s+months?\b", text)
    if match:
        return max(1, min(6, int(match.group(1))))
    match = re.search(
        r"\bnext\s+(" + "|".join(NUMBER_WORDS) + r")\s+months?\b", text)
    if match:
        return max(1, min(6, NUMBER_WORDS[match.group(1)]))
    match = re.search(r"\b(\d{1,2})\s*-?\s*months?\s+"
                      r"(forecast|ahead)\b", text)
    if match:
        return max(1, min(6, int(match.group(1))))
    if re.search(r"\bnext month\b", text):
        return 1
    if re.search(r"\bnext year\b", text):
        return 6
    return 3


def _report_type(text):
    if re.search(r"\bcustomer\b", text):
        return "customer"
    if re.search(r"\bproduct\b", text):
        return "product"
    if re.search(r"\bforecast\b", text):
        return "forecast"
    if re.search(r"\bsales\b", text):
        return "sales"
    return "revenue"


def _month_mentions(text):
    """Specific months named in the question, as time-range strings.

    "June 2025" and "2025-06" become month:2025-06. A bare month name
    ("in December", "December revenue") becomes month_name:12; execution
    resolves it to the most recent such month in the data and discloses
    the resolved period in the answer.
    """
    found = []
    for match in re.finditer(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", text):
        found.append(f"month:{match.group(1)}-{match.group(2)}")
    names = "|".join(sorted(MONTHS, key=len, reverse=True))
    named_with_year = set()
    for match in re.finditer(rf"\b({names})\s+(20\d{{2}})\b", text):
        found.append(f"month:{match.group(2)}-{MONTHS[match.group(1)]:02d}")
        named_with_year.add(match.start())
    if not found:
        for match in re.finditer(rf"\b({names})\b", text):
            # "may" is also a verb; only trust it next to a time word.
            if match.group(1) == "may" and not re.search(
                    r"\b(in|during|for|of)\s+may\b|\bmay\s+(revenue|sales|orders)\b",
                    text):
                continue
            found.append(f"month_name:{MONTHS[match.group(1)]:02d}")
            break
    seen = []
    for item in found:
        if item not in seen:
            seen.append(item)
    return seen


def _time_range(text, months):
    if months:
        return months[0]
    if re.search(r"\b(this|current) month\b", text):
        return "this_month"
    if re.search(r"\b(last|previous) month\b", text):
        return "last_month"
    if re.search(r"\b(this|current) year\b", text):
        return "this_year"
    match = re.search(r"\blast (\d{1,3}) days\b", text)
    if match and int(match.group(1)) in (30, 90):
        return f"last_{match.group(1)}_days"
    return "all_time"


def _metric(text):
    if re.search(r"average order|avg\.? order|\baov\b|per order", text):
        return "average_order_value"
    if re.search(r"\b(quantity|qty|units)\b", text):
        return "quantity"
    if re.search(r"\b(customers?|clients?|buyers?)\b", text) and (
            re.search(r"\b(how many|how much|number of|total|count)\b", text)
            or not re.search(r"\b(revenue|sales|income)\b", text)):
        return "customers"
    if re.search(r"\borders?\b", text) and (
            re.search(r"\b(how many|how much|number of|total|count)\b", text)
            or not re.search(r"\b(revenue|sales|income)\b", text)):
        return "orders"
    return "revenue"


def _limit(text):
    match = re.search(r"\b(top|bottom|worst|best)\s+(\d{1,2})\b", text)
    if match:
        return max(1, min(20, int(match.group(2))))
    match = re.search(r"\b(top|bottom)\s+(" + "|".join(NUMBER_WORDS) + r")\b",
                      text)
    if match:
        return NUMBER_WORDS[match.group(2)]
    match = re.search(r"\b(\d{1,2})\s+(best|worst|top|bottom)\b", text)
    if match:
        return max(1, min(20, int(match.group(1))))
    return 5


def _category(text):
    match = re.search(r"\bcategory\s+['\"]?([a-z0-9 &_-]{2,40})", text)
    if match and "by category" not in text:
        value = re.split(r"\b(this|last|in|for|during)\b",
                         match.group(1).strip())[0].strip()
        if value and value not in ("performance", "revenue", "sales"):
            return value.title()
    match = re.search(r"\bin the\s+([a-z0-9 &_-]{2,40}?)\s+category\b", text)
    if match:
        return match.group(1).strip().title()
    # "Furniture revenue in June 2025", "revenue for Furniture".
    match = re.search(
        r"\b(?:revenue|sales|orders?)\s+(?:for|from|of)\s+"
        r"([a-z][a-z &_-]{1,30}?)(?:\s+(?:in|during|this|last)\b|$)", text)
    if match:
        value = match.group(1).strip()
        if value and value.split()[0] not in _NOT_CATEGORY \
                and "categor" not in value:
            return value.title()
    match = re.match(
        r"^(?:show\s+|give\s+|what\s+is\s+|how\s+much\s+)?"
        r"([a-z][a-z &_-]{1,30}?)\s+(?:revenue|sales)\b", text)
    if match:
        words = match.group(1).split()
        if words and len(words) <= 3 and not any(
                w in _NOT_CATEGORY for w in words):
            return " ".join(words).title()
    return None


def _dimension(text):
    if re.search(r"\b(products?|items?)\b", text):
        return "product"
    if re.search(r"\bcategor(y|ies)\b", text):
        return "category"
    if re.search(r"\b(customers?|clients?|buyers?)\b", text):
        return "customer"
    return None


def parse_question(question):
    """Return (QueryPlan, unsupported_reason_or_None)."""
    text = _normalize(question)

    for pattern, reason in UNSUPPORTED:
        if re.search(pattern, text):
            return clarify_plan(), reason

    months = _month_mentions(text)
    time_range = _time_range(text, months)
    category = _category(text)
    metric = _metric(text)
    dimension = _dimension(text)
    asks_stock = bool(re.search(
        r"\b(in (my|the|our) (store|shop|stock|inventory)|stock|"
        r"inventory|on hand|in warehouse)\b", text))

    # Report generation: "generate a revenue report".
    if re.search(r"\breport\b", text) and re.search(
            r"\b(generate|create|make|build|prepare|give|show|download|"
            r"export)\b", text):
        return QueryPlan(intent="report", metric="revenue",
                         report_type=_report_type(text),
                         forecast_months=_forecast_months(text),
                         category=category), None


    # Store/warehouse inventory and market demand. These come before
    # generic quantity/ranking patterns so "stock in Lahore
    # warehouse" and "market demand of Standing Desk" are not read as
    # sales questions.
    if re.search(r"\b(low stock|running low|stock is low|near to "
                 r"finish|about to finish)\b", text):
        return QueryPlan(intent="inventory",
                         inventory_view="low_stock",
                         asks_stock=True), None
    if re.search(r"\b(out of stock|no stock|zero stock|stock "
                 r"finished|finished stock)\b", text):
        return QueryPlan(intent="inventory",
                         inventory_view="out_of_stock",
                         asks_stock=True), None
    if re.search(r"\b(stock value|inventory value|value of (the )?"
                 r"(stock|inventory))\b", text):
        return QueryPlan(intent="inventory",
                         inventory_view="stock_value",
                         asks_stock=True), None
    if re.search(r"\b(finish soon|finishing soon|will finish|run "
                 r"out soon|running out|stock cover|days of stock|"
                 r"how long.*stock.*last)\b", text):
        return QueryPlan(intent="demand",
                         demand_view="finishing_soon",
                         asks_stock=True), None
    if re.search(r"\b(reorder|re-order|purchase next|buy next|order "
                 r"next|what should i (buy|order|purchase))\b", text):
        return QueryPlan(intent="demand", demand_view="reorder",
                         asks_stock=True), None
    if re.search(r"\bdemand\b", text) and re.search(
            r"\b(increasing|increase|rising|rise|growing|growth|up)\b",
            text):
        return QueryPlan(intent="demand", demand_view="rising"), None
    if re.search(r"\bdemand\b", text) and re.search(
            r"\b(decreasing|decrease|falling|fall|dropping|down)\b",
            text):
        return QueryPlan(intent="demand", demand_view="falling"), None
    demand_item = re.search(
        r"\b(?:market )?demand (?:of|for) ([a-z0-9][a-z0-9 &_-]{1,50})$",
        text) or re.search(
        r"^([a-z0-9][a-z0-9 &_-]{1,50}?) (?:market )?demand$", text)
    if demand_item:
        return QueryPlan(
            intent="demand", demand_view="product_demand",
            item_name=demand_item.group(1).strip().title()), None
    if re.search(r"\b(market demand|demand of (the )?products?|top "
                 r"demand|highest demand|demand report)\b", text):
        return QueryPlan(intent="demand",
                         demand_view="overview"), None
    warehouse_match = re.search(
        r"\bstock in (?:the )?([a-z0-9][a-z0-9 &_-]{1,40}?) "
        r"(?:warehouse|store|godown)\b", text) or re.search(
        r"^([a-z0-9][a-z0-9 &_-]{1,40}?) (?:warehouse|store|godown) "
        r"stock\b", text)
    if warehouse_match and warehouse_match.group(1).strip() not in (
            "my", "the", "our", "a"):
        return QueryPlan(
            intent="inventory", inventory_view="warehouse",
            warehouse_name=warehouse_match.group(1).strip().title(),
            asks_stock=True), None
    if re.search(r"\b(how much|how many|total|show|list)? ?"
                 r"(product|products|item|items|stock|units)? ?"
                 r"(in|at) (the |my |our )?(warehouse|godown|"
                 r"inventory)\b", text) or re.search(
            r"\b(warehouse stock|stock by warehouse|stock in "
            r"warehouse|inventory summary|stock summary|current "
            r"stock|total stock)\b", text):
        return QueryPlan(intent="inventory",
                         inventory_view="overview",
                         asks_stock=True), None
    stock_item = re.search(
        r"\bstock (?:of|for) ([a-z0-9][a-z0-9 &_-]{1,50})$", text)
    if stock_item:
        return QueryPlan(
            intent="inventory", inventory_view="product_stock",
            item_name=stock_item.group(1).strip().title(),
            asks_stock=True), None

    # Forecasting: "forecast next 3 months revenue", "predict sales".
    if re.search(r"\b(forecast|predict|prediction|projected|"
                 r"projection)\b", text) or (
            re.search(r"\bnext\s+(\d{1,2}|month|year|"
                      + "|".join(NUMBER_WORDS) + r")\b", text)
            and re.search(r"\b(revenue|sales|income)\b", text)):
        return QueryPlan(intent="forecast", metric="revenue",
                         dimension="month",
                         forecast_months=_forecast_months(text),
                         category=category), None

    # Why did revenue change?
    if re.search(r"\bwhy\b", text) and re.search(
            r"\b(revenue|sales|income)\b", text):
        compare = months[1] if len(months) > 1 else "last_month"
        current = months[0] if months else "this_month"
        if compare == current:
            compare = "last_month"
        return QueryPlan(intent="explain_change", metric="revenue",
                         time_range=current, compare_range=compare,
                         category=category), None

    # Data overview: "what is in this file", "summary of my data".
    if re.search(r"\b(what is in|what's in|whats in|describe|overview|"
                 r"summary of|about this|columns?|date range)\b", text) \
            and re.search(r"\b(file|data|dataset|source|csv|excel|sheet)\b",
                          text) \
            or re.search(r"^(give |show )?(me )?(a )?summary( of (the |my )?"
                         r"(data|file))?$", text):
        return QueryPlan(intent="data_overview", category=category), None

    # Status questions: "how many cancelled orders", "refunded amount".
    status_match = re.search(
        r"\b(cancelled|canceled|cancel|refunded|refund|pending|failed|"
        r"failure|completed|complete|paid|delivered|shipped)\b", text)
    if status_match and re.search(
            r"\b(how many|how much|number of|total|count|orders?|amount|"
            r"revenue|sales)\b", text) \
            and not re.search(r"\b(top|best|worst|ranking)\b", text):
        return QueryPlan(
            intent="status_count", metric=metric, time_range=time_range,
            category=category,
            status=STATUS_WORDS[status_match.group(1)]), None

    # Not sold / did not buy: "which product not sale this month",
    # "products with no sales in June", "customers who did not buy".
    not_sold = re.search(
        r"\b(not|no|never|did ?n'?t|did not|zero)\b[^.]{0,30}?"
        r"\b(sale|sell|sold|selling|buy|bought|order|ordered|purchase|"
        r"purchased)\b", text) or re.search(
        r"\b(sale|sell|sold|selling)\b[^.]{0,20}?\b(not|no|never|zero)\b",
        text) or re.search(r"\bunsold\b|\bno sales\b|\bzero sales\b", text)
    if not_sold and dimension in ("product", "customer"):
        return QueryPlan(intent="not_sold", dimension=dimension,
                         time_range=time_range, category=category), None

    # Inactive customers (explicit inactivity wording).
    if re.search(r"\b(inactive|dormant|stopped buying)\b", text) and \
            re.search(r"\b(customers?|clients?|buyers?)\b", text):
        match = re.search(r"\b(\d{1,4})\s*days?\b", text)
        days = int(match.group(1)) if match else 90
        return QueryPlan(intent="customer_activity", dimension="customer",
                         inactive_days=max(1, min(3650, days)),
                         category=category), None
    if re.search(r"\b(not ordered|haven'?t ordered|no orders? (in|for))\b",
                 text) and re.search(r"\b(customers?|clients?|buyers?)\b",
                                     text) \
            and time_range == "all_time":
        match = re.search(r"\b(\d{1,4})\s*days?\b", text)
        days = int(match.group(1)) if match else 90
        return QueryPlan(intent="customer_activity", dimension="customer",
                         inactive_days=max(1, min(3650, days)),
                         category=category), None

    # Compare two periods.
    if re.search(r"\b(compare|comparison|versus|vs\.?|difference between)\b",
                 text) or len(months) >= 2:
        if len(months) >= 2:
            current, compare = months[1], months[0]
        elif "this month" in text and re.search(r"\blast month\b", text):
            current, compare = "this_month", "last_month"
        elif re.search(r"\blast (two|2) months\b", text):
            current, compare = "this_month", "last_month"
        elif time_range != "all_time":
            current, compare = time_range, "last_month"
            if current == compare:
                current = "this_month"
        else:
            return clarify_plan(), (
                "Which two periods should I compare? For example: "
                "\"Compare revenue between January 2026 and February 2026.\"")
        return QueryPlan(intent="comparison", metric=metric,
                         time_range=current, compare_range=compare,
                         category=category), None

    # Biggest / smallest single order.
    if re.search(r"\b(biggest|largest|highest|maximum|max|smallest|lowest|"
                 r"minimum|min)\b", text) and re.search(
            r"\borders?\b", text) and not dimension:
        extreme = "min" if re.search(
            r"\b(smallest|lowest|minimum|min)\b", text) else "max"
        return QueryPlan(intent="order_extreme", metric="revenue",
                         extreme=extreme, time_range=time_range,
                         category=category), None

    # Count distinct / list: "how much product in my store",
    # "how many customers", "list all products", "total categories".
    count_word = re.search(
        r"\b(how many|how much|number of|total|count|list|show all|"
        r"all the|distinct|unique)\b", text)
    if dimension and count_word and not re.search(
            r"\b(top|best|worst|highest|lowest|least|performed|ranking|"
            r"by revenue|by sales|by quantity|repeat|inactive)\b", text):
        return QueryPlan(intent="count_distinct", dimension=dimension,
                         time_range=time_range, category=category,
                         asks_stock=asks_stock), None
    if asks_stock and dimension:
        return QueryPlan(intent="count_distinct", dimension=dimension,
                         time_range=time_range, category=category,
                         asks_stock=True), None

    # Quantity: "total quantity sold", "quantity by product",
    # "best product by quantity", "how many units sold".
    if re.search(r"\b(quantity|qty|units?)\b", text) or re.search(
            r"\bhow many (items|pieces)\b", text) or re.search(
            r"\b(most sold|sold the most|sold most)\b", text):
        ascending = bool(re.search(
            r"\b(worst|lowest|least|bottom|smallest)\b", text))
        if dimension and re.search(
                r"\b(top|best|worst|highest|lowest|least|bottom|most|"
                r"by quantity|by units|performed|selling|sold)\b", text) \
                and not re.search(r"\bby (product|category|customer)\b",
                                  text):
            return QueryPlan(intent="ranking", metric="quantity",
                             dimension=dimension, time_range=time_range,
                             limit=_limit(text), category=category,
                             ascending=ascending), None
        return QueryPlan(intent="quantity", metric="quantity",
                         dimension=dimension or "none",
                         time_range=time_range, category=category,
                         ascending=ascending), None

    # Monthly trend.
    if re.search(r"\b(trend|monthly|over time|by month|each month|"
                 r"per month|growth)\b", text) and re.search(
            r"\b(revenue|sales|orders?|income)\b", text):
        return QueryPlan(intent="trend", metric=metric, dimension="month",
                         time_range=time_range, category=category), None

    # Ranking: top/best/worst/least products, categories, or customers,
    # including "revenue by category" and "best selling product".
    if dimension and re.search(
            r"\b(top|bottom|best|worst|highest|lowest|least|most|"
            r"performed|performing|selling|sold|by revenue|by sales|"
            r"ranking|rank)\b", text):
        return QueryPlan(
            intent="ranking", metric="revenue", dimension=dimension,
            time_range=time_range, limit=_limit(text), category=category,
            ascending=bool(re.search(
                r"\b(worst|lowest|least|bottom|poorest)\b", text))), None
    if dimension and re.search(
            r"\b(revenue|sales|income)\s+by\s+(product|category|customer)\b",
            text):
        return QueryPlan(intent="ranking", metric="revenue",
                         dimension=dimension, time_range=time_range,
                         limit=20, category=category), None

    if dimension and re.search(r"\b(revenue|sales|income)\b", text) \
            and not re.search(r"\b(how much|total)\b", text):
        return QueryPlan(intent="ranking", metric="revenue",
                         dimension=dimension, time_range=time_range,
                         limit=20, category=category), None

    # Repeat customers / customer activity.
    if re.search(r"\brepeat\b", text) and re.search(
            r"\b(customers?|clients?|buyers?)\b", text):
        return QueryPlan(intent="customer_activity", metric="customers",
                         dimension="customer", time_range=time_range,
                         category=category), None

    # Plain KPI questions, including a named month or category:
    # "Furniture revenue in June 2025", "how many orders in December".
    if re.search(r"\b(revenue|sales|income|orders?|customers?|clients?|"
                 r"average order|aov)\b", text) and (
            re.search(r"\b(how much|how many|total|what|show|give|"
                      r"generated?|made|earned?|number of)\b", text)
            or category or months or time_range != "all_time"
            or re.search(r"average order|\baov\b", text)):
        return QueryPlan(intent="kpi", metric=metric,
                         time_range=time_range, category=category), None

    return clarify_plan(), None
