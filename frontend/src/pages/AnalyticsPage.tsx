import { useCallback, useEffect, useState } from "react";
import { Plus, AlertCircle } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { AnalyticsOverview, KnowledgeGapCluster } from "../lib/types";
import { formatMs, formatPercent, formatShortDate } from "../lib/format";
import { Badge } from "../components/Badge";

export function AnalyticsPage({
  selectedBotId,
  canEdit,
  onPromoteGap,
}: {
  selectedBotId: string;
  canEdit: boolean;
  onPromoteGap: (gap: KnowledgeGapCluster) => void;
}) {
  const [range, setRange] = useState<"7d" | "30d" | "90d" | "all">("30d");
  const [botScope, setBotScope] = useState<"selected" | "org">("org");
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getOverview({
        chatbot_id: botScope === "selected" ? selectedBotId || undefined : undefined,
        range,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [range, botScope, selectedBotId]);

  useEffect(() => {
    void load();
  }, [load]);

  const maxDay = data ? Math.max(1, ...data.daily_volume.map((d) => d.supported + d.fallback)) : 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 rounded-[6px] border border-[#E3E3DE] bg-white p-0.5">
          {(["7d", "30d", "90d", "all"] as const).map((r) => (
            <button key={r} type="button" onClick={() => setRange(r)} className={`h-7 px-3 rounded-[4px] text-[12px] font-medium cursor-pointer ${range === r ? "bg-[#EAF3F3] text-[#0F5C5C]" : "text-[#52525B] hover:text-[#18181B]"}`}>
              {r === "all" ? "All time" : r}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1 rounded-[6px] border border-[#E3E3DE] bg-white p-0.5">
          <button type="button" onClick={() => setBotScope("org")} className={`h-7 px-3 rounded-[4px] text-[12px] font-medium cursor-pointer ${botScope === "org" ? "bg-[#EAF3F3] text-[#0F5C5C]" : "text-[#52525B]"}`}>
            All chatbots
          </button>
          <button type="button" onClick={() => setBotScope("selected")} className={`h-7 px-3 rounded-[4px] text-[12px] font-medium cursor-pointer ${botScope === "selected" ? "bg-[#EAF3F3] text-[#0F5C5C]" : "text-[#52525B]"}`}>
            Active bot only
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-[8px] border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-[13px] text-[#991B1B]">
          <AlertCircle className="h-4 w-4" /> {error}
        </div>
      )}

      {loading || !data ? (
        <div className="h-64 rounded-[8px] border border-[#E3E3DE] bg-white animate-pulse" />
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Stat label="Resolution Rate" value={data.total_questions ? formatPercent(data.match_rate) : "—"} sub={`${data.supported_answers} / ${data.total_questions} measured`} />
            <Stat label="Fallback / Clarify" value={data.total_questions ? formatPercent(data.fallback_rate) : "—"} sub={`${data.clarification_answers} clarifications`} />
            <Stat label="Feedback CSAT" value={data.satisfaction_rate !== null ? formatPercent(data.satisfaction_rate) : "—"} sub={`${data.feedback_positive} pos · ${data.feedback_negative} neg`} />
            <Stat label="Latency (Avg / p95)" value={formatMs(data.avg_total_ms)} sub={`p95 API: ${formatMs(data.p95_total_ms)}`} mono />
          </div>

          <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-5">
            <h2 className="text-[14px] font-semibold text-[#18181B]">Response Volume Trend</h2>
            <div className="mt-4 flex items-end gap-1.5 h-[140px] border-t border-[#F0F0EC] pt-3">
              {data.daily_volume.map((d) => {
                const total = d.supported + d.fallback;
                return (
                  <div key={d.date} className="flex-1 flex flex-col items-center justify-end h-full gap-1">
                    {total === 0 ? (
                      <div className="w-full max-w-[28px] h-[2px] bg-[#E3E3DE]" />
                    ) : (
                      <div className="w-full max-w-[28px] flex flex-col justify-end rounded-t-[3px] overflow-hidden" style={{ height: `${Math.max(8, (total / maxDay) * 100)}%` }} title={`${d.date}: ${d.supported} verified, ${d.fallback} fallback`}>
                        {d.fallback > 0 && <div className="bg-[#D97706]" style={{ height: `${(d.fallback / total) * 100}%` }} />}
                        {d.supported > 0 && <div className="bg-[#0F5C5C]" style={{ height: `${(d.supported / total) * 100}%` }} />}
                      </div>
                    )}
                    <span className="text-[10px] text-[#71717A] tabular-nums hidden md:inline">{formatShortDate(d.date)}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <section className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
              <div className="px-5 py-3.5 border-b border-[#E3E3DE]">
                <h2 className="text-[14px] font-semibold text-[#18181B]">Top Matched FAQs</h2>
              </div>
              {data.top_faqs.length === 0 ? (
                <div className="p-8 text-center text-[13px] text-[#71717A]">No matched FAQ hits in this date range.</div>
              ) : (
                <div className="divide-y divide-[#F0F0EC]">
                  {data.top_faqs.map((f) => (
                    <div key={f.faq_id} className="px-5 py-3 flex items-center justify-between gap-3 text-[13px]">
                      <div className="min-w-0">
                        <div className="font-medium text-[#18181B] truncate">{f.question}</div>
                        <div className="text-[11.5px] text-[#71717A]">{f.category}</div>
                      </div>
                      <Badge variant="accent">{f.hits} hits</Badge>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
              <div className="px-5 py-3.5 border-b border-[#E3E3DE]">
                <h2 className="text-[14px] font-semibold text-[#18181B]">Knowledge Gaps &amp; Suggested FAQs</h2>
                <p className="text-[12px] text-[#71717A]">Clustered directly from unanswered visitor questions</p>
              </div>
              {data.knowledge_gaps.length === 0 ? (
                <div className="p-8 text-center text-[13px] text-[#71717A]">No recurring unanswered clusters detected yet.</div>
              ) : (
                <div className="divide-y divide-[#F0F0EC]">
                  {data.knowledge_gaps.map((g) => (
                    <div key={g.topic_key} className="px-5 py-3 space-y-1.5 text-[13px]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[#18181B] truncate">{g.suggested_question}</span>
                        <Badge variant="warning">{g.count}x</Badge>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap gap-1">
                          {g.suggested_keywords.slice(0, 4).map((kw) => <Badge key={kw}>{kw}</Badge>)}
                        </div>
                        {canEdit && (
                          <button type="button" onClick={() => onPromoteGap(g)} className="inline-flex items-center gap-1 text-[12px] font-medium text-[#0F5C5C] hover:underline cursor-pointer">
                            <Plus className="h-3 w-3" /> Draft FAQ
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}

function Stat({ label, value, sub, mono }: { label: string; value: string; sub: string; mono?: boolean }) {
  return (
    <div className="rounded-[8px] border border-[#E3E3DE] bg-white p-4">
      <div className="text-[12px] font-medium text-[#71717A]">{label}</div>
      <div className={`mt-1 text-[23px] font-semibold text-[#18181B] tabular-nums ${mono ? "font-mono text-[20px]" : ""}`}>{value}</div>
      <div className="text-[11.5px] text-[#71717A] mt-0.5">{sub}</div>
    </div>
  );
}
