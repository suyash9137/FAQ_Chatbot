import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Copy, Check, Plus, Trash2, RefreshCw, ExternalLink } from "lucide-react";
import { api, ApiError, API_BASE_URL } from "../lib/api";
import type { ApiKeyItem, ApiUsageSummary, Chatbot, WebhookDelivery, WebhookItem } from "../lib/types";
import { Badge, StatusBadge } from "../components/Badge";

const ALL_SCOPES = ["chat:write", "faqs:read", "faqs:write", "knowledge:write", "analytics:read", "handoffs:read", "handoffs:write"];
const ALL_EVENTS = ["chat.answered", "chat.fallback", "handoff.created", "feedback.submitted", "knowledge.published"];

export function DevelopersPage({
  activeBot,
  isAdmin,
  onToast,
}: {
  activeBot: Chatbot | null;
  isAdmin: boolean;
  onToast: (msg: string, tone: "success" | "error") => void;
}) {
  const [tab, setTab] = useState<"integration" | "keys" | "webhooks">("integration");
  const [snippetTab, setSnippetTab] = useState<"html" | "react" | "wp" | "curl" | "python">("html");
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [usage, setUsage] = useState<ApiUsageSummary | null>(null);
  const [newKeyName, setNewKeyName] = useState("");
  const [newKeyScopes, setNewKeyScopes] = useState<string[]>(["chat:write", "faqs:read"]);
  const [revealedKey, setRevealedKey] = useState<string | null>(null);

  const [hooks, setHooks] = useState<WebhookItem[]>([]);
  const [hookName, setHookName] = useState("");
  const [hookUrl, setHookUrl] = useState("");
  const [hookEvents, setHookEvents] = useState<string[]>(["handoff.created", "chat.fallback"]);
  const [revealedSecret, setRevealedSecret] = useState<string | null>(null);
  const [deliveries, setDeliveries] = useState<Record<string, WebhookDelivery[]>>({});

  const loadAdmin = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const [k, u, h] = await Promise.all([api.listApiKeys(), api.getApiUsage("7d"), api.listWebhooks()]);
      setKeys(k);
      setUsage(u);
      setHooks(h);
    } catch {
      // handled per tab
    }
  }, [isAdmin]);

  useEffect(() => {
    if (tab !== "integration") void loadAdmin();
  }, [tab, loadAdmin]);

  async function copy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      onToast("Copied to clipboard.", "success");
      setTimeout(() => setCopiedId(null), 1600);
    } catch {
      onToast("Clipboard blocked.", "error");
    }
  }

  async function handleCreateKey(e: FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createApiKey({ name: newKeyName, scopes: newKeyScopes, rate_limit_per_min: 120 });
      setRevealedKey(created.plaintext_key);
      setNewKeyName("");
      onToast("API key created. Copy it now—it will not be shown again.", "success");
      await loadAdmin();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Failed to create API key.", "error");
    }
  }

  async function handleCreateHook(e: FormEvent) {
    e.preventDefault();
    try {
      const created = await api.createWebhook({ name: hookName, url: hookUrl, events: hookEvents, max_retries: 3 });
      setRevealedSecret(created.signing_secret);
      setHookName("");
      setHookUrl("");
      onToast("Webhook registered. Save signing secret securely.", "success");
      await loadAdmin();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Webhook failed.", "error");
    }
  }

  const wKey = activeBot?.widget_key || "cfq_pub_default_workspace";
  const scriptSrc = `${API_BASE_URL}/widget/citefaq-widget.js`;
  const snippets: Record<typeof snippetTab, string> = {
    html: `<script\n  src="${scriptSrc}"\n  data-api-base="${API_BASE_URL}"\n  data-widget-key="${wKey}"\n  async\n></script>`,
    react: `useEffect(() => {\n  if (document.getElementById("citefaq-loader")) return;\n  const s = document.createElement("script");\n  s.id = "citefaq-loader";\n  s.src = "${scriptSrc}";\n  s.dataset.apiBase = "${API_BASE_URL}";\n  s.dataset.widgetKey = "${wKey}";\n  s.async = true;\n  document.body.appendChild(s);\n}, []);`,
    wp: `<!-- Add via Insert Headers & Footers plugin or theme footer.php -->\n<script src="${scriptSrc}" data-api-base="${API_BASE_URL}" data-widget-key="${wKey}" async></script>`,
    curl: `curl -X POST "${API_BASE_URL}/api/v1/chat/messages" \\\n  -H "Content-Type: application/json" \\\n  -d '{"widget_key": "${wKey}", "message": "What is your refund policy?"}'`,
    python: `import httpx\nresp = httpx.post("${API_BASE_URL}/api/v1/chat/messages", json={\n    "widget_key": "${wKey}",\n    "message": "What is your refund policy?",\n})\nprint(resp.json()["answer"], resp.json()["citations"])`,
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between border-b border-[#E3E3DE]">
        <div className="flex gap-1">
          <button type="button" onClick={() => setTab("integration")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "integration" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>Widget &amp; SDKs</button>
          <button type="button" onClick={() => setTab("keys")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "keys" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>API Keys</button>
          <button type="button" onClick={() => setTab("webhooks")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "webhooks" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>Webhooks</button>
        </div>
        <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[12px] font-medium text-[#0F5C5C] pb-1.5">
          OpenAPI Docs <ExternalLink className="h-3 w-3" />
        </a>
      </div>

      {tab === "integration" && (
        <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-[14.5px] font-semibold text-[#18181B]">Install for {activeBot?.name || "Active Bot"}</h2>
              <p className="text-[12.5px] text-[#71717A]">Public widget key: <code className="font-mono text-[#18181B]">{wKey}</code></p>
            </div>
            <div className="flex gap-1">
              {(["html", "react", "wp", "curl", "python"] as const).map((s) => (
                <button key={s} type="button" onClick={() => setSnippetTab(s)} className={`px-2.5 py-1 rounded-[5px] text-[12px] font-medium uppercase cursor-pointer ${snippetTab === s ? "bg-[#EAF3F3] text-[#0F5C5C]" : "text-[#52525B] hover:bg-[#F0F0EC]"}`}>{s}</button>
              ))}
            </div>
          </div>
          <div className="relative rounded-[6px] border border-[#E3E3DE] bg-[#F7F7F5]">
            <pre className="p-4 pr-20 overflow-x-auto font-mono text-[12px] leading-5 text-[#18181B]"><code>{snippets[snippetTab]}</code></pre>
            <button type="button" onClick={() => void copy("snip", snippets[snippetTab])} className="absolute right-2.5 top-2.5 inline-flex items-center gap-1 rounded-[5px] border border-[#E3E3DE] bg-white px-2.5 py-1 text-[11.5px] cursor-pointer">
              {copiedId === "snip" ? <Check className="h-3 w-3 text-[#166534]" /> : <Copy className="h-3 w-3" />}
              {copiedId === "snip" ? "Copied" : "Copy"}
            </button>
          </div>
          <p className="text-[12.5px] text-[#52525B]">
            Standalone demo page: <code>python -m http.server 5500 --directory widget/demo</code>
          </p>
        </div>
      )}

      {tab === "keys" && (
        !isAdmin ? (
          <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-6 text-[13px] text-[#52525B]">Admin or Owner role required to manage API keys.</div>
        ) : (
          <div className="space-y-4">
            {usage && (
              <div className="grid grid-cols-3 gap-4">
                <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4"><div className="text-[11.5px] text-[#71717A]">7-Day API Calls</div><div className="text-[22px] font-semibold tabular-nums">{usage.total_requests}</div></div>
                <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4"><div className="text-[11.5px] text-[#71717A]">4xx / 5xx Errors</div><div className="text-[22px] font-semibold tabular-nums">{usage.error_requests}</div></div>
                <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4"><div className="text-[11.5px] text-[#71717A]">Avg API Latency</div><div className="text-[22px] font-semibold font-mono tabular-nums">{usage.avg_latency_ms ?? "—"} ms</div></div>
              </div>
            )}

            {revealedKey && (
              <div className="rounded-[8px] border border-[#BBF7D0] bg-[#ECFDF3] p-4 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold text-[#166534]">Copy your new API key now (shown once):</div>
                  <code className="block mt-1 font-mono text-[12.5px] text-[#18181B] break-all">{revealedKey}</code>
                </div>
                <button type="button" onClick={() => void copy("newkey", revealedKey)} className="h-8 rounded-[6px] bg-[#166534] px-3 text-[12px] text-white shrink-0 cursor-pointer">Copy</button>
              </div>
            )}

            <form onSubmit={handleCreateKey} className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 space-y-3">
              <div className="flex flex-col sm:flex-row gap-2">
                <input required value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)} placeholder="Key label (e.g. Production CRM)" className="flex-1 h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px]" />
                <button type="submit" className="inline-flex h-9 items-center gap-1 rounded-[6px] bg-[#0F5C5C] px-4 text-[13px] font-medium text-white cursor-pointer"><Plus className="h-3.5 w-3.5" /> Create API Key</button>
              </div>
              <div className="flex flex-wrap gap-2 text-[12px]">
                {ALL_SCOPES.map((s) => (
                  <label key={s} className="inline-flex items-center gap-1.5 rounded border border-[#E3E3DE] px-2 py-1 cursor-pointer">
                    <input type="checkbox" checked={newKeyScopes.includes(s)} onChange={(e) => setNewKeyScopes((prev) => e.target.checked ? [...prev, s] : prev.filter((x) => x !== s))} className="accent-[#0F5C5C]" />
                    <span className="font-mono">{s}</span>
                  </label>
                ))}
              </div>
            </form>

            <div className="rounded-[8px] border border-[#E3E3DE] bg-white divide-y divide-[#F0F0EC]">
              {keys.length === 0 ? <div className="p-6 text-center text-[13px] text-[#71717A]">No API keys yet.</div> : keys.map((k) => (
                <div key={k.id} className="px-5 py-3 flex items-center justify-between gap-3 text-[13px]">
                  <div className="min-w-0">
                    <div className="font-medium text-[#18181B] flex items-center gap-2">{k.name} <code className="font-mono text-[11.5px] text-[#71717A]">{k.key_prefix}…</code> {k.revoked_at && <Badge variant="danger">Revoked</Badge>}</div>
                    <div className="flex flex-wrap gap-1 mt-1">{k.scopes.map((s) => <Badge key={s}>{s}</Badge>)}</div>
                  </div>
                  {!k.revoked_at && (
                    <button type="button" onClick={async () => { await api.revokeApiKey(k.id); onToast("API key revoked.", "success"); void loadAdmin(); }} className="h-7 rounded-[5px] border border-[#FECACA] px-2.5 text-[12px] text-[#991B1B] cursor-pointer">Revoke</button>
                  )}
                </div>
              ))}
            </div>
          </div>
        )
      )}

      {tab === "webhooks" && (
        !isAdmin ? (
          <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-6 text-[13px] text-[#52525B]">Admin or Owner role required to manage webhooks.</div>
        ) : (
          <div className="space-y-4">
            {revealedSecret && (
              <div className="rounded-[8px] border border-[#BBF7D0] bg-[#ECFDF3] p-4 flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="text-[12px] font-semibold text-[#166534]">HMAC-SHA256 Signing Secret (shown once):</div>
                  <code className="block mt-1 font-mono text-[12.5px] text-[#18181B] break-all">{revealedSecret}</code>
                </div>
                <button type="button" onClick={() => void copy("whsec", revealedSecret)} className="h-8 rounded-[6px] bg-[#166534] px-3 text-[12px] text-white shrink-0 cursor-pointer">Copy</button>
              </div>
            )}

            <form onSubmit={handleCreateHook} className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input required value={hookName} onChange={(e) => setHookName(e.target.value)} placeholder="Webhook name" className="h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px]" />
                <input required type="url" value={hookUrl} onChange={(e) => setHookUrl(e.target.value)} placeholder="https://example.com/webhooks/citefaq" className="h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px]" />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-2 text-[12px]">
                  {ALL_EVENTS.map((ev) => (
                    <label key={ev} className="inline-flex items-center gap-1 rounded border border-[#E3E3DE] px-2 py-1 cursor-pointer">
                      <input type="checkbox" checked={hookEvents.includes(ev)} onChange={(e) => setHookEvents((prev) => e.target.checked ? [...prev, ev] : prev.filter((x) => x !== ev))} className="accent-[#0F5C5C]" />
                      <span className="font-mono">{ev}</span>
                    </label>
                  ))}
                </div>
                <button type="submit" className="h-8 rounded-[6px] bg-[#0F5C5C] px-3.5 text-[12.5px] font-medium text-white cursor-pointer">Add webhook</button>
              </div>
            </form>

            <div className="rounded-[8px] border border-[#E3E3DE] bg-white divide-y divide-[#F0F0EC]">
              {hooks.length === 0 ? <div className="p-6 text-center text-[13px] text-[#71717A]">No webhooks configured.</div> : hooks.map((w) => (
                <div key={w.id} className="p-4 space-y-2 text-[13px]">
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-medium text-[#18181B]">{w.name}</div>
                      <div className="font-mono text-[11.5px] text-[#71717A] truncate">{w.url}</div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button type="button" onClick={async () => { const d = await api.listDeliveries(w.id); setDeliveries((prev) => ({ ...prev, [w.id]: d })); }} className="h-7 rounded-[5px] border border-[#E3E3DE] px-2.5 text-[12px] cursor-pointer">Deliveries</button>
                      <button type="button" onClick={async () => { await api.deleteWebhook(w.id); void loadAdmin(); }} className="p-1.5 text-[#71717A] hover:text-[#991B1B] cursor-pointer"><Trash2 className="h-3.5 w-3.5" /></button>
                    </div>
                  </div>
                  {deliveries[w.id] && (
                    <div className="rounded border border-[#E3E3DE] bg-[#FAFAF8] p-2 space-y-1 text-[11.5px]">
                      {deliveries[w.id].length === 0 ? <div className="text-[#71717A]">No deliveries recorded yet.</div> : deliveries[w.id].map((d) => (
                        <div key={d.id} className="flex items-center justify-between gap-2">
                          <span className="font-mono">{d.event_type}</span>
                          <div className="flex items-center gap-2">
                            <StatusBadge status={d.status} />
                            <button type="button" onClick={async () => { await api.retryDelivery(d.id); const fresh = await api.listDeliveries(w.id); setDeliveries((prev) => ({ ...prev, [w.id]: fresh })); }} className="inline-flex items-center gap-0.5 text-[#0F5C5C] cursor-pointer"><RefreshCw className="h-3 w-3" /> Retry</button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )
      )}
    </div>
  );
}
