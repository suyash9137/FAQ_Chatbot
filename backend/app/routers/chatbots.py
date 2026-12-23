"""Multi-chatbot CRUD and public widget key rotation routes."""

import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import ChatbotCreateRequest, ChatbotResponse, ChatbotUpdateRequest
from app.security import AuthContext, get_client_ip, require_access
from app.services import chatbot_service

router = APIRouter(prefix="/api/v1/chatbots", tags=["Chatbots"])


@router.get("", response_model=list[ChatbotResponse])
def list_bots(
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> list[ChatbotResponse]:
    return [ChatbotResponse.model_validate(b) for b in chatbot_service.list_chatbots(db, ctx.organization_id)]


@router.post("", response_model=ChatbotResponse, status_code=status.HTTP_201_CREATED)
def create_bot(
    payload: ChatbotCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> ChatbotResponse:
    return ChatbotResponse.model_validate(
        chatbot_service.create_chatbot(db, ctx, payload, ip=get_client_ip(request))
    )


@router.get("/{bot_id}", response_model=ChatbotResponse)
def get_bot(
    bot_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> ChatbotResponse:
    return ChatbotResponse.model_validate(chatbot_service.get_chatbot_or_404(db, ctx.organization_id, bot_id))


@router.patch("/{bot_id}", response_model=ChatbotResponse)
def update_bot(
    bot_id: uuid.UUID,
    payload: ChatbotUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> ChatbotResponse:
    return ChatbotResponse.model_validate(
        chatbot_service.update_chatbot(db, ctx, bot_id, payload, ip=get_client_ip(request))
    )


@router.post("/{bot_id}/rotate-widget-key", response_model=ChatbotResponse)
def rotate_key(
    bot_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> ChatbotResponse:
    return ChatbotResponse.model_validate(
        chatbot_service.rotate_widget_key(db, ctx, bot_id, ip=get_client_ip(request))
    )


@router.delete("/{bot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bot(
    bot_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> Response:
    chatbot_service.delete_chatbot(db, ctx, bot_id, ip=get_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
