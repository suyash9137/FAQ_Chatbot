# CiteFAQ v2 — Multi-Tenant FAQ & Customer-Support SaaS Platform

CiteFAQ is a production-oriented, multi-tenant SaaS platform that answers website and API questions **strictly from administrator-approved, published knowledge sources** backed by **PostgreSQL 16**.

## Core Guarantees
- **Zero fabricated answers**: every supported response comes verbatim from a published FAQ or human-approved knowledge chunk with traceable citations (`source_type`, `id`, `title`, `version`, `score`).
- **Two-tier retrieval + verification**: deterministic exact & keyword/PostgreSQL FTS first, local TF-IDF + char n-gram fallback second, contradiction detection, freshness enforcement, and an independent DB verification gate.
- **No mandatory LLMs or paid APIs**: `LLM_PROVIDER=none` by default (provider-agnostic synthesis boundary preserved in `backend/app/services/synthesis_service.py`).
- **Strict tenant isolation**: every resource is scoped by `organization_id` and `chatbot_id`; cross-tenant lookups return `404`.
- **Safe ingestion**: CSV imports, document uploads (`.txt`, `.md`, `.csv`, `.json`, `.html`, max 2 MB), and SSRF-protected website crawls always enter `pending_review` with prompt-injection risk flagging before becoming answerable.

## Project Structure
```
.
├── PRD.md, TRD.md, API_SPEC.md, DESIGN_SYSTEM.md, IMPLEMENTATION_PLAN.md, AGENTS.md
├── docker-compose.yml        # Local PostgreSQL 16 container
├── .env.example              # Environment template (no real secrets)
├── backend/                  # FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL + pytest
├── frontend/                 # React 19 + TypeScript + Vite + Tailwind CSS SaaS Console
└── widget/                   # Zero-dependency Shadow DOM IIFE widget + standalone demo
```

## Quick Start

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
Replace `ADMIN_API_KEY`, `SESSION_SECRET`, and `WEBHOOK_ENCRYPTION_KEY` before production deployment. Set `ENABLE_LEGACY_ADMIN_KEY=false` and `ENABLE_DEV_RESET_PREVIEW=false` in strict production environments.

### 2. Start PostgreSQL 16
```powershell
docker compose up -d postgres
```
*(Or start `citefaq-postgres` inside WSL Ubuntu if Docker Desktop Windows engine is not running.)*

### 3. Build Embeddable Widget
```powershell
cd widget
npm install
npm run build
```
Outputs `widget/dist/citefaq-widget.js` (`25.99 kB` / `8.31 kB` gzipped), served automatically by FastAPI at `/widget/citefaq-widget.js`.

### 4. Migrate, Seed & Start Backend
```powershell
cd backend
.\.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000
```
OpenAPI docs: `http://localhost:8000/docs`

### 5. Start SaaS Console Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (or `http://localhost:5175` if `5173` is busy). Register a new isolated workspace, or unlock the seeded default workspace via the dev Admin Key option (`ADMIN_API_KEY` from `.env`).

### 6. Standalone Host-Site Widget Demo
```powershell
python -m http.server 5500 --directory widget/demo
```
Open `http://localhost:5500`. Uses `data-widget-key="cfq_pub_default_workspace"` inside an isolated Shadow DOM unaffected by aggressive host CSS.

## Running Tests
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
Tests run against real PostgreSQL 16 (no SQLite anywhere) and cover migrations (`0001 <-> 0002`), auth/sessions/password reset, cross-tenant isolation, RBAC, CSV/document/URL ingestion & SSRF guards, prompt-injection flagging, version rollback, exact/keyword/semantic retrieval, contradiction detection, domain allowlisting, feedback, handoffs, API key scoping/revocation, HMAC webhook signatures, analytics, concurrency, and retention purge.

## External Integrations Requiring Credentials (Optional)
- **SMTP Email** (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`) for password reset emails and escalation notifications. Without SMTP, password reset records hashed tokens locally (`delivery_mode: "unconfigured"`) and support tickets stay inside the workspace queue.
- **LLM Synthesis** (`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`) — disabled by default (`none`).
- **Billing Provider** — plan entitlements & quotas are enforced locally in PostgreSQL without any paid billing integration.

## Render Production Deployment (Blueprint)

[`render.yaml`](render.yaml) configures PostgreSQL + FastAPI API/Widget + React Console from a fresh GitHub clone (no Dockerfile required):
- **Database (`citefaq-db`):** Render PostgreSQL (`postgres://` / `postgresql://` URLs are normalized automatically to `postgresql+psycopg://` with `%` escaping for Alembic). *Note: Render free PostgreSQL expires after 30 days — upgrade to a paid plan for permanent data.*
- **Backend (`citefaq-api`, Python 3.12.8, `rootDir: .`):**
  - Build: `cd widget && npm ci && npm run build && cd ../backend && pip install --no-cache-dir -r requirements.txt`
  - Start: `cd backend && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Health check: `/health` (DB-free liveness probe returning `{"status":"ok","timestamp":"..."}`; readiness probe remains `/api/v1/health`)
- **Frontend (`citefaq-web`, Static Site, Node 20, `rootDir: frontend`):**
  - Build: `npm ci && npm run build` (publish dir: `dist`, SPA rewrite `/* -> /index.html`)

### Required Render Environment Variables
- **`citefaq-api`:** `DATABASE_URL` (wired via Blueprint), `SESSION_SECRET` / `WEBHOOK_ENCRYPTION_KEY` (auto-generated), `ENVIRONMENT=production`, `ENABLE_LEGACY_ADMIN_KEY=false`, `ENABLE_DEV_RESET_PREVIEW=false`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none` (for cross-subdomain HTTPS), and **`CORS_ORIGINS`** (`https://<frontend>.onrender.com`, explicit origins only — wildcards rejected in production).
- **`citefaq-web`:** **`VITE_API_BASE_URL`** (`https://<backend>.onrender.com`, no trailing slash). Rebuild static site after changing it.

## Render Keep-Alive & Availability Monitoring
See [`MONITORING.md`](MONITORING.md) for GitHub Actions setup (`.github/workflows/render-keepalive.yml`), variables (`RENDER_BACKEND_URL`), lightweight `GET /health` liveness probe, central frontend config (`frontend/src/config/backend.ts`), and manual test steps. External pings reduce inactivity spin-down on Render free tier but do **not** guarantee always-on availability; permanent availability requires a paid instance.
