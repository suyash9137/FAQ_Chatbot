import { useCallback, useEffect, useRef, useState } from "react";
import { Plus, RotateCcw } from "lucide-react";
import {
  api,
  ApiError,
  clearAuthStorage,
  getStoredAdminKey,
  getStoredSessionToken,
  setStoredAdminKey,
  setStoredSessionToken,
} from "./lib/api";
import type {
  AnalyticsOverview,
  AuthSessionInfo,
  Chatbot,
  HealthResponse,
  KnowledgeGapCluster,
  PageId,
} from "./lib/types";
import { AuthScreen } from "./components/AuthScreen";
import { Layout } from "./components/Layout";
import { ToastContainer, type ToastItem } from "./components/Toast";
import { DashboardPage } from "./pages/DashboardPage";
import { ChatbotsPage } from "./pages/ChatbotsPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { HandoffsPage } from "./pages/HandoffsPage";
import { DevelopersPage } from "./pages/DevelopersPage";
import { OrganizationPage } from "./pages/OrganizationPage";

const PAGE_META: Record<PageId, { title: string; subtitle: string }> = {
  overview: { title: "Overview", subtitle: "Evidence-grounded resolution, activity & latency" },
  chatbots: { title: "Chatbots & Builder", subtitle: "Multiple bots, themes, domains & escalation" },
  knowledge: { title: "Knowledge", subtitle: "FAQs, ingestion, human review & version history" },
  playground: { title: "Playground", subtitle: "Test layered retrieval, citations & escalation" },
  analytics: { title: "Analytics", subtitle: "Measured resolution, CSAT & knowledge gaps" },
  handoffs: { title: "Support Queue", subtitle: "Human escalation tickets & context exports" },
  developers: { title: "Developers", subtitle: "Embed scripts, API keys & signed webhooks" },
  organization: { title: "Organization", subtitle: "Members, RBAC, quotas, retention & audit trail" },
};

