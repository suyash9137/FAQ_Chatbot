"""Public widget configuration & legacy default-bot config update routes."""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import BotConfigResponse, BotConfigUpdate
from app.security import AuthContext, get_client_ip, require_access, resolve_public_chatbot
from app.services import chatbot_service

router = APIRouter(prefix="/api/v1/widget", tags=["Widget"])


@router.get("/config", response_model=BotConfigResponse)
def get_widget_config(
    request: Request,
    widget_key: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> BotConfigResponse:
    bot = resolve_public_chatbot(
        db, widget_key, origin=request.headers.get("origin"), referer=request.headers.get("referer")
    )
    return chatbot_service.to_public_config(bot)


@router.put("/config", response_model=BotConfigResponse)
def update_widget_config(
    payload: BotConfigUpdate,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> BotConfigResponse:
    return chatbot_service.update_legacy_default_config(db, ctx, payload, ip=get_client_ip(request))
