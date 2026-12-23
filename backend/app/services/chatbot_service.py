"""Multi-chatbot management and legacy bot_config synchronization."""

import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.crypto import generate_widget_key
from app.models import BotConfig, Chatbot, utcnow
from app.schemas import BotConfigResponse, BotConfigUpdate, ChatbotCreateRequest, ChatbotUpdateRequest
from app.security import AuthContext
from app.services.audit_service import record_ctx_audit
from app.services.auth_service import check_quota


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:60]
    return slug or f"bot-{uuid.uuid4().hex[:6]}"


def list_chatbots(db: Session, organization_id: uuid.UUID) -> list[Chatbot]:
    return list(
        db.execute(
            select(Chatbot)
            .where(Chatbot.organization_id == organization_id)
            .order_by(Chatbot.is_default.desc(), Chatbot.created_at.asc())
        )
        .scalars()
        .all()
    )


def get_org_default_bot(db: Session, organization_id: uuid.UUID) -> Chatbot:
    bot = db.execute(
        select(Chatbot)
        .where(Chatbot.organization_id == organization_id)
        .order_by(Chatbot.is_default.desc(), Chatbot.created_at.asc())
        .limit(1)
    ).scalar_one_or_none()
    if bot is None:
        bot = Chatbot(
            organization_id=organization_id,
            name="Primary Assistant",
            slug="primary",
            description="Default FAQ chatbot",
            widget_key=generate_widget_key(),
            is_default=False,
            is_active=True,
        )
        db.add(bot)
        db.commit()
        db.refresh(bot)
    return bot


def get_chatbot_or_404(db: Session, organization_id: uuid.UUID, bot_id: uuid.UUID) -> Chatbot:
    bot = db.execute(
        select(Chatbot).where(Chatbot.id == bot_id, Chatbot.organization_id == organization_id)
    ).scalar_one_or_none()
    if bot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chatbot not found.")
    return bot


def resolve_org_bot(db: Session, organization_id: uuid.UUID, chatbot_id: uuid.UUID | None) -> Chatbot:
    if chatbot_id is None:
        return get_org_default_bot(db, organization_id)
    return get_chatbot_or_404(db, organization_id, chatbot_id)


def create_chatbot(
    db: Session, ctx: AuthContext, payload: ChatbotCreateRequest, ip: str | None = None
) -> Chatbot:
    check_quota(db, ctx.organization_id, "chatbots")
    slug = _slugify(payload.slug or payload.name)
    bot = Chatbot(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        widget_key=generate_widget_key(),
        is_default=False,
        is_active=True,
        bot_name=payload.bot_name.strip(),
        default_language=payload.default_language,
        supported_languages=[payload.default_language],
        primary_color=payload.primary_color,
        retrieval_mode=payload.retrieval_mode,
        suggested_questions=[],
    )
    db.add(bot)
    try:
        db.flush()
        record_ctx_audit(db, ctx, "chatbot.created", "chatbot", str(bot.id), {"name": bot.name}, ip)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A chatbot with that slug already exists in this workspace."
        ) from exc
    db.refresh(bot)
    return bot


def _sync_legacy_bot_config(db: Session, bot: Chatbot) -> None:
    if not bot.is_default:
        return
    cfg = db.get(BotConfig, 1)
    if cfg is None:
        cfg = BotConfig(id=1)
        db.add(cfg)
    cfg.bot_name = bot.bot_name
    cfg.welcome_message = bot.welcome_message
    cfg.fallback_message = bot.fallback_message
    cfg.primary_color = bot.primary_color
    cfg.position = bot.position
    cfg.launcher_label = bot.launcher_label
    cfg.updated_at = utcnow()


def update_chatbot(
    db: Session,
    ctx: AuthContext,
    bot_id: uuid.UUID,
    payload: ChatbotUpdateRequest,
    ip: str | None = None,
) -> Chatbot:
    bot = get_chatbot_or_404(db, ctx.organization_id, bot_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(bot, field, value)
    if bot.default_language not in (bot.supported_languages or []):
        bot.supported_languages = [bot.default_language, *(bot.supported_languages or [])]
    bot.config_version += 1
    bot.updated_at = utcnow()
    _sync_legacy_bot_config(db, bot)
    record_ctx_audit(db, ctx, "chatbot.updated", "chatbot", str(bot.id), {"fields": list(updates.keys())}, ip)
    db.commit()
    db.refresh(bot)
    return bot


def rotate_widget_key(
    db: Session, ctx: AuthContext, bot_id: uuid.UUID, ip: str | None = None
) -> Chatbot:
    bot = get_chatbot_or_404(db, ctx.organization_id, bot_id)
    bot.widget_key = generate_widget_key()
    bot.config_version += 1
    bot.updated_at = utcnow()
    record_ctx_audit(db, ctx, "chatbot.widget_key_rotated", "chatbot", str(bot.id), ip_address=ip)
    db.commit()
    db.refresh(bot)
    return bot


def delete_chatbot(db: Session, ctx: AuthContext, bot_id: uuid.UUID, ip: str | None = None) -> None:
    bot = get_chatbot_or_404(db, ctx.organization_id, bot_id)
    if bot.is_default:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete the workspace default chatbot."
        )
    record_ctx_audit(db, ctx, "chatbot.deleted", "chatbot", str(bot.id), {"name": bot.name}, ip)
    db.delete(bot)
    db.commit()


def to_public_config(bot: Chatbot) -> BotConfigResponse:
    return BotConfigResponse(
        bot_id=bot.id,
        widget_key=bot.widget_key,
        config_version=bot.config_version,
        bot_name=bot.bot_name,
        welcome_message=bot.welcome_message,
        fallback_message=bot.fallback_message,
        clarification_message=bot.clarification_message,
        suggested_questions=list(bot.suggested_questions or []),
        primary_color=bot.primary_color,
        logo_url=bot.logo_url,
        font_family=bot.font_family,
        theme_mode=bot.theme_mode,
        position=bot.position,  # type: ignore[arg-type]
        launcher_label=bot.launcher_label,
        default_language=bot.default_language,
        supported_languages=list(bot.supported_languages or ["en"]),
        escalation_enabled=bot.escalation_enabled,
        escalation_notice=bot.escalation_notice,
        updated_at=bot.updated_at,
    )


def update_legacy_default_config(
    db: Session, ctx: AuthContext, payload: BotConfigUpdate, ip: str | None = None
) -> BotConfigResponse:
    bot = get_org_default_bot(db, ctx.organization_id)
    update_req = ChatbotUpdateRequest(
        bot_name=payload.bot_name,
        welcome_message=payload.welcome_message,
        fallback_message=payload.fallback_message,
        primary_color=payload.primary_color,
        position=payload.position,
        launcher_label=payload.launcher_label,
    )
    updated = update_chatbot(db, ctx, bot.id, update_req, ip=ip)
    return to_public_config(updated)
