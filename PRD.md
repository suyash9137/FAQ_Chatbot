# Product Requirements Document (PRD) — CiteFAQ v2 (Multi-Tenant SaaS Platform)

## 1. Overview
**CiteFAQ** is a multi-tenant, strictly evidence-grounded FAQ and customer-support SaaS platform. Organizations create accounts, invite role-scoped members, configure multiple chatbots, curate and review knowledge sources (FAQs, CSV imports, documents, controlled website crawls), measure real retrieval & support analytics, escalate unresolved queries to human support queues, and embed isolated Shadow DOM widgets or integrate via scoped API keys and signed webhooks.

## 2. Non-Negotiable Product Guarantees
1. Answers derive exclusively from **administrator-approved, published** knowledge sources.
2. Never fabricate facts, policies, prices, links, or answers.
3. Semantic or lexical similarity alone never authorizes a response—thresholds, relevance margins, contradiction checks, and verification gates must all pass.
4. Every supported response carries traceable source references (`id`, `type`, `title/question`, `version`, `score`).
5. Insufficient, contradictory, outdated, or ambiguous evidence triggers a configurable **clarification** or **fixed fallback** response.
6. Fast deterministic retrieval runs first; advanced local TF-IDF/char n-gram + PostgreSQL FTS retrieval runs only when Tier 1 cannot resolve confidently.
7. Zero mandatory LLM or paid external inference calls. Optional provider-agnostic synthesis hook defaults to `none` and cannot bypass final grounding verification.
8. Strict organization-level tenant isolation enforced at both service and database layers.
9. No leaked secrets, private API keys, or cross-tenant data.
10. Every metric in analytics is computed directly from PostgreSQL records; unconfigured external channels (SMTP email, paid billing, LLM synthesis) are clearly marked as unconfigured rather than mocked.

## 3. Product Modules

| Module | Capabilities |
|--------|-------------|
| **A. Multi-Tenant SaaS** | Org registration, login/logout, HttpOnly cookie + Bearer session tokens, password reset/recovery flow, RBAC (`owner`, `admin`, `editor`, `viewer`), multiple chatbots per org, member management, org settings, retention policy, audit logs, subscription-ready plan entitlements & quotas. |
| **B. Knowledge Management** | FAQ CRUD & categorization, `draft` / `pending_review` / `published` / `archived` lifecycle, bulk CSV import/export (formula-safe), document ingestion (`.txt`, `.md`, `.csv`, `.json`, `.html`), SSRF-protected controlled URL crawl, duplicate & freshness tracking, prompt-injection risk flagging, version history & rollback, human review before publication, automatic PostgreSQL FTS re-indexing. |
| **C. Layered Retrieval Engine** | (1) Normalization & language detection -> (2) Exact question match -> (3) Keyword & PostgreSQL FTS lexical retrieval -> (4) Local TF-IDF + char n-gram semantic fallback -> (5) Reranking -> (6) Confidence & ambiguity checks -> (7) Contradiction detection -> (8) Source verification -> (9) Verbatim extraction (optional disabled-by-default LLM interface) -> (10) Final grounding check or clarification/fallback. |
| **D. Chatbot Builder & Widget** | Multiple bots per org, versioned config (`config_version`), public `widget_key`, allowed-domain enforcement, colors, logo URL, position, typography, light/dark/auto theme, welcome & fallback/clarification copy, suggested questions, multilingual UI (`en`/`es`/`fr`/`de`/`pt`), session expiry, thumbs up/down feedback, contact-support escalation form, Shadow DOM IIFE widget, HTML/React/WordPress/SDK install guides. |
| **E. Analytics & Intelligence** | Configurable date ranges (`7d`/`30d`/`90d`/`all`), per-bot & org-level metrics: conversations, messages, answered vs. unanswered, resolution & fallback rates, avg/p95 retrieval & total latency, top FAQs, unanswered-question clusters, knowledge-gap FAQ suggestions (one-click Draft creation), CSAT feedback breakdown. |
| **F. Human Support & Escalation** | Configurable escalation triggers (fallback count, negative feedback, always-available form), PostgreSQL `support_handoffs` queue, status workflow (`open`/`in_progress`/`resolved`/`closed`), member assignment, internal notes, JSON context export, explicit pending-human indicator. |
| **G. Developer Platform** | Versioned `/api/v1` REST API, org-scoped hashed API keys with scopes/expiry/revocation, per-key rate limiting, signed webhooks (`HMAC-SHA256`, SSRF-safe URLs, delivery log & retry handling), API usage analytics, cURL/JS/Python SDK snippets. |
| **H. Product Administration** | Organization profile, retention settings, member roles, plan/entitlement quota dashboard, audit event log, live health/service monitoring. |

## 4. Roles & Permissions Matrix

| Action | Owner | Admin | Editor | Viewer |
|--------|-------|-------|--------|--------|
| View analytics, FAQs, bots, handoffs, audit logs | Yes | Yes | Yes | Yes (no API keys/secrets) |
| Create/edit drafts, submit imports | Yes | Yes | Yes | No |
| Publish/approve/archive/delete knowledge & manage handoffs | Yes | Yes | Yes | No |
| Create/edit chatbots & widget config | Yes | Yes | No | No |
| Manage API keys, webhooks, org settings, retention | Yes | Yes | No | No |
| Manage members & roles | Yes | Yes (non-owner) | No | No |
| Transfer ownership / delete org | Yes | No | No | No |

## 5. External Credentials Notice
The base platform runs 100% locally with zero paid API keys. Optional integrations requiring external credentials (documented, not fabricated):
- **SMTP Email** (`SMTP_HOST`, etc.) for delivering password-reset links and escalation email notifications.
- **Optional LLM Synthesis** (`LLM_PROVIDER`, `LLM_API_KEY`) — disabled by default (`none`); deterministic extraction is active.
- **Paid Billing Provider** (e.g., Stripe) — subscription-ready entitlements/quotas exist in DB without fake billing calls.
