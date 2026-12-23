"""Health and service status endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import check_db_connection, get_db
from app.schemas import HealthResponse

router = APIRouter(prefix="/api/v1", tags=["Health"])
liveness_router = APIRouter(tags=["Health"])


@liveness_router.get("/health")
def liveness_check() -> dict[str, str]:
    """Ultra-lightweight liveness probe for Render/external monitors.

    Does not touch PostgreSQL, initialize optional AI providers, or expose configuration.
    """
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health", response_model=HealthResponse)
def health_check(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    now = datetime.now(timezone.utc)
    settings = get_settings()
    try:
        connected = check_db_connection(db)
    except SQLAlchemyError:
        connected = False

    if not connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(status="degraded", database="disconnected", timestamp=now)

    return HealthResponse(
        status="ok",
        database="connected",
        timestamp=now,
        features={
            "multi_tenant": True,
            "postgres_fts": True,
            "llm_synthesis_configured": settings.llm_configured,
            "smtp_configured": settings.smtp_configured,
            "legacy_admin_key_enabled": settings.enable_legacy_admin_key,
        },
    )
