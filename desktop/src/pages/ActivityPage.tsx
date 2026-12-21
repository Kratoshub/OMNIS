import { useEffect, useState } from "react";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { AnalyticIntelligenceView } from "../components/AnalyticIntelligenceView";

type ActivityTab = "analytics" | "feed" | "approvals" | "tasks" | "executions";

function formatLocalTimestamp(raw: string): string {
  if (!raw) return "Just now";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function ActivityPage() {
  const approvals = useAppStore((s) => s.approvals);
  const tasks = useAppStore((s) => s.tasks);
  const terminalRuns = useAppStore((s) => s.terminalRuns);
  const refresh = useAppStore((s) => s.refresh);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const [tab, setTab] = useState<ActivityTab>("feed");
  const [notifications, setNotifications] = useState<Json[]>([]);
  const [notice, setNotice] = useState("");

  const loadFeed = async () => {
    try {
      const hub = await api.notificationHub?.();
      if (hub && typeof hub === "object") {
        const list = (hub as Record<string, unknown>).notifications;
        if (Array.isArray(list)) setNotifications(list as Json[]);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    void loadFeed();
  }, []);

  const approveItem = async (item: Json) => {
    const id = String(item.id ?? "");
    const kind = String(item.kind ?? "plan");
    try {
      if (kind === "google_action") {
        await api.approveGoogleAction(id);
        window.dispatchEvent(new CustomEvent("omnis:google-calendar-updated"));
      }
      else if (kind === "plugin_action") await api.approvePluginProposal?.(id);
      else if (kind === "runtime_execution") await api.executeRuntime(String(item.runtime_id ?? id));
      else if (kind === "plan" && item.runtime_id) await api.approveRuntime(String(item.runtime_id));
      else if (item.coding_action_id) await api.approveCodingAction(String(item.coding_action_id));
      else if (kind === "terminal") await api.approveTerminal(id);
      else if (kind === "changeset") await api.approveChangeSet(id);
      else await api.approvePlan(id);
      setNotice(kind === "google_action" ? "Google Workspace action approved & executed." : "Approved cleanly.");
      setCoreState("SUCCESS", "Approval granted.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Approval failed.");
    }
  };

  const rejectItem = async (item: Json) => {
    const id = String(item.id ?? "");
    const kind = String(item.kind ?? "plan");
    try {
      if (kind === "google_action") await api.rejectGoogleAction(id);
      else if (kind === "plugin_action") await api.rejectPluginProposal?.(id);
      else if (item.coding_action_id) await api.rejectCodingAction(String(item.coding_action_id));
      else await api.rejectApproval(id);
      setNotice("Proposal rejected.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Rejection failed.");
    }
  };

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">REAL-TIME TELEMETRY &amp; GOVERNANCE</p>
          <h1>Activity &amp; Approvals</h1>
        </div>
        {tab === "feed" && notifications.length > 0 && (
          <button
            type="button"
            className="btn-glass"
            onClick={() => void api.markAllNotificationsRead?.().then(loadFeed)}
          >
            Mark All Read
          </button>
        )}
      </header>

      <div className="omnis-tabs" role="tablist" aria-label="Activity sections">
        <button type="button" role="tab" aria-selected={tab === "feed"} className={`omnis-tab ${tab === "feed" ? "active" : ""}`} onClick={() => setTab("feed")}>
          Activity Feed ({notifications.length})
        </button>
        <button type="button" role="tab" aria-selected={tab === "analytics"} className={`omnis-tab ${tab === "analytics" ? "active" : ""}`} onClick={() => setTab("analytics")}>
          Analytic Intelligence
        </button>
        <button type="button" role="tab" aria-selected={tab === "approvals"} className={`omnis-tab ${tab === "approvals" ? "active" : ""}`} onClick={() => setTab("approvals")}>
          Approvals ({approvals.length})
        </button>
        <button type="button" role="tab" aria-selected={tab === "tasks"} className={`omnis-tab ${tab === "tasks" ? "active" : ""}`} onClick={() => setTab("tasks")}>
          Tasks ({tasks.length})
        </button>
        <button type="button" role="tab" aria-selected={tab === "executions"} className={`omnis-tab ${tab === "executions" ? "active" : ""}`} onClick={() => setTab("executions")}>
          Terminal Runs ({terminalRuns.length})
        </button>
      </div>

      {notice && <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

      {tab === "analytics" && <AnalyticIntelligenceView />}

      {tab === "feed" && (
        <div style={{ display: "grid", gap: 10 }}>
          {notifications.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="eyebrow">ACTIVITY STREAM</p>
              <h3>All quiet — no active notifications</h3>
              <p className="muted" style={{ margin: 0 }}>Real build milestones, model pulls, and alerts appear here with local timestamps.</p>
            </div>
          ) : (
            notifications.map((n) => {
              const id = String(n.id ?? "");
              return (
                <article key={id} className="glass-panel" style={{ padding: 16, display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center" }}>
                  <div>
                    <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                      <span className={`live-dot ${n.is_read ? "" : "cyan"}`} />
                      <strong>{String(n.title ?? "Activity")}</strong>
                      <span className="badge">{String(n.category ?? "system")}</span>
                      <span className="muted mono" style={{ fontSize: 10.5 }}>
                        {formatLocalTimestamp(String(n.created_at ?? ""))}
                      </span>
                    </div>
                    <p className="muted" style={{ margin: 0 }}>{String(n.message ?? "")}</p>
                  </div>
                  <div style={{ display: "flex", gap: 6 }}>
                    {!n.is_read && (
                      <button
                        type="button"
                        className="btn-glass"
                        style={{ padding: "4px 10px", fontSize: 11 }}
                        onClick={() => void api.markNotificationRead?.(id).then(loadFeed)}
                      >
                        Read
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-glass"
                      style={{ padding: "4px 10px", fontSize: 11 }}
                      onClick={() => void api.dismissNotification?.(id).then(loadFeed)}
                    >
                      Dismiss
                    </button>
                  </div>
                </article>
              );
            })
          )}
        </div>
      )}

      {tab === "approvals" && (
        <div style={{ display: "grid", gap: 12 }}>
          {approvals.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="eyebrow">HUMAN-IN-THE-LOOP GOVERNANCE</p>
              <h3>Approval queue is clear</h3>
              <p className="muted" style={{ margin: 0 }}>Privileged file edits, test executions, and plugin actions pause here for review.</p>
            </div>
          ) : (
            approvals.map((item, idx) => (
              <article key={String(item.id ?? idx)} className="glass-panel glass-panel-gold" style={{ padding: 18, display: "flex", justifyContent: "space-between", gap: 14, alignItems: "center" }}>
                <div>
                  <span className="badge badge-amber">{String(item.kind ?? "ACTION").toUpperCase()}</span>
                  <h3 style={{ margin: "8px 0 4px", fontSize: 15 }}>
                    {String(item.title ?? item.command ?? item.id ?? "Pending Approval")}
                  </h3>
                  <p className="muted" style={{ margin: 0 }}>
                    {String(item.summary ?? "Review before OMNIS executes this action.")}
                  </p>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button type="button" className="btn-gold" onClick={() => void approveItem(item)}>
                    Approve
                  </button>
                  <button type="button" className="btn-glass btn-danger" onClick={() => void rejectItem(item)}>
                    Reject
                  </button>
                </div>
              </article>
            ))
          )}
        </div>
      )}

      {tab === "tasks" && (
        <div style={{ display: "grid", gap: 10 }}>
          {tasks.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="muted" style={{ margin: 0 }}>No tracked tasks yet.</p>
            </div>
          ) : (
            tasks.map((t, idx) => (
              <div key={String(t.id ?? idx)} className="glass-panel" style={{ padding: 14, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <strong>{String(t.title ?? "Task")}</strong>
                <select
                  className="glass-select"
                  style={{ width: 150 }}
                  value={String(t.status ?? "pending")}
                  onChange={(e) => void api.updateTask(String(t.id), e.target.value).then(refresh)}
                >
                  <option value="pending">Pending</option>
                  <option value="in_progress">In Progress</option>
                  <option value="completed">Completed</option>
                </select>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "executions" && (
        <div style={{ display: "grid", gap: 10 }}>
          {terminalRuns.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="muted" style={{ margin: 0 }}>No recorded terminal runs yet.</p>
            </div>
          ) : (
            terminalRuns.map((run, idx) => (
              <div key={String(run.id ?? idx)} className="glass-panel" style={{ padding: 14, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <code className="mono">{Array.isArray(run.command) ? run.command.join(" ") : String(run.command ?? "")}</code>
                <span className={`badge ${run.state === "COMPLETED" ? "badge-emerald" : run.state === "FAILED" ? "badge-crimson" : "badge-cyan"}`}>
                  {String(run.state ?? "UNKNOWN")}
                </span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
