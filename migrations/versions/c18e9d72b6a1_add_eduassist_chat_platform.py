"""Add persistent EduAssist conversations and engagement data

Revision ID: c18e9d72b6a1
Revises: 9f4c2d1e8a20
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa


revision = "c18e9d72b6a1"
down_revision = "9f4c2d1e8a20"
branch_labels = None
depends_on = None


def _create_table_if_missing(name, *columns, **kwargs):
    if not sa.inspect(op.get_bind()).has_table(name):
        op.create_table(name, *columns, **kwargs)


def _create_index_if_missing(name, table_name, columns, **kwargs):
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table(table_name) and name not in {
        index["name"] for index in inspector.get_indexes(table_name)
    }:
        op.create_index(name, table_name, columns, **kwargs)


def upgrade():
    _create_table_if_missing(
        "chat_conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("guest_subject_hash", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("language", sa.String(length=20), nullable=False),
        sa.Column("pending_action", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_index_if_missing(
        "ix_chat_conversation_user_activity",
        "chat_conversations",
        ["user_id", "updated_at"],
    )
    _create_index_if_missing(
        "ix_chat_conversation_guest_activity",
        "chat_conversations",
        ["guest_subject_hash", "updated_at"],
    )

    _create_table_if_missing(
        "chat_messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=True),
        sa.Column("intent", sa.String(length=50), nullable=True),
        sa.Column("provider_status", sa.String(length=50), nullable=True),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_message_role"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["chat_conversations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_index_if_missing(
        "ix_chat_message_conversation_created",
        "chat_messages",
        ["conversation_id", "created_at"],
    )

    _create_table_if_missing(
        "chatbot_request_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_hash", sa.String(length=64), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "subject_hash", "usage_date", name="uq_chatbot_usage_subject_date"
        ),
    )

    _create_table_if_missing(
        "chatbot_feedback",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=12), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id"),
    )

    _create_table_if_missing(
        "chatbot_leads",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("marketing_consent", sa.Boolean(), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["chat_conversations.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_index_if_missing("ix_chatbot_lead_email", "chatbot_leads", ["email"], unique=False)
    _create_index_if_missing("ix_chatbot_lead_created", "chatbot_leads", ["created_at"])

    _create_table_if_missing(
        "chatbot_knowledge_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_index_if_missing(
        "ix_chatbot_knowledge_active_updated",
        "chatbot_knowledge_documents",
        ["is_active", "updated_at"],
    )

    _create_table_if_missing(
        "chatbot_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["chat_conversations.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    _create_index_if_missing(
        "ix_chatbot_event_type_created",
        "chatbot_events",
        ["event_type", "created_at"],
    )


def downgrade():
    op.drop_index("ix_chatbot_event_type_created", table_name="chatbot_events")
    op.drop_table("chatbot_events")
    op.drop_index(
        "ix_chatbot_knowledge_active_updated",
        table_name="chatbot_knowledge_documents",
    )
    op.drop_table("chatbot_knowledge_documents")
    op.drop_index("ix_chatbot_lead_created", table_name="chatbot_leads")
    op.drop_index("ix_chatbot_lead_email", table_name="chatbot_leads")
    op.drop_table("chatbot_leads")
    op.drop_table("chatbot_feedback")
    op.drop_table("chatbot_request_usage")
    op.drop_index(
        "ix_chat_message_conversation_created",
        table_name="chat_messages",
    )
    op.drop_table("chat_messages")
    op.drop_index(
        "ix_chat_conversation_guest_activity",
        table_name="chat_conversations",
    )
    op.drop_index(
        "ix_chat_conversation_user_activity",
        table_name="chat_conversations",
    )
    op.drop_table("chat_conversations")
