import { MessageSquare, ArrowRight, AlertCircle, RefreshCw } from "lucide-react";
import type { AnalyticsOverview, HealthResponse, PageId } from "../lib/types";
import { formatMs, formatPercent, formatRelativeTime, formatShortDate } from "../lib/format";
import { MatchTypeBadge } from "../components/Badge";
import { EmptyState } from "../components/EmptyState";

export function DashboardPage({
  data,
  health,
  loading,
  error,
  onRetry,
  onNavigate,
}: {
  data: AnalyticsOverview | null;
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onNavigate: (page: PageId) => void;
}) {
  if (error) {
    return (
      <div className="rounded-[8px] border border-[#FECACA] bg-[#FEF2F2] p-5 flex items-center justify-between gap-4">
        <div className="flex items-start gap-2.5 text-[#991B1B]">
          <AlertCircle className="h-4.5 w-4.5 shrink-0 mt-0.5" />
          <div>
            <div className="text-[13.5px] font-medium">Unable to load dashboard metrics</div>
            <div className="text-[12.5px] mt-0.5">{error}</div>
          </div>
        </div>
        <button type="button" onClick={onRetry} className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#FECACA] bg-white px-3 text-[12.5px] font-medium text-[#991B1B] cursor-pointer">
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      </div>
    );
  }

  if (loading || !data) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="h-[100px] rounded-[8px] border border-[#E3E3DE] bg-white p-4 animate-pulse" />
          ))}
        </div>
        <div className="h-56 rounded-[8px] border border-[#E3E3DE] bg-white animate-pulse" />
      </div>
    );
  }

  const maxDayTotal = Math.max(1, ...data.daily_volume.map((d) => d.supported + d.fallback));

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard label="Published FAQs" value={String(data.active_faqs)} meta={`${data.total_faqs} total · ${data.pending_review_count} pending review`} />
        <MetricCard label="Questions Handled" value={String(data.total_questions)} meta={`${data.total_sessions} sessions · ${data.open_handoffs} open tickets`} />
        <MetricCard
          label="Resolution Rate"
          value={data.total_questions > 0 ? formatPercent(data.match_rate) : "—"}
          meta={
            data.satisfaction_rate !== null
              ? `CSAT ${formatPercent(data.satisfaction_rate)} (${data.feedback_positive}↑ ${data.feedback_negative}↓)`
              : `${data.supported_answers} verified · ${data.fallback_answers} fallback`
          }
        />
        <MetricCard
          label="Avg / p95 Retrieval"
          value={formatMs(data.avg_retrieval_ms)}
          meta={`p95: ${formatMs(data.p95_retrieval_ms)} · API avg: ${formatMs(data.avg_total_ms)}`}
          mono
        />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 rounded-[8px] border border-[#E3E3DE] bg-white p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-[14px] font-semibold text-[#18181B]">7-Day Response Breakdown</h2>
              <p className="text-[12px] text-[#71717A] mt-0.5">Measured from live PostgreSQL chat records</p>
            </div>
            <div className="flex items-center gap-3 text-[11.5px] text-[#52525B]">
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-[2px] bg-[#0F5C5C]" />Verified</span>
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-[2px] bg-[#D97706]" />Fallback / Clarify</span>
            </div>
          </div>

          <div className="grid grid-cols-7 gap-2 items-end h-[148px] pt-4 border-t border-[#F0F0EC]">
            {data.daily_volume.map((day) => {
              const total = day.supported + day.fallback;
              const supPct = (day.supported / maxDayTotal) * 100;
              const fbPct = (day.fallback / maxDayTotal) * 100;
              return (
                <div key={day.date} className="flex flex-col items-center gap-2 h-full">
                  <div className="flex-1 w-full flex flex-col justify-end items-center">
                    {total === 0 ? (
                      <div className="w-full max-w-[34px] h-[2px] bg-[#E3E3DE]" />
                    ) : (
                      <div
                        className="w-full max-w-[34px] flex flex-col justify-end overflow-hidden rounded-t-[3px]"
                        style={{ height: `${Math.max(8, supPct + fbPct)}%` }}
                        title={`${formatShortDate(day.date)}: ${day.supported} verified, ${day.fallback} fallback`}
                      >
                        {day.fallback > 0 && <div className="w-full bg-[#D97706]" style={{ height: `${(day.fallback / total) * 100}%` }} />}
                        {day.supported > 0 && <div className="w-full bg-[#0F5C5C]" style={{ height: `${(day.supported / total) * 100}%` }} />}
                      </div>
                    )}
                  </div>
                  <div className="text-[11px] text-[#71717A] tabular-nums whitespace-nowrap">{formatShortDate(day.date)}</div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-5 rounded-[8px] border border-[#E3E3DE] bg-white p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-[14px] font-semibold text-[#18181B]">Platform Guarantees</h2>
            <p className="text-[12px] text-[#71717A] mt-0.5">Live runtime configuration</p>
            <dl className="mt-4 divide-y divide-[#F0F0EC] text-[13px]">
              <ContractRow label="Retrieval Engine" value="2-Tier + Postgres FTS + TF-IDF" />
              <ContractRow label="Grounding Gate" value="Verbatim source check enabled" />
              <ContractRow label="LLM Synthesis" value={health?.features?.llm_synthesis_configured ? "Configured" : "Disabled (none)"} />
              <ContractRow label="SMTP Email" value={health?.features?.smtp_configured ? "Configured" : "Not configured"} />
              <ContractRow label="Database" value="PostgreSQL 16 (GIN FTS)" />
            </dl>
          </div>
          <div className="mt-4 pt-3 border-t border-[#F0F0EC] flex items-center justify-between text-[12.5px]">
            <button type="button" onClick={() => onNavigate("knowledge")} className="inline-flex items-center gap-1 font-medium text-[#0F5C5C] hover:underline cursor-pointer">
              Review knowledge <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button type="button" onClick={() => onNavigate("handoffs")} className="text-[#52525B] hover:text-[#18181B] cursor-pointer">
              Support queue ({data.open_handoffs})
            </button>
          </div>
        </div>
      </section>

      <section className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-[#E3E3DE]">
          <h2 className="text-[14px] font-semibold text-[#18181B]">Recent Activity</h2>
          <button type="button" onClick={() => onNavigate("analytics")} className="text-[12px] font-medium text-[#0F5C5C] hover:underline cursor-pointer">
            Full analytics
          </button>
        </div>
        {data.recent_activity.length === 0 ? (
          <EmptyState
            icon={<MessageSquare className="h-4.5 w-4.5" />}
            title="No chat activity yet"
            description="Send a test question in Playground or embed the widget on a website to measure real resolution rates and latency."
            action={
              <button type="button" onClick={() => onNavigate("playground")} className="h-8 rounded-[6px] bg-[#0F5C5C] px-3.5 text-[13px] font-medium text-white cursor-pointer">
                Open Playground
              </button>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-[#FAFAF8] border-b border-[#E3E3DE] text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">
                  <th className="py-2.5 px-5">Question</th>
                  <th className="py-2.5 px-4">Tier</th>
                  <th className="py-2.5 px-4">Source</th>
                  <th className="py-2.5 px-4">Channel</th>
                  <th className="py-2.5 px-4 text-right">Retrieval</th>
                  <th className="py-2.5 px-5 text-right">When</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0F0EC] text-[13px]">
                {data.recent_activity.map((item) => (
                  <tr key={item.id} className="hover:bg-[#FAFAF8]">
                    <td className="py-2.5 px-5 font-medium text-[#18181B] max-w-[280px] truncate">{item.question}</td>
                    <td className="py-2.5 px-4"><MatchTypeBadge matchType={item.match_type} isFallback={item.is_fallback} /></td>
                    <td className="py-2.5 px-4 text-[#52525B] max-w-[220px] truncate">{item.matched_faq_question || "—"}</td>
                    <td className="py-2.5 px-4 font-mono text-[12px] text-[#52525B]">{item.channel}</td>
                    <td className="py-2.5 px-4 text-right font-mono text-[12px] text-[#52525B] tabular-nums">{formatMs(item.retrieval_ms)}</td>
                    <td className="py-2.5 px-5 text-right text-[12px] text-[#71717A] whitespace-nowrap">{formatRelativeTime(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function MetricCard({ label, value, meta, mono = false }: { label: string; value: string; meta: string; mono?: boolean }) {
  return (
    <div className="rounded-[8px] border border-[#E3E3DE] bg-white px-4 py-4">
      <div className="text-[12px] font-medium text-[#71717A]">{label}</div>
      <div className={`mt-1.5 text-[24px] font-semibold tracking-[-0.02em] text-[#18181B] tabular-nums leading-8 ${mono ? "font-mono text-[21px]" : ""}`}>
        {value}
      </div>
      <div className="mt-1 text-[12px] text-[#71717A] truncate">{meta}</div>
    </div>
  );
}

function ContractRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2.5">
      <dt className="text-[#71717A]">{label}</dt>
      <dd className="font-medium text-[#18181B] text-right">{value}</dd>
    </div>
  );
}
