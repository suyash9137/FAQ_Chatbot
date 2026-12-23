"""Pydantic v2 request and response schemas for CiteFAQ v2."""

import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,78}[a-z0-9]$|^[a-z0-9]{2}$")

FAQStatus = Literal["draft", "pending_review", "published", "archived"]
SourceStatus = Literal["pending_review", "approved", "rejected", "archived"]
RoleType = Literal["owner", "admin", "editor", "viewer"]
LangCode = Literal["en", "es", "fr", "de", "pt"]
ThemeMode = Literal["light", "dark", "auto"]
FontFamily = Literal["inter", "system", "serif", "mono"]
MatchType = Literal["exact", "keyword", "lexical", "semantic", "clarification", "fallback"]
HandoffStatus = Literal["open", "in_progress", "resolved", "closed"]


def _clean_keywords(raw: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in raw:
        trimmed = " ".join(item.strip().split())
        if not trimmed:
            continue
        if len(trimmed) > 60:
            raise ValueError("Each keyword must be 60 characters or fewer.")
        key = trimmed.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(trimmed)
    if len(cleaned) > 25:
        raise ValueError("A maximum of 25 keywords is allowed per FAQ.")
    return cleaned


def _validate_logo_url(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    if not (trimmed.startswith("https://") or trimmed.startswith("http://") or trimmed.startswith("/")):
        raise ValueError("logo_url must start with https://, http://, or /.")
    return trimmed


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "disconnected"]
    timestamp: datetime
    features: dict[str, bool] = Field(default_factory=dict)


# ---------- Auth & Organization ----------
class RegisterRequest(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        e = v.strip().lower()
        if not EMAIL_RE.match(e):
            raise ValueError("Enter a valid email address.")
        return e


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)
    new_password: str = Field(..., min_length=8, max_length=128)


class OrgUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    data_retention_days: int | None = Field(default=None, ge=1, le=3650)


class MemberCreateRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role: RoleType = "editor"

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        e = v.strip().lower()
        if not EMAIL_RE.match(e):
            raise ValueError("Enter a valid email address.")
        return e


class MemberRoleUpdateRequest(BaseModel):
    role: RoleType


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    plan_tier: str
    entitlements: dict[str, Any]
    data_retention_days: int
    created_at: datetime


class UserSummary(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str


class AuthResponse(BaseModel):
    token: str | None = None
    user: UserSummary | None = None
    organization: OrganizationResponse
    role: RoleType
    auth_method: str
    usage: dict[str, Any] = Field(default_factory=dict)


class MemberResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: RoleType
    created_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_label: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    ip_address: str | None
    created_at: datetime


# ---------- Chatbots ----------
class ChatbotCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    slug: str | None = Field(default=None, max_length=80)
    description: str = Field(default="", max_length=500)
    bot_name: str = Field(default="CiteFAQ Assistant", min_length=1, max_length=80)
    default_language: LangCode = "en"
    primary_color: str = "#0F5C5C"
    retrieval_mode: Literal["deterministic", "hybrid"] = "hybrid"

    @field_validator("primary_color")
    @classmethod
    def check_hex(cls, v: str) -> str:
        if not HEX_COLOR_RE.match(v):
            raise ValueError("primary_color must be a 6-digit hex code like #0F5C5C.")
        return v.upper()


class ChatbotUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    allowed_domains: list[str] | None = None
    default_language: LangCode | None = None
    supported_languages: list[LangCode] | None = None
    bot_name: str | None = Field(default=None, min_length=1, max_length=80)
    welcome_message: str | None = Field(default=None, min_length=1, max_length=600)
    fallback_message: str | None = Field(default=None, min_length=1, max_length=600)
    clarification_message: str | None = Field(default=None, min_length=1, max_length=600)
    suggested_questions: list[str] | None = None
    primary_color: str | None = None
    logo_url: str | None = None
    font_family: FontFamily | None = None
    theme_mode: ThemeMode | None = None
    position: Literal["bottom-right", "bottom-left"] | None = None
    launcher_label: str | None = Field(default=None, min_length=1, max_length=40)
    session_ttl_hours: int | None = Field(default=None, ge=1, le=720)
    escalation_enabled: bool | None = None
    escalation_after_fallbacks: int | None = Field(default=None, ge=1, le=10)
    escalation_on_negative_feedback: bool | None = None
    escalation_notice: str | None = Field(default=None, min_length=1, max_length=500)
    retrieval_mode: Literal["deterministic", "hybrid"] | None = None

    @field_validator("primary_color")
    @classmethod
    def check_hex(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not HEX_COLOR_RE.match(v):
            raise ValueError("primary_color must be a 6-digit hex code like #0F5C5C.")
        return v.upper()

    @field_validator("logo_url")
    @classmethod
    def check_logo(cls, v: str | None) -> str | None:
        return _validate_logo_url(v)

    @field_validator("allowed_domains")
    @classmethod
    def clean_domains(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return [d.strip().lower() for d in v if d.strip()][:25]

    @field_validator("suggested_questions")
    @classmethod
    def clean_suggestions(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return [s.strip()[:140] for s in v if s.strip()][:6]


class ChatbotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    description: str
    widget_key: str
    is_default: bool
    is_active: bool
    allowed_domains: list[str]
    default_language: str
    supported_languages: list[str]
    config_version: int
    bot_name: str
    welcome_message: str
    fallback_message: str
    clarification_message: str
    suggested_questions: list[str]
    primary_color: str
    logo_url: str | None
    font_family: str
    theme_mode: str
    position: str
    launcher_label: str
    session_ttl_hours: int
    escalation_enabled: bool
    escalation_after_fallbacks: int
    escalation_on_negative_feedback: bool
    escalation_notice: str
    retrieval_mode: str
    created_at: datetime
    updated_at: datetime


class BotConfigUpdate(BaseModel):
    bot_name: str = Field(..., min_length=1, max_length=80)
    welcome_message: str = Field(..., min_length=1, max_length=600)
    fallback_message: str = Field(..., min_length=1, max_length=600)
    primary_color: str = Field(..., min_length=7, max_length=7)
    position: Literal["bottom-right", "bottom-left"]
    launcher_label: str = Field(..., min_length=1, max_length=40)

    @field_validator("bot_name", "welcome_message", "fallback_message", "launcher_label")
    @classmethod
    def strip_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty.")
        return stripped

    @field_validator("primary_color")
    @classmethod
    def validate_hex(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError("primary_color must be a 6-digit hex color like #0F5C5C.")
        return value.upper()


class BotConfigResponse(BaseModel):
    bot_id: uuid.UUID | None = None
    widget_key: str | None = None
    config_version: int = 1
    bot_name: str
    welcome_message: str
    fallback_message: str
    clarification_message: str = ""
    suggested_questions: list[str] = Field(default_factory=list)
    primary_color: str
    logo_url: str | None = None
    font_family: str = "inter"
    theme_mode: str = "light"
    position: Literal["bottom-right", "bottom-left"]
    launcher_label: str
    default_language: str = "en"
    supported_languages: list[str] = Field(default_factory=lambda: ["en"])
    escalation_enabled: bool = True
    escalation_notice: str = ""
    updated_at: datetime


# ---------- Knowledge & FAQs ----------
class FAQBase(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    answer: str = Field(..., min_length=1, max_length=4000)
    category: str = Field(default="General", min_length=1, max_length=80)
    keywords: list[str] = Field(default_factory=list)
    is_active: bool = True
    status: FAQStatus | None = None
    language: LangCode = "en"
    source_url: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None

    @field_validator("question", "answer", "category")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only.")
        return stripped

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, value: list[str]) -> list[str]:
        return _clean_keywords(value)


class FAQCreate(FAQBase):
    chatbot_id: uuid.UUID | None = None
    change_note: str | None = Field(default=None, max_length=300)


class FAQUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=3, max_length=500)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    keywords: list[str] | None = None
    is_active: bool | None = None
    status: FAQStatus | None = None
    language: LangCode | None = None
    source_url: str | None = Field(default=None, max_length=500)
    expires_at: datetime | None = None
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("question", "answer", "category")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only.")
        return stripped

    @field_validator("keywords")
    @classmethod
    def validate_optional_keywords(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_keywords(value)


class FAQResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    chatbot_id: uuid.UUID
    question: str
    normalized_question: str
    answer: str
    category: str
    keywords: list[str]
    is_active: bool
    status: str
    language: str
    version: int
    source_type: str
    source_id: uuid.UUID | None
    source_url: str | None
    last_reviewed_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


class FAQListResponse(BaseModel):
    items: list[FAQResponse]
    total: int
    categories: list[str]


class KnowledgeRevisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    faq_id: uuid.UUID
    version: int
    action: str
    question_snapshot: str
    answer_snapshot: str
    category_snapshot: str
    status_snapshot: str
    keywords_snapshot: list[str]
    changed_by_label: str
    change_note: str | None
    created_at: datetime


class KnowledgeSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chatbot_id: uuid.UUID
    source_type: str
    title: str
    origin_ref: str
    status: str
    content_hash: str
    raw_excerpt: str
    language: str
    injection_risk: bool
    injection_flags: list[str]
    chunks_count: int
    last_fetched_at: datetime | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class KnowledgeChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    chunk_index: int
    heading: str | None
    content: str
    status: str
    language: str
    created_at: datetime


class UrlIngestRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    chatbot_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=200)
    language: LangCode = "en"
    max_pages: int = Field(default=1, ge=1, le=5)


# ---------- Chat, Feedback & Escalation ----------
class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=800)
    session_id: uuid.UUID | None = None
    widget_key: str | None = Field(default=None, max_length=64)
    chatbot_id: uuid.UUID | None = None
    channel: Literal["playground", "widget", "api"] = "api"
    language: str | None = Field(default=None, max_length=8)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Message cannot be empty.")
        return stripped


class CitationItem(BaseModel):
    source_type: Literal["faq", "chunk"]
    id: uuid.UUID
    title: str
    category: str | None = None
    version: int | None = None
    score: float | None = None
    snippet: str | None = None


class MatchedFAQSummary(BaseModel):
    id: uuid.UUID
    question: str
    category: str
    version: int = 1


class ChatLatencyMetrics(BaseModel):
    retrieval_ms: float
    total_ms: float


class ChatMessageResponse(BaseModel):
    session_id: uuid.UUID
    message_id: uuid.UUID
    chatbot_id: uuid.UUID
    answer: str
    supported: bool
    is_fallback: bool
    match_type: MatchType
    match_score: float | None
    matched_faq: MatchedFAQSummary | None
    citations: list[CitationItem] = Field(default_factory=list)
    fallback_reason: str | None
    contradiction_detected: bool = False
    language: str = "en"
    escalation_suggested: bool = False
    metrics: ChatLatencyMetrics
    created_at: datetime


class SessionMessageItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    is_fallback: bool
    source_type: str = "none"
    matched_faq_id: uuid.UUID | None
    matched_faq_question: str | None
    matched_source_title: str | None = None
    matched_version: int | None = None
    match_type: MatchType | None
    match_score: float | None
    contradiction_detected: bool = False
    citations: list[dict[str, Any]] = Field(default_factory=list)
    retrieval_ms: float | None
    total_ms: float | None
    created_at: datetime


class SessionHistoryResponse(BaseModel):
    session_id: uuid.UUID
    chatbot_id: uuid.UUID
    channel: Literal["playground", "widget", "api"]
    expires_at: datetime | None = None
    messages: list[SessionMessageItem]


class FeedbackRequest(BaseModel):
    widget_key: str | None = Field(default=None, max_length=64)
    session_id: uuid.UUID
    rating: Literal["positive", "negative"]
    comment: str | None = Field(default=None, max_length=600)


class HandoffCreateRequest(BaseModel):
    widget_key: str | None = Field(default=None, max_length=64)
    session_id: uuid.UUID | None = None
    visitor_name: str | None = Field(default=None, max_length=120)
    visitor_email: str | None = Field(default=None, max_length=255)
    subject: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=3, max_length=2000)
    trigger_reason: Literal["user_requested", "fallback_threshold", "negative_feedback"] = "user_requested"

    @field_validator("visitor_email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        e = v.strip().lower()
        if not EMAIL_RE.match(e):
            raise ValueError("Enter a valid email address.")
        return e


class HandoffUpdateRequest(BaseModel):
    status: HandoffStatus | None = None
    assigned_user_id: uuid.UUID | None = None
    internal_notes: str | None = Field(default=None, max_length=2000)


class HandoffResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chatbot_id: uuid.UUID
    session_id: uuid.UUID | None
    visitor_name: str | None
    visitor_email: str | None
    subject: str
    message: str
    trigger_reason: str
    status: str
    assigned_user_id: uuid.UUID | None
    internal_notes: str | None
    context_snapshot: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime


# ---------- Analytics ----------
class RecentActivityItem(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    chatbot_id: uuid.UUID
    channel: str
    question: str
    answer_preview: str
    is_fallback: bool
    match_type: str | None
    match_score: float | None
    matched_faq_id: uuid.UUID | None
    matched_faq_question: str | None
    retrieval_ms: float | None
    total_ms: float | None
    created_at: datetime


class DailyVolumeItem(BaseModel):
    date: str
    supported: int
    fallback: int


class TopFAQItem(BaseModel):
    faq_id: uuid.UUID
    question: str
    category: str
    hits: int


class KnowledgeGapCluster(BaseModel):
    topic_key: str
    count: int
    sample_questions: list[str]
    suggested_question: str
    suggested_keywords: list[str]


class AnalyticsOverviewResponse(BaseModel):
    total_faqs: int
    active_faqs: int
    pending_review_count: int = 0
    categories_count: int
    total_sessions: int
    total_questions: int
    supported_answers: int
    fallback_answers: int
    clarification_answers: int = 0
    match_rate: float
    fallback_rate: float = 0.0
    avg_retrieval_ms: float | None
    p95_retrieval_ms: float | None = None
    avg_total_ms: float | None
    p95_total_ms: float | None = None
    feedback_positive: int = 0
    feedback_negative: int = 0
    satisfaction_rate: float | None = None
    open_handoffs: int = 0
    top_faqs: list[TopFAQItem] = Field(default_factory=list)
    knowledge_gaps: list[KnowledgeGapCluster] = Field(default_factory=list)
    recent_activity: list[RecentActivityItem]
    daily_volume: list[DailyVolumeItem]


# ---------- Developer Platform ----------
class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["chat:write", "faqs:read"])
    rate_limit_per_min: int = Field(default=120, ge=10, le=3000)
    expires_in_days: int | None = Field(default=None, ge=1, le=730)


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    key_prefix: str
    scopes: list[str]
    rate_limit_per_min: int
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeyResponse):
    plaintext_key: str


class WebhookCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    url: str = Field(..., min_length=8, max_length=1000)
    events: list[str] = Field(default_factory=lambda: ["handoff.created", "chat.fallback"])
    max_retries: int = Field(default=3, ge=0, le=5)


class WebhookUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    url: str | None = Field(default=None, min_length=8, max_length=1000)
    events: list[str] | None = None
    is_active: bool | None = None
    max_retries: int | None = Field(default=None, ge=0, le=5)


class WebhookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    url: str
    events: list[str]
    is_active: bool
    max_retries: int
    created_at: datetime
    updated_at: datetime


class WebhookCreatedResponse(WebhookResponse):
    signing_secret: str


class WebhookDeliveryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    webhook_id: uuid.UUID
    event_type: str
    status: str
    attempts: int
    http_status: int | None
    response_excerpt: str | None
    last_error: str | None
    next_retry_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
