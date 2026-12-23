# Render Backend Availability & Keep-Alive Guide (CiteFAQ v2)

> **Important limitation:** GitHub Actions pings reduce inactivity-related spin-down and detect downtime, **not** guarantee always-on availability. GitHub Actions cron timing is best-effort, and this setup does not bypass Render's free-tier policies. **Permanent availability requires a paid Render instance.**

## Components
- **Liveness endpoint:** `GET /health` (`backend/app/routers/health.py`) — returns `200 OK` with `{"status": "ok", "timestamp": "..."}`. Bypasses rate limiting, touches no PostgreSQL connection, initializes no optional AI provider, and exposes no secrets or internal configuration. *(Readiness with DB check remains at `GET /api/v1/health`.)*
- **External scheduler:** [`.github/workflows/render-keepalive.yml`](.github/workflows/render-keepalive.yml) — runs every 12 minutes (`*/12 * * * *`), supports manual `workflow_dispatch`, uses `concurrency` (`cancel-in-progress: false`), `permissions: {}`, timeout, bounded exponential-backoff retries, timestamp/status/latency logs, and Job Summary reporting.
- **Central frontend config & retry:** [`frontend/src/config/backend.ts`](frontend/src/config/backend.ts) & [`frontend/src/lib/api.ts`](frontend/src/lib/api.ts) — bounded retries (2 retries, exponential backoff, 15 s timeout) on idempotent `GET`/`HEAD`/`OPTIONS` requests only; friendly waking-up/unavailable banner with manual **Retry** button on both login and console views (`App.tsx`).

## GitHub Actions Setup
1. Push this repository to GitHub (the workflow lives at `.github/workflows/render-keepalive.yml`).
2. Open **Settings → Secrets and variables → Actions → Variables** and add:
   - `RENDER_BACKEND_URL` *(required)* — e.g. `https://citefaq-api.onrender.com` (no trailing slash, no credentials).
   - `KEEPALIVE_HEALTH_PATH` *(optional, default `/health`)*
   - `KEEPALIVE_TIMEOUT_SECONDS` *(optional, default `15`, range `1–60`)*
   - `KEEPALIVE_MAX_RETRIES` *(optional, default `3`, range `0–5`)*
   - `KEEPALIVE_RETRY_BASE_SECONDS` *(optional, default `5`, range `1–60`)*
3. To change the interval within 10–14 minutes, edit `cron: "*/12 * * * *"` in `.github/workflows/render-keepalive.yml` to `*/10`, `*/12`, or `*/14`.
4. Set `VITE_API_BASE_URL` in your frontend host to match `RENDER_BACKEND_URL`.

## Manual Test Procedure
1. **Local endpoint check:**
   ```powershell
   curl.exe -i http://127.0.0.1:8000/health
   ```
   Expect `HTTP/1.1 200 OK` and `{"status":"ok","timestamp":"..."}`.
2. **GitHub Actions manual run (success):**
   - Go to **Actions → Render Backend Keep-Alive → Run workflow** (leave inputs blank to test `RENDER_BACKEND_URL`, or override `backend_url`).
   - Verify logs show UTC timestamp, `status=200`, `response_ms=...`, and Job Summary shows **Healthy (`HTTP 200`)**.
3. **Failure-path test:**
   - Trigger **Run workflow** with `health_path: /does-not-exist`, `max_retries: 1`, `retry_base_seconds: 1`.
   - Confirm 2 attempts run with backoff, Job Summary reports **Unavailable** with status `404`, and scheduled monitoring remains active.
4. **Frontend resilience test:**
   - Stop the backend, load the Console URL, confirm finite retries stop cleanly (no infinite loop), the friendly unavailable banner + **Retry** button appear, then restart backend and click **Retry** to recover.
