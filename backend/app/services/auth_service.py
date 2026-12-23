"""Multi-tenant authentication, organization settings, memberships, quotas, and retention."""

import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import (
    generate_reset_token,
    generate_session_token,
    generate_widget_key,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.models import (
    AuthSession,
    Chatbot,
    ChatMessage,
    ChatSession,
    DEFAULT_PLAN_ENTITLEMENTS,
    FAQ,
    KnowledgeSource,
    Membership,
    Organization,
    PasswordResetToken,
    User,
    utcnow,
)
from app.schemas import (
    MemberCreateRequest,
    OrgUpdateRequest,
    PasswordResetConfirmRequest,
    RegisterRequest,
    RoleType,
)
from app.security import AuthContext
from app.services.audit_service import record_audit_event, record_ctx_audit


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or "workspace"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def get_org_usage(db: Session, org_id: uuid.UUID) -> dict[str, object]:
    org = db.get(Organization, org_id)
    entitlements = org.entitlements if org else dict(DEFAULT_PLAN_ENTITLEMENTS["free"])
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    bots = int(db.execute(select(func.count(Chatbot.id)).where(Chatbot.organization_id == org_id)).scalar_one())
    faqs = int(db.execute(select(func.count(FAQ.id)).where(FAQ.organization_id == org_id)).scalar_one())
    members = int(db.execute(select(func.count(Membership.id)).where(Membership.organization_id == org_id)).scalar_one())
    sources = int(
        db.execute(select(func.count(KnowledgeSource.id)).where(KnowledgeSource.organization_id == org_id)).scalar_one()
    )
    monthly_messages = int(
        db.execute(
            select(func.count(ChatMessage.id)).where(
                ChatMessage.organization_id == org_id,
                ChatMessage.role == "assistant",
                ChatMessage.created_at >= month_start,
            )
        ).scalar_one()
    )
    return {
        "plan_tier": org.plan_tier if org else "free",
        "limits": entitlements,
        "usage": {
            "chatbots": bots,
            "faqs": faqs,
            "members": members,
            "knowledge_sources": sources,
            "monthly_messages": monthly_messages,
        },
        "billing_status": "entitlements_only_no_provider_configured",
    }


def check_quota(db: Session, org_id: uuid.UUID, resource: str) -> None:
    org = db.get(Organization, org_id)
    if org is None:
        return
    limits = org.entitlements or DEFAULT_PLAN_ENTITLEMENTS.get(org.plan_tier, DEFAULT_PLAN_ENTITLEMENTS["free"])
    summary = get_org_usage(db, org_id)["usage"]
    limit_map = {
        "chatbots": "max_bots",
        "faqs": "max_faqs",
        "members": "max_members",
        "knowledge_sources": "max_sources",
        "monthly_messages": "max_monthly_messages",
    }
    limit_key = limit_map.get(resource)
    if not limit_key:
        return
    max_allowed = limits.get(limit_key)
    current = summary.get(resource, 0)  # type: ignore[union-attr]
    if isinstance(max_allowed, int) and current >= max_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Plan quota reached for {resource} ({current}/{max_allowed}).",
        )


