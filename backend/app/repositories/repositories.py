from datetime import datetime, timezone
from bson import ObjectId
from bson.errors import InvalidId

def now():
    return datetime.now(timezone.utc)

def to_id(value):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None

class Users:
    def __init__(self, db): self.col = db.users
    def by_email(self, email): return self.col.find_one({"email": email.lower()})
    def by_id(self, user_id):
        oid = to_id(user_id)
        return self.col.find_one({"_id": oid}) if oid else None
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def delete(self, user_id): self.col.delete_one({"_id": user_id})
    def update_name(self, user_id, name):
        self.col.update_one({"_id": user_id}, {"$set": {"name": name, "updated_at": now()}})
    def bump_token_version(self, user_id):
        self.col.update_one({"_id": user_id}, {"$inc": {"token_version": 1}})

class Organizations:
    def __init__(self, db): self.col = db.organizations
    def by_id(self, org_id):
        oid = to_id(org_id) if isinstance(org_id, str) else org_id
        return self.col.find_one({"_id": oid}) if oid else None
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def delete(self, org_id): self.col.delete_one({"_id": org_id})

class Members:
    def __init__(self, db): self.col = db.organization_members
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def delete_for_org(self, org_id): self.col.delete_many({"organization_id": org_id})
    def membership(self, org_id, user_id):
        return self.col.find_one({"organization_id": org_id, "user_id": user_id})
    def for_user(self, user_id):
        return list(self.col.find({"user_id": user_id}).sort("created_at", 1))
    def for_org(self, org_id):
        return list(self.col.find({"organization_id": org_id}).sort("created_at", 1))

class Audit:
    def __init__(self, db): self.col = db.audit_logs
    def log(self, action, actor_user_id=None, organization_id=None, target=None):
        self.col.insert_one({
            "action": action,
            "actor_user_id": actor_user_id,
            "organization_id": organization_id,
            "target": target,
            "created_at": now(),
        })

class DataSources:
    def __init__(self, db): self.col = db.data_sources
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def by_id(self, org_id, source_id):
        oid = to_id(source_id) if isinstance(source_id, str) else source_id
        if not oid:
            return None
        return self.col.find_one({"_id": oid, "organization_id": org_id})
    def for_org(self, org_id):
        return list(self.col.find({"organization_id": org_id}).sort("created_at", -1))
    def delete(self, org_id, source_id):
        return self.col.delete_one(
            {"_id": source_id, "organization_id": org_id}).deleted_count

class DatasetRows:
    def __init__(self, db): self.col = db.dataset_rows
    def insert_many(self, org_id, source_id, rows):
        docs = [{"organization_id": org_id, "source_id": source_id,
                 "row_index": i, "data": row} for i, row in enumerate(rows)]
        for start in range(0, len(docs), 1000):
            self.col.insert_many(docs[start:start + 1000])
        return len(docs)
    def _rows(self, org_id, source_id, limit=None):
        cursor = self.col.find(
            {"organization_id": org_id, "source_id": source_id}
        ).sort("row_index", 1)
        if limit:
            cursor = cursor.limit(limit)
        return [doc["data"] for doc in cursor]
    def preview(self, org_id, source_id, limit=20):
        return self._rows(org_id, source_id, limit=limit)
    def all_rows(self, org_id, source_id):
        return self._rows(org_id, source_id)
    def delete_for_source(self, org_id, source_id):
        return self.col.delete_many(
            {"organization_id": org_id, "source_id": source_id}).deleted_count

class Conversations:
    def __init__(self, db): self.col = db.conversations
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def by_id(self, org_id, user_id, conversation_id):
        oid = to_id(conversation_id) if isinstance(conversation_id, str) \
            else conversation_id
        if not oid:
            return None
        return self.col.find_one({"_id": oid, "organization_id": org_id,
                                  "user_id": user_id})
    def for_user(self, org_id, user_id):
        return list(self.col.find(
            {"organization_id": org_id, "user_id": user_id}
        ).sort("updated_at", -1).limit(50))
    def touch(self, conversation_id):
        self.col.update_one({"_id": conversation_id},
                            {"$set": {"updated_at": now()}})

class Messages:
    def __init__(self, db): self.col = db.messages
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def for_conversation(self, org_id, conversation_id):
        return list(self.col.find(
            {"organization_id": org_id,
             "conversation_id": conversation_id}).sort("created_at", 1))

class AgentLogs:
    def __init__(self, db): self.col = db.agent_execution_logs
    def insert(self, doc): return self.col.insert_one(doc).inserted_id

class Reports:
    def __init__(self, db): self.col = db.reports
    def insert(self, doc): return self.col.insert_one(doc).inserted_id
    def by_id(self, org_id, report_id):
        oid = to_id(report_id) if isinstance(report_id, str) else report_id
        if not oid:
            return None
        return self.col.find_one({"_id": oid, "organization_id": org_id})
    def for_org(self, org_id):
        return list(self.col.find({"organization_id": org_id})
                    .sort("created_at", -1).limit(100))