export function App() {
  const [session, setSession] = useState<AuthSessionInfo | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [page, setPage] = useState<PageId>("overview");

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [chatbots, setChatbots] = useState<Chatbot[]>([]);
  const [selectedBotId, setSelectedBotId] = useState<string>("");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(false);
  const [overviewError, setOverviewError] = useState<string | null>(null);

  const [faqCreateSignal, setFaqCreateSignal] = useState(0);
  const [draftFromGap, setDraftFromGap] = useState<{ question: string; keywords: string[] } | null>(null);
  const [playgroundResetSignal, setPlaygroundResetSignal] = useState(0);

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastIdRef = useRef(1);

  const pushToast = useCallback((message: string, tone: "success" | "error") => {
    const id = toastIdRef.current++;
    setToasts((prev) => [...prev, { id, message, tone }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 3600);
  }, []);

  const loadHealth = useCallback(async () => {
    setHealthLoading(true);
    setHealthError(null);
    try {
      setHealth(await api.health());
    } catch (err) {
      setHealth(null);
      setHealthError(
        err instanceof ApiError
          ? err.message
          : "The CiteFAQ backend is waking up or temporarily unavailable. Please wait a moment and try again."
      );
    } finally {
      setHealthLoading(false);
    }
  }, []);

  const loadWorkspaceData = useCallback(async (activeBotId?: string) => {
    setOverviewLoading(true);
    setOverviewError(null);
    try {
      const [bots, ov] = await Promise.all([
        api.listChatbots(),
        api.getOverview({ chatbot_id: activeBotId || undefined, range: "7d" }),
      ]);
      setChatbots(bots);
      setOverview(ov);
      if (bots.length > 0 && (!activeBotId || !bots.some((b) => b.id === activeBotId))) {
        setSelectedBotId(bots[0].id);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuthStorage();
        setSession(null);
      } else {
        setOverviewError(err instanceof ApiError ? err.message : "Failed to load workspace.");
      }
    } finally {
      setOverviewLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
    const hasHint = Boolean(getStoredSessionToken() || getStoredAdminKey());
    if (!hasHint) {
      setAuthChecked(true);
      return;
    }
    api
      .me()
      .then((info) => {
        setSession(info);
        setAuthChecked(true);
      })
      .catch(() => {
        clearAuthStorage();
        setAuthChecked(true);
      });
  }, [loadHealth]);

  useEffect(() => {
    if (!session) return;
    void loadWorkspaceData(selectedBotId || undefined);
  }, [session?.organization.id]); // eslint-disable-line react-hooks/exhaustive-deps

  function handleSession(info: AuthSessionInfo) {
    if (info.token) setStoredSessionToken(info.token);
    setSession(info);
    setSelectedBotId("");
    setPage("overview");
  }

  function handleLegacyKey(key: string, info: AuthSessionInfo) {
    setStoredSessionToken("");
    setStoredAdminKey(key);
    setSession(info);
    setSelectedBotId("");
    setPage("overview");
  }

  async function handleSignOut() {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    clearAuthStorage();
    setSession(null);
    setChatbots([]);
    setOverview(null);
  }

  function handlePromoteGap(gap: KnowledgeGapCluster) {
    setDraftFromGap({ question: gap.suggested_question, keywords: gap.suggested_keywords });
    setPage("knowledge");
  }

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[#F7F7F5] flex items-center justify-center text-[13px] text-[#71717A]">
        Checking CiteFAQ backend...
      </div>
    );
  }

  if (!session) {
    return (
      <>
        {healthLoading && (
          <div className="bg-[#FAFAF8] border-b border-[#E3E3DE] px-4 py-2 text-center text-[12px] text-[#71717A]">
            Connecting to CiteFAQ backend...
          </div>
        )}
        {!healthLoading && healthError && (
          <div
            role="status"
            className="bg-[#FEF7EC] border-b border-[#E8D2AA] px-4 py-2.5 flex flex-wrap items-center justify-center gap-3 text-[12.5px] text-[#7A4B00]"
          >
            <span>{healthError}</span>
            <button
              type="button"
              onClick={() => void loadHealth()}
              className="rounded-[6px] border border-[#D4B47C] bg-white px-2.5 py-1 text-[12px] font-medium text-[#7A4B00] hover:bg-[#FFFDF8] cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}
        <AuthScreen onSession={handleSession} onLegacyKey={handleLegacyKey} />
      </>
    );
  }

  const canEditKnowledge = ["owner", "admin", "editor"].includes(session.role);
  const isAdmin = ["owner", "admin"].includes(session.role);
  const activeBot = chatbots.find((b) => b.id === selectedBotId) || chatbots[0] || null;
  const meta = PAGE_META[page];

  let headerAction = null;
  if ((page === "overview" || page === "knowledge") && canEditKnowledge) {
    headerAction = (
      <button
        type="button"
        onClick={() => {
          setPage("knowledge");
          setFaqCreateSignal((n) => n + 1);
        }}
        className="inline-flex h-8 items-center gap-1.5 rounded-[6px] bg-[#0F5C5C] px-3 text-[13px] font-medium text-white hover:bg-[#0B4747] cursor-pointer"
      >
        <Plus className="h-3.5 w-3.5" /> New FAQ
      </button>
    );
  } else if (page === "playground") {
    headerAction = (
      <button
        type="button"
        onClick={() => setPlaygroundResetSignal((n) => n + 1)}
        className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#E3E3DE] bg-white px-3 text-[12.5px] font-medium cursor-pointer"
      >
        <RotateCcw className="h-3.5 w-3.5 text-[#71717A]" /> New session
      </button>
    );
  }

  return (
    <>
      <Layout
        activePage={page}
        onNavigate={setPage}
        title={meta.title}
        subtitle={meta.subtitle}
        headerAction={headerAction}
        health={health}
        session={session}
        chatbots={chatbots}
        selectedBotId={selectedBotId}
        onSelectBot={setSelectedBotId}
        onSignOut={() => void handleSignOut()}
      >
        {!healthLoading && healthError && (
          <div
            role="status"
            className="mb-4 rounded-[8px] border border-[#E8D2AA] bg-[#FEF7EC] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#7A4B00]"
          >
            <span>{healthError}</span>
            <button
              type="button"
              onClick={() => void loadHealth()}
              className="rounded-[6px] border border-[#D4B47C] bg-white px-2.5 py-1 text-[12px] font-medium text-[#7A4B00] hover:bg-[#FFFDF8] cursor-pointer"
            >
              Retry connection
            </button>
          </div>
        )}
        {page === "overview" && (
          <DashboardPage
            data={overview}
            health={health}
            loading={overviewLoading}
            error={overviewError}
            onRetry={() => void loadWorkspaceData(selectedBotId)}
            onNavigate={setPage}
          />
        )}
        {page === "chatbots" && (
          <ChatbotsPage
            chatbots={chatbots}
            selectedBotId={selectedBotId}
            canEdit={isAdmin}
            onSelectBot={setSelectedBotId}
            onRefresh={() => void loadWorkspaceData(selectedBotId)}
            onToast={pushToast}
          />
        )}
        {page === "knowledge" && (
          <KnowledgePage
            selectedBotId={selectedBotId}
            canEdit={canEditKnowledge}
            createSignal={faqCreateSignal}
            draftFromGap={draftFromGap}
            onClearGapDraft={() => setDraftFromGap(null)}
            onToast={pushToast}
            onChanged={() => void loadWorkspaceData(selectedBotId)}
          />
        )}
        {page === "playground" && (
          <PlaygroundPage
            activeBot={activeBot}
            resetSignal={playgroundResetSignal}
            onNavigate={setPage}
            onChatSent={() => void loadWorkspaceData(selectedBotId)}
            onToast={pushToast}
          />
        )}
        {page === "analytics" && (
          <AnalyticsPage
            selectedBotId={selectedBotId}
            canEdit={canEditKnowledge}
            onPromoteGap={handlePromoteGap}
          />
        )}
        {page === "handoffs" && (
          <HandoffsPage
            selectedBotId={selectedBotId}
            canEdit={canEditKnowledge}
            onToast={pushToast}
            onChanged={() => void loadWorkspaceData(selectedBotId)}
          />
        )}
        {page === "developers" && (
          <DevelopersPage activeBot={activeBot} isAdmin={isAdmin} onToast={pushToast} />
        )}
        {page === "organization" && (
          <OrganizationPage
            session={session}
            isAdmin={isAdmin}
            onSessionRefresh={async () => {
              const refreshed = await api.me();
              setSession(refreshed);
            }}
            onToast={pushToast}
          />
        )}
      </Layout>
      <ToastContainer toasts={toasts} onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))} />
    </>
  );
}
export default App;
