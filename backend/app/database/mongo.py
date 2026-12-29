import logging
from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

logger = logging.getLogger("app.database")

def connect(settings):
    client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=3000)
    return client[settings.mongodb_db_name]

def create_indexes(db):
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.organization_members.create_index(
        [("organization_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
    db.organization_members.create_index([("user_id", ASCENDING)])
    db.audit_logs.create_index([("organization_id", ASCENDING), ("created_at", ASCENDING)])
    db.data_sources.create_index(
        [("organization_id", ASCENDING), ("created_at", ASCENDING)])
    db.dataset_rows.create_index(
        [("organization_id", ASCENDING), ("source_id", ASCENDING),
         ("row_index", ASCENDING)])
    db.conversations.create_index(
        [("organization_id", ASCENDING), ("user_id", ASCENDING),
         ("updated_at", ASCENDING)])
    db.messages.create_index(
        [("organization_id", ASCENDING), ("conversation_id", ASCENDING),
         ("created_at", ASCENDING)])
    db.agent_execution_logs.create_index(
        [("organization_id", ASCENDING), ("created_at", ASCENDING)])
    db.reports.create_index(
        [("organization_id", ASCENDING), ("created_at", ASCENDING)])

def ping(db):
    try:
        db.command("ping")
        return True
    except PyMongoError:
        return False
    except Exception:
        return False
