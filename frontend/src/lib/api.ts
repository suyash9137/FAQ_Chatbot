import type {
  AnalyticsOverview,
  ApiKeyCreated,
  ApiKeyItem,
  ApiUsageSummary,
  AuditLog,
  AuthSessionInfo,
  Chatbot,
  ChatResponse,
  DemoLoginInfo,
  FAQ,
  FAQListResponse,
  FAQPayload,
  Handoff,
  HealthResponse,
  KnowledgeChunk,
  KnowledgeRevision,
  KnowledgeSource,
  Member,
  Organization,
  RoleType,
  UsageSummary,
  WebhookCreated,
  WebhookDelivery,
  WebhookItem,
} from "./types";

import {
  BACKEND_URL,
  HEALTH_ENDPOINT,
  MAX_GET_RETRIES,
  REQUEST_TIMEOUT_MS,
  RETRY_BASE_DELAY_MS,
} from "../config/backend";

const ADMIN_KEY_STORAGE = "citefaq_admin_api_key";
const SESSION_TOKEN_STORAGE = "citefaq_session_token";
const RETRYABLE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const RETRYABLE_STATUSES = new Set([502, 503, 504]);
const UNAVAILABLE_MESSAGE =
  "The CiteFAQ backend is waking up or temporarily unavailable. Please wait a moment and try again.";

export const API_BASE_URL = BACKEND_URL;

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getStoredAdminKey(): string {
  try {
    return sessionStorage.getItem(ADMIN_KEY_STORAGE) || "";
  } catch {
    return "";
  }
}

export function setStoredAdminKey(key: string): void {
  try {
    if (key) sessionStorage.setItem(ADMIN_KEY_STORAGE, key);
    else sessionStorage.removeItem(ADMIN_KEY_STORAGE);
  } catch {
    // ignore
  }
}

export function getStoredSessionToken(): string {
  try {
    return sessionStorage.getItem(SESSION_TOKEN_STORAGE) || "";
  } catch {
    return "";
  }
}

export function setStoredSessionToken(token: string): void {
  try {
    if (token) sessionStorage.setItem(SESSION_TOKEN_STORAGE, token);
    else sessionStorage.removeItem(SESSION_TOKEN_STORAGE);
  } catch {
    // ignore
  }
}

export function clearAuthStorage(): void {
  setStoredAdminKey("");
  setStoredSessionToken("");
}

function sleep(ms: number, signal?: AbortSignal | null): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  const callerSignal = init.signal;
  const controller = new AbortController();
  let timedOut = false;
  const timer = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onCallerAbort = () => controller.abort();
  if (callerSignal) {
    if (callerSignal.aborted) {
      window.clearTimeout(timer);
      throw new DOMException("Aborted", "AbortError");
    }
    callerSignal.addEventListener("abort", onCallerAbort, { once: true });
  }
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (err) {
    if (timedOut) {
      throw new ApiError(UNAVAILABLE_MESSAGE, 504, "backend_timeout");
    }
    throw err;
  } finally {
    window.clearTimeout(timer);
    callerSignal?.removeEventListener("abort", onCallerAbort);
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  auth = false,
  overrideAdminKey?: string
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const sessToken = getStoredSessionToken();
    const adminKey = overrideAdminKey ?? getStoredAdminKey();
    if (overrideAdminKey) {
      headers.set("X-Admin-Key", overrideAdminKey);
    } else if (sessToken) {
      headers.set("Authorization", `Bearer ${sessToken}`);
    } else if (adminKey) {
      headers.set("X-Admin-Key", adminKey);
    }
  }

  const maxAttempts = RETRYABLE_METHODS.has(method) ? 1 + MAX_GET_RETRIES : 1;
  let res: Response | null = null;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    try {
      res = await fetchWithTimeout(
        `${API_BASE_URL}${path}`,
        { ...options, method, headers, credentials: "include" },
        REQUEST_TIMEOUT_MS
      );
      if (!RETRYABLE_STATUSES.has(res.status) || attempt === maxAttempts) {
        break;
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        throw err;
      }
      if (attempt === maxAttempts) {
        if (err instanceof ApiError) throw err;
        throw new ApiError(UNAVAILABLE_MESSAGE, 0, "network_error");
      }
    }
    await sleep(RETRY_BASE_DELAY_MS * 2 ** (attempt - 1), options.signal);
  }

  if (!res) {
    throw new ApiError(UNAVAILABLE_MESSAGE, 0, "network_error");
  }

  if (res.status === 204) return undefined as T;
  const contentType = res.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const data = isJson ? await res.json() : null;

  if (!res.ok) {
    const msg =
      data?.error?.message ||
      data?.detail ||
      (RETRYABLE_STATUSES.has(res.status) ? UNAVAILABLE_MESSAGE : `Request failed (${res.status}).`);
    const code = data?.error?.code || "http_error";
    throw new ApiError(msg, res.status, code);
  }
  return data as T;
}

