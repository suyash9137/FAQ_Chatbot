"""Developer platform routes: API keys, usage analytics, and signed webhooks."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
    WebhookCreatedResponse,
    WebhookCreateRequest,
    WebhookDeliveryResponse,
    WebhookResponse,
    WebhookUpdateRequest,
)
from app.security import AuthContext, get_client_ip, require_access
from app.services import developer_service, webhook_service

router = APIRouter(prefix="/api/v1", tags=["Developers"])


@router.get("/api-keys", response_model=list[ApiKeyResponse])
def list_keys(
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> list[ApiKeyResponse]:
    return [ApiKeyResponse.model_validate(k) for k in developer_service.list_api_keys(db, ctx.organization_id)]


@router.post("/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_key(
    payload: ApiKeyCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> ApiKeyCreatedResponse:
    key, plaintext = developer_service.create_api_key(db, ctx, payload, ip=get_client_ip(request))
    base = ApiKeyResponse.model_validate(key).model_dump()
    return ApiKeyCreatedResponse(**base, plaintext_key=plaintext)


@router.post("/api-keys/{key_id}/revoke", response_model=ApiKeyResponse)
def revoke_key(
    key_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> ApiKeyResponse:
    return ApiKeyResponse.model_validate(
        developer_service.revoke_api_key(db, ctx, key_id, ip=get_client_ip(request))
    )


@router.get("/api-usage")
def api_usage(
    range_key: str = Query(default="7d", alias="range"),
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return developer_service.get_api_usage_summary(db, ctx.organization_id, range_key=range_key)


@router.get("/webhooks", response_model=list[WebhookResponse])
def list_hooks(
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> list[WebhookResponse]:
    return [WebhookResponse.model_validate(w) for w in webhook_service.list_webhooks(db, ctx.organization_id)]


@router.post("/webhooks", response_model=WebhookCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_hook(
    payload: WebhookCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> WebhookCreatedResponse:
    hook, secret = webhook_service.create_webhook(db, ctx, payload, ip=get_client_ip(request))
    return WebhookCreatedResponse(**WebhookResponse.model_validate(hook).model_dump(), signing_secret=secret)


@router.patch("/webhooks/{webhook_id}", response_model=WebhookResponse)
def update_hook(
    webhook_id: uuid.UUID,
    payload: WebhookUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> WebhookResponse:
    return WebhookResponse.model_validate(
        webhook_service.update_webhook(db, ctx, webhook_id, payload, ip=get_client_ip(request))
    )


@router.delete("/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hook(
    webhook_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> Response:
    webhook_service.delete_webhook(db, ctx, webhook_id, ip=get_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/webhooks/{webhook_id}/deliveries", response_model=list[WebhookDeliveryResponse])
def list_hook_deliveries(
    webhook_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> list[WebhookDeliveryResponse]:
    rows = webhook_service.list_deliveries(db, ctx.organization_id, webhook_id)
    return [WebhookDeliveryResponse.model_validate(r) for r in rows]


@router.post("/webhooks/deliveries/{delivery_id}/retry", response_model=WebhookDeliveryResponse)
def retry_hook_delivery(
    delivery_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> WebhookDeliveryResponse:
    return WebhookDeliveryResponse.model_validate(webhook_service.retry_delivery(db, ctx, delivery_id))
