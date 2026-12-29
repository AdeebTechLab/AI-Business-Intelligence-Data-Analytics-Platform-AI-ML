import logging
from app.core.errors import ApiError
from app.repositories.repositories import Audit, Members, Organizations, Users, now
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_token
from app.services.serializers import user_out

logger = logging.getLogger("app.auth")

def register(db, settings, body):
    users, orgs, members, audit = Users(db), Organizations(db), Members(db), Audit(db)
    email = body.email.lower()
    if users.by_email(email):
        raise ApiError(409, "email_taken", "An account with this email already exists.")
    user_id = org_id = None
    try:
        user_id = users.insert({
            "name": body.name, "email": email,
            "password_hash": hash_password(body.password, settings.bcrypt_rounds),
            "token_version": 0, "created_at": now(), "updated_at": now(),
        })
        org_id = orgs.insert({"name": body.organization_name, "created_by": user_id, "created_at": now()})
        members.insert({"organization_id": org_id, "user_id": user_id,
                        "role": "org_admin", "created_at": now()})
    except Exception:
        # Clean up a half-created account so a retry starts fresh.
        if org_id:
            members.delete_for_org(org_id)
            orgs.delete(org_id)
        if user_id:
            users.delete(user_id)
        raise
    user = users.by_id(str(user_id))
    membership = members.membership(org_id, user_id)
    org = orgs.by_id(org_id)
    audit.log("auth.register", actor_user_id=user_id, organization_id=org_id)
    audit.log("organization.create", actor_user_id=user_id, organization_id=org_id)
    logger.info("user registered organization_id=%s", org_id)
    return {"access_token": create_token(user, settings), "token_type": "bearer",
            "user": user_out(user, membership, org)}

def login(db, settings, body):
    users, members, orgs, audit = Users(db), Members(db), Organizations(db), Audit(db)
    user = users.by_email(body.email.lower())
    if not user or not verify_password(body.password, user["password_hash"]):
        raise ApiError(401, "invalid_credentials", "Email or password is incorrect.")
    memberships = members.for_user(user["_id"])
    membership = memberships[0] if memberships else None
    org = orgs.by_id(membership["organization_id"]) if membership else None
    audit.log("auth.login", actor_user_id=user["_id"],
              organization_id=membership["organization_id"] if membership else None)
    return {"access_token": create_token(user, settings), "token_type": "bearer",
            "user": user_out(user, membership, org)}
