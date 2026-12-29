from fastapi import Request
from app.core.errors import ApiError
from app.repositories.repositories import Members, Organizations, Users, to_id
from app.security.tokens import decode_token

def get_db(request: Request):
    return request.app.state.db

def current_user(request: Request):
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError(401, "not_authenticated", "Please log in first.")
    payload = decode_token(header[7:].strip(), request.app.state.settings)
    user = Users(get_db(request)).by_id(payload.get("sub", ""))
    if not user:
        raise ApiError(401, "invalid_token", "Invalid session. Please log in again.")
    if payload.get("tv", 0) != user.get("token_version", 0):
        raise ApiError(401, "token_revoked", "This session was logged out. Please log in again.")
    return user

def current_context(request: Request):
    """User + organization + membership. The organization is chosen from the
    user's own memberships. An X-Organization-Id header may select among
    them, but it is always checked against membership, never trusted alone."""
    user = current_user(request)
    db = get_db(request)
    memberships = Members(db).for_user(user["_id"])
    if not memberships:
        raise ApiError(403, "no_organization", "You do not belong to an organization yet.")
    wanted = request.headers.get("x-organization-id")
    membership = None
    if wanted:
        wanted_id = to_id(wanted)
        membership = next((m for m in memberships if m["organization_id"] == wanted_id), None)
        if membership is None:
            raise ApiError(403, "forbidden", "You do not have access to this organization.")
    else:
        membership = memberships[0]
    org = Organizations(db).by_id(membership["organization_id"])
    if not org:
        raise ApiError(403, "no_organization", "Organization not found.")
    return user, org, membership
