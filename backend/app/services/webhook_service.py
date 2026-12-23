"""Signed webhooks with encrypted secrets at rest, SSRF checks, delivery log, and retry handling."""

import json
import time
import uuid
from datetime import timedelta

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import decrypt_secret, encrypt_secret, generate_webhook_secret, sign_webhook_payload
from app.models import Webhook, WebhookDelivery, utcnow
from app.schemas import WebhookCreateRequest, WebhookUpdateRequest
from app.security import AuthContext, validate_safe_external_url
from app.services.audit_service import record_ctx_audit

SUPPORTED_WEBHOOK_EVENTS = frozenset(
    {"chat.answered", "chat.fallback", "handoff.created", "feedback.submitted", "knowledge.published"}
)


def list_webhooks(db: Session, organization_id: uuid.UUID) -> list[Webhook]:
    return list(
        db.execute(
            select(Webhook).where(Webhook.organization_id == organization_id).order_by(Webhook.created_at.desc())
        )
        .scalars()
        .all()
    )


def create_webhook(
    db: Session, ctx: AuthContext, payload: WebhookCreateRequest, ip: str | None = None
) -> tuple[Webhook, str]:
    try:
        safe_url = validate_safe_external_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    events = [e for e in payload.events if e in SUPPORTED_WEBHOOK_EVENTS]
    if not events:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Select at least one valid event: {', '.join(sorted(SUPPORTED_WEBHOOK_EVENTS))}.",
        )

    settings = get_settings()
    raw_secret = generate_webhook_secret()
    hook = Webhook(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        url=safe_url,
        encrypted_secret=encrypt_secret(raw_secret, settings.webhook_encryption_key),
        events=events,
        is_active=True,
        max_retries=payload.max_retries,
    )
    db.add(hook)
    db.flush()
    record_ctx_audit(db, ctx, "webhook.created", "webhook", str(hook.id), {"events": events}, ip)
    db.commit()
    db.refresh(hook)
    return hook, raw_secret


def update_webhook(
    db: Session, ctx: AuthContext, webhook_id: uuid.UUID, payload: WebhookUpdateRequest, ip: str | None = None
) -> Webhook:
    hook = db.execute(
        select(Webhook).where(Webhook.id == webhook_id, Webhook.organization_id == ctx.organization_id)
    ).scalar_one_or_none()
    if hook is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")

    if payload.url is not None:
        try:
            hook.url = validate_safe_external_url(payload.url)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if payload.name is not None:
        hook.name = payload.name.strip()
    if payload.events is not None:
        events = [e for e in payload.events if e in SUPPORTED_WEBHOOK_EVENTS]
        if not events:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one valid event required.")
        hook.events = events
    if payload.is_active is not None:
        hook.is_active = payload.is_active
    if payload.max_retries is not None:
        hook.max_retries = payload.max_retries
    hook.updated_at = utcnow()
    record_ctx_audit(db, ctx, "webhook.updated", "webhook", str(hook.id), ip_address=ip)
    db.commit()
    db.refresh(hook)
    return hook


def delete_webhook(db: Session, ctx: AuthContext, webhook_id: uuid.UUID, ip: str | None = None) -> None:
    hook = db.execute(
        select(Webhook).where(Webhook.id == webhook_id, Webhook.organization_id == ctx.organization_id)
    ).scalar_one_or_none()
    if hook is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")
    record_ctx_audit(db, ctx, "webhook.deleted", "webhook", str(hook.id), ip_address=ip)
    db.delete(hook)
    db.commit()


def _attempt_delivery(db: Session, hook: Webhook, delivery: WebhookDelivery) -> WebhookDelivery:
    settings = get_settings()
    try:
        secret = decrypt_secret(hook.encrypted_secret, settings.webhook_encryption_key)
    except Exception as exc:
        delivery.status = "failed"
        delivery.last_error = f"Secret decryption error: {exc}"
        return delivery

    body = json.dumps(delivery.payload, default=str, separators=(",", ":"))
    ts = int(time.time())
    signature = sign_webhook_payload(secret, ts, body)
    delivery.signature = signature
    delivery.attempts += 1

    try:
        validate_safe_external_url(hook.url)
        with httpx.Client(timeout=4.0, follow_redirects=False) as client:
            resp = client.post(
                hook.url,
                content=body.encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-CiteFAQ-Event": delivery.event_type,
                    "X-CiteFAQ-Signature": signature,
                    "X-CiteFAQ-Delivery": str(delivery.id),
                },
            )
        delivery.http_status = resp.status_code
        delivery.response_excerpt = resp.text[:300]
        if 200 <= resp.status_code < 300:
            delivery.status = "delivered"
            delivery.delivered_at = utcnow()
            delivery.last_error = None
            delivery.next_retry_at = None
        else:
            delivery.status = "failed"
            delivery.last_error = f"HTTP {resp.status_code}"
            if delivery.attempts <= hook.max_retries:
                backoff_sec = min(300, 10 * (2 ** (delivery.attempts - 1)))
                delivery.next_retry_at = utcnow() + timedelta(seconds=backoff_sec)
            else:
                delivery.next_retry_at = None
    except Exception as exc:
        delivery.status = "failed"
        delivery.last_error = str(exc)[:300]
        if delivery.attempts <= hook.max_retries:
            backoff_sec = min(300, 10 * (2 ** (delivery.attempts - 1)))
            delivery.next_retry_at = utcnow() + timedelta(seconds=backoff_sec)
    return delivery


def emit_event(
    db: Session,
    organization_id: uuid.UUID,
    event_type: str,
    data: dict[str, object],
    *,
    deliver_sync: bool = False,
) -> list[WebhookDelivery]:
    hooks = list(
        db.execute(
            select(Webhook).where(Webhook.organization_id == organization_id, Webhook.is_active.is_(True))
        )
        .scalars()
        .all()
    )
    deliveries: list[WebhookDelivery] = []
    settings = get_settings()
    for hook in hooks:
        if event_type not in (hook.events or []):
            continue
        envelope = {"event": event_type, "organization_id": str(organization_id), "data": data, "ts": int(time.time())}
        body = json.dumps(envelope, default=str, separators=(",", ":"))
        sig = sign_webhook_payload(decrypt_secret(hook.encrypted_secret, settings.webhook_encryption_key), int(time.time()), body)
        delivery = WebhookDelivery(
            organization_id=organization_id,
            webhook_id=hook.id,
            event_type=event_type,
            payload=envelope,
            signature=sig,
            status="pending",
            attempts=0,
        )
        db.add(delivery)
        db.flush()
        if deliver_sync:
            _attempt_delivery(db, hook, delivery)
        deliveries.append(delivery)
    if deliveries:
        db.commit()
    return deliveries


def list_deliveries(db: Session, organization_id: uuid.UUID, webhook_id: uuid.UUID) -> list[WebhookDelivery]:
    hook = db.execute(
        select(Webhook).where(Webhook.id == webhook_id, Webhook.organization_id == organization_id)
    ).scalar_one_or_none()
    if hook is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")
    return list(
        db.execute(
            select(WebhookDelivery)
            .where(WebhookDelivery.webhook_id == hook.id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )


def retry_delivery(db: Session, ctx: AuthContext, delivery_id: uuid.UUID) -> WebhookDelivery:
    delivery = db.execute(
        select(WebhookDelivery).where(
            WebhookDelivery.id == delivery_id, WebhookDelivery.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found.")
    hook = db.get(Webhook, delivery.webhook_id)
    if hook is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found.")
    _attempt_delivery(db, hook, delivery)
    db.commit()
    db.refresh(delivery)
    return delivery
