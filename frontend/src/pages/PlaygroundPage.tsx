import { useEffect, useRef, useState, type FormEvent } from "react";
import { Send, ShieldCheck, AlertTriangle, RotateCcw, ThumbsUp, ThumbsDown, LifeBuoy } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { Chatbot, ChatResponse, PageId } from "../lib/types";
import { formatMs, shortId } from "../lib/format";
import { Badge, MatchTypeBadge } from "../components/Badge";

interface PlaygroundMessage {
  id: string;
  role: "user" | "assistant" | "welcome" | "error";
  content: string;
  response?: ChatResponse;
  feedback?: "positive" | "negative";
}

export function PlaygroundPage({
  activeBot,
  resetSignal,
  onNavigate,
  onChatSent,
  onToast,
}: {
  activeBot: Chatbot | null;
  resetSignal: number;
  onNavigate: (page: PageId) => void;
  onChatSent: () => void;
  onToast: (msg: string, tone: "success" | "error") => void;
}) {
  const welcomeText = activeBot?.welcome_message || "Hi! Ask a question covered in our approved knowledge base.";
  const [messages, setMessages] = useState<PlaygroundMessage[]>([{ id: "welcome", role: "welcome", content: welcomeText }]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [selected, setSelected] = useState<ChatResponse | null>(null);
  const [input, setInput] = useState("");
  const [language, setLanguage] = useState<string>(activeBot?.default_language || "en");
  const [sending, setSending] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMessages([{ id: "welcome", role: "welcome", content: welcomeText }]);
    setSessionId(null);
    setSelected(null);
    setLanguage(activeBot?.default_language || "en");
  }, [activeBot?.id, welcomeText, resetSignal]);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, sending]);

  async function submitQuestion(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setInput("");
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", content: trimmed }]);
    setSending(true);
    try {
      const res = await api.sendChatMessage({
        message: trimmed,
        session_id: sessionId,
        widget_key: activeBot?.widget_key,
        channel: "playground",
        language,
      });
      setSessionId(res.session_id);
      setSelected(res);
      setMessages((prev) => [...prev, { id: res.message_id, role: "assistant", content: res.answer, response: res }]);
      onChatSent();
    } catch (err) {
      setMessages((prev) => [...prev, { id: `err-${Date.now()}`, role: "error", content: err instanceof ApiError ? err.message : "Request failed." }]);
    } finally {
      setSending(false);
    }
  }

  async function handleFeedback(msg: PlaygroundMessage, rating: "positive" | "negative") {
    if (!msg.response || !sessionId) return;
    try {
      await api.submitFeedback(msg.response.message_id, { widget_key: activeBot?.widget_key, session_id: sessionId, rating });
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, feedback: rating } : m)));
      onToast(`Recorded ${rating} feedback.`, "success");
      onChatSent();
    } catch {
      onToast("Feedback failed.", "error");
    }
  }

  async function escalate() {
    try {
      await api.createHandoff({
        widget_key: activeBot?.widget_key,
        session_id: sessionId,
        subject: "Playground escalation test",
        message: selected ? `Escalated after response: ${selected.match_type}` : "Manual playground escalation",
        trigger_reason: "user_requested",
      });
      onToast("Saved escalation ticket in Support Queue.", "success");
      onChatSent();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not escalate.", "error");
    }
  }

  const samples = activeBot?.suggested_questions?.length
    ? activeBot.suggested_questions
    : ["What is your refund policy?", "Can I get my money back?", "When are you open?", "What is the weather in Tokyo?"];

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <section className="lg:col-span-7 flex flex-col rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden h-[600px]">
        <div className="flex items-center justify-between px-4 py-3 text-white shrink-0" style={{ backgroundColor: activeBot?.primary_color || "#0F5C5C" }}>
          <div className="flex items-center gap-2.5">
            <div className="h-7 w-7 rounded-[6px] bg-white/15 flex items-center justify-center"><ShieldCheck className="h-4 w-4" /></div>
            <div>
              <div className="text-[13.5px] font-semibold leading-tight">{activeBot?.bot_name || "CiteFAQ Assistant"}</div>
              <div className="text-[11px] opacity-85">Mode: {activeBot?.retrieval_mode || "hybrid"} · v{activeBot?.config_version || 1}</div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <select value={language} onChange={(e) => setLanguage(e.target.value)} className="h-7 rounded-[5px] bg-white/15 px-1.5 text-[11.5px] text-white outline-none">
              {["en", "es", "fr", "de", "pt"].map((l) => <option key={l} value={l} className="text-[#18181B]">{l.toUpperCase()}</option>)}
            </select>
            <button type="button" onClick={() => { setMessages([{ id: "welcome", role: "welcome", content: welcomeText }]); setSessionId(null); setSelected(null); }} className="inline-flex h-7 items-center gap-1 rounded-[5px] bg-white/15 px-2 text-[11.5px] cursor-pointer">
              <RotateCcw className="h-3 w-3" /> Clear
            </button>
          </div>
        </div>

        <div ref={scrollRef} className="flex-1 overflow-y-auto bg-[#F7F7F5] p-4 space-y-3">
          {messages.map((msg) => {
            if (msg.role === "user") {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[82%] rounded-[8px] rounded-br-[3px] px-3.5 py-2 text-[13.5px] text-white whitespace-pre-wrap" style={{ backgroundColor: activeBot?.primary_color || "#0F5C5C" }}>
                    {msg.content}
                  </div>
                </div>
              );
            }
            if (msg.role === "welcome" || msg.role === "error") {
              return (
                <div key={msg.id} className="flex justify-start">
                  <div className={`max-w-[86%] rounded-[8px] border px-3.5 py-2.5 text-[13px] ${msg.role === "error" ? "bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]" : "bg-white border-[#E3E3DE] text-[#18181B]"}`}>
                    {msg.content}
                  </div>
                </div>
              );
            }

            const resp = msg.response;
            const isClarify = resp?.match_type === "clarification";
            const isFallback = Boolean(resp?.is_fallback);
            return (
              <div key={msg.id} className="flex flex-col items-start max-w-[92%] gap-1">
                <div
                  onClick={() => resp && setSelected(resp)}
                  className={`w-full rounded-[8px] border px-3.5 py-2.5 text-[13.5px] leading-5 cursor-pointer ${
                    isClarify
                      ? "bg-[#EFF6FF] border-[#BFDBFE] border-l-[3px] border-l-[#2563EB] text-[#1E3A8A]"
                      : isFallback
                      ? "bg-[#FFFBEB] border-[#FDE68A] border-l-[3px] border-l-[#D97706] text-[#78350F]"
                      : "bg-white border-[#E3E3DE] border-l-[3px] border-l-[#0F5C5C] text-[#18181B]"
                  }`}
                >
                  <div className="whitespace-pre-wrap">{msg.content}</div>
                  {resp && (
                    <div className="mt-2 pt-2 border-t border-black/5 flex flex-wrap items-center gap-2 text-[11px]">
                      <MatchTypeBadge matchType={resp.match_type} isFallback={resp.is_fallback} />
                      <span className="font-mono text-[#71717A] tabular-nums">{formatMs(resp.metrics.retrieval_ms)}</span>
                      <div className="ml-auto flex items-center gap-1">
                        <button type="button" onClick={(e) => { e.stopPropagation(); void handleFeedback(msg, "positive"); }} className={`p-1 rounded border cursor-pointer ${msg.feedback === "positive" ? "border-[#166534] text-[#166534]" : "border-[#E3E3DE] text-[#71717A]"}`} aria-label="Thumbs up"><ThumbsUp className="h-3 w-3" /></button>
                        <button type="button" onClick={(e) => { e.stopPropagation(); void handleFeedback(msg, "negative"); }} className={`p-1 rounded border cursor-pointer ${msg.feedback === "negative" ? "border-[#991B1B] text-[#991B1B]" : "border-[#E3E3DE] text-[#71717A]"}`} aria-label="Thumbs down"><ThumbsDown className="h-3 w-3" /></button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
          {sending && <div className="text-[12.5px] text-[#71717A]">Running layered retrieval &amp; verification...</div>}
        </div>

        <div className="border-t border-[#F0F0EC] bg-[#FAFAF8] px-3 py-2 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-[#71717A]">Try:</span>
          {samples.slice(0, 4).map((p) => (
            <button key={p} type="button" onClick={() => void submitQuestion(p)} className="rounded-[5px] border border-[#E3E3DE] bg-white px-2.5 py-1 text-[11.5px] text-[#52525B] hover:text-[#18181B] cursor-pointer">
              {p}
            </button>
          ))}
        </div>

        <form onSubmit={(e: FormEvent) => { e.preventDefault(); void submitQuestion(input); }} className="flex items-center gap-2 border-t border-[#E3E3DE] bg-white p-3 shrink-0">
          <input value={input} onChange={(e) => setInput(e.target.value)} maxLength={800} placeholder="Test exact, keyword, semantic, or out-of-scope questions..." className="flex-1 h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]" />
          <button type="submit" disabled={sending || !input.trim()} className="inline-flex h-9 w-9 items-center justify-center rounded-[6px] bg-[#0F5C5C] text-white cursor-pointer disabled:opacity-45"><Send className="h-4 w-4" /></button>
        </form>
      </section>

      <aside className="lg:col-span-5 rounded-[8px] border border-[#E3E3DE] bg-white p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#F0F0EC] pb-3">
          <div>
            <h2 className="text-[14px] font-semibold text-[#18181B]">Evidence &amp; Grounding Inspector</h2>
            <p className="text-[12px] text-[#71717A]">Traceable citations &amp; retrieval timing</p>
          </div>
          {selected && <MatchTypeBadge matchType={selected.match_type} isFallback={selected.is_fallback} />}
        </div>

        {!selected ? (
          <p className="py-8 text-center text-[13px] text-[#71717A]">Send a message to inspect confidence, citations, and verification state.</p>
        ) : (
          <div className="space-y-4 text-[13px]">
            <div className={`rounded-[6px] border p-3 flex items-start gap-2 ${selected.contradiction_detected ? "bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]" : selected.is_fallback ? "bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]" : "bg-[#ECFDF3] border-[#BBF7D0] text-[#166534]"}`}>
              {selected.is_fallback ? <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" /> : <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />}
              <div>
                <div className="font-medium">
                  {selected.contradiction_detected
                    ? "Contradiction Detected — Clarification Issued"
                    : selected.is_fallback
                    ? "Fallback Enforced"
                    : "Verified Verbatim Source"}
                </div>
                <div className="text-[12px] mt-0.5 opacity-90">
                  {selected.fallback_reason ? `Reason: ${selected.fallback_reason}` : "Passed tenant, freshness, and verbatim checks."}
                </div>
              </div>
            </div>

            <dl className="divide-y divide-[#F0F0EC]">
              <Row label="Match Tier" value={selected.match_type} />
              <Row label="Confidence Score" value={selected.match_score !== null ? selected.match_score.toFixed(4) : "—"} />
              <Row label="Retrieval Latency" value={formatMs(selected.metrics.retrieval_ms)} />
              <Row label="Total API Latency" value={formatMs(selected.metrics.total_ms)} />
              <Row label="Language" value={selected.language.toUpperCase()} />
              <Row label="Session" value={shortId(selected.session_id)} />
            </dl>

            <div>
              <div className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A] mb-2">Citations ({selected.citations.length})</div>
              {selected.citations.length === 0 ? (
                <p className="text-[12.5px] text-[#71717A]">No source cited for fallback/clarification.</p>
              ) : (
                <div className="space-y-2">
                  {selected.citations.map((c) => (
                    <div key={c.id} className="rounded-[6px] border border-[#E3E3DE] bg-[#FAFAF8] p-3 text-[12px]">
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <Badge>{c.source_type}</Badge>
                        <span className="font-mono text-[#71717A]">v{c.version || 1} · {shortId(c.id)}</span>
                      </div>
                      <div className="font-medium text-[#18181B]">{c.title}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="pt-2 border-t border-[#F0F0EC] flex items-center justify-between">
              <button type="button" onClick={() => void escalate()} className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-[#0F5C5C] hover:underline cursor-pointer">
                <LifeBuoy className="h-3.5 w-3.5" /> Test escalation ticket
              </button>
              <button type="button" onClick={() => onNavigate("handoffs")} className="text-[12px] text-[#52525B] hover:text-[#18181B] cursor-pointer">
                View queue
              </button>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between py-2">
      <dt className="text-[#71717A]">{label}</dt>
      <dd className="font-mono text-[12.5px] font-medium text-[#18181B] tabular-nums">{value}</dd>
    </div>
  );
}
