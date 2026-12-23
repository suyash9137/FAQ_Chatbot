import type { ReactNode } from "react";
import type { ChatResponse, FAQStatus } from "../lib/types";

type BadgeVariant = "neutral" | "accent" | "success" | "warning" | "danger" | "info";

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  neutral: "bg-[#F0F0EC] text-[#52525B] border-[#E3E3DE]",
  accent: "bg-[#EAF3F3] text-[#0F5C5C] border-[#CBE0E0]",
  success: "bg-[#ECFDF3] text-[#166534] border-[#BBF7D0]",
  warning: "bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]",
  danger: "bg-[#FEF2F2] text-[#991B1B] border-[#FECACA]",
  info: "bg-[#EFF6FF] text-[#1E40AF] border-[#BFDBFE]",
};

export function Badge({
  children,
  variant = "neutral",
  className = "",
}: {
  children: ReactNode;
  variant?: BadgeVariant;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-[5px] border px-2 py-0.5 text-[11.5px] font-medium leading-4 whitespace-nowrap ${VARIANT_CLASSES[variant]} ${className}`}
    >
      {children}
    </span>
  );
}

export function MatchTypeBadge({
  matchType,
  isFallback,
}: {
  matchType: ChatResponse["match_type"] | null | undefined;
  isFallback?: boolean;
}) {
  if (matchType === "clarification") return <Badge variant="info">Clarification</Badge>;
  if (isFallback || matchType === "fallback") return <Badge variant="warning">Fallback</Badge>;
  if (matchType === "exact") return <Badge variant="accent">Exact</Badge>;
  if (matchType === "keyword") return <Badge variant="success">Keyword</Badge>;
  if (matchType === "lexical") return <Badge variant="success">Lexical FTS</Badge>;
  if (matchType === "semantic") return <Badge variant="info">Semantic</Badge>;
  return <Badge variant="neutral">—</Badge>;
}

export function StatusBadge({ status }: { status: FAQStatus | string }) {
  if (status === "published" || status === "approved" || status === "resolved" || status === "delivered") {
    return <Badge variant="success">{status.replace("_", " ")}</Badge>;
  }
  if (status === "pending_review" || status === "open" || status === "pending") {
    return <Badge variant="warning">{status.replace("_", " ")}</Badge>;
  }
  if (status === "in_progress") return <Badge variant="info">in progress</Badge>;
  if (status === "rejected" || status === "failed") return <Badge variant="danger">{status}</Badge>;
  return <Badge variant="neutral">{status.replace("_", " ")}</Badge>;
}
