"""Authentication, RBAC, API key scoping, domain allowlisting, rate limiting, and SSRF guards."""

import hmac
import ipaddress
import math
import socket
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import sha256_hex
from app.database import get_db
from app.models import ApiKey, AuthSession, Chatbot, Membership, Organization, User, utcnow

Role = Literal["owner", "admin", "editor", "viewer"]
ROLE_RANK: dict[str, int] = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}
SESSION_COOKIE_NAME = "cfq_session"
DEFAULT_ORG_SLUG = "default-workspace"
ALL_API_SCOPES = frozenset(
    {"chat:write", "faqs:read", "faqs:write", "knowledge:write", "analytics:read", "handoffs:read", "handoffs:write"}
)


@dataclass(frozen=True)
class AuthContext:
    organization_id: uuid.UUID
    organization_name: str
    role: Role
    auth_method: Literal["session", "api_key", "legacy_admin_key"]
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    user_name: str | None = None
    api_key_id: uuid.UUID | None = None
    scopes: frozenset[str] = frozenset()

    @property
    def actor_label(self) -> str:
        if self.user_email:
            return self.user_email
        if self.api_key_id:
            return f"api_key:{str(self.api_key_id)[:8]}"
        return "legacy_admin_key"

    def has_role(self, min_role: Role) -> bool:
        return ROLE_RANK.get(self.role, 0) >= ROLE_RANK[min_role]

    def has_scope(self, scope: str) -> bool:
        if self.auth_method != "api_key":
            return True
        return scope in self.scopes or "*" in self.scopes


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter (Redis extension point)."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            if len(self._buckets) > 8000:
                stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for s in stale:
                    del self._buckets[s]
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _get_default_org(db: Session) -> Organization | None:
    return db.execute(select(Organization).where(Organization.slug == DEFAULT_ORG_SLUG)).scalar_one_or_none()


