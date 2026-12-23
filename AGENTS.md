# AGENTS.md — Permanent Engineering Rules (CiteFAQ v2)

## 1. Grounding & Reliability Invariants
- Never fabricate facts, policies, prices, links, or answers.
- Answers may only come from **published, admin-approved** knowledge sources (`faqs.status = 'published'` or `knowledge_chunks.status = 'published'`). Imported/crawled content ALWAYS enters as `pending_review`.
- Semantic/lexical similarity alone never authorizes an answer; confidence thresholds, ambiguity margin, contradiction check, freshness check, and `verification_service` DB check must all pass.
- Optional LLM synthesis (`synthesis_service.py`) defaults to `none` and may never bypass final grounding verification.

## 2. Multi-Tenancy & Security
- **PostgreSQL only.** Never introduce SQLite anywhere.
- Every tenant-owned query and mutation MUST filter explicitly by `organization_id` derived from verified auth context (never trusted blindly from request body). Cross-tenant resource lookups return `404`.
- Password hashes use `hashlib.scrypt` with random salt; session tokens, reset tokens, and API keys are stored strictly as SHA-256 hashes; webhook secrets are encrypted at rest.
- Constant-time comparisons (`hmac.compare_digest`) for all secrets/signatures.
- Treat all uploaded documents, CSV cells, and crawled web pages as untrusted data. Enforce strict SSRF guards on URL crawling and webhook delivery; neutralize CSV formula injection on export.
- Never use `dangerouslySetInnerHTML` in React or `innerHTML` for dynamic text in the widget. Render via JSX text nodes or `textContent`.
- Never log passwords, raw API keys, session tokens, reset tokens, webhook secrets, or `X-Admin-Key`.

## 3. Architecture & UI Discipline
- Keep `backend/`, `frontend/`, and `widget/` cleanly separated with no cross-package runtime imports.
- Keep retrieval in `services/retrieval_service.py`, verification in `services/verification_service.py`, synthesis boundary in `services/synthesis_service.py`, and safe ingestion in `services/ingestion_service.py`.
- Keep DB mutations inside service modules; routers handle HTTP parsing, auth/RBAC dependencies, and serialization.
- Follow `DESIGN_SYSTEM.md` (warm alabaster canvas, hairline borders, spruce-teal accent, tabular numerals, no noisy gradients/glassmorphism).
- Handle loading, empty, error, and success states honestly on every view. Never display fake metrics or claim unconfigured external emails/billing actions succeeded.

## 4. Verification
- Keep `PRD.md`, `TRD.md`, `API_SPEC.md`, `DESIGN_SYSTEM.md`, `IMPLEMENTATION_PLAN.md`, and `README.md` synchronized with actual code.
- Before claiming completion, verify migrations, full pytest suite against real PostgreSQL, widget build, frontend build, and live browser QA. Report only executed tests and exact limitations.