def _create_session(
    db: Session,
    user: User,
    org: Organization,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> str:
    settings = get_settings()
    token = generate_session_token()
    expires = utcnow() + timedelta(days=settings.session_ttl_days)
    db.add(
        AuthSession(
            user_id=user.id,
            organization_id=org.id,
            token_hash=sha256_hex(token),
            ip_address=ip_address[:64] if ip_address else None,
            user_agent=user_agent[:255] if user_agent else None,
            expires_at=expires,
        )
    )
    return token


def register_organization(
    db: Session,
    payload: RegisterRequest,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, User, Organization, str]:
    existing = db.execute(select(User.id).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    org = Organization(
        name=payload.organization_name.strip(),
        slug=_slugify(payload.organization_name),
        plan_tier="free",
        entitlements=dict(DEFAULT_PLAN_ENTITLEMENTS["free"]),
    )
    user = User(
        email=payload.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add_all([org, user])
    db.flush()

    db.add(Membership(organization_id=org.id, user_id=user.id, role="owner"))
    bot = Chatbot(
        organization_id=org.id,
        name="Primary Assistant",
        slug="primary",
        description="Default FAQ chatbot",
        widget_key=generate_widget_key(),
        is_default=False,
        is_active=True,
        bot_name=f"{org.name} Assistant"[:80],
        suggested_questions=[],
    )
    db.add(bot)
    token = _create_session(db, user, org, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=user.id,
        actor_label=user.email,
        action="org.registered",
        resource_type="organization",
        resource_id=str(org.id),
        ip_address=ip_address,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Registration conflict.") from exc
    db.refresh(org)
    db.refresh(user)
    return token, user, org, "owner"


def login_user(
    db: Session,
    email: str,
    password: str,
    *,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, User, Organization, str]:
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    membership = db.execute(
        select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at.asc()).limit(1)
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active workspace membership.")

    org = db.get(Organization, membership.organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace not found.")

    token = _create_session(db, user, org, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=user.id,
        actor_label=user.email,
        action="auth.login",
        resource_type="session",
        ip_address=ip_address,
    )
    db.commit()
    return token, user, org, membership.role


def revoke_session_token(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    tok_hash = sha256_hex(raw_token.strip())
    sess = db.execute(select(AuthSession).where(AuthSession.token_hash == tok_hash)).scalar_one_or_none()
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at = utcnow()
        db.commit()


def request_password_reset(db: Session, email: str) -> dict[str, object]:
    settings = get_settings()
    user = db.execute(select(User).where(User.email == email, User.is_active.is_(True))).scalar_one_or_none()
    debug_token: str | None = None
    if user is not None:
        raw_token = generate_reset_token()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=sha256_hex(raw_token),
                expires_at=utcnow() + timedelta(minutes=30),
            )
        )
        db.commit()
        if settings.enable_dev_reset_preview and settings.environment != "production":
            debug_token = raw_token

    result: dict[str, object] = {
        "accepted": True,
        "message": (
            "If an account exists for that email, a password reset link has been queued."
            if settings.smtp_configured
            else "SMTP email is not configured on this instance. Reset token created locally."
        ),
        "delivery_mode": "smtp" if settings.smtp_configured else "unconfigured",
    }
    if debug_token is not None:
        result["dev_reset_token"] = debug_token
    return result


def confirm_password_reset(db: Session, payload: PasswordResetConfirmRequest) -> None:
    tok_hash = sha256_hex(payload.token.strip())
    record = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == tok_hash)
    ).scalar_one_or_none()
    now = utcnow()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    user.updated_at = now
    record.used_at = now

    # Revoke all active sessions after password reset.
    sessions = list(
        db.execute(
            select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        )
        .scalars()
        .all()
    )
    for sess in sessions:
        sess.revoked_at = now
    db.commit()


def update_organization(db: Session, ctx: AuthContext, payload: OrgUpdateRequest, ip: str | None = None) -> Organization:
    org = db.get(Organization, ctx.organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.data_retention_days is not None:
        org.data_retention_days = payload.data_retention_days
    org.updated_at = utcnow()
    record_ctx_audit(db, ctx, "org.updated", "organization", str(org.id), payload.model_dump(exclude_unset=True), ip)
    db.commit()
    db.refresh(org)
    return org


def purge_retained_sessions(db: Session, ctx: AuthContext, ip: str | None = None) -> int:
    org = db.get(Organization, ctx.organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    cutoff = utcnow() - timedelta(days=org.data_retention_days)
    result = db.execute(
        delete(ChatSession).where(
            ChatSession.organization_id == org.id,
            ChatSession.last_active_at < cutoff,
        )
    )
    deleted_count = int(result.rowcount or 0)
    record_ctx_audit(
        db,
        ctx,
        "org.retention_purge",
        "chat_sessions",
        details={"retention_days": org.data_retention_days, "deleted_sessions": deleted_count},
        ip_address=ip,
    )
    db.commit()
    return deleted_count


def list_members(db: Session, ctx: AuthContext) -> list[dict[str, object]]:
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == ctx.organization_id)
        .order_by(Membership.created_at.asc())
    ).all()
    return [
        {
            "id": m.id,
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": m.role,
            "created_at": m.created_at,
        }
        for m, u in rows
    ]


def add_member(db: Session, ctx: AuthContext, payload: MemberCreateRequest, ip: str | None = None) -> dict[str, object]:
    if payload.role == "owner" and ctx.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can assign the owner role.")
    check_quota(db, ctx.organization_id, "members")

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is None:
        user = User(
            email=payload.email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        exists = db.execute(
            select(Membership.id).where(
                Membership.organization_id == ctx.organization_id,
                Membership.user_id == user.id,
            )
        ).scalar_one_or_none()
        if exists is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member of this workspace.")

    membership = Membership(organization_id=ctx.organization_id, user_id=user.id, role=payload.role)
    db.add(membership)
    db.flush()
    record_ctx_audit(
        db, ctx, "member.added", "membership", str(membership.id), {"email": user.email, "role": payload.role}, ip
    )
    db.commit()
    return {
        "id": membership.id,
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": membership.role,
        "created_at": membership.created_at,
    }


def update_member_role(
    db: Session, ctx: AuthContext, membership_id: uuid.UUID, new_role: RoleType, ip: str | None = None
) -> dict[str, object]:
    m = db.execute(
        select(Membership).where(Membership.id == membership_id, Membership.organization_id == ctx.organization_id)
    ).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")
    if (m.role == "owner" or new_role == "owner") and ctx.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can modify owner roles.")
    if m.role == "owner" and new_role != "owner":
        owner_count = int(
            db.execute(
                select(func.count(Membership.id)).where(
                    Membership.organization_id == ctx.organization_id, Membership.role == "owner"
                )
            ).scalar_one()
        )
        if owner_count <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot demote the last owner.")

    m.role = new_role
    user = db.get(User, m.user_id)
    record_ctx_audit(db, ctx, "member.role_updated", "membership", str(m.id), {"role": new_role}, ip)
    db.commit()
    return {
        "id": m.id,
        "user_id": m.user_id,
        "email": user.email if user else "",
        "full_name": user.full_name if user else "",
        "role": m.role,
        "created_at": m.created_at,
    }


def remove_member(db: Session, ctx: AuthContext, membership_id: uuid.UUID, ip: str | None = None) -> None:
    m = db.execute(
        select(Membership).where(Membership.id == membership_id, Membership.organization_id == ctx.organization_id)
    ).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")
    if m.role == "owner":
        if ctx.role != "owner":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can remove owners.")
        owner_count = int(
            db.execute(
                select(func.count(Membership.id)).where(
                    Membership.organization_id == ctx.organization_id, Membership.role == "owner"
                )
            ).scalar_one()
        )
        if owner_count <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove the last owner.")
    record_ctx_audit(db, ctx, "member.removed", "membership", str(m.id), ip_address=ip)
    db.delete(m)
    db.commit()
