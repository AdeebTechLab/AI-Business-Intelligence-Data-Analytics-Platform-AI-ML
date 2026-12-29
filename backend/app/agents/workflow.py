"""LangGraph workflow for one analyst question.

authenticate/org-context -> understand -> route -> validate plan ->
execute -> analyze -> chart -> insight -> save -> respond.

The graph is a straight line with one conditional branch (reject skips
execution), so it always terminates in a bounded number of steps.
"""
import logging
import time
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agents.assistant import (build_facts_packet, chat_answer,
                                  llm_configured,
                                  packet_calculation_context)
from app.agents.execution import (execute_plan, format_demand_result,
                                  format_inventory_result)
from app.agents.llm_parser import understand
from app.agents.plan import QueryPlan, clarify_plan
from app.repositories.repositories import (AgentLogs, Audit, Conversations,
                                           DataSources, DatasetRows,
                                           Messages, now)

logger = logging.getLogger("app.analyst")

CLARIFY_TEXT = (
    "I could not match that to a question I can calculate from this data "
    "source, so I will not guess. Try one of these:\n"
    "- How much revenue did we generate this month?\n"
    "- Show my top five products by revenue last month.\n"
    "- Show monthly sales trends.\n"
    "- Compare sales between January 2026 and February 2026.\n"
    "- Which customers are inactive?\n"
    "- Which products did not sell this month?\n"
    "- How many products are in this file?\n"
    "- Which are the worst selling products?\n"
    "- How many cancelled orders are there?\n"
    "- What is in this file?\n"
    "- Why did revenue decrease?\n"
    "- Forecast revenue for the next 3 months.\n"
    "- Generate a revenue report.\n"
    "- How much product is in the warehouse?\n"
    "- Which products are low stock?\n"
    "- What is the market demand of Standing Desk?\n"
    "- Which product will finish soon?\n"
    "- What should I reorder next month?\n\n"
    "You are using the rule-based engine, which answers calculable "
    "questions like these. Add an LLM key (see the README) to enable "
    "full assistant conversation: any question about this file, "
    "follow-ups, and business advice such as how to increase sales.")


class AnalystState(TypedDict, total=False):
    db: object
    settings: object
    user: dict
    org: dict
    membership: dict
    source_id: str
    question: str
    conversation_id: Optional[str]
    source: Optional[dict]
    conversation: Optional[dict]
    history: list
    rows: list
    roles: Optional[dict]
    plan: Optional[QueryPlan]
    engine: str
    route: str
    unsupported_reason: Optional[str]
    result: Optional[dict]
    answer: str
    status: str
    error_code: Optional[str]
    error_message: Optional[str]
    response: Optional[dict]
    started_at: float


def _authenticate_context(state):
    """Org context comes from the authenticated membership (checked by the
    route dependency). Here the source and conversation are checked
    against that organization; anything else is rejected as not found."""
    db, org, user = state["db"], state["org"], state["user"]
    source = DataSources(db).by_id(org["_id"], state["source_id"])
    if not source:
        return {"status": "rejected", "route": "reject",
                "error_code": "data_source_not_found",
                "error_message": "Data source not found."}
    conversation = None
    if state.get("conversation_id"):
        conversation = Conversations(db).by_id(
            org["_id"], user["_id"], state["conversation_id"])
        if not conversation:
            return {"status": "rejected", "route": "reject",
                    "error_code": "conversation_not_found",
                    "error_message": "Conversation not found."}
        if str(conversation["source_id"]) != str(source["_id"]):
            return {"status": "rejected", "route": "reject",
                    "error_code": "conversation_source_mismatch",
                    "error_message": "That conversation belongs to a "
                                     "different data source. Start a new "
                                     "conversation for this source."}
    history = []
    if conversation is not None:
        # Org-scoped read of this user's own conversation only; the
        # conversation itself was already checked against org + user.
        stored = Messages(db).for_conversation(org["_id"],
                                               conversation["_id"])
        history = [{"role": item.get("role"),
                    "content": item.get("content")}
                   for item in stored[-10:]]
    return {"source": source, "conversation": conversation,
            "history": history, "status": "running"}


def _understand_question(state):
    plan, engine, reason = understand(state["question"], state["settings"],
                                      history=state.get("history"))
    return {"plan": plan, "engine": engine, "unsupported_reason": reason}


def _route(state):
    return {"route": state["plan"].intent}


def _validate_plan(state):
    try:
        plan = QueryPlan.model_validate(state["plan"].model_dump())
    except (ValidationError, AttributeError):
        logger.warning("invalid query plan; asking for clarification")
        return {"plan": clarify_plan(), "route": "clarify"}
    return {"plan": plan, "route": plan.intent}


