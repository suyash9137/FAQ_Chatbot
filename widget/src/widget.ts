/* CiteFAQ v2 Embeddable Widget — Zero-dependency Shadow DOM IIFE */

interface WidgetConfig {
  bot_id?: string;
  widget_key?: string;
  config_version?: number;
  bot_name: string;
  welcome_message: string;
  fallback_message: string;
  clarification_message?: string;
  suggested_questions?: string[];
  primary_color: string;
  logo_url?: string | null;
  font_family?: "inter" | "system" | "serif" | "mono";
  theme_mode?: "light" | "dark" | "auto";
  position: "bottom-right" | "bottom-left";
  launcher_label: string;
  default_language?: string;
  supported_languages?: string[];
  escalation_enabled?: boolean;
  escalation_notice?: string;
}

interface CitationItem {
  source_type: "faq" | "chunk";
  id: string;
  title: string;
  version?: number | null;
  score?: number | null;
}

interface ChatResponse {
  session_id: string;
  message_id: string;
  answer: string;
  supported: boolean;
  is_fallback: boolean;
  match_type: "exact" | "keyword" | "lexical" | "semantic" | "clarification" | "fallback";
  match_score: number | null;
  citations: CitationItem[];
  contradiction_detected: boolean;
  escalation_suggested: boolean;
  metrics: { retrieval_ms: number; total_ms: number };
}

interface UIMessage {
  id?: string;
  role: "user" | "assistant" | "welcome" | "error";
  content: string;
  isFallback?: boolean;
  matchType?: ChatResponse["match_type"];
  citations?: CitationItem[];
  retrievalMs?: number | null;
  feedback?: "positive" | "negative";
  escalationSuggested?: boolean;
}

const I18N: Record<string, Record<string, string>> = {
  en: {
    subtitle: "Evidence-grounded answers only",
    placeholder: "Ask a question...",
    footer: "Answers come verbatim from published sources.",
    close: "Close",
    verified: "Verified",
    exact: "Exact",
    keyword: "Keyword",
    lexical: "Lexical",
    semantic: "Semantic",
    clarification: "Clarification needed",
    noMatch: "No verified match",
    helpful: "Helpful",
    notHelpful: "Not helpful",
    contactSupport: "Contact human support",
    sendTicket: "Submit to support queue",
    ticketSaved: "Request saved to the workspace support queue (pending human review). No automated reply has been sent.",
    subject: "Subject",
    email: "Email (optional)",
    name: "Name (optional)",
    details: "How can we help?",
    back: "Back to chat",
  },
  es: {
    subtitle: "Respuestas basadas en fuentes verificadas",
    placeholder: "Haz una pregunta...",
    footer: "Respuestas extraídas literalmente de fuentes publicadas.",
    close: "Cerrar",
    verified: "Verificado",
    exact: "Exacto",
    keyword: "Palabra clave",
    lexical: "Léxico",
    semantic: "Semántico",
    clarification: "Aclaración necesaria",
    noMatch: "Sin coincidencia verificada",
    helpful: "Útil",
    notHelpful: "No útil",
    contactSupport: "Contactar soporte humano",
    sendTicket: "Enviar a soporte",
    ticketSaved: "Solicitud guardada en la cola de soporte (pendiente de revisión humana).",
    subject: "Asunto",
    email: "Correo (opcional)",
    name: "Nombre (opcional)",
    details: "¿Cómo podemos ayudarte?",
    back: "Volver al chat",
  },
  fr: {
    subtitle: "Réponses fondées sur des sources vérifiées",
    placeholder: "Posez une question...",
    footer: "Réponses extraites mot pour mot des sources publiées.",
    close: "Fermer",
    verified: "Vérifié",
    exact: "Exact",
    keyword: "Mot-clé",
    lexical: "Lexical",
    semantic: "Sémantique",
    clarification: "Précision requise",
    noMatch: "Aucune source vérifiée",
    helpful: "Utile",
    notHelpful: "Inutile",
    contactSupport: "Contacter le support",
    sendTicket: "Envoyer au support",
    ticketSaved: "Demande enregistrée dans la file de support (en attente de revue humaine).",
    subject: "Objet",
    email: "E-mail (optionnel)",
    name: "Nom (optionnel)",
    details: "Comment pouvons-nous aider ?",
    back: "Retour au chat",
  },
  de: {
    subtitle: "Nur quellenbasierte Antworten",
    placeholder: "Frage stellen...",
    footer: "Antworten stammen wortwörtlich aus veröffentlichten Quellen.",
    close: "Schließen",
    verified: "Verifiziert",
    exact: "Exakt",
    keyword: "Stichwort",
    lexical: "Lexikalisch",
    semantic: "Semantisch",
    clarification: "Klärung nötig",
    noMatch: "Kein verifizierter Treffer",
    helpful: "Hilfreich",
    notHelpful: "Nicht hilfreich",
    contactSupport: "Menschlichen Support kontaktieren",
    sendTicket: "An Support senden",
    ticketSaved: "Anfrage in der Support-Warteschlange gespeichert (wartet auf Prüfung).",
    subject: "Betreff",
    email: "E-Mail (optional)",
    name: "Name (optional)",
    details: "Wie können wir helfen?",
    back: "Zurück zum Chat",
  },
  pt: {
    subtitle: "Respostas baseadas em fontes verificadas",
    placeholder: "Faça uma pergunta...",
    footer: "Respostas extraídas literalmente de fontes publicadas.",
    close: "Fechar",
    verified: "Verificado",
    exact: "Exato",
    keyword: "Palavra-chave",
    lexical: "Léxico",
    semantic: "Semântico",
    clarification: "Esclarecimento necessário",
    noMatch: "Sem correspondência verificada",
    helpful: "Útil",
    notHelpful: "Não útil",
    contactSupport: "Falar com suporte humano",
    sendTicket: "Enviar para suporte",
    ticketSaved: "Solicitação salva na fila de suporte (aguardando revisão humana).",
    subject: "Assunto",
    email: "E-mail (opcional)",
    name: "Nome (opcional)",
    details: "Como podemos ajudar?",
    back: "Voltar ao chat",
  },
};

