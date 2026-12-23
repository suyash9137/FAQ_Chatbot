import { useEffect, useState, type FormEvent } from "react";
import { X, Copy, Check, Trash2, Pencil, AlertCircle, History, RotateCcw } from "lucide-react";
import type { FAQ, FAQPayload, FAQStatus, KnowledgeRevision, LangCode } from "../lib/types";
import { api, ApiError } from "../lib/api";
import { Badge, StatusBadge } from "./Badge";

export type DrawerMode = "create" | "edit" | "view";

export function FaqDrawer({
  open,
  mode,
  faq,
  chatbotId,
  categories,
  saving,
  error,
  initialDraft,
  onClose,
  onSwitchToEdit,
  onRequestDelete,
  onSave,
  onRestored,
}: {
  open: boolean;
  mode: DrawerMode;
  faq: FAQ | null;
  chatbotId: string;
  categories: string[];
  saving: boolean;
  error: string | null;
  initialDraft?: { question?: string; keywords?: string[] } | null;
  onClose: () => void;
  onSwitchToEdit: () => void;
  onRequestDelete: (faq: FAQ) => void;
  onSave: (payload: FAQPayload) => void;
  onRestored: () => void;
}) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [category, setCategory] = useState("General");
  const [keywordsText, setKeywordsText] = useState("");
  const [status, setStatus] = useState<FAQStatus>("published");
  const [language, setLanguage] = useState<LangCode>("en");
  const [sourceUrl, setSourceUrl] = useState("");
  const [changeNote, setChangeNote] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState(false);
  const [revisions, setRevisions] = useState<KnowledgeRevision[]>([]);
  const [showRevs, setShowRevs] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLocalError(null);
    setCopiedId(false);
    setShowRevs(false);
    setRevisions([]);
    setChangeNote("");
    if (mode === "create" || !faq) {
      setQuestion(initialDraft?.question || "");
      setAnswer("");
      setCategory(categories[0] || "General");
      setKeywordsText((initialDraft?.keywords || []).join(", "));
      setStatus(initialDraft ? "draft" : "published");
      setLanguage("en");
      setSourceUrl("");
    } else {
      setQuestion(faq.question);
      setAnswer(faq.answer);
      setCategory(faq.category);
      setKeywordsText(faq.keywords.join(", "));
      setStatus(faq.status);
      setLanguage(faq.language);
      setSourceUrl(faq.source_url || "");
    }
  }, [open, mode, faq, categories, initialDraft]);

  if (!open) return null;

  async function toggleRevisions() {
    if (!faq) return;
    const next = !showRevs;
    setShowRevs(next);
    if (next && revisions.length === 0) {
      try {
        setRevisions(await api.listRevisions(faq.id));
      } catch {
        setLocalError("Could not load revision history.");
      }
    }
  }

  async function handleRestore(version: number) {
    if (!faq) return;
    try {
      await api.restoreRevision(faq.id, version);
      onRestored();
      onClose();
    } catch (err) {
      setLocalError(err instanceof ApiError ? err.message : "Restore failed.");
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (question.trim().length < 3) {
      setLocalError("Question must be at least 3 characters.");
      return;
    }
    if (!answer.trim()) {
      setLocalError("Answer is required.");
      return;
    }
    const keywords = keywordsText
      .split(",")
      .map((k) => k.trim())
      .filter(Boolean);
    if (keywords.length > 25) {
      setLocalError("Maximum 25 keywords allowed.");
      return;
    }
    setLocalError(null);
    onSave({
      chatbot_id: chatbotId || undefined,
      question: question.trim(),
      answer: answer.trim(),
      category: category.trim() || "General",
      keywords,
      is_active: status === "published",
      status,
      language,
      source_url: sourceUrl.trim() || null,
      change_note: changeNote.trim() || null,
    });
  }

  async function copyFaqId() {
    if (!faq) return;
    try {
      await navigator.clipboard.writeText(faq.id);
      setCopiedId(true);
      setTimeout(() => setCopiedId(false), 1600);
    } catch {
      // ignore
    }
  }

  const displayError = localError || error;
  const heading =
    mode === "create" ? "New knowledge entry" : mode === "edit" ? "Edit FAQ entry" : "FAQ details & history";

  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true">
      <div className="fixed inset-0 bg-[#18181B]/30" onClick={onClose} />
      <div className="relative z-10 flex h-full w-full max-w-[520px] flex-col border-l border-[#E3E3DE] bg-white shadow-[0_12px_32px_rgba(24,24,27,0.14)]">
        <div className="flex h-[54px] shrink-0 items-center justify-between border-b border-[#E3E3DE] px-5">
          <h2 className="text-[15px] font-semibold text-[#18181B]">{heading}</h2>
          <button type="button" onClick={onClose} className="rounded-[6px] p-1 text-[#71717A] hover:bg-[#F0F0EC] cursor-pointer">
            <X className="h-4 w-4" />
          </button>
        </div>

        {mode === "view" && faq ? (
          <>
            <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <StatusBadge status={faq.status} />
                  <Badge variant="neutral">{faq.category}</Badge>
                  <Badge variant="neutral">{faq.language.toUpperCase()}</Badge>
                  <Badge variant="accent">v{faq.version}</Badge>
                </div>
                <button
                  type="button"
                  onClick={copyFaqId}
                  className="inline-flex items-center gap-1 rounded-[5px] border border-[#E3E3DE] bg-[#F7F7F5] px-2 py-1 text-[11px] font-mono text-[#52525B] cursor-pointer"
                >
                  {copiedId ? <Check className="h-3 w-3 text-[#166534]" /> : <Copy className="h-3 w-3" />}
                  {faq.id.slice(0, 8)}
                </button>
              </div>

              <div>
                <div className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">Question</div>
                <p className="mt-1 text-[15px] font-medium text-[#18181B]">{faq.question}</p>
                <p className="mt-1 text-[11.5px] font-mono text-[#71717A]">normalized: {faq.normalized_question}</p>
              </div>

              <div>
                <div className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">Verbatim Answer</div>
                <div className="mt-1.5 rounded-[8px] border border-[#E3E3DE] border-l-[3px] border-l-[#0F5C5C] bg-[#FAFAF8] p-3.5 text-[13.5px] leading-6 text-[#18181B] whitespace-pre-wrap">
                  {faq.answer}
                </div>
              </div>

              <div>
                <div className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">Keywords</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {faq.keywords.length === 0 ? (
                    <span className="text-[12.5px] text-[#71717A]">None configured</span>
                  ) : (
                    faq.keywords.map((kw) => <Badge key={kw}>{kw}</Badge>)
                  )}
                </div>
              </div>

              <div className="border-t border-[#E3E3DE] pt-3">
                <button
                  type="button"
                  onClick={() => void toggleRevisions()}
                  className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-[#0F5C5C] hover:underline cursor-pointer"
                >
                  <History className="h-3.5 w-3.5" />
                  {showRevs ? "Hide version history" : "View version history"}
                </button>
                {showRevs && (
                  <div className="mt-3 space-y-2">
                    {revisions.map((r) => (
                      <div key={r.id} className="rounded-[6px] border border-[#E3E3DE] bg-[#FAFAF8] p-3 text-[12px]">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-medium text-[#18181B]">
                            v{r.version} · {r.action}
                          </span>
                          {r.version !== faq.version && (
                            <button
                              type="button"
                              onClick={() => void handleRestore(r.version)}
                              className="inline-flex items-center gap-1 text-[#0F5C5C] hover:underline cursor-pointer"
                            >
                              <RotateCcw className="h-3 w-3" />
                              Restore
                            </button>
                          )}
                        </div>
                        <p className="mt-1 text-[#52525B] line-clamp-2">{r.answer_snapshot}</p>
                        <div className="mt-1 text-[11px] text-[#71717A]">
                          {r.changed_by_label} · {new Date(r.created_at).toLocaleString()}
                          {r.change_note ? ` · ${r.change_note}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
            <div className="flex shrink-0 items-center justify-between border-t border-[#E3E3DE] bg-[#FAFAF8] px-5 py-3">
              <button
                type="button"
                onClick={() => onRequestDelete(faq)}
                className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#FECACA] bg-white px-3 text-[13px] font-medium text-[#991B1B] hover:bg-[#FEF2F2] cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </button>
              <button
                type="button"
                onClick={onSwitchToEdit}
                className="inline-flex h-8 items-center gap-1.5 rounded-[6px] bg-[#0F5C5C] px-3.5 text-[13px] font-medium text-white hover:bg-[#0B4747] cursor-pointer"
              >
                <Pencil className="h-3.5 w-3.5" />
                Edit FAQ
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={handleSubmit} className="flex flex-1 flex-col overflow-hidden">
            <div className="flex-1 overflow-y-auto px-5 py-5 space-y-4">
              {displayError && (
                <div className="flex items-start gap-2 rounded-[6px] border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-[12.5px] text-[#991B1B]">
                  <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{displayError}</span>
                </div>
              )}

              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Question *</label>
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  maxLength={500}
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Verbatim Answer *</label>
                <textarea
                  rows={5}
                  value={answer}
                  onChange={(e) => setAnswer(e.target.value)}
                  maxLength={4000}
                  className="w-full rounded-[6px] border border-[#E3E3DE] px-3 py-2 text-[13px] leading-5 focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Status</label>
                  <select
                    value={status}
                    onChange={(e) => setStatus(e.target.value as FAQStatus)}
                    className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                  >
                    <option value="published">Published (live)</option>
                    <option value="draft">Draft</option>
                    <option value="pending_review">Pending review</option>
                    <option value="archived">Archived</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-[#18181B] mb-1">Language</label>
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value as LangCode)}
                    className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                  >
                    <option value="en">English (en)</option>
                    <option value="es">Spanish (es)</option>
                    <option value="fr">French (fr)</option>
                    <option value="de">German (de)</option>
                    <option value="pt">Portuguese (pt)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Category</label>
                <input
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  list="faq-cat-list"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
                <datalist id="faq-cat-list">
                  {Array.from(new Set(["General", "Getting Started", "Billing", "Shipping & Returns", "Security & Privacy", ...categories])).map((c) => (
                    <option key={c} value={c} />
                  ))}
                </datalist>
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Keywords (comma-separated)</label>
                <input
                  value={keywordsText}
                  onChange={(e) => setKeywordsText(e.target.value)}
                  placeholder="refund, money back"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Source URL (optional provenance)</label>
                <input
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://docs.example.com/refunds"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Change note (optional)</label>
                <input
                  value={changeNote}
                  onChange={(e) => setChangeNote(e.target.value)}
                  placeholder="Updated refund window after legal review"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
            </div>
            <div className="flex shrink-0 items-center justify-end gap-2 border-t border-[#E3E3DE] bg-[#FAFAF8] px-5 py-3">
              <button type="button" onClick={onClose} className="h-8 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[13px] cursor-pointer">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="h-8 rounded-[6px] bg-[#0F5C5C] px-4 text-[13px] font-medium text-white cursor-pointer disabled:opacity-50">
                {saving ? "Saving..." : mode === "create" ? "Create entry" : "Save version"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