def _execute(state):
    plan = state["plan"]
    source = state["source"]
    rows = DatasetRows(state["db"]).all_rows(state["org"]["_id"],
                                             source["_id"])
    roles = (source.get("profile") or {}).get("roles")
    # Rows stay in workflow state so the assistant layer can build its
    # facts packet even when the question is conversational (clarify
    # plan) rather than a single calculable intent.
    if plan.intent in ("clarify", "reject"):
        return {"result": None, "rows": rows, "roles": roles}
    if plan.intent in ("inventory", "demand"):
        # Org-joined: demand joins the latest sales + inventory
        # sources in this organization; inventory reads this source.
        base = {"intent": plan.intent, "period_label": "",
                "chart": None, "table": None, "facts": [],
                "patterns": [], "hypotheses": [], "next_steps": [],
                "calculation_context": None}
        if plan.intent == "inventory":
            from app.services.inventory_service import get_inventory
            inventory = get_inventory(state["db"], state["org"],
                                      str(source["_id"]))
            result = format_inventory_result(base, plan, inventory)
        else:
            from app.services.demand_service import get_demand
            demand = get_demand(state["db"], state["org"],
                                str(source["_id"]))
            result = format_demand_result(base, plan, demand)
            for note in demand.get("notes", []):
                if note not in result["patterns"]:
                    result["patterns"].append(note)
        return {"result": result, "rows": rows, "roles": roles}
    if plan.intent == "report":
        from app.services import report_service
        report = report_service.create_report(
            state["db"], state["user"], state["org"],
            str(source["_id"]), plan.report_type,
            forecast_months=plan.forecast_months)
        metrics = report["metrics"]
        revenue = metrics["total_revenue"]
        result = {
            "intent": "report",
            "period_label": report["period"]["label"],
            "chart": None,
            "table": {"columns": ["Metric", "Value"], "rows": [
                ["Total revenue", revenue],
                ["Total orders", metrics["total_orders"]],
                ["Total customers", metrics["total_customers"]],
                ["Average order value",
                 metrics["average_order_value"]]]},
            "facts": [
                f"I created your {report['title']}. Counted revenue "
                f"for {report['period']['label']}: "
                + ("not available." if revenue is None
                   else f"{revenue:,.2f}."),
                "The report is saved in your organization. Open the "
                "Reports page to view it and download PDF, Excel, or "
                "CSV."],
            "patterns": [], "hypotheses": [],
            "next_steps": ["Download the report from the Reports page, "
                           "or ask for a customer, product, sales, or "
                           "forecast report."],
            "calculation_context": report["calculation_context"],
            "report_id": report["id"],
            "report": report,
        }
        return {"result": result, "rows": rows, "roles": roles}
    return {"result": execute_plan(plan, rows, roles=roles),
            "rows": rows, "roles": roles}


def _analyze(state):
    """Patterns were derived during execution from the same numbers;
    this node only guarantees the sections exist."""
    result = state.get("result")
    if result is None:
        return {}
    for key in ("facts", "patterns", "hypotheses", "next_steps"):
        result.setdefault(key, [])
    return {"result": result}


def _chart(state):
    result = state.get("result")
    if result is None:
        return {}
    chart = result.get("chart")
    if chart is not None:
        valid = chart.get("type") in ("bar", "line", "kpi") and \
            isinstance(chart.get("data"), list) and chart["data"] and \
            all(isinstance(point.get("value"), (int, float))
                for point in chart["data"])
        if not valid:
            result["chart"] = None
    return {"result": result}


def _insight(state):
    plan = state["plan"]
    # Full assistant mode: with a model configured, every question gets
    # a conversational answer grounded in the facts packet (exact
    # QueryPlan result included when one was calculated). Advice,
    # follow-ups, and general questions about the file are answered
    # here instead of clarifying. Any model failure falls through to
    # the deterministic answer below, labelled honestly by engine.
    if llm_configured(state["settings"]) and state.get("source"):
        try:
            demand = None
            try:
                from app.services.demand_service import get_demand
                demand = get_demand(state["db"], state["org"],
                                    str(state["source"]["_id"]))
            except Exception:
                logger.warning("demand packet unavailable",
                               exc_info=True)
            packet = build_facts_packet(
                state.get("rows") or [], roles=state.get("roles"),
                source_name=state["source"].get("name"),
                result=state.get("result"), plan=plan, demand=demand)
            answer, _guard = chat_answer(
                state["question"], state["settings"], packet,
                history=state.get("history"))
            update = {"answer": answer, "engine": "llm_assistant"}
            if state.get("result") is None:
                update["result"] = {
                    "intent": plan.intent, "chart": None, "table": None,
                    "facts": [], "patterns": [], "hypotheses": [],
                    "next_steps": [],
                    "calculation_context":
                        packet_calculation_context(packet)}
            return update
        except Exception:
            logger.warning("assistant chat failed; using deterministic "
                           "answer", exc_info=True)
    if plan.intent == "clarify":
        reason = state.get("unsupported_reason")
        answer = f"{reason}\n\n{CLARIFY_TEXT}" if reason else CLARIFY_TEXT
        return {"answer": answer}
    result = state["result"]
    sections = [("Verified findings", result["facts"]),
                ("Observed patterns", result["patterns"]),
                ("Possible reasons (hypotheses, not confirmed facts)",
                 result["hypotheses"]),
                ("Suggested next steps", result["next_steps"])]
    parts = []
    for title, lines in sections:
        if lines:
            parts.append(title + "\n" + "\n".join(f"- {line}"
                                                  for line in lines))
    return {"answer": "\n\n".join(parts)}


