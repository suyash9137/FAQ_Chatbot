# Technical Requirements Document (TRD) — CiteFAQ v2

## 1. System Architecture
Modular monorepo with strict package boundaries:
- `backend/`: Python 3.14 + FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16.
- `frontend/`: React 19 + TypeScript + Vite + Tailwind CSS v4 (Multi-tenant SaaS Console).
- `widget/`: Zero-runtime-dependency TypeScript compiled to single IIFE bundle (`widget/dist/citefaq-widget.js`) using open Shadow DOM isolation.

```
[Website + <script data-widget-key="cfq_pub_...">] ─┐
[External API Client (X-API-Key: cfq_live_...)]    ──┼─> [FastAPI /api/v1]
[SaaS Console (HttpOnly Cookie / Bearer Session)]  ──┘     ├── Auth / RBAC / Tenant Guard
                                                           ├── Knowledge & Safe Ingestion
                                                           ├── Layered Retrieval + Verification
                                                           ├── Analytics & Escalation Queue
                                                           ├── Webhooks & API Key Metering
                                                           └── PostgreSQL 16 (TSVECTOR GIN)
```

## 2. Authentication, Sessions & Multi-Tenancy
- **Password hashing**: Python stdlib `hashlib.scrypt` (`n=16384, r=8, p=1`, 16-byte salt, constant-time `hmac.compare_digest`). Zero fragile C-extension deps.
- **Sessions**: Opaque 32-byte URL-safe random token (`secrets.token_urlsafe(32)`), stored exclusively as SHA-256 hash in `auth_sessions`. Supported via HttpOnly `SameSite=Lax` cookie (`cfq_session`, `Secure` in production) and `Authorization: Bearer <token>`.
- **Password reset**: SHA-256 hashed single-use `password_reset_tokens` with 30-min expiry. When SMTP is unconfigured, returns honest `delivery_mode: "unconfigured"` (in `development`/`test` only, optional `debug_reset_token` returned when `ENABLE_DEV_RESET_PREVIEW=true`).
- **Tenant Isolation**: Every domain row carries `organization_id` (and `chatbot_id` for bot-scoped entities). Every service query filters explicitly by `organization_id` resolved from the verified `AuthContext`. Cross-tenant IDs return `404` (preventing ID enumeration).
- **Backward Compatibility**: When `ENABLE_LEGACY_ADMIN_KEY=true` (local dev/test), `X-Admin-Key` resolves to the seeded default workspace (`default-workspace`) as `owner` so legacy base tests keep working. Public chat without `widget_key` resolves the default active bot only when `is_default = true`.

## 3. PostgreSQL Schema (Migration `0002_saas_platform`)
Upgrades cleanly from `0001_initial_schema` with automatic backfill to a seeded default org & chatbot.

Core tables:
- **Identity & Tenancy**: `organizations`, `users`, `memberships`, `auth_sessions`, `password_reset_tokens`, `audit_logs`
- **Chatbots**: `chatbots` (holds `widget_key`, `config_version`, `allowed_domains`, styling, multilingual config, escalation policy, `session_ttl_hours`)
- **Knowledge**: `faqs` (tenant/bot-scoped, `status`, `language`, `version`, `last_reviewed_at`, `expires_at`, `search_vector` GIN), `knowledge_sources` (`csv`/`document`/`website`, `content_hash`, `injection_risk`, `injection_flags`, `status`), `knowledge_chunks` (human-reviewed searchable excerpts, `search_vector` GIN), `knowledge_revisions` (immutable version snapshots)
- **Conversations & Support**: `chat_sessions`, `chat_messages` (provenance `citations` JSONB, `match_tier`, `confidence`, `contradiction_detected`, `query_tokens`), `message_feedback`, `support_handoffs`
- **Developer Platform**: `api_keys` (SHA-256 hashed, prefix, scopes, expiry, revocation), `webhooks` (HMAC-SHA256 signing, encrypted secret at rest via derived key), `webhook_deliveries` (status, attempts, response excerpt, retry), `api_usage_events`
- **Legacy compatibility**: `bot_config` retained and kept synchronized with the default chatbot.

