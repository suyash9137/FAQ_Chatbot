"""Initial PostgreSQL schema for CiteFAQ.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "faqs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("normalized_question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False, server_default="General"),
        sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_faqs_normalized_question", "faqs", ["normalized_question"], unique=False)
    op.create_index("ix_faqs_category", "faqs", ["category"], unique=False)
    op.create_index("ix_faqs_is_active", "faqs", ["is_active"], unique=False)
    op.create_index(
        "uq_faqs_active_normalized_question",
        "faqs",
        ["normalized_question"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    op.create_table(
        "bot_config",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("bot_name", sa.String(length=80), nullable=False),
        sa.Column("welcome_message", sa.Text(), nullable=False),
        sa.Column("fallback_message", sa.Text(), nullable=False),
        sa.Column("primary_color", sa.String(length=7), nullable=False),
        sa.Column("position", sa.String(length=20), nullable=False),
        sa.Column("launcher_label", sa.String(length=40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_bot_config_singleton"),
        sa.CheckConstraint("position IN ('bottom-right', 'bottom-left')", name="ck_bot_config_position"),
    )

    op.create_table(
        "chat_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False, server_default="api"),
        sa.Column("origin", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("channel IN ('playground', 'widget', 'api')", name="ck_chat_sessions_channel"),
    )
    op.create_index("ix_chat_sessions_channel", "chat_sessions", ["channel"], unique=False)
    op.create_index("ix_chat_sessions_last_active_at", "chat_sessions", ["last_active_at"], unique=False)

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_fallback", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "matched_faq_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("faqs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("matched_faq_question", sa.Text(), nullable=True),
        sa.Column("match_type", sa.String(length=16), nullable=True),
        sa.Column("match_score", sa.Float(), nullable=True),
        sa.Column("retrieval_ms", sa.Float(), nullable=True),
        sa.Column("total_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_messages_role"),
        sa.CheckConstraint(
            "match_type IS NULL OR match_type IN ('exact', 'keyword', 'fallback')",
            name="ck_chat_messages_match_type",
        ),
    )
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"], unique=False)
    op.create_index("ix_chat_messages_is_fallback", "chat_messages", ["is_fallback"], unique=False)
    op.create_index("ix_chat_messages_matched_faq_id", "chat_messages", ["matched_faq_id"], unique=False)
    op.create_index("ix_chat_messages_created_at", "chat_messages", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chat_messages_created_at", table_name="chat_messages")
    op.drop_index("ix_chat_messages_matched_faq_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_is_fallback", table_name="chat_messages")
    op.drop_index("ix_chat_messages_session_id", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_sessions_last_active_at", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_channel", table_name="chat_sessions")
    op.drop_table("chat_sessions")
    op.drop_table("bot_config")
    op.drop_index("uq_faqs_active_normalized_question", table_name="faqs")
    op.drop_index("ix_faqs_is_active", table_name="faqs")
    op.drop_index("ix_faqs_category", table_name="faqs")
    op.drop_index("ix_faqs_normalized_question", table_name="faqs")
    op.drop_table("faqs")
