# Implementation Plan — CiteFAQ v2 Upgrade

## Phases (Completed)
1. **Audit & Architecture** — Audited base repo, updated all 6 root docs, designed Alembic `0002_saas_platform`.
2. **Multi-Tenant SaaS Foundation** — Organizations, users, memberships, RBAC (`owner`/`admin`/`editor`/`viewer`), scrypt auth, HttpOnly + Bearer sessions, password reset, entitlements/quotas, audit logs, tenant-isolated query guards, legacy `X-Admin-Key` compatibility toggle.
3. **Knowledge Platform** — FAQ lifecycle (`draft`/`pending_review`/`published`/`archived`), revisions & restore, CSV import/export (formula-safe), document upload (`.txt`/`.md`/`.csv`/`.json`/`.html`), SSRF-safe controlled URL crawl, prompt-injection detection, freshness tracking, PostgreSQL `TSVECTOR` GIN re-indexing.
4. **Layered Retrieval & Grounding Engine** — Normalization & language detection (`en`/`es`/`fr`/`de`/`pt`), Tier 1 exact & keyword + Postgres FTS, Tier 2 local TF-IDF + char n-gram cosine similarity, reranking, ambiguity guard, contradiction detection, source verification & grounding gate, optional disabled-by-default LLM synthesis interface.
5. **Multi-Bot Builder & Upgraded Widget** — Multiple bots, versioned config, `widget_key` + `allowed_domains`, colors/logo/font/theme/position, suggested questions, multilingual UI, session expiry, feedback buttons, escalation form, HTML/React/WordPress/SDK snippets.
6. **Analytics, Knowledge Gaps & Human Escalation** — Date-range & per-bot analytics, avg/p95 latency, top FAQs, unanswered clusters, suggested FAQ promotion, CSAT feedback, `support_handoffs` queue, assignment, internal notes, JSON context export.
7. **Developer Platform** — Hashed org-scoped API keys, scopes, rate limits, API usage analytics, HMAC-SHA256 signed webhooks with encrypted secrets, delivery history, retry handling.
8. **Console UI Upgrade & Full Verification** — Multi-page SaaS console matching `DESIGN_SYSTEM.md`, Alembic upgrade/downgrade test, 24-test pytest suite against real PostgreSQL 16, widget build, frontend build, live browser QA.

## Acceptance Test Matrix
- [x] Alembic `0001 -> 0002 -> 0001 -> 0002` clean PostgreSQL migration
- [x] Existing base test suite passes (with legacy dev key compat)
- [x] Registration, login, logout, HttpOnly cookie + Bearer session, password reset revokes sessions
- [x] Cross-tenant isolation: Org B rejected (`404`) on Org A bots, FAQs, sources, handoffs, webhooks, API keys, analytics, audit logs
- [x] RBAC: `viewer` read-only, `editor` manages knowledge/handoffs only, `admin` manages bots/keys/webhooks/members, `owner` protected
- [x] CSV import lands in `pending_review`, dedupes duplicates, export neutralizes formulas
- [x] Document upload validates type/size, flags prompt-injection patterns, blocks retrieval until approved
- [x] URL ingestion blocks SSRF targets (`127.0.0.1`, `169.254.169.254`, private IPs, `file://`)
- [x] Knowledge revision history & rollback work cleanly
- [x] Exact, keyword/FTS, and local semantic TF-IDF matching return verbatim verified answers
- [x] Contradictory published FAQs trigger clarification instead of guessing
- [x] Hallucination/tampering/expired FAQ checks force fallback
- [x] Widget `widget_key` + `allowed_domains` enforcement + feedback + escalation form
- [x] API key scoping, expiry, revocation, rate limit, usage tracking
- [x] Webhook HMAC-SHA256 signature verification, SSRF guard, delivery retry
- [x] Analytics & knowledge-gap counts match live PostgreSQL rows
- [x] Retention purge & audit log recording
- [x] Concurrent request latency & throughput verified
- [x] Widget & frontend production builds pass with zero TS errors
- [x] Live browser QA on v2 SaaS Console + upgraded Shadow DOM widget
