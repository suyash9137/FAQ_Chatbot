import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Trash2, ShieldAlert } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { AuditLog, AuthSessionInfo, Member, RoleType, UsageSummary } from "../lib/types";
import { Badge } from "../components/Badge";

export function OrganizationPage({
  session,
  isAdmin,
  onSessionRefresh,
  onToast,
}: {
  session: AuthSessionInfo;
  isAdmin: boolean;
  onSessionRefresh: () => void;
  onToast: (msg: string, tone: "success" | "error") => void;
}) {
  const [tab, setTab] = useState<"general" | "members" | "audit">("general");
  const [orgName, setOrgName] = useState(session.organization.name);
  const [retentionDays, setRetentionDays] = useState(session.organization.data_retention_days);
  const [usage, setUsage] = useState<UsageSummary | null>(session.usage);
  const [members, setMembers] = useState<Member[]>([]);
  const [logs, setLogs] = useState<AuditLog[]>([]);

  const [mEmail, setMEmail] = useState("");
  const [mName, setMName] = useState("");
  const [mPass, setMPass] = useState("");
  const [mRole, setMRole] = useState<RoleType>("editor");

  const load = useCallback(async () => {
    try {
      const [u, m, l] = await Promise.all([api.getUsage(), api.listMembers(), api.listAuditLogs()]);
      setUsage(u);
      setMembers(m);
      setLogs(l);
    } catch {
      // handled gracefully
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function saveOrg(e: FormEvent) {
    e.preventDefault();
    try {
      await api.updateOrg({ name: orgName, data_retention_days: retentionDays });
      onToast("Organization settings updated.", "success");
      onSessionRefresh();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Update failed.", "error");
    }
  }

  async function handlePurge() {
    try {
      const res = await api.purgeRetention();
      onToast(`Purged ${res.deleted_sessions} expired sessions.`, "success");
      void load();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Purge failed.", "error");
    }
  }

  async function handleAddMember(e: FormEvent) {
    e.preventDefault();
    try {
      await api.addMember({ email: mEmail, full_name: mName, password: mPass, role: mRole });
      setMEmail(""); setMName(""); setMPass("");
      onToast("Member added to workspace.", "success");
      void load();
    } catch (err) {
      onToast(err instanceof ApiError ? err.message : "Could not add member.", "error");
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex gap-1 border-b border-[#E3E3DE]">
        <button type="button" onClick={() => setTab("general")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "general" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>General &amp; Quotas</button>
        <button type="button" onClick={() => setTab("members")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "members" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>Members ({members.length})</button>
        <button type="button" onClick={() => setTab("audit")} className={`px-3.5 py-2 text-[13px] font-medium border-b-2 -mb-px cursor-pointer ${tab === "audit" ? "border-[#0F5C5C] text-[#0F5C5C]" : "border-transparent text-[#71717A]"}`}>Audit Logs</button>
      </div>

      {tab === "general" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          <form onSubmit={saveOrg} className="lg:col-span-6 rounded-[8px] border border-[#E3E3DE] bg-white p-5 space-y-4">
            <h2 className="text-[14.5px] font-semibold text-[#18181B]">Workspace &amp; Retention</h2>
            <div>
              <label className="block text-[12px] font-medium mb-1">Organization name</label>
              <input disabled={!isAdmin} value={orgName} onChange={(e) => setOrgName(e.target.value)} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px]" />
            </div>
            <div>
              <label className="block text-[12px] font-medium mb-1">Chat retention period (days)</label>
              <input disabled={!isAdmin} type="number" min={1} max={3650} value={retentionDays} onChange={(e) => setRetentionDays(Number(e.target.value))} className="w-full h-9 rounded-[6px] border border-[#E3E3DE] px-3 text-[13px]" />
            </div>
            {isAdmin && (
              <div className="flex items-center justify-between pt-2 border-t border-[#F0F0EC]">
                <button type="button" onClick={() => void handlePurge()} className="inline-flex h-8 items-center gap-1.5 rounded-[6px] border border-[#FECACA] bg-white px-3 text-[12px] text-[#991B1B] cursor-pointer">
                  <ShieldAlert className="h-3.5 w-3.5" /> Purge expired chats
                </button>
                <button type="submit" className="h-8 rounded-[6px] bg-[#0F5C5C] px-4 text-[13px] font-medium text-white cursor-pointer">Save</button>
              </div>
            )}
          </form>

          <section className="lg:col-span-6 rounded-[8px] border border-[#E3E3DE] bg-white p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-[14.5px] font-semibold text-[#18181B]">Plan &amp; Quota Usage</h2>
              <Badge variant="accent">{usage?.plan_tier.toUpperCase()}</Badge>
            </div>
            <p className="text-[12px] text-[#71717A]">Subscription entitlements enforced locally. No paid billing provider is connected.</p>
            {usage && (
              <div className="space-y-3 pt-2">
                <QuotaBar label="Chatbots" used={usage.usage.chatbots} max={Number(usage.limits.max_bots || 10)} />
                <QuotaBar label="FAQs" used={usage.usage.faqs} max={Number(usage.limits.max_faqs || 100)} />
                <QuotaBar label="Members" used={usage.usage.members} max={Number(usage.limits.max_members || 3)} />
                <QuotaBar label="Knowledge Sources" used={usage.usage.knowledge_sources} max={Number(usage.limits.max_sources || 10)} />
                <QuotaBar label="Monthly Messages" used={usage.usage.monthly_messages} max={Number(usage.limits.max_monthly_messages || 2000)} />
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "members" && (
        <div className="space-y-4">
          {isAdmin && (
            <form onSubmit={handleAddMember} className="rounded-[8px] border border-[#E3E3DE] bg-white p-4 grid grid-cols-1 sm:grid-cols-5 gap-2">
              <input required value={mName} onChange={(e) => setMName(e.target.value)} placeholder="Full name" className="h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]" />
              <input required type="email" value={mEmail} onChange={(e) => setMEmail(e.target.value)} placeholder="email@company.com" className="h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]" />
              <input required type="password" minLength={8} value={mPass} onChange={(e) => setMPass(e.target.value)} placeholder="Temp password" className="h-9 rounded-[6px] border border-[#E3E3DE] px-2.5 text-[13px]" />
              <select value={mRole} onChange={(e) => setMRole(e.target.value as RoleType)} className="h-9 rounded-[6px] border border-[#E3E3DE] px-2 text-[13px]">
                <option value="viewer">Viewer</option>
                <option value="editor">Editor</option>
                <option value="admin">Admin</option>
                {session.role === "owner" && <option value="owner">Owner</option>}
              </select>
              <button type="submit" className="h-9 rounded-[6px] bg-[#0F5C5C] text-[13px] font-medium text-white cursor-pointer">Add member</button>
            </form>
          )}
          <div className="rounded-[8px] border border-[#E3E3DE] bg-white divide-y divide-[#F0F0EC]">
            {members.length === 0 ? <div className="p-6 text-center text-[13px] text-[#71717A]">No user accounts yet (legacy dev Admin Key mode).</div> : members.map((m) => (
              <div key={m.id} className="px-5 py-3 flex items-center justify-between gap-3 text-[13px]">
                <div>
                  <div className="font-medium text-[#18181B]">{m.full_name}</div>
                  <div className="text-[12px] text-[#71717A]">{m.email}</div>
                </div>
                <div className="flex items-center gap-2">
                  {isAdmin ? (
                    <select value={m.role} onChange={async (e) => { try { await api.updateMemberRole(m.id, e.target.value as RoleType); void load(); } catch (err) { onToast(err instanceof ApiError ? err.message : "Role change denied.", "error"); } }} className="h-8 rounded-[5px] border border-[#E3E3DE] px-2 text-[12px]">
                      <option value="viewer">viewer</option>
                      <option value="editor">editor</option>
                      <option value="admin">admin</option>
                      <option value="owner">owner</option>
                    </select>
                  ) : <Badge>{m.role}</Badge>}
                  {isAdmin && (
                    <button type="button" onClick={async () => { try { await api.removeMember(m.id); void load(); } catch (err) { onToast(err instanceof ApiError ? err.message : "Remove denied.", "error"); } }} className="p-1.5 text-[#71717A] hover:text-[#991B1B] cursor-pointer"><Trash2 className="h-3.5 w-3.5" /></button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "audit" && (
        <div className="rounded-[8px] border border-[#E3E3DE] bg-white overflow-x-auto">
          <table className="w-full text-left border-collapse text-[12.5px]">
            <thead>
              <tr className="bg-[#FAFAF8] border-b border-[#E3E3DE] text-[11px] font-medium uppercase tracking-[0.04em] text-[#71717A]">
                <th className="py-2.5 px-4">When</th>
                <th className="py-2.5 px-4">Actor</th>
                <th className="py-2.5 px-4">Action</th>
                <th className="py-2.5 px-4">Resource</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F0F0EC]">
              {logs.length === 0 ? <tr><td colSpan={4} className="p-8 text-center text-[#71717A]">No audit events yet.</td></tr> : logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2.5 px-4 font-mono text-[11.5px] text-[#71717A] whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="py-2.5 px-4 text-[#18181B]">{l.actor_label}</td>
                  <td className="py-2.5 px-4 font-mono text-[#0F5C5C]">{l.action}</td>
                  <td className="py-2.5 px-4 font-mono text-[#52525B]">{l.resource_type}{l.resource_id ? `:${l.resource_id.slice(0, 8)}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function QuotaBar({ label, used, max }: { label: string; used: number; max: number }) {
  const pct = Math.min(100, Math.round((used / Math.max(1, max)) * 100));
  return (
    <div className="space-y-1 text-[12.5px]">
      <div className="flex justify-between">
        <span className="text-[#52525B]">{label}</span>
        <span className="font-mono tabular-nums text-[#18181B]">{used} / {max}</span>
      </div>
      <div className="h-1.5 w-full rounded-full bg-[#F0F0EC] overflow-hidden">
        <div className="h-full bg-[#0F5C5C] rounded-full" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
