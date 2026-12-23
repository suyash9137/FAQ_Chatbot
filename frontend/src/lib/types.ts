export type RoleType = "owner" | "admin" | "editor" | "viewer";
export type FAQStatus = "draft" | "pending_review" | "published" | "archived";
export type LangCode = "en" | "es" | "fr" | "de" | "pt";
export type PageId =
  | "overview"
  | "chatbots"
  | "knowledge"
  | "playground"
  | "analytics"
  | "handoffs"
  | "developers"
  | "organization";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  plan_tier: string;
  entitlements: Record<string, number | boolean>;
  data_retention_days: number;
  created_at: string;
}

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
}

export interface DemoLoginInfo {
  enabled: boolean;
  email?: string;
  password?: string;
  role?: RoleType;
  organization_name?: string;
}

export interface UsageSummary {
  plan_tier: string;
  limits: Record<string, number | boolean>;
  usage: {
    chatbots: number;
    faqs: number;
    members: number;
    knowledge_sources: number;
    monthly_messages: number;
  };
  billing_status: string;
}

export interface AuthSessionInfo {
  token?: string | null;
  user: UserSummary | null;
  organization: Organization;
  role: RoleType;
  auth_method: string;
  usage: UsageSummary;
}

export interface Member {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: RoleType;
  created_at: string;
}

