"""Tenant-scoped audit logging service."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.security import AuthContext


def record_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_label: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_label=actor_label[:160],
        action=action[:80],
        resource_type=resource_type[:60],
        resource_id=(str(resource_id)[:64] if resource_id else None),
        details=details or {},
        ip_address=(ip_address[:64] if ip_address else None),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def record_ctx_audit(
    db: Session,
    ctx: AuthContext,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    record_audit_event(
        db,
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user_id,
        actor_label=ctx.actor_label,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_address,
        commit=False,
    )


def list_audit_logs(
    db: Session, organization_id: uuid.UUID, *, action: str | None = None, limit: int = 50, offset: int = 0
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.organization_id == organization_id)
    if action and action.strip():
        stmt = stmt.where(AuditLog.action == action.strip())
    stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
    return list(db.execute(stmt).scalars().all())
