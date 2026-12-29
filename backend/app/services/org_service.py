from app.core.errors import ApiError
from app.repositories.repositories import Audit, Members, Organizations, Users, now
from app.services.serializers import org_out

def create_organization(db, user, body):
    orgs, members, audit = Organizations(db), Members(db), Audit(db)
    org_id = orgs.insert({"name": body.name, "created_by": user["_id"], "created_at": now()})
    try:
        members.insert({"organization_id": org_id, "user_id": user["_id"],
                        "role": "org_admin", "created_at": now()})
    except Exception:
        orgs.delete(org_id)
        raise
    audit.log("organization.create", actor_user_id=user["_id"], organization_id=org_id)
    return org_out(orgs.by_id(org_id))

def list_members(db, org):
    users, members = Users(db), Members(db)
    out = []
    for m in members.for_org(org["_id"]):
        u = users.by_id(str(m["user_id"]))
        if u:
            out.append({"user_id": str(u["_id"]), "name": u["name"],
                        "email": u["email"], "role": m["role"]})
    return out

def add_member(db, actor, org, actor_membership, body):
    if actor_membership["role"] != "org_admin":
        raise ApiError(403, "forbidden", "Only an organization admin can add members.")
    users, members, audit = Users(db), Members(db), Audit(db)
    target = users.by_email(body.email.lower())
    if not target:
        raise ApiError(404, "user_not_found",
                       "No account with this email. Ask them to register first.")
    if members.membership(org["_id"], target["_id"]):
        raise ApiError(409, "already_member", "This user is already a member.")
    members.insert({"organization_id": org["_id"], "user_id": target["_id"],
                    "role": body.role, "created_at": now()})
    audit.log("organization.member_add", actor_user_id=actor["_id"],
              organization_id=org["_id"], target=str(target["_id"]))
    return {"user_id": str(target["_id"]), "name": target["name"],
            "email": target["email"], "role": body.role}
