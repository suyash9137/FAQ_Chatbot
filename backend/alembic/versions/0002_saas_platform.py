"""Upgrade base schema to multi-tenant SaaS platform v2.

Revision ID: 0002_saas_platform
Revises: 0001_initial_schema
Create Date: 2026-12-21
"""

import secrets
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_saas_platform"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULT_ORG_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
DEFAULT_BOT_ID = uuid.UUID("00000000-0000-0000-0000-000000000010")


def upgrade() -> None:
    # 1. Organizations, users, memberships, auth sessions, password resets
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("plan_tier", sa.String(24), nullable=False, server_default="free"),
        sa.Column("entitlements", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("data_retention_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("plan_tier IN ('free', 'starter', 'pro', 'enterprise')", name="ck_org_plan_tier"),
        sa.CheckConstraint("data_retention_days >= 1 AND data_retention_days <= 3650", name="ck_org_retention_days"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="viewer"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
        sa.CheckConstraint("role IN ('owner', 'admin', 'editor', 'viewer')", name="ck_membership_role"),
    )
    op.create_index("ix_memberships_organization_id", "memberships", ["organization_id"])
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])

    op.create_table(
        "auth_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"], unique=True)
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_organization_id", "auth_sessions", ["organization_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    # 2. Chatbots
    op.create_table(
        "chatbots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("widget_key", sa.String(64), nullable=False, unique=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("allowed_domains", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("default_language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("supported_languages", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='["en"]'),
        sa.Column("config_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("bot_name", sa.String(80), nullable=False, server_default="CiteFAQ Assistant"),
        sa.Column("welcome_message", sa.Text(), nullable=False),
        sa.Column("fallback_message", sa.Text(), nullable=False),
        sa.Column("clarification_message", sa.Text(), nullable=False),
        sa.Column("suggested_questions", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("primary_color", sa.String(7), nullable=False, server_default="#0F5C5C"),
        sa.Column("logo_url", sa.String(500), nullable=True),
        sa.Column("font_family", sa.String(20), nullable=False, server_default="inter"),
        sa.Column("theme_mode", sa.String(12), nullable=False, server_default="light"),
        sa.Column("position", sa.String(20), nullable=False, server_default="bottom-right"),
        sa.Column("launcher_label", sa.String(40), nullable=False, server_default="Help"),
        sa.Column("session_ttl_hours", sa.Integer(), nullable=False, server_default="24"),
        sa.Column("escalation_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("escalation_after_fallbacks", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("escalation_on_negative_feedback", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("escalation_notice", sa.Text(), nullable=False),
        sa.Column("retrieval_mode", sa.String(20), nullable=False, server_default="hybrid"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "slug", name="uq_chatbot_org_slug"),
        sa.CheckConstraint("position IN ('bottom-right', 'bottom-left')", name="ck_chatbot_position"),
        sa.CheckConstraint("theme_mode IN ('light', 'dark', 'auto')", name="ck_chatbot_theme_mode"),
        sa.CheckConstraint("font_family IN ('inter', 'system', 'serif', 'mono')", name="ck_chatbot_font_family"),
        sa.CheckConstraint("retrieval_mode IN ('deterministic', 'hybrid')", name="ck_chatbot_retrieval_mode"),
    )
    op.create_index("ix_chatbots_organization_id", "chatbots", ["organization_id"])
    op.create_index("ix_chatbots_widget_key", "chatbots", ["widget_key"], unique=True)
    op.create_index("ix_chatbots_is_active", "chatbots", ["is_active"])

    # Seed default organization + default chatbot before backfilling existing v1 rows
    conn = op.get_bind()
    conn.execute(
        sa.text(
            """
            INSERT INTO organizations (id, name, slug, plan_tier, entitlements, data_retention_days)
            VALUES (
                :id, 'Default Workspace', 'default-workspace', 'pro',
                '{"max_bots": 20, "max_faqs": 10000, "max_members": 50, "max_monthly_messages": 200000, "max_sources": 250, "webhooks_enabled": true, "ingestion_enabled": true, "api_keys_enabled": true}'::jsonb,
                365
            ) ON CONFLICT (slug) DO NOTHING
            """
        ),
        {"id": str(DEFAULT_ORG_ID)},
    )
    cfg_row = conn.execute(
        sa.text("SELECT bot_name, welcome_message, fallback_message, primary_color, position, launcher_label FROM bot_config WHERE id = 1")
    ).fetchone()
    bot_name = cfg_row[0] if cfg_row else "CiteFAQ Assistant"
    welcome_msg = cfg_row[1] if cfg_row else "Hi! Ask a question covered in our FAQ and I will answer with the exact verified policy."
    fallback_msg = cfg_row[2] if cfg_row else "I can only answer questions covered directly in our FAQ. I could not find a verified match for that question—please try rephrasing or contact support."
    primary_color = cfg_row[3] if cfg_row else "#0F5C5C"
    position = cfg_row[4] if cfg_row else "bottom-right"
    launcher_label = cfg_row[5] if cfg_row else "Help"

    conn.execute(
        sa.text(
            """
            INSERT INTO chatbots (
                id, organization_id, name, slug, description, widget_key, is_default, is_active,
                allowed_domains, default_language, supported_languages, config_version,
                bot_name, welcome_message, fallback_message, clarification_message,
                suggested_questions, primary_color, font_family, theme_mode, position,
                launcher_label, session_ttl_hours, escalation_enabled, escalation_after_fallbacks,
                escalation_on_negative_feedback, escalation_notice, retrieval_mode
            ) VALUES (
                :bot_id, :org_id, 'Primary Assistant', 'primary', 'Default workspace FAQ chatbot',
                'cfq_pub_default_workspace', true, true,
                '[]'::jsonb, 'en', '["en", "es", "fr", "de", "pt"]'::jsonb, 1,
                :bot_name, :welcome_msg, :fallback_msg,
                'I found multiple related or conflicting entries in our knowledge base. Please clarify which specific topic you mean or contact support.',
                '["What is your refund policy?", "When are you open?", "How do I track my order?"]'::jsonb,
                :primary_color, 'inter', 'light', :position,
                :launcher_label, 24, true, 2, true,
                'Submit your question to our support queue. A human teammate will review it—no automated response has been sent yet.',
                'hybrid'
            ) ON CONFLICT (widget_key) DO NOTHING
            """
        ),
        {
            "bot_id": str(DEFAULT_BOT_ID),
            "org_id": str(DEFAULT_ORG_ID),
            "bot_name": bot_name,
            "welcome_msg": welcome_msg,
            "fallback_msg": fallback_msg,
            "primary_color": primary_color,
            "position": position,
            "launcher_label": launcher_label,
        },
    )

    # 3. Knowledge sources & chunks
    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("origin_ref", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_review"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("raw_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("injection_risk", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("injection_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("chunks_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_type IN ('csv', 'document', 'website')", name="ck_knowledge_source_type"),
        sa.CheckConstraint("status IN ('pending_review', 'approved', 'rejected', 'archived')", name="ck_knowledge_source_status"),
    )
    op.create_index("ix_knowledge_sources_organization_id", "knowledge_sources", ["organization_id"])
    op.create_index("ix_knowledge_sources_chatbot_id", "knowledge_sources", ["chatbot_id"])
    op.create_index("ix_knowledge_sources_status", "knowledge_sources", ["status"])
    op.create_index("ix_knowledge_sources_content_hash", "knowledge_sources", ["content_hash"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(200), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("normalized_content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_review"),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending_review', 'published', 'rejected', 'archived')", name="ck_knowledge_chunk_status"),
    )
    op.create_index("ix_knowledge_chunks_organization_id", "knowledge_chunks", ["organization_id"])
    op.create_index("ix_knowledge_chunks_chatbot_id", "knowledge_chunks", ["chatbot_id"])
    op.create_index("ix_knowledge_chunks_source_id", "knowledge_chunks", ["source_id"])
    op.create_index("ix_knowledge_chunks_status", "knowledge_chunks", ["status"])
    op.create_index("ix_knowledge_chunks_fts", "knowledge_chunks", ["search_vector"], postgresql_using="gin")

    # 4. Upgrade FAQs table with tenant, lifecycle, versioning, FTS
    op.drop_index("uq_faqs_active_normalized_question", table_name="faqs")
    op.add_column("faqs", sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("faqs", sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("faqs", sa.Column("status", sa.String(20), nullable=False, server_default="published"))
    op.add_column("faqs", sa.Column("language", sa.String(8), nullable=False, server_default="en"))
    op.add_column("faqs", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("faqs", sa.Column("source_type", sa.String(20), nullable=False, server_default="manual"))
    op.add_column("faqs", sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("faqs", sa.Column("source_url", sa.Text(), nullable=True))
    op.add_column("faqs", sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("faqs", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("faqs", sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True))

    conn.execute(
        sa.text(
            """
            UPDATE faqs SET
                organization_id = :org_id,
                chatbot_id = :bot_id,
                status = CASE WHEN is_active THEN 'published' ELSE 'draft' END,
                search_vector = to_tsvector('simple', coalesce(question, '') || ' ' || coalesce(answer, '') || ' ' || coalesce(category, ''))
            """
        ),
        {"org_id": str(DEFAULT_ORG_ID), "bot_id": str(DEFAULT_BOT_ID)},
    )
    op.alter_column("faqs", "organization_id", nullable=False)
    op.alter_column("faqs", "chatbot_id", nullable=False)
    op.create_foreign_key("fk_faqs_organization", "faqs", "organizations", ["organization_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_faqs_chatbot", "faqs", "chatbots", ["chatbot_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_faqs_source", "faqs", "knowledge_sources", ["source_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint("ck_faqs_status", "faqs", "status IN ('draft', 'pending_review', 'published', 'archived')")
    op.create_check_constraint("ck_faqs_source_type", "faqs", "source_type IN ('manual', 'csv', 'document', 'website')")
    op.create_index("ix_faqs_organization_id", "faqs", ["organization_id"])
    op.create_index("ix_faqs_chatbot_id", "faqs", ["chatbot_id"])
    op.create_index("ix_faqs_status", "faqs", ["status"])
    op.create_index("ix_faqs_language", "faqs", ["language"])
    op.create_index(
        "uq_faqs_bot_published_norm_q",
        "faqs",
        ["chatbot_id", "language", "normalized_question"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_index("ix_faqs_fts", "faqs", ["search_vector"], postgresql_using="gin")

    op.create_table(
        "knowledge_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("faq_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("faqs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("question_snapshot", sa.Text(), nullable=False),
        sa.Column("answer_snapshot", sa.Text(), nullable=False),
        sa.Column("category_snapshot", sa.String(80), nullable=False),
        sa.Column("status_snapshot", sa.String(20), nullable=False),
        sa.Column("keywords_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("changed_by_label", sa.String(160), nullable=False, server_default="system"),
        sa.Column("change_note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_knowledge_revisions_organization_id", "knowledge_revisions", ["organization_id"])
    op.create_index("ix_knowledge_revisions_faq_id", "knowledge_revisions", ["faq_id"])

    # 5. Upgrade chat_sessions & chat_messages
    op.add_column("chat_sessions", sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("chat_sessions", sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("chat_sessions", sa.Column("language", sa.String(8), nullable=False, server_default="en"))
    op.add_column("chat_sessions", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("chat_sessions", sa.Column("consecutive_fallbacks", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("chat_sessions", sa.Column("escalation_offered", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    conn.execute(
        sa.text("UPDATE chat_sessions SET organization_id = :org_id, chatbot_id = :bot_id"),
        {"org_id": str(DEFAULT_ORG_ID), "bot_id": str(DEFAULT_BOT_ID)},
    )
    op.alter_column("chat_sessions", "organization_id", nullable=False)
    op.alter_column("chat_sessions", "chatbot_id", nullable=False)
    op.create_foreign_key("fk_chat_sessions_org", "chat_sessions", "organizations", ["organization_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_chat_sessions_bot", "chat_sessions", "chatbots", ["chatbot_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_chat_sessions_organization_id", "chat_sessions", ["organization_id"])
    op.create_index("ix_chat_sessions_chatbot_id", "chat_sessions", ["chatbot_id"])
    op.create_index("ix_chat_sessions_expires_at", "chat_sessions", ["expires_at"])

    op.drop_constraint("ck_chat_messages_match_type", "chat_messages", type_="check")
    op.alter_column("chat_messages", "match_type", type_=sa.String(20))
    op.add_column("chat_messages", sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("chat_messages", sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("chat_messages", sa.Column("source_type", sa.String(16), nullable=False, server_default="none"))
    op.add_column("chat_messages", sa.Column("matched_chunk_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("chat_messages", sa.Column("matched_source_title", sa.String(200), nullable=True))
    op.add_column("chat_messages", sa.Column("matched_version", sa.Integer(), nullable=True))
    op.add_column("chat_messages", sa.Column("fallback_reason", sa.String(40), nullable=True))
    op.add_column("chat_messages", sa.Column("contradiction_detected", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("chat_messages", sa.Column("language", sa.String(8), nullable=True))
    op.add_column("chat_messages", sa.Column("citations", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"))
    op.add_column("chat_messages", sa.Column("query_tokens", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"))
    conn.execute(
        sa.text(
            """
            UPDATE chat_messages SET
                organization_id = :org_id,
                chatbot_id = :bot_id,
                source_type = CASE WHEN matched_faq_id IS NOT NULL THEN 'faq' ELSE 'none' END
            """
        ),
        {"org_id": str(DEFAULT_ORG_ID), "bot_id": str(DEFAULT_BOT_ID)},
    )
    op.alter_column("chat_messages", "organization_id", nullable=False)
    op.alter_column("chat_messages", "chatbot_id", nullable=False)
    op.create_foreign_key("fk_chat_messages_org", "chat_messages", "organizations", ["organization_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_chat_messages_bot", "chat_messages", "chatbots", ["chatbot_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("fk_chat_messages_chunk", "chat_messages", "knowledge_chunks", ["matched_chunk_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint(
        "ck_chat_messages_match_type",
        "chat_messages",
        "match_type IS NULL OR match_type IN ('exact', 'keyword', 'lexical', 'semantic', 'clarification', 'fallback')",
    )
    op.create_index("ix_chat_messages_organization_id", "chat_messages", ["organization_id"])
    op.create_index("ix_chat_messages_chatbot_id", "chat_messages", ["chatbot_id"])

    # 6. Feedback, Support Handoffs, API Keys, Webhooks, API Usage, Audit Logs
    op.create_table(
        "message_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chat_messages.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("rating", sa.String(12), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating IN ('positive', 'negative')", name="ck_feedback_rating"),
    )
    op.create_index("ix_message_feedback_organization_id", "message_feedback", ["organization_id"])
    op.create_index("ix_message_feedback_chatbot_id", "message_feedback", ["chatbot_id"])
    op.create_index("ix_message_feedback_session_id", "message_feedback", ["session_id"])

    op.create_table(
        "support_handoffs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chatbots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chat_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("visitor_name", sa.String(120), nullable=True),
        sa.Column("visitor_email", sa.String(255), nullable=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("trigger_reason", sa.String(32), nullable=False, server_default="user_requested"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("internal_notes", sa.Text(), nullable=True),
        sa.Column("context_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_handoff_status"),
        sa.CheckConstraint("trigger_reason IN ('user_requested', 'fallback_threshold', 'negative_feedback')", name="ck_handoff_trigger"),
    )
    op.create_index("ix_support_handoffs_organization_id", "support_handoffs", ["organization_id"])
    op.create_index("ix_support_handoffs_chatbot_id", "support_handoffs", ["chatbot_id"])
    op.create_index("ix_support_handoffs_status", "support_handoffs", ["status"])
    op.create_index("ix_support_handoffs_created_at", "support_handoffs", ["created_at"])

    op.create_table(
        "api_keys",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("key_prefix", sa.String(24), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("scopes", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("rate_limit_per_min", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_api_keys_organization_id", "api_keys", ["organization_id"])
    op.create_index("ix_api_keys_key_prefix", "api_keys", ["key_prefix"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)

    op.create_table(
        "webhooks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("encrypted_secret", sa.Text(), nullable=False),
        sa.Column("events", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_webhooks_organization_id", "webhooks", ["organization_id"])

    op.create_table(
        "webhook_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("webhook_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("webhooks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("signature", sa.String(160), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("response_excerpt", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending', 'delivered', 'failed')", name="ck_webhook_delivery_status"),
    )
    op.create_index("ix_webhook_deliveries_organization_id", "webhook_deliveries", ["organization_id"])
    op.create_index("ix_webhook_deliveries_webhook_id", "webhook_deliveries", ["webhook_id"])
    op.create_index("ix_webhook_deliveries_status", "webhook_deliveries", ["status"])
    op.create_index("ix_webhook_deliveries_created_at", "webhook_deliveries", ["created_at"])

    op.create_table(
        "api_usage_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("chatbot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("chatbots.id", ondelete="SET NULL"), nullable=True),
        sa.Column("api_key_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(200), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_api_usage_events_organization_id", "api_usage_events", ["organization_id"])
    op.create_index("ix_api_usage_events_chatbot_id", "api_usage_events", ["chatbot_id"])
    op.create_index("ix_api_usage_events_api_key_id", "api_usage_events", ["api_key_id"])
    op.create_index("ix_api_usage_events_created_at", "api_usage_events", ["created_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_label", sa.String(160), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(60), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_organization_id", "audit_logs", ["organization_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("api_usage_events")
    op.drop_table("webhook_deliveries")
    op.drop_table("webhooks")
    op.drop_table("api_keys")
    op.drop_table("support_handoffs")
    op.drop_table("message_feedback")

    op.drop_index("ix_chat_messages_chatbot_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_organization_id", table_name="chat_messages")
    op.drop_constraint("ck_chat_messages_match_type", "chat_messages", type_="check")
    op.drop_constraint("fk_chat_messages_chunk", "chat_messages", type_="foreignkey")
    op.drop_constraint("fk_chat_messages_bot", "chat_messages", type_="foreignkey")
    op.drop_constraint("fk_chat_messages_org", "chat_messages", type_="foreignkey")
    for col in (
        "query_tokens", "citations", "language", "contradiction_detected", "fallback_reason",
        "matched_version", "matched_source_title", "matched_chunk_id", "source_type",
        "chatbot_id", "organization_id",
    ):
        op.drop_column("chat_messages", col)
    op.alter_column("chat_messages", "match_type", type_=sa.String(16))
    op.create_check_constraint(
        "ck_chat_messages_match_type",
        "chat_messages",
        "match_type IS NULL OR match_type IN ('exact', 'keyword', 'fallback')",
    )

    op.drop_index("ix_chat_sessions_expires_at", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_chatbot_id", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_organization_id", table_name="chat_sessions")
    op.drop_constraint("fk_chat_sessions_bot", "chat_sessions", type_="foreignkey")
    op.drop_constraint("fk_chat_sessions_org", "chat_sessions", type_="foreignkey")
    for col in ("escalation_offered", "consecutive_fallbacks", "expires_at", "language", "chatbot_id", "organization_id"):
        op.drop_column("chat_sessions", col)

    op.drop_table("knowledge_revisions")

    op.drop_index("ix_faqs_fts", table_name="faqs")
    op.drop_index("uq_faqs_bot_published_norm_q", table_name="faqs")
    op.drop_index("ix_faqs_language", table_name="faqs")
    op.drop_index("ix_faqs_status", table_name="faqs")
    op.drop_index("ix_faqs_chatbot_id", table_name="faqs")
    op.drop_index("ix_faqs_organization_id", table_name="faqs")
    op.drop_constraint("ck_faqs_source_type", "faqs", type_="check")
    op.drop_constraint("ck_faqs_status", "faqs", type_="check")
    op.drop_constraint("fk_faqs_source", "faqs", type_="foreignkey")
    op.drop_constraint("fk_faqs_chatbot", "faqs", type_="foreignkey")
    op.drop_constraint("fk_faqs_organization", "faqs", type_="foreignkey")
    for col in (
        "search_vector", "expires_at", "last_reviewed_at", "source_url", "source_id",
        "source_type", "version", "language", "status", "chatbot_id", "organization_id",
    ):
        op.drop_column("faqs", col)
    op.create_index(
        "uq_faqs_active_normalized_question",
        "faqs",
        ["normalized_question"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    op.drop_table("knowledge_chunks")
    op.drop_table("knowledge_sources")
    op.drop_table("chatbots")
    op.drop_table("password_reset_tokens")
    op.drop_table("auth_sessions")
    op.drop_table("memberships")
    op.drop_table("users")
    op.drop_table("organizations")
