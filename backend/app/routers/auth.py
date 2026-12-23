"""Authentication, registration, session management, and password reset routes."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Organization
from app.schemas import (
    AuthResponse,
    LoginRequest,
    OrganizationResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
    UserSummary,
)
from app.security import AuthContext, SESSION_COOKIE_NAME, get_auth_context, get_client_ip
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite=settings.cookie_samesite,
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_days * 86400,
        path="/",
    )


@router.get("/demo")
def demo_credentials(response: Response) -> dict[str, object]:
    """Return configured demo account details only when ENABLE_DEMO_LOGIN=true."""
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()
    if not settings.enable_demo_login or not settings.demo_user_email.strip() or not settings.demo_user_password:
        return {"enabled": False}
    return {
        "enabled": True,
        "email": settings.demo_user_email.strip().lower(),
        "password": settings.demo_user_password,
        "role": "owner",
        "organization_name": "Default Workspace",
    }


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    token, user, org, role = auth_service.register_organization(
        db,
        payload,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_session_cookie(response, token)
    return AuthResponse(
        token=token,
        user=UserSummary(id=user.id, email=user.email, full_name=user.full_name),
        organization=OrganizationResponse.model_validate(org),
        role=role,  # type: ignore[arg-type]
        auth_method="session",
        usage=auth_service.get_org_usage(db, org.id),
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthResponse:
    token, user, org, role = auth_service.login_user(
        db,
        payload.email,
        payload.password,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_session_cookie(response, token)
    return AuthResponse(
        token=token,
        user=UserSummary(id=user.id, email=user.email, full_name=user.full_name),
        organization=OrganizationResponse.model_validate(org),
        role=role,  # type: ignore[arg-type]
        auth_method="session",
        usage=auth_service.get_org_usage(db, org.id),
    )


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, bool]:
    auth_header = request.headers.get("authorization")
    bearer = auth_header.split(" ", 1)[1].strip() if auth_header and auth_header.lower().startswith("bearer ") else None
    raw_token = bearer or request.cookies.get(SESSION_COOKIE_NAME)
    auth_service.revoke_session_token(db, raw_token)
    settings = get_settings()
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        samesite=settings.cookie_samesite,
        secure=settings.cookie_secure,
    )
    return {"logged_out": True}


@router.get("/me", response_model=AuthResponse)
def me(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> AuthResponse:
    org = db.get(Organization, ctx.organization_id)
    assert org is not None
    user_summary = (
        UserSummary(id=ctx.user_id, email=ctx.user_email or "", full_name=ctx.user_name or "")
        if ctx.user_id
        else None
    )
    return AuthResponse(
        token=None,
        user=user_summary,
        organization=OrganizationResponse.model_validate(org),
        role=ctx.role,
        auth_method=ctx.auth_method,
        usage=auth_service.get_org_usage(db, org.id),
    )


@router.post("/password-reset/request")
def password_reset_request(payload: PasswordResetRequest, db: Session = Depends(get_db)) -> dict[str, object]:
    return auth_service.request_password_reset(db, payload.email)


@router.post("/password-reset/confirm")
def password_reset_confirm(payload: PasswordResetConfirmRequest, db: Session = Depends(get_db)) -> dict[str, bool]:
    auth_service.confirm_password_reset(db, payload)
    return {"password_reset": True}
