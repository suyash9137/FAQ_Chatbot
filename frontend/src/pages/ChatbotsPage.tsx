import { useEffect, useState, type FormEvent } from "react";
import { Plus, RefreshCw, ShieldCheck, MessageSquare, Trash2, Copy, Check } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { Chatbot, LangCode } from "../lib/types";
import { Badge } from "../components/Badge";

const COLOR_PRESETS = ["#0F5C5C", "#1D4ED8", "#334155", "#166534", "#7C2D12"];

export function ChatbotsPage({
  chatbots,
  selectedBotId,
  canEdit,
  onSelectBot,
  onRefresh,
  onToast,
}: {
  chatbots: Chatbot[];
  selectedBotId: string;
  canEdit: boolean;
  onSelectBot: (id: string) => void;
  onRefresh: () => void;
  onToast: (msg: string, tone: "success" | "error") => void;
}) {
  const activeBot = chatbots.find((b) => b.id === selectedBotId) || chatbots[0] || null;
  const [form, setForm] = useState<Chatbot | null>(activeBot);
  const [domainsText, setDomainsText] = useState("");
  const [suggestionsText, setSuggestionsText] = useState("");
  const [saving, setSaving] = useState(false);
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);

  useEffect(() => {
    setForm(activeBot);
    setDomainsText((activeBot?.allowed_domains || []).join(", "));
    setSuggestionsText((activeBot?.suggested_questions || []).join("\n"));
  }, [activeBot]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    try {
      const bot = await api.createChatbot({ name: newName.trim(), bot_name: newName.trim() });
      setNewName("");
      onToast(`Created chatbot "${bot.name}".`, "success");
      onRefresh();
      onSelectBot(bot.id);
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not create chatbot.", "error");
    } finally {
      setCreating(false);
    }
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    try {
      await api.updateChatbot(form.id, {
        name: form.name,
        description: form.description,
        is_active: form.is_active,
        bot_name: form.bot_name,
        welcome_message: form.welcome_message,
        fallback_message: form.fallback_message,
        clarification_message: form.clarification_message,
        primary_color: form.primary_color,
        logo_url: form.logo_url || null,
        font_family: form.font_family,
        theme_mode: form.theme_mode,
        position: form.position,
        launcher_label: form.launcher_label,
        default_language: form.default_language,
        session_ttl_hours: form.session_ttl_hours,
        retrieval_mode: form.retrieval_mode,
        escalation_enabled: form.escalation_enabled,
        escalation_after_fallbacks: form.escalation_after_fallbacks,
        escalation_on_negative_feedback: form.escalation_on_negative_feedback,
        escalation_notice: form.escalation_notice,
        allowed_domains: domainsText.split(",").map((d) => d.trim()).filter(Boolean),
        suggested_questions: suggestionsText.split("\n").map((s) => s.trim()).filter(Boolean),
      });
      onToast("Chatbot builder configuration saved (new version).", "success");
      onRefresh();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Failed to save chatbot.", "error");
    } finally {
      setSaving(false);
    }
  }

  async function handleRotateKey() {
    if (!form) return;
    try {
      await api.rotateWidgetKey(form.id);
      onToast("Public widget key rotated.", "success");
      onRefresh();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Rotation failed.", "error");
    }
  }

  async function handleDelete() {
    if (!form || form.is_default) return;
    try {
      await api.deleteChatbot(form.id);
      onToast("Chatbot deleted.", "success");
      onRefresh();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Delete failed.", "error");
    }
  }

  const darkPreview = form?.theme_mode === "dark";

  return (
    <div className="space-y-5">
      {/* Bot switcher & create bar */}
      <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 flex flex-col md:flex-row md:items-center gap-3 justify-between">
        <div className="flex flex-wrap items-center gap-2">
          {chatbots.map((b) => (
            <button
              key={b.id}
              type="button"
              onClick={() => onSelectBot(b.id)}
              className={`inline-flex items-center gap-2 h-8 px-3 rounded-[6px] border text-[12.5px] font-medium cursor-pointer ${
                activeBot?.id === b.id
                  ? "border-[#0F5C5C] bg-[#EAF3F3] text-[#0F5C5C]"
                  : "border-[#E3E3DE] bg-white text-[#52525B] hover:bg-[#F7F7F5]"
              }`}
            >
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: b.primary_color }} />
              {b.name}
              {b.is_default && <span className="text-[10px] opacity-70">default</span>}
            </button>
          ))}
        </div>

        {canEdit && (
          <form onSubmit={handleCreate} className="flex items-center gap-2">
            <input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="New chatbot name..."
              className="h-8 w-44 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[12.5px] focus:outline-none focus:border-[#0F5C5C]"
            />
            <button type="submit" disabled={creating || !newName.trim()} className="inline-flex h-8 items-center gap-1 rounded-[6px] bg-[#0F5C5C] px-3 text-[12.5px] font-medium text-white cursor-pointer disabled:opacity-45">
              <Plus className="h-3.5 w-3.5" />
              Create
            </button>
          </form>
        )}
      </div>

      {form && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <form onSubmit={handleSave} className="lg:col-span-7 rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
            <div className="px-5 py-3.5 border-b border-[#E3E3DE] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <h2 className="text-[14.5px] font-semibold text-[#18181B]">Widget Builder</h2>
                <Badge variant="accent">v{form.config_version}</Badge>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(form.widget_key);
                    setCopiedKey(true);
                    setTimeout(() => setCopiedKey(false), 1500);
                  }}
                  className="inline-flex items-center gap-1 rounded-[5px] border border-[#E3E3DE] bg-[#F7F7F5] px-2 py-1 font-mono text-[11px] text-[#52525B] cursor-pointer"
                >
                  {copiedKey ? <Check className="h-3 w-3 text-[#166534]" /> : <Copy className="h-3 w-3" />}
                  {form.widget_key.slice(0, 18)}...
                </button>
                {canEdit && (
                  <button type="button" onClick={() => void handleRotateKey()} title="Rotate widget key" className="p-1.5 rounded-[5px] border border-[#E3E3DE] text-[#52525B] hover:bg-[#F0F0EC] cursor-pointer">
                    <RefreshCw className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>

            <div className="p-5 space-y-4 text-[13px]">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Field label="Internal bot name" value={form.name} disabled={!canEdit} onChange={(v) => setForm({ ...form, name: v })} />
                <Field label="Public display title" value={form.bot_name} disabled={!canEdit} onChange={(v) => setForm({ ...form, bot_name: v })} />
                <Field label="Launcher label" value={form.launcher_label} disabled={!canEdit} onChange={(v) => setForm({ ...form, launcher_label: v })} />
                <Field label="Logo URL (optional)" value={form.logo_url || ""} placeholder="https://..." disabled={!canEdit} onChange={(v) => setForm({ ...form, logo_url: v })} />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Theme</label>
                  <select disabled={!canEdit} value={form.theme_mode} onChange={(e) => setForm({ ...form, theme_mode: e.target.value as Chatbot["theme_mode"] })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]">
                    <option value="light">Light</option>
                    <option value="dark">Dark</option>
                    <option value="auto">Auto (OS)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Font preset</label>
                  <select disabled={!canEdit} value={form.font_family} onChange={(e) => setForm({ ...form, font_family: e.target.value as Chatbot["font_family"] })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]">
                    <option value="inter">Inter</option>
                    <option value="system">System Sans</option>
                    <option value="serif">Serif (Georgia)</option>
                    <option value="mono">Mono</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Language</label>
                  <select disabled={!canEdit} value={form.default_language} onChange={(e) => setForm({ ...form, default_language: e.target.value as LangCode })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]">
                    <option value="en">English (en)</option>
                    <option value="es">Spanish (es)</option>
                    <option value="fr">French (fr)</option>
                    <option value="de">German (de)</option>
                    <option value="pt">Portuguese (pt)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Accent color</label>
                  <div className="flex items-center gap-2">
                    <input disabled={!canEdit} type="color" value={form.primary_color} onChange={(e) => setForm({ ...form, primary_color: e.target.value.toUpperCase() })} className="h-9 w-10 rounded border border-[#E3E3DE] p-0.5 bg-white" />
                    <input disabled={!canEdit} value={form.primary_color} onChange={(e) => setForm({ ...form, primary_color: e.target.value })} className="flex-1 h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 font-mono text-[12.5px]" />
                  </div>
                  <div className="mt-1.5 flex gap-1.5">
                    {COLOR_PRESETS.map((hex) => (
                      <button key={hex} type="button" disabled={!canEdit} onClick={() => setForm({ ...form, primary_color: hex })} className="h-5 w-5 rounded-[4px] border border-black/15 cursor-pointer" style={{ backgroundColor: hex }} />
                    ))}
                  </div>
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Position &amp; Retrieval</label>
                  <div className="grid grid-cols-2 gap-2">
                    <select disabled={!canEdit} value={form.position} onChange={(e) => setForm({ ...form, position: e.target.value as Chatbot["position"] })} className="h-9 rounded-[6px] border border-[#E3E3DE] px-2 text-[12.5px]">
                      <option value="bottom-right">Bottom right</option>
                      <option value="bottom-left">Bottom left</option>
                    </select>
                    <select disabled={!canEdit} value={form.retrieval_mode} onChange={(e) => setForm({ ...form, retrieval_mode: e.target.value as Chatbot["retrieval_mode"] })} className="h-9 rounded-[6px] border border-[#E3E3DE] px-2 text-[12.5px]">
                      <option value="hybrid">Hybrid (2-tier)</option>
                      <option value="deterministic">Deterministic only</option>
                    </select>
                  </div>
                </div>
              </div>

              <TextArea label="Welcome message" rows={2} value={form.welcome_message} disabled={!canEdit} onChange={(v) => setForm({ ...form, welcome_message: v })} />
              <TextArea label="Fallback message" rows={2} value={form.fallback_message} disabled={!canEdit} onChange={(v) => setForm({ ...form, fallback_message: v })} />
              <TextArea label="Clarification message (ambiguous/contradictory)" rows={2} value={form.clarification_message} disabled={!canEdit} onChange={(v) => setForm({ ...form, clarification_message: v })} />
              <TextArea label="Suggested questions (one per line, max 6)" rows={3} value={suggestionsText} disabled={!canEdit} onChange={setSuggestionsText} />

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 border-t border-[#F0F0EC]">
                <Field label="Allowed domains (comma-separated, empty=any)" value={domainsText} placeholder="docs.example.com, *.acme.com" disabled={!canEdit} onChange={setDomainsText} />
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[12px] font-medium text-[#18181B] mb-1">Session TTL (h)</label>
                    <input disabled={!canEdit} type="number" min={1} max={720} value={form.session_ttl_hours} onChange={(e) => setForm({ ...form, session_ttl_hours: Number(e.target.value) })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]" />
                  </div>
                  <div>
                    <label className="block text-[12px] font-medium text-[#18181B] mb-1">Escalate after</label>
                    <input disabled={!canEdit} type="number" min={1} max={10} value={form.escalation_after_fallbacks} onChange={(e) => setForm({ ...form, escalation_after_fallbacks: Number(e.target.value) })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]" />
                  </div>
                </div>
              </div>

              <label className="flex items-center gap-2 text-[12.5px] text-[#18181B]">
                <input disabled={!canEdit} type="checkbox" checked={form.escalation_enabled} onChange={(e) => setForm({ ...form, escalation_enabled: e.target.checked })} className="accent-[#0F5C5C]" />
                Enable human support escalation form inside widget
              </label>
            </div>

            {canEdit && (
              <div className="flex items-center justify-between border-t border-[#E3E3DE] bg-[#FAFAF8] px-5 py-3">
                {!form.is_default ? (
                  <button type="button" onClick={() => void handleDelete()} className="inline-flex h-8 items-center gap-1 rounded-[6px] border border-[#FECACA] bg-white px-3 text-[12.5px] font-medium text-[#991B1B] cursor-pointer">
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete bot
                  </button>
                ) : (
                  <span className="text-[11.5px] text-[#71717A]">Default workspace chatbot</span>
                )}
                <button type="submit" disabled={saving} className="h-8 rounded-[6px] bg-[#0F5C5C] px-4 text-[13px] font-medium text-white cursor-pointer disabled:opacity-50">
                  {saving ? "Saving..." : "Save builder config"}
                </button>
              </div>
            )}
          </form>

          {/* Live widget preview */}
          <aside className="lg:col-span-5 rounded-[8px] border border-[#E3E3DE] bg-white p-5 space-y-3">
            <div>
              <h3 className="text-[14px] font-semibold text-[#18181B]">Live Widget Preview</h3>
              <p className="text-[12px] text-[#71717A]">Theme: {form.theme_mode} · Font: {form.font_family} · {form.position}</p>
            </div>
            <div className={`flex flex-col gap-3 rounded-[8px] border border-[#E3E3DE] p-4 ${darkPreview ? "bg-[#111113]" : "bg-[#F7F7F5]"} ${form.position === "bottom-left" ? "items-start" : "items-end"}`}>
              <div className={`w-full max-w-[320px] rounded-[10px] border overflow-hidden shadow-[0_8px_24px_rgba(24,24,27,0.12)] ${darkPreview ? "bg-[#18181B] border-[#2E2E33] text-[#F4F4F5]" : "bg-white border-[#E3E3DE] text-[#18181B]"}`}>
                <div className="flex items-center gap-2.5 px-3.5 py-2.5 text-white" style={{ backgroundColor: form.primary_color }}>
                  <div className="h-6 w-6 rounded-[5px] bg-white/18 flex items-center justify-center overflow-hidden">
                    {form.logo_url ? <img src={form.logo_url} alt="" className="h-full w-full object-cover" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                  </div>
                  <div className="min-w-0">
                    <div className="text-[12.5px] font-semibold truncate">{form.bot_name}</div>
                    <div className="text-[10.5px] opacity-85">Evidence-grounded answers only</div>
                  </div>
                </div>
                <div className="p-3 space-y-2 text-[12px]">
                  <div className={`rounded-[7px] border px-2.5 py-2 ${darkPreview ? "bg-[#1F1F23] border-[#2E2E33]" : "bg-white border-[#E3E3DE]"}`}>
                    {form.welcome_message}
                  </div>
                  {suggestionsText.split("\n").filter((s) => s.trim()).slice(0, 2).length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {suggestionsText.split("\n").filter((s) => s.trim()).slice(0, 2).map((s) => (
                        <span key={s} className={`rounded-[5px] border px-2 py-0.5 text-[11px] ${darkPreview ? "border-[#3F3F46] text-[#D4D4D8]" : "border-[#E3E3DE] bg-white text-[#52525B]"}`}>
                          {s}
                        </span>
                      ))}
                    </div>
                  )}
                  <div className={`rounded-[7px] border px-2.5 py-2 text-[11.5px] ${darkPreview ? "bg-[#2E2411] border-[#785513] text-[#FCD34D]" : "bg-[#FFFBEB] border-[#FDE68A] text-[#78350F]"}`}>
                    {form.fallback_message}
                  </div>
                </div>
              </div>
              <div className="inline-flex h-10 items-center gap-2 rounded-full px-4 text-[12.5px] font-medium text-white shadow" style={{ backgroundColor: form.primary_color }}>
                <MessageSquare className="h-4 w-4" />
                <span>{form.launcher_label}</span>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

function Field({ label, value, placeholder, disabled, onChange }: { label: string; value: string; placeholder?: string; disabled?: boolean; onChange: (v: string) => void }) {
  return (
    <div>
      <label className="block text-[12px] font-medium text-[#18181B] mb-1">{label}</label>
      <input
        disabled={disabled}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full h-9 rounded-[6px] border border-[#E3E3DE] bg-white px-2.5 text-[13px] disabled:bg-[#FAFAF8] focus:outline-none focus:border-[#0F5C5C]"
      />
    </div>
  );
}

function TextArea({ label, rows, value, disabled, onChange }: { label: string; rows: number; value: string; disabled?: boolean; onChange: (v: string) => void }) {
  return (
    <div>
      <label className="block text-[12px] font-medium text-[#18181B] mb-1">{label}</label>
      <textarea
        disabled={disabled}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-[6px] border border-[#E3E3DE] bg-white px-2.5 py-2 text-[13px] disabled:bg-[#FAFAF8] focus:outline-none focus:border-[#0F5C5C]"
      />
    </div>
  );
}
