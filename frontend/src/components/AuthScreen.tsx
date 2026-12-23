import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, KeyRound, ShieldCheck, CheckCircle2, LogIn } from "lucide-react";
import { api, ApiError, API_BASE_URL } from "../lib/api";
import type { AuthSessionInfo, DemoLoginInfo } from "../lib/types";

export function BrandMark() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="#0F5C5C" />
      <path d="M7 8.5H17M7 12.5H13.5M7 16.5H11" stroke="#FFFFFF" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="16.5" cy="15.5" r="2" fill="#A7F3D0" />
    </svg>
  );
}

type Mode = "login" | "register" | "reset" | "legacy";

export function AuthScreen({
  onSession,
  onLegacyKey,
}: {
  onSession: (session: AuthSessionInfo) => void;
  onLegacyKey: (key: string, info: AuthSessionInfo) => void;
}) {
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [legacyKey, setLegacyKey] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetInfo, setResetInfo] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demo, setDemo] = useState<DemoLoginInfo | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getDemoLogin()
      .then((info) => {
        if (active && info.enabled && info.email && info.password) {
          setDemo(info);
        }
      })
      .catch(() => {
        // Hide demo helper if backend is unreachable or demo login is disabled.
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleDemoSignIn() {
    if (!demo?.email || !demo?.password) return;
    setMode("login");
    setEmail(demo.email);
    setPassword(demo.password);
    setError(null);
    setResetInfo(null);
    setLoading(true);
    try {
      const res = await api.login({ email: demo.email, password: demo.password });
      onSession(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Demo sign-in failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setResetInfo(null);
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await api.login({ email, password });
        onSession(res);
      } else if (mode === "register") {
        const res = await api.register({
          organization_name: orgName,
          full_name: fullName,
          email,
          password,
        });
        onSession(res);
      } else if (mode === "legacy") {
        const info = await api.me(legacyKey.trim());
        onLegacyKey(legacyKey.trim(), info);
      } else if (mode === "reset") {
        if (!resetToken) {
          const res = await api.requestPasswordReset(email);
          setResetInfo(
            res.dev_reset_token
              ? `${res.message} Dev preview token: ${res.dev_reset_token}`
              : res.message
          );
          if (res.dev_reset_token) setResetToken(res.dev_reset_token);
        } else {
          await api.confirmPasswordReset(resetToken, newPassword);
          setResetInfo("Password updated. All previous sessions revoked. Sign in with your new password.");
          setResetToken("");
          setNewPassword("");
          setMode("login");
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#F7F7F5] flex items-center justify-center p-4">
      <div className="w-full max-w-[430px] rounded-[10px] border border-[#E3E3DE] bg-white shadow-[0_8px_24px_rgba(24,24,27,0.05)] overflow-hidden">
        <div className="px-6 pt-6 pb-4 border-b border-[#E3E3DE]">
          <div className="flex items-center gap-2.5">
            <BrandMark />
            <div>
              <h1 className="text-[16px] font-semibold tracking-[-0.02em] text-[#18181B]">CiteFAQ</h1>
              <p className="text-[12px] text-[#71717A] leading-none mt-0.5">Multi-Tenant FAQ &amp; Support Platform</p>
            </div>
          </div>
          <div className="mt-4 flex gap-1 border-b border-[#E3E3DE] -mb-4">
            {(
              [
                ["login", "Sign in"],
                ["register", "Create workspace"],
                ["reset", "Reset"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setMode(id);
                  setError(null);
                }}
                className={`px-3 py-2 text-[12.5px] font-medium border-b-2 -mb-px cursor-pointer ${
                  mode === id ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A] hover:text-[#18181B]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-3.5">
          {error && (
            <div className="flex items-start gap-2 rounded-[6px] border border-[#FECACA] bg-[#FEF2F2] px-3 py-2 text-[12.5px] text-[#991B1B]">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}
          {resetInfo && (
            <div className="flex items-start gap-2 rounded-[6px] border border-[#BBF7D0] bg-[#ECFDF3] px-3 py-2 text-[12px] text-[#166534] break-all">
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{resetInfo}</span>
            </div>
          )}

          {mode === "register" && (
            <>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Organization name</label>
                <input
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="Acme Inc."
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Full name</label>
                <input
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
            </>
          )}

          {(mode === "login" || mode === "register" || (mode === "reset" && !resetToken)) && (
            <div>
              <label className="block text-[12px] font-medium text-[#18181B] mb-1">Email</label>
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
                className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
              />
            </div>
          )}

          {(mode === "login" || mode === "register") && (
            <div>
              <label className="block text-[12px] font-medium text-[#18181B] mb-1">Password</label>
              <input
                required
                type="password"
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "At least 8 characters" : "Password"}
                className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
              />
            </div>
          )}

          {mode === "reset" && resetToken && (
            <>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">Reset token</label>
                <input
                  required
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 font-mono text-[12px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#18181B] mb-1">New password</label>
                <input
                  required
                  type="password"
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
            </>
          )}

          {mode === "legacy" && (
            <div>
              <label className="block text-[12px] font-medium text-[#18181B] mb-1">Legacy Admin API Key</label>
              <div className="relative">
                <KeyRound className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#71717A]" />
                <input
                  required
                  type="password"
                  value={legacyKey}
                  onChange={(e) => setLegacyKey(e.target.value)}
                  placeholder="X-Admin-Key (default workspace)"
                  className="w-full h-9 rounded-[6px] border border-[#E3E3DE] pl-9 pr-3 font-mono text-[13px] focus:outline-none focus:border-[#0F5C5C]"
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full h-9 rounded-[6px] bg-[#0F5C5C] text-[13.5px] font-medium text-white hover:bg-[#0B4747] cursor-pointer disabled:opacity-60"
          >
            {loading
              ? "Working..."
              : mode === "login"
              ? "Sign in"
              : mode === "register"
              ? "Create workspace"
              : mode === "legacy"
              ? "Unlock default workspace"
              : resetToken
              ? "Confirm new password"
              : "Request reset token"}
          </button>

          {mode === "login" && demo?.enabled && demo.email && demo.password && (
            <div className="rounded-[8px] border border-[#E3E3DE] bg-[#F7F7F5] p-3 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11.5px] font-semibold uppercase tracking-[0.04em] text-[#52525B]">
                  Demo account
                </span>
                <span className="text-[11px] font-medium text-[#0F5C5C]">
                  {demo.organization_name || "Default Workspace"} · {demo.role || "owner"}
                </span>
              </div>
              <div className="space-y-0.5 font-mono text-[11.5px] text-[#3F3F46] break-all">
                <div>{demo.email}</div>
                <div>{demo.password}</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => void handleDemoSignIn()}
                  className="flex-1 inline-flex h-8 items-center justify-center gap-1.5 rounded-[6px] border border-[#0F5C5C] bg-white px-3 text-[12.5px] font-medium text-[#0F5C5C] hover:bg-[#F0F7F7] cursor-pointer disabled:opacity-60"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  Fill &amp; sign in with demo
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => {
                    setEmail(demo.email || "");
                    setPassword(demo.password || "");
                    setError(null);
                  }}
                  className="inline-flex h-8 items-center justify-center rounded-[6px] border border-[#E3E3DE] bg-white px-2.5 text-[12px] font-medium text-[#52525B] hover:text-[#18181B] cursor-pointer disabled:opacity-60"
                >
                  Fill only
                </button>
              </div>
            </div>
          )}

          <div className="pt-2 flex items-center justify-between text-[11.5px] text-[#71717A] border-t border-[#F0F0EC]">
            <button
              type="button"
              onClick={() => {
                setMode(mode === "legacy" ? "login" : "legacy");
                setError(null);
              }}
              className="text-[#0F5C5C] hover:underline cursor-pointer"
            >
              {mode === "legacy" ? "Back to email sign-in" : "Use dev Admin Key"}
            </button>
            <span className="inline-flex items-center gap-1 font-mono text-[11px]">
              <ShieldCheck className="h-3 w-3 text-[#0F5C5C]" />
              {API_BASE_URL.replace(/^https?:\/\//, "")}
            </span>
          </div>
        </form>
      </div>
    </div>
  );
}
