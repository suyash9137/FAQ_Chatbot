# API Specification — CiteFAQ v2 (`/api/v1`)

All non-2xx errors return:
```json
{
  "error": { "code": "error_code", "message": "Human message", "details": null },
  "request_id": "uuid"
}
```

## Authentication Modes
1. **Session Auth (Console)**: HttpOnly cookie `cfq_session` or `Authorization: Bearer <session_token>`. Tenant resolved from active membership.
2. **API Key Auth (Programmatic)**: `X-API-Key: cfq_live_...` or `Authorization: Bearer cfq_live_...`. Enforces org scope, key expiry, revocation, scopes, and per-key rate limit.
3. **Public Widget Auth**: `widget_key` (`cfq_pub_...`) on public widget/chat routes, checked against chatbot's `allowed_domains` when configured.
4. **Legacy Dev Key** (`ENABLE_LEGACY_ADMIN_KEY=true` only): `X-Admin-Key` maps to default workspace as `owner`.

## Public & Widget Endpoints
- `GET /health` — Ultra-lightweight liveness probe (`{"status": "ok", "timestamp": "..."}`); no DB query, no AI init, no rate limiting, no config exposed.
- `GET /api/v1/health` — DB connectivity & service uptime check.
- `GET /api/v1/widget/config?widget_key=...` — Versioned public bot config, theme, branding, suggested questions, language labels, escalation settings.
- `POST /api/v1/chat/messages` — `{ message, widget_key?, session_id?, channel?, language? }` -> returns grounded verbatim answer (or clarification/fallback), `citations[]`, `match_tier`, `confidence`, `contradiction_detected`, `escalation_suggested`, `metrics { retrieval_ms, total_ms }`.
- `GET /api/v1/chat/sessions/{session_id}?widget_key=...` — Session history (checks expiry & bot/tenant match).
- `POST /api/v1/chat/messages/{message_id}/feedback` — `{ widget_key?, session_id, rating: "positive"|"negative", comment? }`.
- `POST /api/v1/chat/handoffs` — Public contact-support escalation form `{ widget_key?, session_id?, visitor_name?, visitor_email?, subject, message, trigger_reason? }`.

## Auth & Account Endpoints
- `GET /api/v1/auth/demo` — Returns demo credentials when `ENABLE_DEMO_LOGIN=true` (`{"enabled": false}` otherwise; `Cache-Control: no-store`).
- `POST /api/v1/auth/register` — Creates organization + owner user + default chatbot + session cookie/token.
- `POST /api/v1/auth/login` — Verifies scrypt password, sets HttpOnly cookie & returns token + user/org/role.
- `POST /api/v1/auth/logout` — Revokes active session & clears cookie.
- `GET /api/v1/auth/me` — Current user, active org, role, entitlements, usage summary.
- `POST /api/v1/auth/password-reset/request` — Creates hashed single-use reset token (never leaks user existence).
- `POST /api/v1/auth/password-reset/confirm` — Verifies token, resets password, revokes all active sessions.

## Organization & Admin Endpoints
- `GET /api/v1/org` / `PATCH /api/v1/org` — View/update org name, retention policy.
- `POST /api/v1/org/retention/purge` — Purges expired sessions/messages older than retention policy (`owner`/`admin`).
- `GET /api/v1/org/members` / `POST /api/v1/org/members` / `PATCH /api/v1/org/members/{membership_id}` / `DELETE /api/v1/org/members/{membership_id}` — Member invitations/creation & RBAC role updates.
- `GET /api/v1/org/usage` — Plan entitlements vs. live resource counts (bots, FAQs, members, monthly messages).
- `GET /api/v1/audit-logs` — Paginated org-scoped audit event trail.

## Chatbots & Widget Builder
- `GET /api/v1/chatbots` / `POST /api/v1/chatbots`
- `GET /api/v1/chatbots/{bot_id}` / `PATCH /api/v1/chatbots/{bot_id}` / `DELETE /api/v1/chatbots/{bot_id}`
- `POST /api/v1/chatbots/{bot_id}/rotate-widget-key` — Rotates public `cfq_pub_...` key.
- `GET /api/v1/widget/config` & `PUT /api/v1/widget/config` — Legacy default-bot aliases kept compatible.

## Knowledge Management (FAQs, CSV, Documents, URLs, Versioning)
- `GET /api/v1/faqs` — Search/filter by `chatbot_id`, `search`, `category`, `status`, `is_active`, `language`.
- `POST /api/v1/faqs` / `GET /api/v1/faqs/{faq_id}` / `PATCH /api/v1/faqs/{faq_id}` / `DELETE /api/v1/faqs/{faq_id}`
- `POST /api/v1/faqs/{faq_id}/publish` / `archive` / `restore` — Explicit lifecycle transitions.
- `GET /api/v1/faqs/{faq_id}/revisions` — Full immutable version history.
- `POST /api/v1/faqs/{faq_id}/revisions/{version}/restore` — Restores historical version as new revision.
- `POST /api/v1/knowledge/csv/import` — Bulk CSV upload -> `pending_review` FAQs with duplicate report.
- `GET /api/v1/knowledge/csv/export?chatbot_id=...` — Formula-safe CSV export.
- `GET /api/v1/knowledge/sources` — List ingested documents/websites/CSV sources with `injection_risk` flags.
- `GET /api/v1/knowledge/sources/{source_id}/chunks` — Preview chunks before approval.
- `POST /api/v1/knowledge/documents/upload` — Multipart upload (`.txt`, `.md`, `.csv`, `.json`, `.html`, max 2 MB) -> `pending_review`.
- `POST /api/v1/knowledge/urls/ingest` — Controlled SSRF-safe crawl (`url`, `max_pages` 1–5, `chatbot_id`) -> `pending_review`.
- `POST /api/v1/knowledge/sources/{source_id}/approve` / `reject` / `archive` — Human review gate enabling/disabling retrieval.
- `POST /api/v1/knowledge/reindex` — Rebuilds PostgreSQL `tsvector` FTS indexes for org/bot.

## Analytics & Support Handoffs
- `GET /api/v1/analytics/overview?chatbot_id=...&range=7d|30d|90d|all` — Full org or per-bot analytics (includes latency avg/p95, top FAQs, unanswered clusters, knowledge gaps, CSAT feedback).
- `GET /api/v1/analytics/knowledge-gaps?chatbot_id=...` — Unanswered question clusters + suggested draft FAQ payloads.
- `GET /api/v1/handoffs?status=...&chatbot_id=...` — Support escalation queue.
- `PATCH /api/v1/handoffs/{handoff_id}` — Update status, assignee, internal notes.
- `GET /api/v1/handoffs/{handoff_id}/export` — Export conversation context JSON.

## Developer Platform (API Keys & Webhooks)
- `GET /api/v1/api-keys` / `POST /api/v1/api-keys` / `POST /api/v1/api-keys/{key_id}/revoke`
- `GET /api/v1/api-usage?range=7d|30d` — Per-key & endpoint usage stats.
- `GET /api/v1/webhooks` / `POST /api/v1/webhooks` / `PATCH /api/v1/webhooks/{webhook_id}` / `DELETE /api/v1/webhooks/{webhook_id}`
- `GET /api/v1/webhooks/{webhook_id}/deliveries` — Delivery history & status.
- `POST /api/v1/webhooks/deliveries/{delivery_id}/retry` — Manual retry with HMAC signature.

## Static Widget Asset
- `GET /widget/citefaq-widget.js` — Serves standalone Shadow DOM IIFE widget.
