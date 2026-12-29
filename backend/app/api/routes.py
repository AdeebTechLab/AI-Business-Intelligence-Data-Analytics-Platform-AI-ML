from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from app.core.errors import envelope
from app.core.rate_limit import auth_rate_limit
from app.database.mongo import ping
from app.repositories.repositories import Audit, Users
from app.schemas.schemas import AnalystQueryIn, LoginIn, MemberAddIn, OrganizationIn, ProfilePatchIn, RegisterIn, ReportIn
from app.security.dependencies import current_context, current_user, get_db
from app.services import (analytics_service, analyst_service, auth_service,
                          data_service, demand_service, forecast_service,
                          inventory_service, org_service, report_service)
from app.services.serializers import report_out
from app.services.serializers import org_out, user_out

router = APIRouter()

@router.get("/health", tags=["health"])
def health(request: Request):
    db_ok = ping(get_db(request))
    data = {"status": "ok" if db_ok else "degraded",
            "database": "ok" if db_ok else "unavailable", "phase": 9}
    return JSONResponse(status_code=200 if db_ok else 503, content=envelope(data))

@router.post("/api/auth/register", status_code=201, tags=["auth"],
             dependencies=[Depends(auth_rate_limit)])
def register(request: Request, body: RegisterIn):
    data = auth_service.register(get_db(request), request.app.state.settings, body)
    return envelope(data)

@router.post("/api/auth/login", tags=["auth"], dependencies=[Depends(auth_rate_limit)])
def login(request: Request, body: LoginIn):
    return envelope(auth_service.login(get_db(request), request.app.state.settings, body))

@router.post("/api/auth/logout", tags=["auth"])
def logout(request: Request):
    """Stateless JWT logout: bump token_version so every token issued so far
    stops working, and the client discards its copy."""
    user = current_user(request)
    db = get_db(request)
    Users(db).bump_token_version(user["_id"])
    Audit(db).log("auth.logout", actor_user_id=user["_id"])
    return envelope({"logged_out": True})

@router.get("/api/auth/me", tags=["auth"])
def me(request: Request):
    user, org, membership = current_context(request)
    return envelope(user_out(user, membership, org))

@router.patch("/api/auth/me", tags=["auth"])
def patch_me(request: Request, body: ProfilePatchIn):
    user, org, membership = current_context(request)
    db = get_db(request)
    Users(db).update_name(user["_id"], body.name)
    fresh = Users(db).by_id(str(user["_id"]))
    return envelope(user_out(fresh, membership, org))

@router.post("/api/organizations", status_code=201, tags=["organizations"])
def create_org(request: Request, body: OrganizationIn):
    user = current_user(request)
    return envelope(org_service.create_organization(get_db(request), user, body))

@router.get("/api/organizations/current", tags=["organizations"])
def current_org(request: Request):
    user, org, membership = current_context(request)
    data = org_out(org)
    data["your_role"] = membership["role"]
    return envelope(data)

@router.get("/api/organizations/members", tags=["organizations"])
def members(request: Request):
    user, org, membership = current_context(request)
    return envelope(org_service.list_members(get_db(request), org))

@router.post("/api/organizations/members", status_code=201, tags=["organizations"])
def add_member(request: Request, body: MemberAddIn):
    user, org, membership = current_context(request)
    return envelope(org_service.add_member(get_db(request), user, org, membership, body))

@router.post("/api/data-sources/upload", status_code=201, tags=["data-sources"])
async def upload_data_source(request: Request, file: UploadFile = File(...),
                             name: str = Form(default="")):
    user, org, membership = current_context(request)
    settings = request.app.state.settings
    # Read at most one byte past the limit, so a huge file cannot fill memory.
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    data = data_service.upload_data_source(
        get_db(request), settings, user, org, membership,
        file.filename or "", content, name=name)
    return envelope(data)