export interface AuditLog {
  id: string;
  actor_label: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface Chatbot {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  widget_key: string;
  is_default: boolean;
  is_active: boolean;
  allowed_domains: string[];
  default_language: LangCode;
  supported_languages: LangCode[];
  config_version: number;
  bot_name: string;
  welcome_message: string;
  fallback_message: string;
  clarification_message: string;
  suggested_questions: string[];
  primary_color: string;
  logo_url: string | null;
  font_family: "inter" | "system" | "serif" | "mono";
  theme_mode: "light" | "dark" | "auto";
  position: "bottom-right" | "bottom-left";
  launcher_label: string;
  session_ttl_hours: number;
  escalation_enabled: boolean;
  escalation_after_fallbacks: number;
  escalation_on_negative_feedback: boolean;
  escalation_notice: string;
  retrieval_mode: "deterministic" | "hybrid";
  created_at: string;
  updated_at: string;
}

export interface FAQ {
  id: string;
  organization_id: string;
  chatbot_id: string;
  question: string;
  normalized_question: string;
  answer: string;
  category: string;
  keywords: string[];
  is_active: boolean;
  status: FAQStatus;
  language: LangCode;
  version: number;
  source_type: string;
  source_id: string | null;
  source_url: string | null;
  last_reviewed_at: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface FAQListResponse {
  items: FAQ[];
  total: number;
  categories: string[];
}

export interface FAQPayload {
  chatbot_id?: string;
  question: string;
  answer: string;
  category: string;
  keywords: string[];
  is_active: boolean;
  status?: FAQStatus;
  language?: LangCode;
  source_url?: string | null;
  expires_at?: string | null;
  change_note?: string | null;
}

export interface KnowledgeRevision {
  id: string;
  faq_id: string;
  version: number;
  action: string;
  question_snapshot: string;
  answer_snapshot: string;
  category_snapshot: string;
  status_snapshot: string;
  keywords_snapshot: string[];
  changed_by_label: string;
  change_note: string | null;
  created_at: string;
}

export interface KnowledgeSource {
  id: string;
  chatbot_id: string;
  source_type: "csv" | "document" | "website";
  title: string;
  origin_ref: string;
  status: "pending_review" | "approved" | "rejected" | "archived";
  content_hash: string;
  raw_excerpt: string;
  language: string;
  injection_risk: boolean;
  injection_flags: string[];
  chunks_count: number;
  last_fetched_at: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeChunk {
  id: string;
  source_id: string;
  chunk_index: number;
  heading: string | null;
  content: string;
  status: string;
  language: string;
  created_at: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  database: "connected" | "disconnected";
  timestamp: string;
  features?: Record<string, boolean>;
}

export interface CitationItem {
  source_type: "faq" | "chunk";
  id: string;
  title: string;
  category?: string | null;
  version?: number | null;
  score?: number | null;
  snippet?: string | null;
}

export interface ChatResponse {
  session_id: string;
  message_id: string;
  chatbot_id: string;
  answer: string;
  supported: boolean;
  is_fallback: boolean;
  match_type: "exact" | "keyword" | "lexical" | "semantic" | "clarification" | "fallback";
  match_score: number | null;
  matched_faq: { id: string; question: string; category: string; version: number } | null;
  citations: CitationItem[];
  fallback_reason: string | null;
  contradiction_detected: boolean;
  language: string;
  escalation_suggested: boolean;
  metrics: { retrieval_ms: number; total_ms: number };
  created_at: string;
}

export interface Handoff {
  id: string;
  chatbot_id: string;
  session_id: string | null;
  visitor_name: string | null;
  visitor_email: string | null;
  subject: string;
  message: string;
  trigger_reason: string;
  status: "open" | "in_progress" | "resolved" | "closed";
  assigned_user_id: string | null;
  internal_notes: string | null;
  context_snapshot: Array<{ role: string; content: string; is_fallback?: boolean; match_type?: string; created_at?: string }>;
  created_at: string;
  updated_at: string;
}

export interface TopFAQItem {
  faq_id: string;
  question: string;
  category: string;
  hits: number;
}

export interface KnowledgeGapCluster {
  topic_key: string;
  count: number;
  sample_questions: string[];
  suggested_question: string;
  suggested_keywords: string[];
}

export interface RecentActivityItem {
  id: string;
  session_id: string;
  chatbot_id: string;
  channel: string;
  question: string;
  answer_preview: string;
  is_fallback: boolean;
  match_type: ChatResponse["match_type"] | null;
  match_score: number | null;
  matched_faq_id: string | null;
  matched_faq_question: string | null;
  retrieval_ms: number | null;
  total_ms: number | null;
  created_at: string;
}

export interface DailyVolumeItem {
  date: string;
  supported: number;
  fallback: number;
}

export interface AnalyticsOverview {
  total_faqs: number;
  active_faqs: number;
  pending_review_count: number;
  categories_count: number;
  total_sessions: number;
  total_questions: number;
  supported_answers: number;
  fallback_answers: number;
  clarification_answers: number;
  match_rate: number;
  fallback_rate: number;
  avg_retrieval_ms: number | null;
  p95_retrieval_ms: number | null;
  avg_total_ms: number | null;
  p95_total_ms: number | null;
  feedback_positive: number;
  feedback_negative: number;
  satisfaction_rate: number | null;
  open_handoffs: number;
  top_faqs: TopFAQItem[];
  knowledge_gaps: KnowledgeGapCluster[];
  recent_activity: RecentActivityItem[];
  daily_volume: DailyVolumeItem[];
}

export interface ApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  rate_limit_per_min: number;
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  created_at: string;
}

export interface ApiKeyCreated extends ApiKeyItem {
  plaintext_key: string;
}

export interface ApiUsageSummary {
  range: string;
  total_requests: number;
  error_requests: number;
  avg_latency_ms: number | null;
  top_endpoints: Array<{ path: string; method: string; count: number; avg_ms: number }>;
}

export interface WebhookItem {
  id: string;
  name: string;
  url: string;
  events: string[];
  is_active: boolean;
  max_retries: number;
  created_at: string;
  updated_at: string;
}

export interface WebhookCreated extends WebhookItem {
  signing_secret: string;
}

export interface WebhookDelivery {
  id: string;
  webhook_id: string;
  event_type: string;
  status: "pending" | "delivered" | "failed";
  attempts: number;
  http_status: number | null;
  response_excerpt: string | null;
  last_error: string | null;
  next_retry_at: string | null;
  delivered_at: string | null;
  created_at: string;
}