## 4. Layered Retrieval Pipeline (`services/retrieval_service.py`)
1. **Normalize & Language Detect**: NFKC, lowercase, apostrophe/punctuation folding, deterministic stopword sets & script/function-word language detection (`en`, `es`, `fr`, `de`, `pt`).
2. **Tier 1a — Exact Match**: `normalized_question == norm_q` on published FAQs matching bot/language (fallback to cross-language only if explicitly supported; exact unique match -> `score=1.0`, `match_tier="exact"`).
3. **Tier 1b — Keyword & Lexical Match**: Conservative content-token overlap + admin keyword phrase bonus + PostgreSQL `ts_rank_cd` FTS candidates (`plainto_tsquery` over `search_vector`).
4. **Tier 2 — Local Semantic-Like Fallback** (only if Tier 1 does not confidently resolve): Pure-Python deterministic TF-IDF cosine similarity combined with character 3–5 n-gram Jaccard/cosine similarity over published FAQs AND published `knowledge_chunks`. *Zero external API calls.* Requires strict combined threshold (`>= 0.56` + lexical anchor overlap >= 1 meaningful token so pure fuzzy noise never authorizes an answer!).
5. **Reranking & Ambiguity Guard**: Sorts top candidates; rejects as `ambiguous` (`clarification` or `fallback`) when runner-up is within `0.10` margin with different source.
6. **Contradiction Detection**: When two strong published candidates share high question similarity (`>= 0.72`) yet diverge strongly in answer content (`token Jaccard < 0.35`), refuses to guess and emits `match_tier="clarification"`, `contradiction_detected=true`, listing the conflicting topic titles without fabricating a merged answer.
7. **Freshness Check**: Excludes expired FAQs (`expires_at < now()`) from authorizing answers.
8. **Source Verification & Final Grounding Gate (`services/verification_service.py`)**: Re-fetches source record from PostgreSQL confirming `organization_id`, `chatbot_id`, and `status == 'published'`, verifies extracted answer matches stored text verbatim, attaches immutable citation (`id`, `type`, `title`, `version`, `score`).
9. **Optional LLM Synthesis Interface (`services/synthesis_service.py`)**: Provider-agnostic interface defaulting to `LLM_PROVIDER=none` (passthrough verbatim extraction). Any future provider receives evidence-only prompt and MUST pass grounding verification.

## 5. Safe Knowledge Ingestion (`services/ingestion_service.py`)
- **CSV Import/Export**: Validates headers/lengths, deduplicates normalized questions, creates entries strictly as `pending_review` (never auto-published!). CSV export neutralizes spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`).
- **Document Upload**: Accepts `.txt`, `.md`, `.csv`, `.json`, `.html` up to `2 MB`. Validates extension + MIME/UTF-8 decoding + null-byte rejection. Chunks cleanly on headings/paragraphs -> `pending_review` chunks requiring human approval before retrieval.
- **Controlled Website URL Ingestion**:
  - Strict SSRF guard: resolves DNS, rejects loopback, RFC1918 private, link-local (`169.254.0.0/16`), multicast, reserved, non-HTTP(S) schemes, and embedded credentials. Re-validates redirects manually!
  - Enforces timeout (`8s`), max body (`1 MB`), same-origin limit, max pages (`1–5`).
  - Extracts text via stdlib `html.parser` stripping `<script>`, `<style>`, `<noscript>`, `<iframe>`.
  - Creates `knowledge_sources` + `knowledge_chunks` strictly in `pending_review`.
- **Prompt-Injection Detection**: Flags suspicious instruction-override patterns (`ignore previous instructions`, `system prompt`, `act as`, `<script>`, `data:`, etc.) with `injection_risk = true` + matched `injection_flags`, highlighted in the review queue. Imported content is always treated as untrusted data.

## 6. Security Controls
- Scrypt password hashing, SHA-256 hashed session tokens, reset tokens, and API keys.
- Constant-time secret comparisons (`hmac.compare_digest`).
- Per-IP and per-API-key sliding-window rate limits (`429` + `Retry-After`).
- Widget public `widget_key` + optional `allowed_domains` Origin/Referer validation.
- Webhook payloads signed with `X-CiteFAQ-Signature: t=<unix>,v1=<hmac_sha256>` using encrypted-at-rest secret + SSRF-safe delivery + retry tracking (`max_retries`).
- Comprehensive audit logging (`audit_logs`) with sensitive key redaction.
- Data retention endpoint allowing org admins to purge expired sessions/messages safely.
- Strict React JSX escaping and Shadow DOM `textContent`-only rendering (no `dangerouslySetInnerHTML` or dynamic `innerHTML`).