@router.get("/api/data-sources", tags=["data-sources"])
def list_data_sources(request: Request):
    user, org, membership = current_context(request)
    return envelope(data_service.list_data_sources(get_db(request), org))

@router.get("/api/data-sources/{source_id}", tags=["data-sources"])
def get_data_source(request: Request, source_id: str):
    user, org, membership = current_context(request)
    return envelope(data_service.get_data_source(get_db(request), org, source_id))

@router.delete("/api/data-sources/{source_id}", tags=["data-sources"])
def delete_data_source(request: Request, source_id: str):
    user, org, membership = current_context(request)
    return envelope(data_service.delete_data_source(
        get_db(request), user, org, membership, source_id))

@router.get("/api/analytics/summary", tags=["analytics"])
def analytics_summary(request: Request, source_id: str,
                      date_from: str = None, date_to: str = None,
                      category: str = None):
    user, org, membership = current_context(request)
    return envelope(analytics_service.get_summary(
        get_db(request), org, source_id, date_from=date_from,
        date_to=date_to, category=category))


@router.post("/api/analytics/query", tags=["analytics"])
def analytics_query(request: Request, body: AnalystQueryIn):
    user, org, membership = current_context(request)
    request.app.state.analyst_rate_limiter.check(str(user["_id"]))
    return envelope(analyst_service.ask(
        get_db(request), request.app.state.settings, user, org,
        membership, body))

@router.get("/api/conversations", tags=["analytics"])
def list_conversations(request: Request):
    user, org, membership = current_context(request)
    return envelope(analyst_service.list_conversations(
        get_db(request), user, org))

@router.get("/api/conversations/{conversation_id}/messages", tags=["analytics"])
def conversation_messages(request: Request, conversation_id: str):
    user, org, membership = current_context(request)
    return envelope(analyst_service.get_messages(
        get_db(request), user, org, conversation_id))


@router.get("/api/analytics/inventory", tags=["analytics"])
def analytics_inventory(request: Request, source_id: str):
    user, org, membership = current_context(request)
    return envelope(inventory_service.get_inventory(
        get_db(request), org, source_id))

@router.get("/api/analytics/demand", tags=["analytics"])
def analytics_demand(request: Request, source_id: str):
    user, org, membership = current_context(request)
    return envelope(demand_service.get_demand(
        get_db(request), org, source_id))

@router.get("/api/analytics/forecast", tags=["analytics"])
def analytics_forecast(request: Request, source_id: str, months: int = 3):
    user, org, membership = current_context(request)
    return envelope(forecast_service.get_forecast(
        get_db(request), org, source_id, months=months))

@router.get("/api/analytics/anomalies", tags=["analytics"])
def analytics_anomalies(request: Request, source_id: str):
    user, org, membership = current_context(request)
    return envelope(forecast_service.get_anomalies(
        get_db(request), org, source_id))

@router.post("/api/reports", status_code=201, tags=["reports"])
def create_report(request: Request, body: ReportIn):
    user, org, membership = current_context(request)
    return envelope(report_service.create_report(
        get_db(request), user, org, body.source_id, body.report_type,
        date_from=body.date_from, date_to=body.date_to,
        forecast_months=body.forecast_months))

@router.get("/api/reports", tags=["reports"])
def list_reports(request: Request):
    user, org, membership = current_context(request)
    return envelope(report_service.list_reports(get_db(request), org))

@router.get("/api/reports/{report_id}", tags=["reports"])
def get_report(request: Request, report_id: str):
    user, org, membership = current_context(request)
    doc = report_service.get_report(get_db(request), org, report_id)
    return envelope(report_out(doc, full=True))

@router.get("/api/reports/{report_id}/export", tags=["reports"])
def export_report(request: Request, report_id: str, format: str = "pdf"):
    user, org, membership = current_context(request)
    content, media_type, filename = report_service.export_report(
        get_db(request), user, org, report_id, format)
    return Response(content=content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"'})
