/**
 * Central backend URL and availability-retry configuration for CiteFAQ.
 * Set VITE_API_BASE_URL to your deployed Render backend URL (e.g. https://citefaq-api.onrender.com).
 */
const rawBackendUrl = (import.meta.env.VITE_API_BASE_URL || "").trim();

if (!rawBackendUrl && import.meta.env.PROD) {
  console.error(
    "CiteFAQ configuration error: VITE_API_BASE_URL is not set for this production build."
  );
}

export const BACKEND_URL = (
  rawBackendUrl || (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/+$/, "");

export const HEALTH_ENDPOINT = "/health";
export const REQUEST_TIMEOUT_MS = 15_000;
export const MAX_GET_RETRIES = 2;
export const RETRY_BASE_DELAY_MS = 800;
