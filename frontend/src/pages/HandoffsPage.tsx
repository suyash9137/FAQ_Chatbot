import { useCallback, useEffect, useState } from "react";
import { Download, LifeBuoy } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { Handoff, Member } from "../lib/types";
import { formatRelativeTime } from "../lib/format";
import { Badge, StatusBadge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";

export function HandoffsPage({
  selectedBotId,
  canEdit,
  onToast,
  onChanged,
}: {
  selectedBotId: string;
  canEdit: boolean;
  onToast: (msg: string, tone: "success" | "error") => void;
  onChanged: () => void;
}) {
  const [items, setItems] = useState<Handoff[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [active, setActive] = useState<Handoff | null>(null);
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [ho, mem] = await Promise.all([
        api.listHandoffs({ chatbot_id: selectedBotId || undefined, status: statusFilter || undefined }),
        api.listMembers().catch(() => [] as Member[]),
      ]);
      setItems(ho);
      setMembers(mem);
      if (active) {
        const refreshed = ho.find((x) => x.id === active.id) || null;
        setActive(refreshed);
        setNotes(refreshed?.internal_notes || "");
      }
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Failed to load support queue.", "error");
    } finally {
      setLoading(false);
    }
  }, [selectedBotId, statusFilter, onToast]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void load();
  }, [load]);

  async function update(id: string, payload: { status?: string; assigned_user_id?: string | null; internal_notes?: string }) {
    try {
      const updated = await api.updateHandoff(id, payload);
      setActive(updated);
      onToast("Ticket updated.", "success");
      await load();
      onChanged();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Update failed.", "error");
    }
  }

  async function exportJson(id: string) {
    try {
      const payload = await api.exportHandoff(id);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `handoff-${id.slice(0, 8)}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      onToast("Export failed.", "error");
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-[8px] border border-[#FDE68A] bg-[#FFFBEB] px-4 py-2.5 text-[12.5px] text-[#92400E]">
        Escalation tickets are stored inside this PostgreSQL support queue (pending human review). External email notifications are not sent unless SMTP or a webhook is configured.
      </div>

      <div className="flex items-center gap-2">
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-9 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[13px]">
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="in_progress">In progress</option>
          <option value="resolved">Resolved</option>
          <option value="closed">Closed</option>
        </select>
        <span className="ml-auto text-[12px] text-[#71717A] tabular-nums">{items.length} tickets</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-6 rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
          {loading ? (
            <div className="p-8 text-center text-[13px] text-[#71717A]">Loading tickets...</div>
          ) : items.length === 0 ? (
            <EmptyState icon={<LifeBuoy className="h-4.5 w-4.5" />} title="Support queue is empty" description="Visitor escalations from the widget or Playground appear here with full conversation context." />
          ) : (
            <div className="divide-y divide-[#F0F0EC]">
              {items.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => { setActive(h); setNotes(h.internal_notes || ""); }}
                  className={`w-full text-left px-4 py-3 hover:bg-[#FAFAF8] cursor-pointer space-y-1 ${active?.id === h.id ? "bg-[#EAF3F3]/60" : ""}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[13.5px] text-[#18181B] truncate">{h.subject}</span>
                    <StatusBadge status={h.status} />
                  </div>
                  <div className="flex items-center justify-between text-[11.5px] text-[#71717A]">
                    <span>{h.visitor_email || h.visitor_name || "Anonymous visitor"} · {h.trigger_reason.replace("_", " ")}</span>
                    <span>{formatRelativeTime(h.created_at)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-6 rounded-[8px] border border-[#E3E3DE] bg-white p-5">
          {!active ? (
            <p className="py-12 text-center text-[13px] text-[#71717A]">Select a ticket to view conversation context, assign an agent, or export JSON.</p>
          ) : (
            <div className="space-y-4 text-[13px]">
              <div className="flex items-start justify-between gap-3 border-b border-[#F0F0EC] pb-3">
                <div>
                  <h3 className="text-[15px] font-semibold text-[#18181B]">{active.subject}</h3>
                  <div className="text-[12px] text-[#71717A] mt-0.5">{active.visitor_name || "Visitor"}{active.visitor_email ? ` · ${active.visitor_email}` : ""}</div>
                </div>
                <button type="button" onClick={() => void exportJson(active.id)} className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[12px] text-[#52525B] cursor-pointer">
                  <Download className="h-3.5 w-3.5" /> Export JSON
                </button>
              </div>

              <div className="rounded-[6px] bg-[#FAFAF8] border border-[#E3E3DE] p-3 whitespace-pre-wrap">{active.message}</div>

              {canEdit && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11.5px] font-medium text-[#71717A] mb-1">Status</label>
                    <select value={active.status} onChange={(e) => void update(active.id, { status: e.target.value })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]">
                      <option value="open">Open</option>
                      <option value="in_progress">In progress</option>
                      <option value="resolved">Resolved</option>
                      <option value="closed">Closed</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11.5px] font-medium text-[#71717A] mb-1">Assignee</label>
                    <select value={active.assigned_user_id || ""} onChange={(e) => void update(active.id, { assigned_user_id: e.target.value || null })} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]">
                      <option value="">Unassigned</option>
                      {members.map((m) => <option key={m.user_id} value={m.user_id}>{m.full_name} ({m.role})</option>)}
                    </select>
                  </div>
                </div>
              )}

              {canEdit && (
                <div className="space-y-2">
                  <label className="block text-[11.5px] font-medium text-[#71717A]">Internal notes</label>
                  <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-[6px] border border-[#E3E3DE] px-3 py-2 text-[13px]" />
                  <button type="button" onClick={() => void update(active.id, { internal_notes: notes })} className="h-8 rounded-[6px] bg-[#0F5C5C] px-3 text-[12.5px] font-medium text-white cursor-pointer">Save notes</button>
                </div>
              )}

              <div className="border-t border-[#F0F0EC] pt-3 space-y-2">
                <div className="text-[11.5px] font-medium uppercase tracking-[0.04em] text-[#71717A]">Conversation Context ({active.context_snapshot.length})</div>
                {active.context_snapshot.length === 0 ? (
                  <p className="text-[12px] text-[#71717A]">No prior chat session linked.</p>
                ) : (
                  <div className="space-y-1.5 max-h-56 overflow-y-auto">
                    {active.context_snapshot.map((m, i) => (
                      <div key={i} className="rounded border border-[#E3E3DE] px-2.5 py-1.5 text-[12px]">
                        <Badge variant={m.role === "user" ? "accent" : m.is_fallback ? "warning" : "neutral"} className="mr-2">{m.role}</Badge>
                        <span>{m.content}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
