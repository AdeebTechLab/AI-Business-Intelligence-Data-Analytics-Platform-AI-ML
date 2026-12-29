def user_out(user, membership=None, organization=None):
    out = {"id": str(user["_id"]), "name": user["name"], "email": user["email"]}
    if membership:
        out["role"] = membership["role"]
        out["organization_id"] = str(membership["organization_id"])
    if organization:
        out["organization"] = org_out(organization)
    return out

def org_out(org):
    return {"id": str(org["_id"]), "name": org["name"],
            "created_at": org["created_at"].isoformat() if org.get("created_at") else None}

def data_source_out(source, include_profile=False):
    out = {
        "id": str(source["_id"]),
        "name": source["name"],
        "original_filename": source["original_filename"],
        "file_type": source["file_type"],
        "dataset_kind": source.get("dataset_kind")
        or (source.get("profile") or {}).get("dataset_kind")
        or "sales",
        "row_count": source["row_count"],
        "column_count": source["column_count"],
        "status": source["status"],
        "uploaded_by": str(source["uploaded_by"]),
        "created_at": source["created_at"].isoformat()
        if source.get("created_at") else None,
    }
    if include_profile:
        out["profile"] = source.get("profile")
    else:
        out["roles"] = (source.get("profile") or {}).get("roles")
    return out

def conversation_out(conversation):
    return {
        "id": str(conversation["_id"]),
        "title": conversation["title"],
        "source_id": str(conversation["source_id"]),
        "created_at": conversation["created_at"].isoformat()
        if conversation.get("created_at") else None,
        "updated_at": conversation["updated_at"].isoformat()
        if conversation.get("updated_at") else None,
    }

def message_out(message):
    out = {
        "id": str(message["_id"]),
        "role": message["role"],
        "content": message["content"],
        "created_at": message["created_at"].isoformat()
        if message.get("created_at") else None,
    }
    for key in ("intent", "plan", "chart", "table", "calculation_context",
                "engine"):
        if message.get(key) is not None:
            out[key] = message[key]
    return out

def report_out(report, full=False):
    out = {
        "id": str(report["_id"]),
        "title": report["title"],
        "report_type": report["report_type"],
        "source_id": str(report["source_id"]),
        "source_name": report.get("source_name"),
        "organization_name": report.get("organization_name"),
        "period": report.get("period"),
        "metrics": report.get("metrics"),
        "created_by": str(report["created_by"])
        if report.get("created_by") else None,
        "created_at": report["created_at"].isoformat()
        if report.get("created_at") else None,
    }
    if full:
        out["sections"] = report.get("sections", [])
        out["monthly_revenue_trend"] = report.get(
            "monthly_revenue_trend", [])
        out["top_products"] = report.get("top_products", [])
        out["forecast"] = report.get("forecast")
        out["calculation_context"] = report.get("calculation_context")
    return out
