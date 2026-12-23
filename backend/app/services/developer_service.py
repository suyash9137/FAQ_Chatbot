"""Organization-scoped API key lifecycle and API usage telemetry."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.crypto import generate_api_key
from app.models import ApiKey, ApiUsageEvent, utcnow
from app.schemas import ApiKeyCreateRequest
from app.security import ALL_API_SCOPES, AuthContext
from app.services.audit_service import record_ctx_audit


def list_api_keys(db: Session, organization_id: uuid.UUID) -> list[ApiKey]:
    return list(
        db.execute(
            select(ApiKey).where(ApiKey.organization_id == organization_id).order_by(ApiKey.created_at.desc())
        )
        .scalars()
        .all()
    )


def create_api_key(
    db: Session, ctx: AuthContext, payload: ApiKeyCreateRequest, ip: str | None = None
) -> tuple[ApiKey, str]:
    valid_scopes = [s for s in payload.scopes if s in ALL_API_SCOPES]
    if not valid_scopes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Provide at least one valid scope: {', '.join(sorted(ALL_API_SCOPES))}.",
        )
    plaintext, prefix, key_hash = generate_api_key()
    expires_at = (utcnow() + timedelta(days=payload.expires_in_days)) if payload.expires_in_days else None
    key = ApiKey(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=valid_scopes,
        rate_limit_per_min=payload.rate_limit_per_min,
        created_by_user_id=ctx.user_id,
        expires_at=expires_at,
    )
    db.add(key)
    db.flush()
    record_ctx_audit(db, ctx, "api_key.created", "api_key", str(key.id), {"prefix": prefix, "scopes": valid_scopes}, ip)
    db.commit()
    db.refresh(key)
    return key, plaintext


def revoke_api_key(db: Session, ctx: AuthContext, key_id: uuid.UUID, ip: str | None = None) -> ApiKey:
    key = db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.organization_id == ctx.organization_id)
    ).scalar_one_or_none()
    if key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found.")
    key.revoked_at = utcnow()
    record_ctx_audit(db, ctx, "api_key.revoked", "api_key", str(key.id), {"prefix": key.key_prefix}, ip)
    db.commit()
    db.refresh(key)
    return key


def get_api_usage_summary(db: Session, organization_id: uuid.UUID, range_key: str = "7d") -> dict[str, object]:
    days = 30 if range_key == "30d" else 7
    since = datetime.now(timezone.utc) - timedelta(days=days)
    base_filter = (ApiUsageEvent.organization_id == organization_id, ApiUsageEvent.created_at >= since)

    total = int(db.execute(select(func.count(ApiUsageEvent.id)).where(*base_filter)).scalar_one())
    errors = int(
        db.execute(select(func.count(ApiUsageEvent.id)).where(*base_filter, ApiUsageEvent.status_code >= 400)).scalar_one()
    )
    avg_lat = db.execute(select(func.avg(ApiUsageEvent.latency_ms)).where(*base_filter)).scalar_one()

    by_endpoint_rows = db.execute(
        select(ApiUsageEvent.path, ApiUsageEvent.method, func.count(ApiUsageEvent.id), func.avg(ApiUsageEvent.latency_ms))
        .where(*base_filter)
        .group_by(ApiUsageEvent.path, ApiUsageEvent.method)
        .order_by(func.count(ApiUsageEvent.id).desc())
        .limit(10)
    ).all()

    return {
        "range": range_key,
        "total_requests": total,
        "error_requests": errors,
        "avg_latency_ms": round(float(avg_lat), 2) if avg_lat is not None else None,
        "top_endpoints": [
            {"path": r[0], "method": r[1], "count": int(r[2]), "avg_ms": round(float(r[3] or 0), 2)}
            for r in by_endpoint_rows
        ],
    }
