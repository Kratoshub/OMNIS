import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" ? (v as Rec) : {});
const asList = (v: unknown): Rec[] => (Array.isArray(v) ? v.map(asRec) : []);

export function ProactivePartnerHub() {
  const projects = useAppStore((s) => s.projects) ?? [];
  const missions = useAppStore((s) => s.missions) ?? [];
  const tasks = useAppStore((s) => s.tasks) ?? [];
  const approvals = useAppStore((s) => s.approvals) ?? [];
  const eventCursor = useAppStore((s) => s.eventCursor);

  const [briefing, setBriefing] = useState<Rec | null>(null);
  const [continuity, setContinuity] = useState<Rec | null>(null);
  const [attention, setAttention] = useState<Rec | null>(null);
  const [wakeup, setWakeup] = useState<Rec | null>(null);
  const [wakeupFeedback, setWakeupFeedback] = useState<string>("");

  useEffect(() => {
    void api.dailyBriefing?.()
      ?.then((res) => setBriefing(asRec(res)))
      .catch(() => setBriefing(null));
    void api.sessionContinuity?.()
      ?.then((res) => setContinuity(asRec(res)))
      .catch(() => setContinuity(null));
    void api.attentionSignals?.()
      ?.then((res) => setAttention(asRec(res)))
      .catch(() => setAttention(null));
    void api.wakeupSchedule?.()
      ?.then((res) => setWakeup(asRec(res)))
      .catch(() => setWakeup(null));
  }, [projects.length, missions.length, tasks.length, approvals.length, eventCursor]);

  const updateWakeup = async (patch: { enabled?: boolean; morning_time?: string; respect_dnd?: boolean }) => {
    setWakeup((prev) => ({ ...(prev ?? {}), ...patch }));
    try {
      const saved = await api.configureWakeupSchedule?.(patch);
      if (saved) setWakeup(asRec(saved));
    } catch { /* ignore */ }
  };

  const previewWakeupDigest = async () => {
    try {
      const desktopBridge = (window as unknown as { omnisDesktop?: { triggerWakeupDigest?: (u?: string, f?: boolean) => Promise<Rec> } }).omnisDesktop;
      const result = desktopBridge?.triggerWakeupDigest
        ? await desktopBridge.triggerWakeupDigest(undefined, true)
        : await api.checkWakeupSchedule?.({ force: true });
      const digest = asRec(result?.digest);
      if (result?.suppressed_reason === "os_dnd_active") {
        setWakeupFeedback("Paused: OS Do-Not-Disturb is active.");
      } else {
        setWakeupFeedback(`Digest ready: ${String(digest.headline ?? briefing?.headline ?? "Morning Briefing")}`);
      }
    } catch {
      setWakeupFeedback("Unable to preview wakeup digest.");
    }
  };

  const priorities = asList(briefing?.priorities);
  const activeMissions = asList(briefing?.active_missions);
  const projectStatus = asList(briefing?.project_status);
  const suggestedActions = asList(briefing?.suggested_next_actions);

  const lastProject = continuity?.last_project ? asRec(continuity.last_project) : null;
  const lastMission = continuity?.last_mission ? asRec(continuity.last_mission) : null;
  const lastChat = continuity?.last_chat ? asRec(continuity.last_chat) : null;
  const lastExecution = continuity?.last_execution ? asRec(continuity.last_execution) : null;
  const hasContinuity = Boolean(continuity?.has_continuity);

  const overdueApprovals = asList(attention?.overdue_approvals);
  const unfinishedProjects = asList(attention?.unfinished_projects);
  const repeatedFailures = asList(attention?.repeated_failures);
  const stalledGoals = asList(attention?.stalled_goals);
  const forgottenTasks = asList(attention?.forgotten_tasks);
  const recurringBehaviors = asList(attention?.recurring_behaviors);
  const googleAlerts = asList(attention?.google_alerts);
  const recommendations = asList(attention?.recommendations);

  return (
    <div className="proactive-partner-hub">
      {/* PHASE 4: WORK SESSION CONTINUITY */}
      {hasContinuity && (
        <section className="panel continuity-panel" aria-label="What would you like to resume?">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">WORK SESSION CONTINUITY</p>
              <h2>What would you like to resume?</h2>
            </div>
            <span className="live-chip"><i /> Session memory ready</span>
          </div>
          <div className="continuity-grid">
            {lastProject && (
              <Link className="continuity-card" to={String(lastProject.to ?? "/projects")}>
                <span className="eyebrow">LAST PROJECT</span>
                <strong>{String(lastProject.name)}</strong>
                <small>{String(lastProject.root_path)}</small>
              </Link>
            )}
            {lastMission && (
              <Link className="continuity-card" to={String(lastMission.to ?? "/missions")}>
                <span className="eyebrow">LAST MISSION ({String(lastMission.progress_percent)}%)</span>
                <strong>{String(lastMission.title)}</strong>
                <small>Next: {String(lastMission.next_action)}</small>
              </Link>
            )}
            {lastChat && (
              <Link className="continuity-card" to={String(lastChat.to ?? "/chat")}>
                <span className="eyebrow">LAST CONVERSATION</span>
                <strong>{String(lastChat.title)}</strong>
                <small>{String(lastChat.preview).slice(0, 72)}</small>
              </Link>
            )}
            {lastExecution && (
              <Link className="continuity-card" to={String(lastExecution.to ?? "/monitor")}>
                <span className="eyebrow">LAST EXECUTION ({String(lastExecution.state)})</span>
                <strong>{String(lastExecution.title)}</strong>
                <small>Type: {String(lastExecution.kind)}</small>
              </Link>
            )}
          </div>
        </section>
      )}

      {/* PHASE 3: DAILY / MORNING BRIEFING */}
      {briefing && (
        <section className="panel briefing-panel" aria-label="Morning Briefing">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">DAILY BRIEFING</p>
              <h2>Morning Briefing</h2>
              <p className="briefing-headline">{String(briefing.headline)}</p>
            </div>
            <Link className="secondary-button" to="/chat?ask=Give%20me%20my%20morning%20briefing">
              Discuss briefing in chat →
            </Link>
          </div>
          <div className="briefing-grid">
            <div className="briefing-column">
              <h3>Today’s Priorities & Approvals ({String(briefing.approvals_count ?? 0)})</h3>
              <ul className="briefing-list">
                {priorities.map((item, idx) => (
                  <li key={`${String(item.title)}-${idx}`}>
                    <span>{String(item.title)}</span>
                    <Link to={String(item.to ?? "/chat")}>Open →</Link>
                  </li>
                ))}
              </ul>
            </div>

            <div className="briefing-column">
              <h3>Active Missions & Project Status</h3>
              <ul className="briefing-list">
                {activeMissions.map((m) => (
                  <li key={String(m.id)}>
                    <span><strong>{String(m.title)}</strong> ({String(m.progress_percent)}%) — {String(m.next_action)}</span>
                    <Link to="/missions">Mission →</Link>
                  </li>
                ))}
                {projectStatus.map((p) => (
                  <li key={String(p.id)}>
                    <span><strong>{String(p.name)}</strong> · {String(p.status_label)}</span>
                    <Link to="/projects">Workspace →</Link>
                  </li>
                ))}
                {activeMissions.length === 0 && projectStatus.length === 0 && (
                  <li><span>No active missions or projects registered yet.</span></li>
                )}
              </ul>
            </div>

            <div className="briefing-column">
              <h3>Suggested Next Actions</h3>
              <ul className="briefing-list">
                {suggestedActions.length === 0 ? (
                  <li><span>Launch a mission or ask OMNIS to bootstrap a project.</span></li>
                ) : (
                  suggestedActions.map((act, idx) => (
                    <li key={`${String(act.title)}-${idx}`}>
                      <span>{String(act.title)}</span>
                      <Link to={String(act.to ?? "/chat")}>{String(act.label ?? "Act")} →</Link>
                    </li>
                  ))
                )}
              </ul>
            </div>
          </div>
          {wakeup && (
            <div className="wakeup-schedule-bar" role="region" aria-label="Desktop Morning Wakeup">
              <div className="wakeup-schedule-info">
                <span className="eyebrow">OS TRAY WAKEUP</span>
                <small>Opt-in native morning briefing digest outside the app window.</small>
              </div>
              <div className="wakeup-schedule-controls">
                <label className="wakeup-toggle">
                  <input
                    type="checkbox"
                    aria-label="Enable morning tray digest"
                    checked={Boolean(wakeup.enabled)}
                    onChange={(e) => void updateWakeup({ enabled: e.target.checked })}
                  />
                  <span>Enable tray digest</span>
                </label>
                <label className="wakeup-time-label">
                  <span>At</span>
                  <input
                    type="time"
                    aria-label="Morning wakeup time"
                    value={String(wakeup.morning_time ?? "08:30")}
                    onChange={(e) => void updateWakeup({ morning_time: e.target.value })}
                  />
                </label>
                <label className="wakeup-toggle">
                  <input
                    type="checkbox"
                    aria-label="Respect OS Do-Not-Disturb"
                    checked={wakeup.respect_dnd !== false}
                    onChange={(e) => void updateWakeup({ respect_dnd: e.target.checked })}
                  />
                  <span>Respect OS DND</span>
                </label>
                <button type="button" className="secondary-button" onClick={() => void previewWakeupDigest()}>
                  Preview tray digest
                </button>
              </div>
              {wakeupFeedback && <small className="wakeup-feedback">{wakeupFeedback}</small>}
            </div>
          )}
        </section>
      )}

      {/* PHASE 1 & PHASE 5: ATTENTION ENGINE */}
      {attention && (
        overdueApprovals.length > 0
        || unfinishedProjects.length > 0
        || repeatedFailures.length > 0
        || stalledGoals.length > 0
        || forgottenTasks.length > 0
        || recurringBehaviors.length > 0
        || googleAlerts.length > 0
      ) && (
        <section className="panel attention-panel" aria-label="Attention Engine">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">PROACTIVE OS · ATTENTION ENGINE</p>
              <h2>What needs your attention</h2>
            </div>
            <span className="tag amber">{recommendations.length} recommendation(s)</span>
          </div>
          <div className="attention-signals-grid">
            {overdueApprovals.map((item) => (
              <article className="attention-card critical" key={`att-app-${String(item.id)}`}>
                <span className="tag amber">Unresolved approval</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/approvals">Review approval →</Link>
              </article>
            ))}
            {googleAlerts.map((item) => (
              <article className="attention-card high" key={`att-goog-${String(item.id)}`}>
                <span className="tag amber">Google · {String(item.service)}</span>
                <strong>{String(item.title)}</strong>
                <Link to={String(item.action_to ?? "/google")}>{String(item.action_label ?? "Open Google Suite")} →</Link>
              </article>
            ))}
            {repeatedFailures.map((item) => (
              <article className="attention-card high" key={`att-fail-${String(item.id)}`}>
                <span className="tag amber">Repeated failure</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/repairs">Diagnose & repair →</Link>
              </article>
            ))}
            {unfinishedProjects.map((item) => (
              <article className="attention-card medium" key={`att-proj-${String(item.project_id)}`}>
                <span className="tag">Abandoned / Unfinished project</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/projects">Resume workspace →</Link>
              </article>
            ))}
            {stalledGoals.map((item) => (
              <article className="attention-card medium" key={`att-goal-${String(item.mission_id)}`}>
                <span className="tag">Stalled goal</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/missions">Advance mission →</Link>
              </article>
            ))}
            {forgottenTasks.map((item) => (
              <article className="attention-card normal" key={`att-task-${String(item.task_id)}`}>
                <span className="tag">Forgotten task</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/tasks">Complete task →</Link>
              </article>
            ))}
            {recurringBehaviors.map((item) => (
              <article className="attention-card normal" key={`att-beh-${String(item.id)}`}>
                <span className="tag">Recurring behavior</span>
                <strong>{String(item.summary)}</strong>
                <Link to="/chat">Continue habit →</Link>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