const FONT_STACKS: Record<string, string> = {
  inter: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
  system: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  serif: 'Georgia, "Times New Roman", serif',
  mono: '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace',
};

const DEFAULT_CONFIG: WidgetConfig = {
  bot_name: "CiteFAQ Assistant",
  welcome_message: "Hi! Ask a question covered in our FAQ.",
  fallback_message: "I can only answer questions covered directly in our FAQ.",
  suggested_questions: [],
  primary_color: "#0F5C5C",
  font_family: "inter",
  theme_mode: "light",
  position: "bottom-right",
  launcher_label: "Help",
  default_language: "en",
  escalation_enabled: true,
};

const HEX_COLOR_RE = /^#[0-9A-Fa-f]{6}$/;
const SAFE_LOGO_RE = /^(https?:\/\/|\/)/;
const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(tag: string, attrs: Record<string, string>): SVGElement {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

function makeIcon(paths: Array<[string, Record<string, string>]>, size = 16): SVGElement {
  const svg = svgEl("svg", {
    width: String(size),
    height: String(size),
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "aria-hidden": "true",
  });
  for (const [tag, attrs] of paths) svg.appendChild(svgEl(tag, attrs));
  return svg;
}

const createChatIcon = () =>
  makeIcon([["path", { d: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" }]], 18);
const createCloseIcon = () =>
  makeIcon([["line", { x1: "18", y1: "6", x2: "6", y2: "18" }], ["line", { x1: "6", y1: "6", x2: "18", y2: "18" }]], 16);
const createSendIcon = () =>
  makeIcon([["line", { x1: "22", y1: "2", x2: "11", y2: "13" }], ["polygon", { points: "22 2 15 22 11 13 2 9 22 2" }]], 15);
const createShieldIcon = () =>
  makeIcon([["path", { d: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" }], ["path", { d: "m9 12 2 2 4-4" }]], 14);
const createThumbUpIcon = () =>
  makeIcon([["path", { d: "M7 10v12" }], ["path", { d: "M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z" }]], 12);
const createThumbDownIcon = () =>
  makeIcon([["path", { d: "M17 14V2" }], ["path", { d: "M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z" }]], 12);

function resolveScriptElement(): HTMLScriptElement | null {
  if (document.currentScript instanceof HTMLScriptElement) return document.currentScript;
  const scripts = Array.from(document.querySelectorAll("script[src]"));
  for (let i = scripts.length - 1; i >= 0; i--) {
    if ((scripts[i].getAttribute("src") || "").includes("citefaq-widget")) return scripts[i] as HTMLScriptElement;
  }
  return null;
}

function buildStyles(): string {
  return `
    :host {
      all: initial;
      --cf-accent: #0F5C5C;
      --cf-bg: #FFFFFF;
      --cf-canvas: #F7F7F5;
      --cf-subtle: #FAFAF8;
      --cf-border: #E3E3DE;
      --cf-ink: #18181B;
      --cf-muted: #71717A;
      --cf-fallback-bg: #FFFBEB;
      --cf-fallback-border: #FDE68A;
      --cf-fallback-ink: #92400E;
      --cf-clarify-bg: #EFF6FF;
      --cf-clarify-border: #BFDBFE;
      --cf-clarify-ink: #1E40AF;
      --cf-danger-bg: #FEF2F2;
      --cf-danger-ink: #991B1B;
      --cf-font: ${FONT_STACKS.inter};
      position: fixed;
      z-index: 2147483000;
      bottom: 20px;
      right: 20px;
      font-family: var(--cf-font);
      font-size: 13.5px;
      line-height: 1.45;
      color: var(--cf-ink);
      -webkit-font-smoothing: antialiased;
    }
    :host([data-theme="dark"]) {
      --cf-bg: #18181B;
      --cf-canvas: #111113;
      --cf-subtle: #1F1F23;
      --cf-border: #2E2E33;
      --cf-ink: #F4F4F5;
      --cf-muted: #A1A1AA;
      --cf-fallback-bg: #2E2411;
      --cf-fallback-border: #785513;
      --cf-fallback-ink: #FCD34D;
      --cf-clarify-bg: #14223B;
      --cf-clarify-border: #2B4C8C;
      --cf-clarify-ink: #93C5FD;
    }
    :host([data-pos="bottom-left"]) { right: auto; left: 20px; }
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    .cf-container { display: flex; flex-direction: column; align-items: flex-end; gap: 12px; }
    :host([data-pos="bottom-left"]) .cf-container { align-items: flex-start; }
    .cf-panel {
      width: 372px; height: 540px; max-height: calc(100vh - 96px);
      background: var(--cf-bg); border: 1px solid var(--cf-border); border-radius: 10px;
      box-shadow: 0 14px 36px rgba(24,24,27,0.16), 0 2px 6px rgba(24,24,27,0.06);
      display: flex; flex-direction: column; overflow: hidden;
      opacity: 0; transform: translateY(8px) scale(0.985); pointer-events: none;
      transition: opacity 150ms cubic-bezier(0.22,1,0.36,1), transform 150ms cubic-bezier(0.22,1,0.36,1);
    }
    .cf-panel.cf-open { opacity: 1; transform: translateY(0) scale(1); pointer-events: auto; }
    .cf-header {
      display: flex; align-items: center; justify-content: space-between;
      padding: 11px 13px; background: var(--cf-accent); color: #FFFFFF; flex-shrink: 0;
    }
    .cf-header-info { display: flex; align-items: center; gap: 9px; min-width: 0; }
    .cf-header-icon {
      width: 28px; height: 28px; border-radius: 6px; background: rgba(255,255,255,0.16);
      display: flex; align-items: center; justify-content: center; flex-shrink: 0; overflow: hidden;
    }
    .cf-header-icon img { width: 100%; height: 100%; object-fit: cover; }
    .cf-header-text { min-width: 0; }
    .cf-title { font-size: 13.5px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cf-subtitle { font-size: 11px; opacity: 0.86; line-height: 1.25; }
    .cf-icon-btn {
      appearance: none; border: 0; background: transparent; color: #FFFFFF;
      width: 28px; height: 28px; border-radius: 6px; display: flex; align-items: center; justify-content: center;
      cursor: pointer; opacity: 0.88;
    }
    .cf-icon-btn:hover { background: rgba(255,255,255,0.18); opacity: 1; }
    .cf-messages {
      flex: 1; overflow-y: auto; background: var(--cf-canvas); padding: 13px;
      display: flex; flex-direction: column; gap: 10px;
    }
    .cf-msg-row { display: flex; flex-direction: column; max-width: 90%; }
    .cf-msg-row.cf-user { align-self: flex-end; align-items: flex-end; }
    .cf-msg-row.cf-bot { align-self: flex-start; align-items: flex-start; }
    .cf-bubble {
      padding: 9px 12px; border-radius: 8px; font-size: 13px; line-height: 1.5;
      white-space: pre-wrap; word-break: break-word;
    }
    .cf-user .cf-bubble { background: var(--cf-accent); color: #FFFFFF; border-bottom-right-radius: 3px; }
    .cf-bot .cf-bubble {
      background: var(--cf-bg); color: var(--cf-ink); border: 1px solid var(--cf-border);
      border-left: 2.5px solid var(--cf-accent); border-bottom-left-radius: 3px;
    }
    .cf-bot.cf-welcome .cf-bubble { border-left-color: #9CA3AF; }
    .cf-bot.cf-fallback .cf-bubble {
      background: var(--cf-fallback-bg); border-color: var(--cf-fallback-border);
      border-left-color: #D97706; color: var(--cf-fallback-ink);
    }
    .cf-bot.cf-clarify .cf-bubble {
      background: var(--cf-clarify-bg); border-color: var(--cf-clarify-border);
      border-left-color: #2563EB; color: var(--cf-clarify-ink);
    }
    .cf-bot.cf-error .cf-bubble {
      background: var(--cf-danger-bg); border-color: #FECACA; border-left-color: #DC2626; color: var(--cf-danger-ink);
    }
    .cf-meta {
      margin-top: 4px; font-size: 10.5px; color: var(--cf-muted);
      display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
    }
    .cf-meta-tag { font-weight: 600; color: var(--cf-accent); }
    .cf-meta-tag.cf-tag-fallback { color: var(--cf-fallback-ink); }
    .cf-meta-tag.cf-tag-clarify { color: var(--cf-clarify-ink); }
    .cf-cite { font-size: 10.5px; color: var(--cf-muted); max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .cf-fb-btn {
      appearance: none; border: 1px solid var(--cf-border); background: var(--cf-bg); color: var(--cf-muted);
      border-radius: 4px; width: 22px; height: 20px; display: inline-flex; align-items: center; justify-content: center;
      cursor: pointer;
    }
    .cf-fb-btn.cf-active-pos { border-color: #16A34A; color: #16A34A; }
    .cf-fb-btn.cf-active-neg { border-color: #DC2626; color: #DC2626; }
    .cf-suggestions {
      display: flex; flex-wrap: wrap; gap: 6px; padding: 8px 12px;
      background: var(--cf-subtle); border-top: 1px solid var(--cf-border);
    }
    .cf-chip {
      appearance: none; border: 1px solid var(--cf-border); background: var(--cf-bg); color: var(--cf-ink);
      font-family: inherit; font-size: 11.5px; padding: 4px 9px; border-radius: 5px; cursor: pointer;
    }
    .cf-chip:hover { border-color: var(--cf-accent); color: var(--cf-accent); }
    .cf-escalate-link {
      appearance: none; border: 0; background: transparent; color: var(--cf-accent);
      font-family: inherit; font-size: 11.5px; font-weight: 500; text-decoration: underline;
      cursor: pointer; padding: 2px 0;
    }
    .cf-composer {
      display: flex; align-items: center; gap: 8px; padding: 9px 11px;
      background: var(--cf-bg); border-top: 1px solid var(--cf-border); flex-shrink: 0;
    }
    .cf-input, .cf-textarea {
      flex: 1; border: 1px solid var(--cf-border); border-radius: 6px; padding: 0 10px;
      font-family: inherit; font-size: 13px; color: var(--cf-ink); background: var(--cf-bg); outline: none;
    }
    .cf-input { height: 35px; width: 100%; }
    .cf-textarea { padding: 8px 10px; min-height: 76px; resize: vertical; width: 100%; }
    .cf-input:focus, .cf-textarea:focus { border-color: var(--cf-accent); }
    .cf-send-btn {
      appearance: none; border: 0; width: 35px; height: 35px; border-radius: 6px;
      background: var(--cf-accent); color: #FFFFFF; display: flex; align-items: center; justify-content: center;
      cursor: pointer; flex-shrink: 0;
    }
    .cf-send-btn:disabled { opacity: 0.45; cursor: not-allowed; }
    .cf-primary-btn {
      appearance: none; border: 0; height: 36px; border-radius: 6px; width: 100%;
      background: var(--cf-accent); color: #FFFFFF; font-family: inherit; font-size: 13px; font-weight: 500; cursor: pointer;
    }
    .cf-form-body {
      flex: 1; overflow-y: auto; padding: 14px; background: var(--cf-canvas);
      display: flex; flex-direction: column; gap: 10px;
    }
    .cf-field-label { display: block; font-size: 11.5px; font-weight: 500; color: var(--cf-muted); margin-bottom: 4px; }
    .cf-notice { font-size: 11.5px; color: var(--cf-muted); background: var(--cf-bg); border: 1px solid var(--cf-border); border-radius: 6px; padding: 8px 10px; }
    .cf-footer-bar {
      padding: 6px 12px; background: var(--cf-subtle); border-top: 1px solid var(--cf-border);
      font-size: 10.5px; color: var(--cf-muted); display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }
    .cf-launcher {
      appearance: none; border: 0; height: 46px; padding: 0 18px; border-radius: 9999px;
      background: var(--cf-accent); color: #FFFFFF; font-family: inherit; font-size: 13.5px; font-weight: 500;
      display: inline-flex; align-items: center; gap: 8px; cursor: pointer;
      box-shadow: 0 8px 20px rgba(24,24,27,0.18), 0 1px 3px rgba(24,24,27,0.10);
    }
    .cf-typing { display: inline-flex; gap: 4px; padding: 4px 2px; }
    .cf-dot { width: 5px; height: 5px; border-radius: 999px; background: #9CA3AF; animation: cf-pulse 1.1s infinite ease-in-out; }
    .cf-dot:nth-child(2) { animation-delay: 140ms; }
    .cf-dot:nth-child(3) { animation-delay: 280ms; }
    @keyframes cf-pulse { 0%,80%,100% { opacity: 0.35; } 40% { opacity: 1; } }
    @media (max-width: 480px) {
      :host { bottom: 12px; right: 12px; }
      :host([data-pos="bottom-left"]) { left: 12px; }
      .cf-panel { width: calc(100vw - 24px); height: min(540px, calc(100vh - 84px)); }
    }
    @media (prefers-reduced-motion: reduce) { .cf-panel, .cf-dot { transition: none; animation: none; } }
  `;
}

function mountWidget(): void {
  if (document.getElementById("citefaq-widget-root")) return;
  const script = resolveScriptElement();
  let apiBase = typeof window !== "undefined" ? window.location.origin : "";
  let widgetKey: string | null = null;
  let explicitLang: string | null = null;

  if (script) {
    const attrBase = script.getAttribute("data-api-base");
    if (attrBase) apiBase = attrBase.replace(/\/+$/, "");
    else if (script.src) {
      try {
        apiBase = new URL(script.src).origin;
      } catch {
        // default
      }
    }
    widgetKey = script.getAttribute("data-widget-key");
    explicitLang = script.getAttribute("data-lang");
  }

  const overrides: Partial<WidgetConfig> = {};
  if (script) {
    const pos = script.getAttribute("data-position");
    if (pos === "bottom-left" || pos === "bottom-right") overrides.position = pos;
    const color = script.getAttribute("data-primary-color");
    if (color && HEX_COLOR_RE.test(color)) overrides.primary_color = color;
    const label = script.getAttribute("data-launcher-label");
    if (label && label.trim()) overrides.launcher_label = label.trim().slice(0, 40);
    const botName = script.getAttribute("data-bot-name");
    if (botName && botName.trim()) overrides.bot_name = botName.trim().slice(0, 80);
    const theme = script.getAttribute("data-theme");
    if (theme === "light" || theme === "dark" || theme === "auto") overrides.theme_mode = theme;
  }

  const sessionKey = `citefaq_session_${widgetKey || "default"}`;
  let config: WidgetConfig = { ...DEFAULT_CONFIG, ...overrides };
  let isOpen = false;
  let isLoading = false;
  let viewMode: "chat" | "support" = "chat";
  let sessionId: string | null = null;
  try {
    sessionId = sessionStorage.getItem(sessionKey);
  } catch {
    sessionId = null;
  }

  function langStrings(): Record<string, string> {
    const code = explicitLang || config.default_language || "en";
    return I18N[code] || I18N.en;
  }

  const host = document.createElement("div");
  host.id = "citefaq-widget-root";
  const shadow = host.attachShadow({ mode: "open" });

  const styleEl = document.createElement("style");
  styleEl.textContent = buildStyles();
  shadow.appendChild(styleEl);

  const container = document.createElement("div");
  container.className = "cf-container";

  const panel = document.createElement("section");
  panel.className = "cf-panel";
  panel.setAttribute("role", "dialog");

  const header = document.createElement("header");
  header.className = "cf-header";
  const headerInfo = document.createElement("div");
  headerInfo.className = "cf-header-info";
  const headerIcon = document.createElement("div");
  headerIcon.className = "cf-header-icon";
  const headerText = document.createElement("div");
  headerText.className = "cf-header-text";
  const titleEl = document.createElement("div");
  titleEl.className = "cf-title";
  const subtitleEl = document.createElement("div");
  subtitleEl.className = "cf-subtitle";
  headerText.append(titleEl, subtitleEl);
  headerInfo.append(headerIcon, headerText);
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "cf-icon-btn";
  closeBtn.setAttribute("aria-label", "Close chat");
  closeBtn.appendChild(createCloseIcon());
  header.append(headerInfo, closeBtn);

  const messagesEl = document.createElement("div");
  messagesEl.className = "cf-messages";
  messagesEl.setAttribute("aria-live", "polite");

  const suggestionsEl = document.createElement("div");
  suggestionsEl.className = "cf-suggestions";

  const form = document.createElement("form");
  form.className = "cf-composer";
  const input = document.createElement("input");
  input.type = "text";
  input.className = "cf-input";
  input.maxLength = 800;
  const sendBtn = document.createElement("button");
  sendBtn.type = "submit";
  sendBtn.className = "cf-send-btn";
  sendBtn.setAttribute("aria-label", "Send message");
  sendBtn.appendChild(createSendIcon());
  form.append(input, sendBtn);

  // Support escalation form view
  const supportFormWrap = document.createElement("div");
  supportFormWrap.className = "cf-form-body";
  supportFormWrap.style.display = "none";

  const footerBar = document.createElement("div");
  footerBar.className = "cf-footer-bar";
  const footerNote = document.createElement("span");
  const escalateBtn = document.createElement("button");
  escalateBtn.type = "button";
  escalateBtn.className = "cf-escalate-link";
  footerBar.append(footerNote, escalateBtn);

  panel.append(header, messagesEl, suggestionsEl, supportFormWrap, form, footerBar);

  const launcher = document.createElement("button");
  launcher.type = "button";
  launcher.className = "cf-launcher";
  launcher.setAttribute("aria-expanded", "false");
  const launcherIconWrap = document.createElement("span");
  launcherIconWrap.style.display = "inline-flex";
  launcherIconWrap.appendChild(createChatIcon());
  const launcherText = document.createElement("span");
  launcher.append(launcherIconWrap, launcherText);

  container.append(panel, launcher);
  shadow.appendChild(container);
  document.body.appendChild(host);

  const messages: UIMessage[] = [];

  function resolveTheme(): "light" | "dark" {
    const mode = config.theme_mode || "light";
    if (mode === "dark") return "dark";
    if (mode === "auto") {
      return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    return "light";
  }

  function applyConfig(): void {
    const t = langStrings();
    const safeColor = HEX_COLOR_RE.test(config.primary_color) ? config.primary_color : DEFAULT_CONFIG.primary_color;
    host.style.setProperty("--cf-accent", safeColor);
    host.style.setProperty("--cf-font", FONT_STACKS[config.font_family || "inter"] || FONT_STACKS.inter);
    host.setAttribute("data-pos", config.position);
    host.setAttribute("data-theme", resolveTheme());
    titleEl.textContent = config.bot_name;
    subtitleEl.textContent = t.subtitle;
    input.placeholder = t.placeholder;
    input.setAttribute("aria-label", t.placeholder);
    footerNote.textContent = t.footer;
    escalateBtn.textContent = viewMode === "support" ? t.back : t.contactSupport;
    escalateBtn.style.display = config.escalation_enabled === false ? "none" : "inline";
    launcherText.textContent = isOpen ? t.close : config.launcher_label;
    panel.setAttribute("aria-label", config.bot_name);

    headerIcon.replaceChildren();
    if (config.logo_url && SAFE_LOGO_RE.test(config.logo_url)) {
      const img = document.createElement("img");
      img.src = config.logo_url;
      img.alt = config.bot_name;
      img.onerror = () => {
        headerIcon.replaceChildren(createShieldIcon());
      };
      headerIcon.appendChild(img);
    } else {
      headerIcon.appendChild(createShieldIcon());
    }

    suggestionsEl.replaceChildren();
    const sugg = config.suggested_questions || [];
    if (viewMode === "chat" && messages.length <= 1 && sugg.length > 0) {
      suggestionsEl.style.display = "flex";
      for (const q of sugg.slice(0, 4)) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "cf-chip";
        chip.textContent = q;
        chip.addEventListener("click", () => void sendMessage(q));
        suggestionsEl.appendChild(chip);
      }
    } else {
      suggestionsEl.style.display = "none";
    }
  }

  function renderSupportForm(triggerReason: "user_requested" | "fallback_threshold" | "negative_feedback" = "user_requested"): void {
    const t = langStrings();
    supportFormWrap.replaceChildren();

    const notice = document.createElement("div");
    notice.className = "cf-notice";
    notice.textContent =
      config.escalation_notice ||
      "Submit your question to our support queue. A human teammate will review it—no automated reply has been sent.";
    supportFormWrap.appendChild(notice);

    const makeField = (labelText: string, el: HTMLInputElement | HTMLTextAreaElement) => {
      const wrap = document.createElement("div");
      const lbl = document.createElement("label");
      lbl.className = "cf-field-label";
      lbl.textContent = labelText;
      wrap.append(lbl, el);
      return wrap;
    };

    const nameIn = document.createElement("input");
    nameIn.className = "cf-input";
    nameIn.maxLength = 120;
    const emailIn = document.createElement("input");
    emailIn.className = "cf-input";
    emailIn.type = "email";
    emailIn.maxLength = 255;
    const subjIn = document.createElement("input");
    subjIn.className = "cf-input";
    subjIn.required = true;
    subjIn.maxLength = 200;
    const msgIn = document.createElement("textarea");
    msgIn.className = "cf-textarea";
    msgIn.required = true;
    msgIn.maxLength = 2000;

    const statusBox = document.createElement("div");
    statusBox.style.fontSize = "12px";

    const submit = document.createElement("button");
    submit.type = "button";
    submit.className = "cf-primary-btn";
    submit.textContent = t.sendTicket;
    submit.addEventListener("click", async () => {
      if (!subjIn.value.trim() || !msgIn.value.trim()) {
        statusBox.style.color = "#991B1B";
        statusBox.textContent = "Subject and details are required.";
        return;
      }
      submit.disabled = true;
      try {
        const res = await fetch(`${apiBase}/api/v1/chat/handoffs`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({
            widget_key: widgetKey,
            session_id: sessionId,
            visitor_name: nameIn.value.trim() || null,
            visitor_email: emailIn.value.trim() || null,
            subject: subjIn.value.trim(),
            message: msgIn.value.trim(),
            trigger_reason: triggerReason,
          }),
        });
        if (!res.ok) {
          statusBox.style.color = "#991B1B";
          statusBox.textContent = "Could not submit request. Check your email format and try again.";
        } else {
          statusBox.style.color = "#166534";
          statusBox.textContent = t.ticketSaved;
          subjIn.value = "";
          msgIn.value = "";
        }
      } catch {
        statusBox.style.color = "#991B1B";
        statusBox.textContent = "Connection error submitting support request.";
      } finally {
        submit.disabled = false;
      }
    });

    supportFormWrap.append(
      makeField(t.name, nameIn),
      makeField(t.email, emailIn),
      makeField(t.subject, subjIn),
      makeField(t.details, msgIn),
      submit,
      statusBox
    );
  }

  function setView(mode: "chat" | "support", reason: "user_requested" | "fallback_threshold" | "negative_feedback" = "user_requested"): void {
    viewMode = mode;
    messagesEl.style.display = mode === "chat" ? "flex" : "none";
    form.style.display = mode === "chat" ? "flex" : "none";
    supportFormWrap.style.display = mode === "support" ? "flex" : "none";
    if (mode === "support") renderSupportForm(reason);
    applyConfig();
  }

  escalateBtn.addEventListener("click", () => {
    setView(viewMode === "chat" ? "support" : "chat");
  });

  async function submitFeedback(msg: UIMessage, rating: "positive" | "negative"): Promise<void> {
    if (!msg.id || !sessionId) return;
    try {
      const res = await fetch(`${apiBase}/api/v1/chat/messages/${msg.id}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ widget_key: widgetKey, session_id: sessionId, rating }),
      });
      if (res.ok) {
        const data = (await res.json()) as { escalation_suggested?: boolean };
        msg.feedback = rating;
        if (data.escalation_suggested) msg.escalationSuggested = true;
        renderMessages();
      }
    } catch {
      // Ignore silent feedback failure.
    }
  }

  function renderMessages(): void {
    const t = langStrings();
    messagesEl.replaceChildren();
    for (const msg of messages) {
      const row = document.createElement("div");
      if (msg.role === "user") {
        row.className = "cf-msg-row cf-user";
      } else {
        const cls =
          msg.role === "welcome"
            ? " cf-welcome"
            : msg.role === "error"
            ? " cf-error"
            : msg.matchType === "clarification"
            ? " cf-clarify"
            : msg.isFallback
            ? " cf-fallback"
            : "";
        row.className = `cf-msg-row cf-bot${cls}`;
      }

      const bubble = document.createElement("div");
      bubble.className = "cf-bubble";
      bubble.textContent = msg.content;
      row.appendChild(bubble);

      if (msg.role === "assistant") {
        const meta = document.createElement("div");
        meta.className = "cf-meta";
        const tag = document.createElement("span");
        if (msg.matchType === "clarification") {
          tag.className = "cf-meta-tag cf-tag-clarify";
          tag.textContent = t.clarification;
        } else if (msg.isFallback) {
          tag.className = "cf-meta-tag cf-tag-fallback";
          tag.textContent = t.noMatch;
        } else {
          tag.className = "cf-meta-tag";
          const tierLabel = t[msg.matchType || "keyword"] || msg.matchType;
          tag.textContent = `${t.verified} · ${tierLabel}`;
        }
        meta.appendChild(tag);

        if (typeof msg.retrievalMs === "number") {
          const time = document.createElement("span");
          time.textContent = `${msg.retrievalMs.toFixed(1)} ms`;
          meta.appendChild(time);
        }

        if (msg.id && sessionId) {
          const up = document.createElement("button");
          up.type = "button";
          up.className = `cf-fb-btn${msg.feedback === "positive" ? " cf-active-pos" : ""}`;
          up.setAttribute("aria-label", t.helpful);
          up.appendChild(createThumbUpIcon());
          up.addEventListener("click", () => void submitFeedback(msg, "positive"));

          const down = document.createElement("button");
          down.type = "button";
          down.className = `cf-fb-btn${msg.feedback === "negative" ? " cf-active-neg" : ""}`;
          down.setAttribute("aria-label", t.notHelpful);
          down.appendChild(createThumbDownIcon());
          down.addEventListener("click", () => void submitFeedback(msg, "negative"));
          meta.append(up, down);
        }
        row.appendChild(meta);

        if (msg.citations && msg.citations.length > 0) {
          const cite = document.createElement("div");
          cite.className = "cf-cite";
          const c = msg.citations[0];
          cite.textContent = `Source: ${c.title}${c.version ? ` (v${c.version})` : ""}`;
          row.appendChild(cite);
        }

        if (msg.escalationSuggested && config.escalation_enabled !== false) {
          const esc = document.createElement("button");
          esc.type = "button";
          esc.className = "cf-escalate-link";
          esc.textContent = t.contactSupport;
          esc.addEventListener("click", () =>
            setView("support", msg.feedback === "negative" ? "negative_feedback" : "fallback_threshold")
          );
          row.appendChild(esc);
        }
      }
      messagesEl.appendChild(row);
    }

    if (isLoading) {
      const row = document.createElement("div");
      row.className = "cf-msg-row cf-bot";
      const bubble = document.createElement("div");
      bubble.className = "cf-bubble";
      const typing = document.createElement("div");
      typing.className = "cf-typing";
      for (let i = 0; i < 3; i++) {
        const dot = document.createElement("span");
        dot.className = "cf-dot";
        typing.appendChild(dot);
      }
      bubble.appendChild(typing);
      row.appendChild(bubble);
      messagesEl.appendChild(row);
    }

    messagesEl.scrollTop = messagesEl.scrollHeight;
    applyConfig();
  }

  function setOpen(next: boolean): void {
    isOpen = next;
    panel.classList.toggle("cf-open", isOpen);
    launcher.setAttribute("aria-expanded", String(isOpen));
    launcherText.textContent = isOpen ? langStrings().close : config.launcher_label;
    if (isOpen && viewMode === "chat") setTimeout(() => input.focus(), 60);
  }

  launcher.addEventListener("click", () => setOpen(!isOpen));
  closeBtn.addEventListener("click", () => setOpen(false));
  shadow.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key === "Escape" && isOpen) setOpen(false);
  });

  async function loadConfig(): Promise<void> {
    try {
      const qs = widgetKey ? `?widget_key=${encodeURIComponent(widgetKey)}` : "";
      const res = await fetch(`${apiBase}/api/v1/widget/config${qs}`, {
        headers: { Accept: "application/json" },
      });
      if (res.ok) {
        const serverCfg = (await res.json()) as Partial<WidgetConfig>;
        config = { ...DEFAULT_CONFIG, ...serverCfg, ...overrides };
      }
    } catch {
      // keep defaults
    }
    if (messages.length === 0) {
      messages.push({ role: "welcome", content: config.welcome_message });
    } else if (messages[0].role === "welcome") {
      messages[0].content = config.welcome_message;
    }
    renderMessages();
  }

  async function sendMessage(text: string): Promise<void> {
    if (isLoading || !text.trim()) return;
    const trimmed = text.trim();
    messages.push({ role: "user", content: trimmed });
    input.value = "";
    isLoading = true;
    sendBtn.disabled = true;
    input.disabled = true;
    renderMessages();

    try {
      const res = await fetch(`${apiBase}/api/v1/chat/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          message: trimmed,
          widget_key: widgetKey,
          session_id: sessionId,
          channel: "widget",
          language: explicitLang || undefined,
        }),
      });

      if (!res.ok) {
        messages.push({
          role: "error",
          content: res.status === 429 ? "Rate limit exceeded. Please wait briefly." : "Unable to reach FAQ service.",
        });
      } else {
        const data = (await res.json()) as ChatResponse;
        sessionId = data.session_id;
        try {
          sessionStorage.setItem(sessionKey, data.session_id);
        } catch {
          // ignore
        }
        messages.push({
          id: data.message_id,
          role: "assistant",
          content: data.answer,
          isFallback: data.is_fallback,
          matchType: data.match_type,
          citations: data.citations || [],
          retrievalMs: data.metrics?.retrieval_ms ?? null,
          escalationSuggested: data.escalation_suggested,
        });
      }
    } catch {
      messages.push({
        role: "error",
        content: "Connection error. Confirm the CiteFAQ backend is reachable.",
      });
    } finally {
      isLoading = false;
      sendBtn.disabled = false;
      input.disabled = false;
      renderMessages();
      input.focus();
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void sendMessage(input.value);
  });

  messages.push({ role: "welcome", content: config.welcome_message });
  renderMessages();
  void loadConfig();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mountWidget, { once: true });
} else {
  mountWidget();
}
