import hashlib
import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from models import ChatConversation, ChatMessage, ChatbotRequestUsage, db


GUEST_SESSION_HEADER = "X-Chatbot-Guest-Session"
GUEST_SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 30


def _serializer():
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"],
        salt="eduassist-guest-session-v1",
    )


def issue_guest_session():
    return _serializer().dumps(str(uuid.uuid4()))


def guest_subject_hash(token):
    if not isinstance(token, str) or not token:
        return None
    try:
        guest_id = _serializer().loads(
            token,
            max_age=GUEST_SESSION_MAX_AGE_SECONDS,
        )
        uuid.UUID(guest_id)
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None

    return _hash_subject(f"guest:{guest_id}")


def _hash_subject(subject):
    key = str(current_app.config["SECRET_KEY"]).encode("utf-8")
    return hmac.new(key, subject.encode("utf-8"), hashlib.sha256).hexdigest()


def quota_subject_hash(current_user, guest_hash, remote_address):
    if current_user:
        return _hash_subject(f"user:{current_user.id}")
    if guest_hash:
        return _hash_subject(f"guest-hash:{guest_hash}")
    return _hash_subject(f"ip:{remote_address or 'unknown'}")


def _configured_limit(setting_name, default):
    try:
        return max(1, int(os.getenv(setting_name, str(default))))
    except (TypeError, ValueError):
        return default


def daily_request_limit(current_user):
    if current_user:
        return _configured_limit("CHATBOT_USER_DAILY_LIMIT", 50)
    return _configured_limit("CHATBOT_GUEST_DAILY_LIMIT", 20)


def consume_daily_request(subject_hash, limit):
    usage_date = datetime.now(timezone.utc).date()
    dialect = db.session.get_bind().dialect.name
    values = {
        "subject_hash": subject_hash,
        "usage_date": usage_date,
        "request_count": 1,
        "updated_at": datetime.now(timezone.utc),
    }

    if dialect == "postgresql":
        insert = postgresql_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        return _consume_daily_request_with_lock(subject_hash, usage_date, limit)

    statement = insert(ChatbotRequestUsage).values(**values)
    statement = statement.on_conflict_do_update(
        index_elements=[
            ChatbotRequestUsage.subject_hash,
            ChatbotRequestUsage.usage_date,
        ],
        set_={
            "request_count": ChatbotRequestUsage.request_count + 1,
            "updated_at": values["updated_at"],
        },
        where=ChatbotRequestUsage.request_count < limit,
    )
    result = db.session.execute(statement)
    db.session.commit()
    return result.rowcount == 1


def _consume_daily_request_with_lock(subject_hash, usage_date, limit):
    row = (
        ChatbotRequestUsage.query
        .filter_by(subject_hash=subject_hash, usage_date=usage_date)
        .with_for_update()
        .first()
    )
    if row:
        if row.request_count >= limit:
            db.session.rollback()
            return False
        row.request_count += 1
        db.session.commit()
        return True

    db.session.add(ChatbotRequestUsage(
        subject_hash=subject_hash,
        usage_date=usage_date,
        request_count=1,
    ))
    try:
        db.session.commit()
        return True
    except IntegrityError:
        db.session.rollback()
        return _consume_daily_request_with_lock(subject_hash, usage_date, limit)


def get_owned_conversation(conversation_id, current_user, guest_hash):
    conversation = db.session.get(ChatConversation, conversation_id)
    if conversation is None:
        return None
    if current_user:
        return conversation if conversation.user_id == current_user.id else None
    if (
        guest_hash
        and conversation.user_id is None
        and hmac.compare_digest(conversation.guest_subject_hash or "", guest_hash)
    ):
        return conversation
    return None


def create_conversation(current_user, guest_hash, title, language):
    conversation = ChatConversation(
        id=str(uuid.uuid4()),
        user_id=current_user.id if current_user else None,
        guest_subject_hash=None if current_user else guest_hash,
        title=title[:160],
        language=language,
    )
    db.session.add(conversation)
    db.session.commit()
    return conversation


def recent_messages(conversation, limit=8):
    rows = (
        ChatMessage.query
        .filter_by(conversation_id=conversation.id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return [
        {"role": row.role, "content": row.content}
        for row in reversed(rows)
    ]


def record_message(conversation, role, content, *, sources=None, intent=None,
                   provider_status=None, model_name=None, prompt_tokens=None,
                   completion_tokens=None):
    conversation_id = conversation.id
    message = ChatMessage(
        conversation_id=conversation_id,
        role=role,
        content=content,
        sources=sources,
        intent=intent,
        provider_status=provider_status,
        model_name=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    db.session.add(message)
    db.session.flush()
    message_id = message.id
    db.session.commit()
    return message_id


def prune_expired_conversations(retention_days=30, batch_size=100):
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    expired = (
        ChatConversation.query
        .filter(ChatConversation.updated_at < cutoff)
        .order_by(ChatConversation.updated_at.asc())
        .limit(batch_size)
        .all()
    )
    for conversation in expired:
        db.session.delete(conversation)
    db.session.commit()
    return len(expired)


def serialize_conversation(conversation, include_messages=False):
    result = {
        "id": conversation.id,
        "title": conversation.title,
        "language": conversation.language,
        "updated_at": conversation.updated_at.isoformat(),
    }
    if include_messages:
        result["messages"] = [
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "sources": message.sources or [],
                "intent": message.intent,
                "created_at": message.created_at.isoformat(),
                "feedback": (
                    {"rating": message.feedback.rating}
                    if message.feedback else None
                ),
            }
            for message in conversation.messages
        ]
    return result
