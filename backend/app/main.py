"""FastAPI application entry point for CiteFAQ v2."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.config import get_settings
from app.database import SessionLocal, engine
from app.logging_config import configure_logging
from app.models import ApiUsageEvent
from app.routers import (
    analytics,
    auth,
    chat,
    chatbots,
    developers,
    faqs,
    handoffs,
    health,
    knowledge,
    org,
    widget,
)
from app.security import get_client_ip, rate_limiter

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("citefaq.api")


def _error_payload(code: str, message: str, request_id: str, details: object = None) -> dict[str, object]:
    return {
        "error": {"code": code, "message": message, "details": details},
        "request_id": request_id,
    }


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        logger.info(
            "citefaq_startup",
            extra={"fields": {"environment": settings.environment, "version": "2.0.0"}},
        )
        yield
        engine.dispose()
        logger.info("citefaq_shutdown", extra={"fields": {"environment": settings.environment}})

    app = FastAPI(
        title="CiteFAQ API",
        version="2.0.0",
        description="Multi-tenant, strictly evidence-grounded FAQ & customer-support SaaS REST API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Admin-Key", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms", "Retry-After"],
    )

    @app.middleware("http")
    async def request_context_and_telemetry(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()

        path = request.url.path
        if request.method != "OPTIONS" and path.startswith("/api/v1/") and path != "/api/v1/health":
            client_ip = get_client_ip(request)
            if path.startswith("/api/v1/chat/messages") and request.method == "POST":
                allowed, retry_after = rate_limiter.check(f"chat:{client_ip}", settings.rate_limit_chat_per_min)
            else:
                allowed, retry_after = rate_limiter.check(f"api:{client_ip}", settings.rate_limit_admin_per_min)
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content=_error_payload(
                        "rate_limit_exceeded",
                        "Too many requests. Please wait before retrying.",
                        request_id,
                    ),
                    headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
                )

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(duration_ms)

        # Record API usage event for authenticated or chat routes (best effort).
        org_id = getattr(request.state, "organization_id", None)
        if org_id is not None and path.startswith("/api/v1/") and path != "/api/v1/health":
            try:
                with SessionLocal() as usage_db:
                    usage_db.add(
                        ApiUsageEvent(
                            organization_id=org_id,
                            chatbot_id=getattr(request.state, "chatbot_id", None),
                            api_key_id=getattr(request.state, "api_key_id", None),
                            method=request.method,
                            path=path[:200],
                            status_code=response.status_code,
                            latency_ms=duration_ms,
                        )
                    )
                    usage_db.commit()
            except Exception:
                pass

        log_fields: dict[str, object] = {
            "request_id": request_id,
            "method": request.method,
            "path": path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        }
        chat_meta = getattr(request.state, "chat_meta", None)
        if isinstance(chat_meta, dict):
            log_fields.update(chat_meta)
        logger.info("http_request", extra={"fields": log_fields})
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        code_map = {
            400: "bad_request",
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            409: "conflict",
            413: "payload_too_large",
            429: "rate_limit_exceeded",
        }
        headers = {"X-Request-ID": request_id}
        if exc.headers:
            headers.update(exc.headers)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code_map.get(exc.status_code, "http_error"), str(exc.detail), request_id),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        issues = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", []) if loc != "body"),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload("validation_error", "Request validation failed.", request_id, issues),
            headers={"X-Request-ID": request_id},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        logger.exception("unhandled_error", extra={"fields": {"request_id": request_id, "path": request.url.path}})
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload("internal_error", "An unexpected server error occurred.", request_id),
            headers={"X-Request-ID": request_id},
        )

    for r in (
        health.liveness_router,
        health.router,
        auth.router,
        org.router,
        chatbots.router,
        faqs.router,
        knowledge.router,
        chat.router,
        widget.router,
        analytics.router,
        handoffs.router,
        developers.router,
    ):
        app.include_router(r)

    @app.get("/widget/citefaq-widget.js", include_in_schema=False)
    def serve_widget_bundle():
        bundle_path = settings.widget_dist_dir / "citefaq-widget.js"
        if not bundle_path.is_file():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Widget bundle not built yet. Run 'npm run build' inside widget/.",
            )
        return FileResponse(
            bundle_path,
            media_type="application/javascript",
            headers={"Cache-Control": "public, max-age=300"},
        )

    return app


app = create_app()