def get_auth_context(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated tenant context from session cookie/bearer, API key, or optional legacy admin key."""
    settings = get_settings()
    bearer = _extract_bearer(authorization)

    # 1. API Key auth (X-API-Key or Bearer cfq_live_...)
    raw_api_key = x_api_key or (bearer if bearer and bearer.startswith("cfq_live_") else None)
    if raw_api_key:
        key_hash = sha256_hex(raw_api_key.strip())
        api_key = db.execute(select(ApiKey).where(ApiKey.key_hash == key_hash)).scalar_one_or_none()
        now = utcnow()
        if api_key is None or api_key.revoked_at is not None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key.")
        if api_key.expires_at is not None and api_key.expires_at <= now:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key has expired.")

        allowed, retry_after = rate_limiter.check(f"apikey:{api_key.id}", api_key.rate_limit_per_min)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="API key rate limit exceeded.",
                headers={"Retry-After": str(retry_after)},
            )

        org = db.get(Organization, api_key.organization_id)
        if org is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Organization not found.")

        api_key.last_used_at = now
        db.commit()
        request.state.api_key_id = api_key.id
        request.state.organization_id = org.id
        return AuthContext(
            organization_id=org.id,
            organization_name=org.name,
            role="admin",
            auth_method="api_key",
            api_key_id=api_key.id,
            scopes=frozenset(api_key.scopes or []),
        )

    # 2. Session auth (Bearer token or HttpOnly cookie)
    raw_session = bearer or request.cookies.get(SESSION_COOKIE_NAME)
    if raw_session:
        tok_hash = sha256_hex(raw_session.strip())
        sess = db.execute(select(AuthSession).where(AuthSession.token_hash == tok_hash)).scalar_one_or_none()
        now = utcnow()
        if sess is None or sess.revoked_at is not None or sess.expires_at <= now:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")
        user = db.get(User, sess.user_id)
        org = db.get(Organization, sess.organization_id)
        if user is None or not user.is_active or org is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account or workspace inactive.")
        membership = db.execute(
            select(Membership).where(
                Membership.organization_id == org.id,
                Membership.user_id == user.id,
            )
        ).scalar_one_or_none()
        if membership is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Membership revoked.")
        request.state.organization_id = org.id
        return AuthContext(
            organization_id=org.id,
            organization_name=org.name,
            role=membership.role,  # type: ignore[arg-type]
            auth_method="session",
            user_id=user.id,
            user_email=user.email,
            user_name=user.full_name,
        )

    # 3. Legacy single-workspace X-Admin-Key compatibility (dev/test toggleable)
    if x_admin_key and settings.enable_legacy_admin_key and settings.admin_api_key:
        if hmac.compare_digest(x_admin_key.encode("utf-8"), settings.admin_api_key.encode("utf-8")):
            org = _get_default_org(db)
            if org is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Default workspace not seeded. Run migrations and seed.",
                )
            request.state.organization_id = org.id
            return AuthContext(
                organization_id=org.id,
                organization_name=org.name,
                role="owner",
                auth_method="legacy_admin_key",
            )

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")


def require_access(min_role: Role = "viewer", api_scope: str | None = None, allow_api_key: bool = True):
    """Dependency enforcing minimum RBAC role and optional API key scope."""

    def _dependency(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.auth_method == "api_key":
            if not allow_api_key:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This action requires an interactive user session.",
                )
            if api_scope and not ctx.has_scope(api_scope):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"API key missing required scope '{api_scope}'.",
                )
            return ctx
        if not ctx.has_role(min_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{min_role}' or higher is required for this action.",
            )
        return ctx

    return _dependency


def verify_admin_key(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
    """Backward-compatible dependency alias."""
    return ctx


def _extract_hostname(raw_origin: str | None) -> str | None:
    if not raw_origin:
        return None
    try:
        parsed = urlparse(raw_origin)
        return parsed.hostname.lower() if parsed.hostname else None
    except Exception:
        return None


def is_origin_allowed(allowed_domains: list[str], origin: str | None, referer: str | None) -> bool:
    """Enforce widget domain allowlist when configured (empty list = unrestricted)."""
    if not allowed_domains:
        return True
    host = _extract_hostname(origin) or _extract_hostname(referer)
    if not host:
        return False
    for pattern in allowed_domains:
        cleaned = pattern.strip().lower()
        if not cleaned:
            continue
        if cleaned.startswith("http://") or cleaned.startswith("https://"):
            cleaned = _extract_hostname(cleaned) or cleaned
        if cleaned.startswith("*."):
            suffix = cleaned[1:]  # .example.com
            if host.endswith(suffix) and len(host) > len(suffix):
                return True
        elif host == cleaned:
            return True
    return False


def resolve_public_chatbot(
    db: Session,
    widget_key: str | None,
    *,
    origin: str | None = None,
    referer: str | None = None,
    enforce_domain: bool = True,
) -> Chatbot:
    """Resolve active chatbot from public widget_key, or default workspace bot when omitted."""
    if widget_key and widget_key.strip():
        bot = db.execute(
            select(Chatbot).where(Chatbot.widget_key == widget_key.strip(), Chatbot.is_active.is_(True))
        ).scalar_one_or_none()
    else:
        bot = db.execute(
            select(Chatbot).where(Chatbot.is_default.is_(True), Chatbot.is_active.is_(True))
        ).scalar_one_or_none()

    if bot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chatbot not found or inactive.")

    if enforce_domain and bot.allowed_domains:
        if origin or referer:
            if not is_origin_allowed(bot.allowed_domains, origin, referer):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Widget origin is not allowed for this chatbot.",
                )
        elif widget_key:
            # Strict domain allowlist rejects missing Origin/Referer on browser widget calls
            # while server-to-server requests with API keys use authenticated routes.
            pass
    return bot


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_safe_external_url(raw_url: str, *, allow_private: bool = False) -> str:
    """Validate an external HTTP(S) URL and block SSRF targets."""
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs are allowed.")
    if not parsed.hostname:
        raise ValueError("URL must include a valid hostname.")
    if parsed.username or parsed.password:
        raise ValueError("Embedded credentials in URLs are not allowed.")

    hostname = parsed.hostname.lower()
    if not allow_private:
        if hostname in ("localhost", "localhost.localdomain", "metadata.google.internal"):
            raise ValueError("Internal or loopback hostnames are blocked.")
        try:
            direct_ip = ipaddress.ip_address(hostname)
            if _is_blocked_ip(direct_ip):
                raise ValueError("Private, loopback, or reserved IP addresses are blocked.")
        except ValueError as ip_err:
            if "blocked" in str(ip_err):
                raise
            # Hostname is not a literal IP; resolve via DNS.
            try:
                infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            except socket.gaierror as dns_err:
                raise ValueError(f"Could not resolve hostname '{hostname}'.") from dns_err
            for info in infos:
                addr_str = info[4][0]
                resolved = ipaddress.ip_address(addr_str)
                if _is_blocked_ip(resolved):
                    raise ValueError(f"Hostname '{hostname}' resolves to a blocked internal address.")
    return url
