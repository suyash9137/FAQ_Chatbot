"""Organization settings, members, quotas, retention, and audit log routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Organization
from app.schemas import (
    AuditLogResponse,
    MemberCreateRequest,
    MemberResponse,
    MemberRoleUpdateRequest,
    OrganizationResponse,
    OrgUpdateRequest,
)
from app.security import AuthContext, get_client_ip, require_access
from app.services import audit_service, auth_service

router = APIRouter(prefix="/api/v1", tags=["Organization"])


@router.get("/org", response_model=OrganizationResponse)
def get_org(
    ctx: AuthContext = Depends(require_access("viewer", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return OrganizationResponse.model_validate(db.get(Organization, ctx.organization_id))


@router.patch("/org", response_model=OrganizationResponse)
def update_org(
    payload: OrgUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    return OrganizationResponse.model_validate(
        auth_service.update_organization(db, ctx, payload, ip=get_client_ip(request))
    )


@router.post("/org/retention/purge")
def purge_retention(
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    deleted = auth_service.purge_retained_sessions(db, ctx, ip=get_client_ip(request))
    return {"deleted_sessions": deleted}


@router.get("/org/usage")
def org_usage(
    ctx: AuthContext = Depends(require_access("viewer", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return auth_service.get_org_usage(db, ctx.organization_id)


@router.get("/org/members", response_model=list[MemberResponse])
def list_members(
    ctx: AuthContext = Depends(require_access("viewer", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> list[MemberResponse]:
    return [MemberResponse(**m) for m in auth_service.list_members(db, ctx)]


@router.post("/org/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def add_member(
    payload: MemberCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> MemberResponse:
    return MemberResponse(**auth_service.add_member(db, ctx, payload, ip=get_client_ip(request)))


@router.patch("/org/members/{membership_id}", response_model=MemberResponse)
def update_member_role(
    membership_id: uuid.UUID,
    payload: MemberRoleUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> MemberResponse:
    return MemberResponse(
        **auth_service.update_member_role(db, ctx, membership_id, payload.role, ip=get_client_ip(request))
    )


@router.delete("/org/members/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    membership_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("admin", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> Response:
    auth_service.remove_member(db, ctx, membership_id, ip=get_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def get_audit_logs(
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthContext = Depends(require_access("viewer", allow_api_key=False)),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = audit_service.list_audit_logs(db, ctx.organization_id, action=action, limit=limit, offset=offset)
    return [AuditLogResponse.model_validate(entry) for entry in logs]
