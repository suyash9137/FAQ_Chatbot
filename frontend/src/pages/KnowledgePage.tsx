import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Search, Plus, Eye, Pencil, Trash2, Upload, Download, Globe, RefreshCw, AlertTriangle, Check, X } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { FAQ, FAQPayload, KnowledgeChunk, KnowledgeSource } from "../lib/types";
import { shortId } from "../lib/format";
import { Badge, StatusBadge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";
import { FaqDrawer, type DrawerMode } from "../components/FaqDrawer";
import { ConfirmDialog } from "../components/ConfirmDialog";

export function KnowledgePage({
  selectedBotId,
  canEdit,
  createSignal,
  draftFromGap,
  onClearGapDraft,
  onToast,
  onChanged,
}: {
  selectedBotId: string;
  canEdit: boolean;
  createSignal: number;
  draftFromGap: { question: string; keywords: string[] } | null;
  onClearGapDraft: () => void;
  onToast: (message: string, tone: "success" | "error") => void;
  onChanged: () => void;
}) {
  const [tab, setTab] = useState<"faqs" | "sources">("faqs");
  const [items, setItems] = useState<FAQ[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [total, setTotal] = useState(0);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerMode, setDrawerMode] = useState<DrawerMode>("create");
  const [activeFaq, setActiveFaq] = useState<FAQ | null>(null);
  const [saving, setSaving] = useState(false);
  const [drawerError, setDrawerError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<FAQ | null>(null);

  const [crawlUrl, setCrawlUrl] = useState("");
  const [crawlPages, setCrawlPages] = useState(1);
  const [ingesting, setIngesting] = useState(false);
  const [previewChunks, setPreviewChunks] = useState<{ source: KnowledgeSource; chunks: KnowledgeChunk[] } | null>(null);

  const loadFaqs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listFaqs({
        chatbot_id: selectedBotId || undefined,
        search,
        category: categoryFilter,
        status: statusFilter,
      });
      setItems(res.items);
      setTotal(res.total);
      setCategories(res.categories);
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Failed to load FAQs.", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedBotId, search, categoryFilter, statusFilter, onToast]);

  const loadSources = useCallback(async () => {
    try {
      setSources(await api.listSources(selectedBotId || undefined));
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Failed to load knowledge sources.", "error");
    }
  }, [selectedBotId, onToast]);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadFaqs();
      void loadSources();
    }, 120);
    return () => clearTimeout(t);
  }, [loadFaqs, loadSources]);

  useEffect(() => {
    if (createSignal > 0) {
      setTab("faqs");
      setActiveFaq(null);
      setDrawerMode("create");
      setDrawerError(null);
      setDrawerOpen(true);
    }
  }, [createSignal]);

  useEffect(() => {
    if (draftFromGap) {
      setTab("faqs");
      setActiveFaq(null);
      setDrawerMode("create");
      setDrawerError(null);
      setDrawerOpen(true);
    }
  }, [draftFromGap]);

  async function handleSave(payload: FAQPayload) {
    setSaving(true);
    setDrawerError(null);
    try {
      if (drawerMode === "create") {
        await api.createFaq(payload);
        onToast("FAQ entry created.", "success");
      } else if (activeFaq) {
        await api.updateFaq(activeFaq.id, payload);
        onToast("FAQ updated (new revision saved).", "success");
      }
      setDrawerOpen(false);
      onClearGapDraft();
      await loadFaqs();
      onChanged();
    } catch (err) {
      setDrawerError(err instanceof ApiError ? err.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    try {
      await api.deleteFaq(deleteTarget.id);
      onToast("FAQ deleted.", "success");
      setDeleteTarget(null);
      setDrawerOpen(false);
      await loadFaqs();
      onChanged();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Delete failed.", "error");
    }
  }

  async function handleExportCsv() {
    try {
      const csv = await api.exportCsv(selectedBotId || undefined);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "citefaq-export.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Export failed.", "error");
    }
  }

  async function handleCsvUpload(file: File | undefined) {
    if (!file) return;
    setIngesting(true);
    try {
      const res = await api.importCsv(file, selectedBotId || undefined);
      onToast(`Imported ${res.created_pending_review} FAQs to pending review (${res.skipped_duplicates} duplicates skipped).`, "success");
      await loadFaqs();
      await loadSources();
      onChanged();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "CSV import failed.", "error");
    } finally {
      setIngesting(false);
    }
  }

  async function handleDocUpload(file: File | undefined) {
    if (!file) return;
    setIngesting(true);
    try {
      const src = await api.uploadDocument(file, selectedBotId || undefined);
      onToast(
        src.injection_risk
          ? `Uploaded "${src.title}" to review queue — WARNING: suspicious prompt pattern flagged!`
          : `Uploaded "${src.title}" (${src.chunks_count} chunks) pending human review.`,
        "success"
      );
      await loadSources();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Upload failed.", "error");
    } finally {
      setIngesting(false);
    }
  }

  async function handleUrlIngest(e: FormEvent) {
    e.preventDefault();
    if (!crawlUrl.trim()) return;
    setIngesting(true);
    try {
      const src = await api.ingestUrl({ url: crawlUrl.trim(), chatbot_id: selectedBotId || undefined, max_pages: crawlPages });
      setCrawlUrl("");
      onToast(`Crawled "${src.title}" (${src.chunks_count} chunks) into review queue.`, "success");
      await loadSources();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "URL crawl blocked or failed.", "error");
    } finally {
      setIngesting(false);
    }
  }

  async function handleReview(source: KnowledgeSource, decision: "approve" | "reject" | "archive") {
    try {
      await api.reviewSource(source.id, decision);
      onToast(`Source marked ${decision}.`, "success");
      await loadSources();
      await loadFaqs();
      onChanged();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Review failed.", "error");
    }
  }

  async function handleReindex() {
    try {
      const res = await api.reindex(selectedBotId || undefined);
      onToast(`Re-indexed PostgreSQL FTS (${res.faqs_indexed} FAQs, ${res.chunks_indexed} chunks).`, "success");
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Re-index failed.", "error");
    }
  }

  const pendingCount = sources.filter((s) => s.status === "pending_review").length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E3E3DE]">
        <div className="flex gap-1">
          <button type="button" onClick={() => setTab("faqs")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "faqs" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>
            FAQs ({total})
          </button>
          <button type="button" onClick={() => setTab("sources")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "sources" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>
            Ingestion &amp; Review Queue {pendingCount > 0 ? `(${pendingCount})` : ""}
          </button>
        </div>

        <div className="flex items-center gap-2 pb-1.5">
          <button type="button" onClick={() => void handleExportCsv()} className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#E3E3DE] bg-white px-2.5 text-[12px] text-[#52525B] hover:bg-[#F7F7F5] cursor-pointer">
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
          {canEdit && (
            <button type="button" onClick={() => void handleReindex()} className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#E3E3DE] bg-white px-2.5 text-[12px] text-[#52525B] hover:bg-[#F7F7F5] cursor-pointer">
              <RefreshCw className="h-3.5 w-3.5" /> Re-index FTS
            </button>
          )}
        </div>
      </div>

      {tab === "faqs" ? (
        <>
          <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#71717A]" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search question, answer, keywords..." className="w-full h-9 rounded-[6px] border border-[#E3E3DE] bg-white pl-9 pr-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]" />
            </div>
            <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="h-9 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[13px]">
              <option value="">All categories</option>
              {categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-9 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[13px]">
              <option value="">All statuses</option>
              <option value="published">Published</option>
              <option value="pending_review">Pending review</option>
              <option value="draft">Draft</option>
              <option value="archived">Archived</option>
            </select>
          </div>

          <div className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
            {loading ? (
              <div className="p-8 text-center text-[13px] text-[#71717A]">Loading knowledge entries...</div>
            ) : items.length === 0 ? (
              <EmptyState
                icon={<Plus className="h-4.5 w-4.5" />}
                title="No FAQs match"
                description="Add a manual FAQ or import a CSV/document from the Ingestion tab."
                action={canEdit ? (
                  <button type="button" onClick={() => { setActiveFaq(null); setDrawerMode("create"); setDrawerOpen(true); }} className="h-8 rounded-[6px] bg-[#0F5C5C] px-3.5 text-[13px] font-medium text-white cursor-pointer">
                    New FAQ
                  </button>
                ) : undefined}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-[#FAFAF8] border-b border-[#E3E3DE] text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">
                      <th className="py-2.5 px-5">Question</th>
                      <th className="py-2.5 px-4">Status</th>
                      <th className="py-2.5 px-4">Category</th>
                      <th className="py-2.5 px-4">Ver / Lang</th>
                      <th className="py-2.5 px-5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0F0EC] text-[13px]">
                    {items.map((faq) => (
                      <tr key={faq.id} className="hover:bg-[#FAFAF8]">
                        <td className="py-3 px-5 max-w-[360px]">
                          <button type="button" onClick={() => { setActiveFaq(faq); setDrawerMode("view"); setDrawerOpen(true); }} className="font-medium text-[#18181B] hover:text-[#0F5C5C] cursor-pointer text-left truncate block w-full">
                            {faq.question}
                          </button>
                          <div className="text-[12px] text-[#71717A] truncate">{faq.answer}</div>
                        </td>
                        <td className="py-3 px-4"><StatusBadge status={faq.status} /></td>
                        <td className="py-3 px-4"><Badge>{faq.category}</Badge></td>
                        <td className="py-3 px-4 font-mono text-[12px] text-[#71717A] whitespace-nowrap">v{faq.version} · {faq.language}</td>
                        <td className="py-3 px-5 text-right whitespace-nowrap">
                          <button type="button" onClick={() => { setActiveFaq(faq); setDrawerMode("view"); setDrawerOpen(true); }} className="p-1.5 text-[#71717A] hover:text-[#18181B] cursor-pointer" title="View & history"><Eye className="h-3.5 w-3.5 inline" /></button>
                          {canEdit && (
                            <>
                              <button type="button" onClick={() => { setActiveFaq(faq); setDrawerMode("edit"); setDrawerOpen(true); }} className="p-1.5 text-[#71717A] hover:text-[#18181B] cursor-pointer" title="Edit"><Pencil className="h-3.5 w-3.5 inline" /></button>
                              <button type="button" onClick={() => setDeleteTarget(faq)} className="p-1.5 text-[#71717A] hover:text-[#991B1B] cursor-pointer" title="Delete"><Trash2 className="h-3.5 w-3.5 inline" /></button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : (
        <div className="space-y-5">
          {canEdit && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 space-y-2">
                <div className="text-[13px] font-semibold text-[#18181B] flex items-center gap-1.5"><Upload className="h-4 w-4 text-[#0F5C5C]" /> Bulk CSV Import</div>
                <p className="text-[12px] text-[#71717A]">Requires <code>question,answer</code> columns. Enters <strong>pending review</strong> before going live.</p>
                <input type="file" accept=".csv" disabled={ingesting} onChange={(e) => void handleCsvUpload(e.target.files?.[0])} className="block w-full text-[12px] text-[#52525B]" />
              </div>

              <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 space-y-2">
                <div className="text-[13px] font-semibold text-[#18181B] flex items-center gap-1.5"><Upload className="h-4 w-4 text-[#0F5C5C]" /> Document Upload</div>
                <p className="text-[12px] text-[#71717A]">Supports <code>.txt .md .csv .json .html</code> (max 2 MB). Scanned for prompt-injection risks.</p>
                <input type="file" accept=".txt,.md,.csv,.json,.html,.htm" disabled={ingesting} onChange={(e) => void handleDocUpload(e.target.files?.[0])} className="block w-full text-[12px] text-[#52525B]" />
              </div>

              <form onSubmit={handleUrlIngest} className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 space-y-2">
                <div className="text-[13px] font-semibold text-[#18181B] flex items-center gap-1.5"><Globe className="h-4 w-4 text-[#0F5C5C]" /> Controlled URL Crawl</div>
                <input required type="url" value={crawlUrl} onChange={(e) => setCrawlUrl(e.target.value)} placeholder="https://docs.example.com/faq" className="w-full h-8 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[12.5px]" />
                <div className="flex items-center justify-between gap-2">
                  <select value={crawlPages} onChange={(e) => setCrawlPages(Number(e.target.value))} className="h-8 rounded-[6px] border border-[#E3E3DE] px-2 text-[12px]">
                    {[1, 2, 3, 5].map((n) => <option key={n} value={n}>{n} page{n > 1 ? "s" : ""}</option>)}
                  </select>
                  <button type="submit" disabled={ingesting} className="h-8 rounded-[6px] bg-[#0F5C5C] px-3 text-[12px] font-medium text-white cursor-pointer disabled:opacity-50">
                    {ingesting ? "Fetching..." : "Ingest URL"}
                  </button>
                </div>
              </form>
            </div>
          )}

          <div className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
            <div className="px-5 py-3 border-b border-[#E3E3DE] flex items-center justify-between">
              <h3 className="text-[13.5px] font-semibold text-[#18181B]">Imported Sources &amp; Human Review Gate</h3>
              <span className="text-[12px] text-[#71717A]">{sources.length} sources</span>
            </div>
            {sources.length === 0 ? (
              <div className="p-8 text-center text-[13px] text-[#71717A]">No imported sources yet. Unreviewed content can never influence chatbot answers.</div>
            ) : (
              <div className="divide-y divide-[#F0F0EC]">
                {sources.map((src) => (
                  <div key={src.id} className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-[13.5px] text-[#18181B] truncate">{src.title}</span>
                        <Badge>{src.source_type}</Badge>
                        <StatusBadge status={src.status} />
                        {src.injection_risk && (
                          <Badge variant="danger">
                            <AlertTriangle className="h-3 w-3" /> Injection risk: {src.injection_flags.join(", ")}
                          </Badge>
                        )}
                      </div>
                      <div className="text-[11.5px] font-mono text-[#71717A] truncate">
                        {shortId(src.id)} · {src.chunks_count} items · {src.origin_ref}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={async () => {
                          const chunks = await api.listChunks(src.id);
                          setPreviewChunks({ source: src, chunks });
                        }}
                        className="h-7 rounded-[5px] border border-[#E3E3DE] px-2.5 text-[12px] text-[#52525B] cursor-pointer"
                      >
                        Inspect
                      </button>
                      {canEdit && src.status === "pending_review" && (
                        <>
                          <button type="button" onClick={() => void handleReview(src, "approve")} className="inline-flex h-7 items-center gap-1 rounded-[5px] bg-[#166534] px-2.5 text-[12px] font-medium text-white cursor-pointer">
                            <Check className="h-3 w-3" /> Approve
                          </button>
                          <button type="button" onClick={() => void handleReview(src, "reject")} className="inline-flex h-7 items-center gap-1 rounded-[5px] border border-[#FECACA] bg-white px-2.5 text-[12px] text-[#991B1B] cursor-pointer">
                            <X className="h-3 w-3" /> Reject
                          </button>
                        </>
                      )}
                      {canEdit && src.status === "approved" && (
                        <button type="button" onClick={() => void handleReview(src, "archive")} className="h-7 rounded-[5px] border border-[#E3E3DE] px-2.5 text-[12px] text-[#52525B] cursor-pointer">
                          Archive
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {previewChunks && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#18181B]/35 p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-2xl max-h-[82vh] flex flex-col rounded-[10px] border border-[#E3E3DE] bg-white shadow-xl">
            <div className="px-5 py-3.5 border-b border-[#E3E3DE] flex items-center justify-between">
              <div className="font-semibold text-[14.5px]">{previewChunks.source.title} — Extracted Preview</div>
              <button type="button" onClick={() => setPreviewChunks(null)} className="text-[#71717A] cursor-pointer"><X className="h-4 w-4" /></button>
            </div>
            <div className="flex-1 overflow-y-auto p-5 space-y-3 text-[12.5px]">
              {previewChunks.chunks.length === 0 ? (
                <p className="text-[#71717A]">CSV rows are previewed in the FAQs tab under status <code>pending_review</code>.</p>
              ) : (
                previewChunks.chunks.map((c) => (
                  <div key={c.id} className="rounded-[6px] border border-[#E3E3DE] bg-[#FAFAF8] p-3">
                    <div className="font-medium text-[#18181B] mb-1">Chunk #{c.chunk_index + 1}{c.heading ? ` · ${c.heading}` : ""}</div>
                    <div className="text-[#52525B] whitespace-pre-wrap">{c.content}</div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      <FaqDrawer
        open={drawerOpen}
        mode={drawerMode}
        faq={activeFaq}
        chatbotId={selectedBotId}
        categories={categories}
        saving={saving}
        error={drawerError}
        initialDraft={draftFromGap}
        onClose={() => { setDrawerOpen(false); onClearGapDraft(); }}
        onSwitchToEdit={() => setDrawerMode("edit")}
        onRequestDelete={(faq) => setDeleteTarget(faq)}
        onSave={handleSave}
        onRestored={() => { onToast("Revision restored.", "success"); void loadFaqs(); onChanged(); }}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete FAQ entry?"
        description={deleteTarget ? `Delete "${deleteTarget.question}" permanently? Past chat snapshots remain intact.` : ""}
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
