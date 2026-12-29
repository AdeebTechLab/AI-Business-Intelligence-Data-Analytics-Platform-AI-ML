"""Run the analyst workflow, read conversations."""
from app.agents.workflow import run_workflow
from app.core.errors import ApiError
from app.repositories.repositories import Conversations, Messages
from app.services.serializers import conversation_out, message_out


def ask(db, settings, user, org, membership, body):
    state = run_workflow(db, settings, user, org, membership,
                         body.source_id, body.question,
                         conversation_id=body.conversation_id)
    if state.get("status") == "rejected":
        code = state.get("error_code", "data_source_not_found")
        status = 422 if code == "conversation_source_mismatch" else 404
        raise ApiError(status, code,
                       state.get("error_message", "Not found."))
    return state["response"]


def list_conversations(db, user, org):
    return [conversation_out(item)
            for item in Conversations(db).for_user(org["_id"], user["_id"])]


def get_messages(db, user, org, conversation_id):
    conversation = Conversations(db).by_id(org["_id"], user["_id"],
                                           conversation_id)
    if not conversation:
        raise ApiError(404, "conversation_not_found",
                       "Conversation not found.")
    messages = Messages(db).for_conversation(org["_id"],
                                             conversation["_id"])
    return {"conversation": conversation_out(conversation),
            "messages": [message_out(message) for message in messages]}