def _save(state):
    db, org, user = state["db"], state["org"], state["user"]
    plan = state.get("plan")
    latency_ms = int((time.monotonic() - state["started_at"]) * 1000)
    AgentLogs(db).insert({
        "organization_id": org["_id"],
        "user_id": user["_id"],
        "source_id": state["source"]["_id"] if state.get("source") else None,
        "question": state["question"],
        "intent": plan.intent if plan else "reject",
        "plan": plan.model_dump() if plan else None,
        "status": state.get("status", "completed"),
        "latency_ms": latency_ms,
        "engine": state.get("engine", "rule_based"),
        "created_at": now(),
    })
    Audit(db).log("analytics.query", actor_user_id=user["_id"],
                  organization_id=org["_id"],
                  target=str(state["source"]["_id"])
                  if state.get("source") else None)
    if state.get("status") == "rejected":
        return {"response": None}

    conversation = state.get("conversation")
    if conversation is None:
        title = state["question"][:80]
        conversation_id = Conversations(db).insert({
            "organization_id": org["_id"],
            "user_id": user["_id"],
            "source_id": state["source"]["_id"],
            "title": title,
            "created_at": now(),
            "updated_at": now(),
        })
        conversation = {"_id": conversation_id}
    result = state.get("result") or {}
    Messages(db).insert({
        "organization_id": org["_id"],
        "conversation_id": conversation["_id"],
        "role": "user",
        "content": state["question"],
        "created_at": now(),
    })
    message_id = Messages(db).insert({
        "organization_id": org["_id"],
        "conversation_id": conversation["_id"],
        "role": "assistant",
        "content": state["answer"],
        "intent": plan.intent,
        "plan": plan.model_dump(),
        "chart": result.get("chart"),
        "table": result.get("table"),
        "calculation_context": result.get("calculation_context"),
        "engine": state["engine"],
        "created_at": now(),
    })
    Conversations(db).touch(conversation["_id"])
    response = {
        "answer": state["answer"],
        "intent": plan.intent,
        "plan": plan.model_dump(),
        "chart": result.get("chart"),
        "table": result.get("table"),
        "calculation_context": result.get("calculation_context"),
        "engine": state["engine"],
        "conversation_id": str(conversation["_id"]),
        "message_id": str(message_id),
        "report_id": result.get("report_id"),
        "report": result.get("report"),
    }
    return {"response": response, "status": "completed"}


def _respond(state):
    logger.info("analyst query intent=%s engine=%s status=%s",
                state["plan"].intent if state.get("plan") else "reject",
                state.get("engine", "rule_based"),
                state.get("status", "completed"))
    return {}


def _after_context(state):
    return "save" if state.get("status") == "rejected" else "understand"


def build_graph():
    graph = StateGraph(AnalystState)
    graph.add_node("authenticate_context", _authenticate_context)
    graph.add_node("understand_question", _understand_question)
    graph.add_node("route", _route)
    graph.add_node("validate_plan", _validate_plan)
    graph.add_node("execute", _execute)
    graph.add_node("analyze", _analyze)
    graph.add_node("chart", _chart)
    graph.add_node("insight", _insight)
    graph.add_node("save", _save)
    graph.add_node("respond", _respond)
    graph.add_edge(START, "authenticate_context")
    graph.add_conditional_edges("authenticate_context", _after_context,
                                {"save": "save",
                                 "understand": "understand_question"})
    graph.add_edge("understand_question", "route")
    graph.add_edge("route", "validate_plan")
    graph.add_edge("validate_plan", "execute")
    graph.add_edge("execute", "analyze")
    graph.add_edge("analyze", "chart")
    graph.add_edge("chart", "insight")
    graph.add_edge("insight", "save")
    graph.add_edge("save", "respond")
    graph.add_edge("respond", END)
    return graph.compile()


_GRAPH = None


def run_workflow(db, settings, user, org, membership, source_id, question,
                 conversation_id=None):
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    state = _GRAPH.invoke(
        {"db": db, "settings": settings, "user": user, "org": org,
         "membership": membership, "source_id": source_id,
         "question": question, "conversation_id": conversation_id,
         "started_at": time.monotonic()},
        config={"recursion_limit": 25})
    return state