export const api = {
  liveness: () => request<{ status: string; timestamp: string }>(HEALTH_ENDPOINT),
  health: () => request<HealthResponse>("/api/v1/health"),

  // Auth
  getDemoLogin: () => request<DemoLoginInfo>("/api/v1/auth/demo"),
  register: (payload: { organization_name: string; full_name: string; email: string; password: string }) =>
    request<AuthSessionInfo>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload: { email: string; password: string }) =>
    request<AuthSessionInfo>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  logout: () => request<{ logged_out: boolean }>("/api/v1/auth/logout", { method: "POST" }, true),
  me: (overrideAdminKey?: string) =>
    request<AuthSessionInfo>("/api/v1/auth/me", {}, true, overrideAdminKey),
  requestPasswordReset: (email: string) =>
    request<{ accepted: boolean; message: string; delivery_mode: string; dev_reset_token?: string }>(
      "/api/v1/auth/password-reset/request",
      { method: "POST", body: JSON.stringify({ email }) }
    ),
  confirmPasswordReset: (token: string, new_password: string) =>
    request<{ password_reset: boolean }>("/api/v1/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),

  // Org & Admin
  updateOrg: (payload: { name?: string; data_retention_days?: number }) =>
    request<Organization>("/api/v1/org", { method: "PATCH", body: JSON.stringify(payload) }, true),
  purgeRetention: () =>
    request<{ deleted_sessions: number }>("/api/v1/org/retention/purge", { method: "POST" }, true),
  getUsage: () => request<UsageSummary>("/api/v1/org/usage", {}, true),
  listMembers: () => request<Member[]>("/api/v1/org/members", {}, true),
  addMember: (payload: { email: string; full_name: string; password: string; role: RoleType }) =>
    request<Member>("/api/v1/org/members", { method: "POST", body: JSON.stringify(payload) }, true),
  updateMemberRole: (membershipId: string, role: RoleType) =>
    request<Member>(`/api/v1/org/members/${membershipId}`, { method: "PATCH", body: JSON.stringify({ role }) }, true),
  removeMember: (membershipId: string) =>
    request<void>(`/api/v1/org/members/${membershipId}`, { method: "DELETE" }, true),
  listAuditLogs: () => request<AuditLog[]>("/api/v1/audit-logs?limit=100", {}, true),

  // Chatbots
  listChatbots: () => request<Chatbot[]>("/api/v1/chatbots", {}, true),
  createChatbot: (payload: { name: string; description?: string; bot_name?: string; default_language?: string; primary_color?: string; retrieval_mode?: string }) =>
    request<Chatbot>("/api/v1/chatbots", { method: "POST", body: JSON.stringify(payload) }, true),
  updateChatbot: (id: string, payload: Partial<Chatbot>) =>
    request<Chatbot>(`/api/v1/chatbots/${id}`, { method: "PATCH", body: JSON.stringify(payload) }, true),
  rotateWidgetKey: (id: string) =>
    request<Chatbot>(`/api/v1/chatbots/${id}/rotate-widget-key`, { method: "POST" }, true),
  deleteChatbot: (id: string) =>
    request<void>(`/api/v1/chatbots/${id}`, { method: "DELETE" }, true),

  // FAQs & Knowledge
  listFaqs: (params: { chatbot_id?: string; search?: string; category?: string; status?: string; language?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.chatbot_id) qs.set("chatbot_id", params.chatbot_id);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    if (params.category?.trim()) qs.set("category", params.category.trim());
    if (params.status?.trim()) qs.set("status", params.status.trim());
    if (params.language?.trim()) qs.set("language", params.language.trim());
    return request<FAQListResponse>(`/api/v1/faqs${qs.toString() ? `?${qs}` : ""}`, {}, true);
  },
  createFaq: (payload: FAQPayload) =>
    request<FAQ>("/api/v1/faqs", { method: "POST", body: JSON.stringify(payload) }, true),
  updateFaq: (id: string, payload: Partial<FAQPayload>) =>
    request<FAQ>(`/api/v1/faqs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }, true),
  publishFaq: (id: string) => request<FAQ>(`/api/v1/faqs/${id}/publish`, { method: "POST" }, true),
  archiveFaq: (id: string) => request<FAQ>(`/api/v1/faqs/${id}/archive`, { method: "POST" }, true),
  deleteFaq: (id: string) => request<void>(`/api/v1/faqs/${id}`, { method: "DELETE" }, true),
  listRevisions: (faqId: string) => request<KnowledgeRevision[]>(`/api/v1/faqs/${faqId}/revisions`, {}, true),
  restoreRevision: (faqId: string, version: number) =>
    request<FAQ>(`/api/v1/faqs/${faqId}/revisions/${version}/restore`, { method: "POST" }, true),

  importCsv: (file: File, chatbotId?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (chatbotId) fd.append("chatbot_id", chatbotId);
    return request<{ source_id: string; created_pending_review: number; skipped_duplicates: number; errors: string[]; injection_risk: boolean; injection_flags: string[] }>(
      "/api/v1/knowledge/csv/import",
      { method: "POST", body: fd },
      true
    );
  },
  exportCsv: async (chatbotId?: string): Promise<string> => {
    const headers = new Headers();
    const sessToken = getStoredSessionToken();
    const adminKey = getStoredAdminKey();
    if (sessToken) headers.set("Authorization", `Bearer ${sessToken}`);
    else if (adminKey) headers.set("X-Admin-Key", adminKey);
    const qs = chatbotId ? `?chatbot_id=${encodeURIComponent(chatbotId)}` : "";
    const res = await fetch(`${API_BASE_URL}/api/v1/knowledge/csv/export${qs}`, { headers, credentials: "include" });
    if (!res.ok) throw new ApiError("CSV export failed.", res.status);
    return res.text();
  },
  uploadDocument: (file: File, chatbotId?: string, language = "en") => {
    const fd = new FormData();
    fd.append("file", file);
    if (chatbotId) fd.append("chatbot_id", chatbotId);
    fd.append("language", language);
    return request<KnowledgeSource>("/api/v1/knowledge/documents/upload", { method: "POST", body: fd }, true);
  },
  ingestUrl: (payload: { url: string; chatbot_id?: string; title?: string; language?: string; max_pages?: number }) =>
    request<KnowledgeSource>("/api/v1/knowledge/urls/ingest", { method: "POST", body: JSON.stringify(payload) }, true),
  listSources: (chatbotId?: string) =>
    request<KnowledgeSource[]>(`/api/v1/knowledge/sources${chatbotId ? `?chatbot_id=${chatbotId}` : ""}`, {}, true),
  listChunks: (sourceId: string) =>
    request<KnowledgeChunk[]>(`/api/v1/knowledge/sources/${sourceId}/chunks`, {}, true),
  reviewSource: (sourceId: string, decision: "approve" | "reject" | "archive") =>
    request<KnowledgeSource>(`/api/v1/knowledge/sources/${sourceId}/${decision}`, { method: "POST" }, true),
  reindex: (chatbotId?: string) =>
    request<{ faqs_indexed: number; chunks_indexed: number }>(
      `/api/v1/knowledge/reindex${chatbotId ? `?chatbot_id=${chatbotId}` : ""}`,
      { method: "POST" },
      true
    ),

  // Chat, Feedback, Handoffs
  sendChatMessage: (payload: { message: string; session_id: string | null; widget_key?: string; channel?: "playground" | "api"; language?: string }) =>
    request<ChatResponse>("/api/v1/chat/messages", { method: "POST", body: JSON.stringify(payload) }),
  submitFeedback: (messageId: string, payload: { widget_key?: string; session_id: string; rating: "positive" | "negative"; comment?: string }) =>
    request<{ id: string; rating: string; escalation_suggested: boolean }>(
      `/api/v1/chat/messages/${messageId}/feedback`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  createHandoff: (payload: { widget_key?: string; session_id?: string | null; visitor_name?: string; visitor_email?: string; subject: string; message: string; trigger_reason?: string }) =>
    request<Handoff>("/api/v1/chat/handoffs", { method: "POST", body: JSON.stringify(payload) }),
  listHandoffs: (params: { chatbot_id?: string; status?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.chatbot_id) qs.set("chatbot_id", params.chatbot_id);
    if (params.status) qs.set("status", params.status);
    return request<Handoff[]>(`/api/v1/handoffs${qs.toString() ? `?${qs}` : ""}`, {}, true);
  },
  updateHandoff: (id: string, payload: { status?: string; assigned_user_id?: string | null; internal_notes?: string }) =>
    request<Handoff>(`/api/v1/handoffs/${id}`, { method: "PATCH", body: JSON.stringify(payload) }, true),
  exportHandoff: (id: string) => request<Record<string, unknown>>(`/api/v1/handoffs/${id}/export`, {}, true),

  // Analytics
  getOverview: (params: { chatbot_id?: string; range?: string } = {}) => {
    const qs = new URLSearchParams({ recent_limit: "10", range: params.range || "7d" });
    if (params.chatbot_id) qs.set("chatbot_id", params.chatbot_id);
    return request<AnalyticsOverview>(`/api/v1/analytics/overview?${qs}`, {}, true);
  },

  // Developers
  listApiKeys: () => request<ApiKeyItem[]>("/api/v1/api-keys", {}, true),
  createApiKey: (payload: { name: string; scopes: string[]; rate_limit_per_min: number; expires_in_days?: number | null }) =>
    request<ApiKeyCreated>("/api/v1/api-keys", { method: "POST", body: JSON.stringify(payload) }, true),
  revokeApiKey: (id: string) => request<ApiKeyItem>(`/api/v1/api-keys/${id}/revoke`, { method: "POST" }, true),
  getApiUsage: (range = "7d") => request<ApiUsageSummary>(`/api/v1/api-usage?range=${range}`, {}, true),

  listWebhooks: () => request<WebhookItem[]>("/api/v1/webhooks", {}, true),
  createWebhook: (payload: { name: string; url: string; events: string[]; max_retries: number }) =>
    request<WebhookCreated>("/api/v1/webhooks", { method: "POST", body: JSON.stringify(payload) }, true),
  updateWebhook: (id: string, payload: Partial<WebhookItem>) =>
    request<WebhookItem>(`/api/v1/webhooks/${id}`, { method: "PATCH", body: JSON.stringify(payload) }, true),
  deleteWebhook: (id: string) => request<void>(`/api/v1/webhooks/${id}`, { method: "DELETE" }, true),
  listDeliveries: (webhookId: string) => request<WebhookDelivery[]>(`/api/v1/webhooks/${webhookId}/deliveries`, {}, true),
  retryDelivery: (deliveryId: string) =>
    request<WebhookDelivery>(`/api/v1/webhooks/deliveries/${deliveryId}/retry`, { method: "POST" }, true),
};
