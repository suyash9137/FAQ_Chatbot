import { useState, type ReactNode } from "react";
import {
  LayoutGrid,
  Bot,
  BookOpen,
  MessageSquare,
  BarChart3,
  LifeBuoy,
  Code2,
  Building2,
  LogOut,
  Menu,
  X,
} from "lucide-react";
import type { AuthSessionInfo, Chatbot, HealthResponse, PageId } from "../lib/types";
import { BrandMark } from "./AuthScreen";

const NAV_GROUPS: Array<{ label: string; items: Array<{ id: PageId; label: string; icon: typeof LayoutGrid }> }> = [
  {
    label: "Core",
    items: [
      { id: "overview", label: "Overview", icon: LayoutGrid },
      { id: "chatbots", label: "Chatbots", icon: Bot },
      { id: "knowledge", label: "Knowledge", icon: BookOpen },
      { id: "playground", label: "Playground", icon: MessageSquare },
    ],
  },
  {
    label: "Insights & Support",
    items: [
      { id: "analytics", label: "Analytics", icon: BarChart3 },
      { id: "handoffs", label: "Support Queue", icon: LifeBuoy },
    ],
  },
  {
    label: "Platform",
    items: [
      { id: "developers", label: "Developers", icon: Code2 },
      { id: "organization", label: "Organization", icon: Building2 },
    ],
  },
];

export function Layout({
  activePage,
  onNavigate,
  title,
  subtitle,
  headerAction,
  health,
  session,
  chatbots,
  selectedBotId,
  onSelectBot,
  onSignOut,
  children,
}: {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  title: string;
  subtitle?: string;
  headerAction?: ReactNode;
  health: HealthResponse | null;
  session: AuthSessionInfo;
  chatbots: Chatbot[];
  selectedBotId: string;
  onSelectBot: (id: string) => void;
  onSignOut: () => void;
  children: ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#E3E3DE]">
      <div className="flex h-[52px] items-center justify-between px-4 border-b border-[#E3E3DE]">
        <button
          type="button"
          onClick={() => {
            onNavigate("overview");
            setMobileOpen(false);
          }}
          className="flex items-center gap-2.5 text-left cursor-pointer min-w-0"
        >
          <BrandMark />
          <div className="leading-tight min-w-0">
            <div className="text-[14px] font-semibold tracking-[-0.02em] text-[#18181B]">CiteFAQ</div>
            <div className="text-[11px] text-[#71717A] truncate">{session.organization.name}</div>
          </div>
        </button>
        <button
          type="button"
          className="lg:hidden p-1 text-[#71717A] hover:text-[#18181B] cursor-pointer"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Active chatbot selector */}
      {chatbots.length > 0 && (
        <div className="px-3 pt-3 pb-1">
          <label className="block text-[10.5px] font-medium uppercase tracking-[0.05em] text-[#71717A] mb-1 px-0.5">
            Active Chatbot
          </label>
          <select
            value={selectedBotId}
            onChange={(e) => onSelectBot(e.target.value)}
            aria-label="Select active chatbot"
            className="w-full h-8 rounded-[6px] border border-[#E3E3DE] bg-[#FAFAF8] px-2 text-[12.5px] text-[#18181B] focus:outline-none focus:border-[#0F5C5C]"
          >
            {chatbots.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-2.5 py-2 space-y-4" aria-label="Primary navigation">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2.5 pb-1 text-[10.5px] font-medium uppercase tracking-[0.05em] text-[#71717A]">
              {group.label}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = item.id === activePage;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onNavigate(item.id);
                      setMobileOpen(false);
                    }}
                    className={`group relative flex w-full items-center gap-2.5 rounded-[6px] px-2.5 py-1.5 text-[13px] transition-colors cursor-pointer ${
                      active
                        ? "bg-[#EAF3F3] font-medium text-[#0F5C5C]"
                        : "font-normal text-[#52525B] hover:bg-[#F7F7F5] hover:text-[#18181B]"
                    }`}
                  >
                    {active && <span className="absolute left-0 top-1 bottom-1 w-[2.5px] rounded-r bg-[#0F5C5C]" />}
                    <Icon className={`h-4 w-4 shrink-0 ${active ? "text-[#0F5C5C]" : "text-[#71717A]"}`} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-[#E3E3DE] p-3 space-y-2">
        <div className="flex items-center justify-between px-1 text-[11.5px] text-[#52525B]">
          <span className="inline-flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${health?.status === "ok" ? "bg-[#16A34A]" : "bg-[#DC2626]"}`} />
            {health?.status === "ok" ? "PostgreSQL live" : "API offline"}
          </span>
          <span className="rounded bg-[#F0F0EC] px-1.5 py-0.5 text-[10.5px] font-medium uppercase text-[#52525B]">
            {session.role}
          </span>
        </div>
        <div className="px-1 text-[11.5px] text-[#71717A] truncate">
          {session.user ? session.user.email : "Dev Admin Key"}
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="flex w-full items-center gap-2 rounded-[6px] px-2 py-1.5 text-[12.5px] text-[#52525B] hover:bg-[#F7F7F5] hover:text-[#18181B] cursor-pointer"
        >
          <LogOut className="h-3.5 w-3.5 text-[#71717A]" />
          <span>Sign out</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F7F7F5] flex">
      <aside className="hidden lg:block w-[238px] shrink-0 sticky top-0 h-screen">{navContent}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="fixed inset-0 bg-[#18181B]/30" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-[238px] max-w-[82vw] h-full">{navContent}</aside>
        </div>
      )}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 flex h-[52px] items-center justify-between gap-4 border-b border-[#E3E3DE] bg-white px-4 lg:px-7">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden -ml-1 p-1.5 rounded-[6px] text-[#52525B] hover:bg-[#F0F0EC] cursor-pointer"
              aria-label="Open menu"
            >
              <Menu className="h-4.5 w-4.5" />
            </button>
            <div className="min-w-0 flex items-baseline gap-3">
              <h1 className="text-[16px] lg:text-[17px] font-semibold tracking-[-0.02em] text-[#18181B] truncate">
                {title}
              </h1>
              {subtitle && <span className="hidden sm:inline text-[12.5px] text-[#71717A] truncate">{subtitle}</span>}
            </div>
          </div>
          {headerAction && <div className="shrink-0">{headerAction}</div>}
        </header>
        <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 lg:px-7 py-6">{children}</main>
      </div>
    </div>
  );
}
