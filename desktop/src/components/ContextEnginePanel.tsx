import { useEffect, useState, type FormEvent } from "react";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" ? (v as Rec) : {});

const PERSONAL_CATEGORIES = [
  ["goal", "Goals"],
  ["interest", "Interests"],
  ["recurring_project", "Recurring Projects"],
  ["communication_preference", "Communication"],
  ["habit", "Habits"],
  ["workflow", "Workflows"],
] as const;

export function ContextEnginePanel({
  conversationId,
  attachedNames = [],
  refreshTrigger = 0,
}: {
  conversationId?: string | null;
  attachedNames?: string[];
  refreshTrigger?: number;
}) {
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const storeProjects = useAppStore((s) => s.projects) ?? [];
  const storeMissions = useAppStore((s) => s.missions) ?? [];
  const storeMemories = useAppStore((s) => s.memories) ?? [];
  const storeApprovals = useAppStore((s) => s.approvals) ?? [];
  const storeTasks = useAppStore((s) => s.tasks) ?? [];

  const [snapshot, setSnapshot] = useState<Rec | null>(null);
  const [osState, setOsState] = useState<Rec | null>(null);
  const [routingHistory, setRoutingHistory] = useState<Rec[]>([]);
  const [entityNodes, setEntityNodes] = useState<Rec[]>([]);
  const [tab, setTab] = useState<"context" | "personal" | "brain">("context");
  const [traitCategory, setTraitCategory] = useState("goal");
  const [traitKey, setTraitKey] = useState("");
  const [traitValue, setTraitValue] = useState("");
  const [traitWhy, setTraitWhy] = useState("");
  const [statusNote, setStatusNote] = useState("");

  const loadContext = async () => {
    try {
      const res = await api.liveContext?.(activeProjectId ?? undefined, conversationId ?? undefined);
      if (res && typeof res === "object") setSnapshot(asRec(res));
    } catch {
      /* fallback to store values when mocked */
    }
    try {
      const stateRes = await api.omnisStateModel?.(activeProjectId ?? undefined, conversationId ?? undefined);
      if (stateRes && typeof stateRes === "object") setOsState(asRec(stateRes));
      const routeRes = await api.conversationRoutingLogs?.(8);
      if (Array.isArray(routeRes)) {
        setRoutingHistory(routeRes.map(asRec));
      } else if (routeRes && typeof routeRes === "object") {
        const items = asRec(routeRes).routing_decisions;
        if (Array.isArray(items)) setRoutingHistory(items.map(asRec));
      }
      const entRes = await api.conversationEntities?.();
      if (entRes && typeof entRes === "object") {
        const list = asRec(entRes).entities;
        if (Array.isArray(list)) setEntityNodes(list.map(asRec));
      }
    } catch {
      /* fallback when mocked */
    }
  };

  useEffect(() => {
    void loadContext();
  }, [
    activeProjectId,
    conversationId,
    refreshTrigger,
    storeProjects.length,
    storeMissions?.length,
    storeMemories.length,
    storeApprovals.length,
    storeTasks.length,
  ]);

  const currentProject = asRec(snapshot?.current_project ?? storeProjects.find((p) => p.id === activeProjectId) ?? storeProjects[0]);
  const activeMission = asRec(snapshot?.active_mission ?? storeMissions?.find((m) => m.status === "active") ?? storeMissions?.[0]);
  const memories = ((snapshot?.relevant_memories as Json[] | undefined) ?? storeMemories).slice(0, 5);
  const personalTraits = ((snapshot?.personal_intelligence as Json[] | undefined) ?? []);
  const pendingApprovals = ((snapshot?.pending_approvals as Json[] | undefined) ?? storeApprovals);
  const persistedAttachments = ((snapshot?.attachments as Json[] | undefined) ?? []);
  const execState = asRec(snapshot?.execution_state);
  const execStatus = String(
    execState.status ?? (pendingApprovals.length > 0 ? "AWAITING_APPROVAL" : storeTasks.length > 0 ? "IN_PROGRESS" : "IDLE"),
  );
  const execDetail = String(
    execState.detail ?? (pendingApprovals.length > 0 ? `${pendingApprovals.length} approval(s) pending` : "Ready for your next instruction"),
  );

  const approveInline = async (item: Rec) => {
    const id = String(item.id);
    const kind = String(item.kind ?? "plan");
    try {
      if (kind === "terminal") await api.approveTerminal?.(id);
      else if (kind === "changeset") await api.approveChangeSet?.(id);
      else await api.approvePlan?.(id);
      setStatusNote(`Approved ${kind} ${id.slice(0, 8)}.`);
      await useAppStore.getState().refresh?.();
      await loadContext();
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Approval failed");
    }
  };

  const addPersonalTrait = async (event: FormEvent) => {
    event.preventDefault();
    if (!traitKey.trim() || !traitValue.trim()) return;
    try {
      await api.upsertPersonalProfile?.(
        traitKey.trim(),
        traitValue.trim(),
        traitWhy.trim() || `Saved in ${traitCategory.replace(/_/g, " ")}`,
        traitCategory,
      );
      setTraitKey("");
      setTraitValue("");
      setTraitWhy("");
      setStatusNote("Personal intelligence updated.");
      await loadContext();
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Could not save trait");
    }
  };

  const forgetTrait = async (id: string) => {
    try {
      await api.forgetPersonalProfile?.(id);
      setStatusNote("Trait forgotten.");
      await loadContext();
    } catch (err) {
      setStatusNote(err instanceof Error ? err.message : "Could not forget trait");
    }
  };

  return (
    <aside className="context-engine-panel" aria-label="Visible Context Engine">
      <div className="context-engine-header">
        <div>
          <p className="eyebrow">CONTEXT ENGINE</p>
          <h3>What OMNIS knows</h3>
        </div>
        <div className="context-engine-tabs" role="tablist" aria-label="Context Engine views">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "context"}
            className={tab === "context" ? "active" : ""}
            onClick={() => setTab("context")}
          >
            Live Context
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "personal"}
            className={tab === "personal" ? "active" : ""}
            onClick={() => setTab("personal")}
          >
            Personal ({personalTraits.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "brain"}
            className={tab === "brain" ? "active" : ""}
            onClick={() => setTab("brain")}
          >
            OS Brain
          </button>
        </div>
      </div>

      {statusNote && <p className="context-status-note">{statusNote}</p>}

      {tab === "context" ? (
        <div className="context-sections">
          <section className="context-block" aria-label="Current Project">
            <header><span>Current Project</span><b>{currentProject.name ? "Active" : "None"}</b></header>
            <strong>{String(currentProject.name ?? "No active project yet")}</strong>
            {Boolean(currentProject.root_path || currentProject.path) && (
              <small>{String(currentProject.root_path ?? currentProject.path)}</small>
            )}
          </section>

          <section className="context-block" aria-label="Active Mission">
            <header>
              <span>Active Mission</span>
              <b>{activeMission.title ? `${Number(activeMission.progress_percent ?? 0)}%` : "None"}</b>
            </header>
            <strong>{String(activeMission.title ?? "No active mission yet")}</strong>
            {Boolean(activeMission.purpose) && <small>{String(activeMission.purpose)}</small>}
          </section>

          <section className="context-block" aria-label="Execution State">
            <header><span>Execution State</span><b className={`state-pill ${execStatus.toLowerCase()}`}>{execStatus.replace(/_/g, " ")}</b></header>
            <small>{execDetail}</small>
          </section>

          <section className="context-block" aria-label="Pending Approvals">
            <header><span>Pending Approvals</span><b>{pendingApprovals.length}</b></header>
            {pendingApprovals.length === 0 ? (
              <small>Approval queue is clear.</small>
            ) : (
              <ul className="context-mini-list">
                {pendingApprovals.slice(0, 4).map((item) => {
                  const rec = asRec(item);
                  return (
                    <li key={`${String(rec.kind)}:${String(rec.id)}`}>
                      <span>{String(rec.title ?? rec.command ?? rec.id)}</span>
                      <button type="button" onClick={() => void approveInline(rec)}>
                        Approve
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section className="context-block" aria-label="Relevant Memories">
            <header><span>Relevant Memories</span><b>{memories.length}</b></header>
            {memories.length === 0 ? (
              <small>No memories stored yet.</small>
            ) : (
              <ul className="context-mini-list">
                {memories.map((m) => {
                  const rec = asRec(m);
                  return <li key={String(rec.id)}><span>{String(rec.content).slice(0, 90)}</span></li>;
                })}
              </ul>
            )}
          </section>

          <section className="context-block" aria-label="Context Attachments">
            <header><span>Attachments</span><b>{attachedNames.length + persistedAttachments.length}</b></header>
            {attachedNames.length === 0 && persistedAttachments.length === 0 ? (
              <small>No files attached to this context.</small>
            ) : (
              <ul className="context-mini-list">
                {attachedNames.map((name) => <li key={`staged-${name}`}><span>{name} (staged)</span></li>)}
                {persistedAttachments.map((att) => {
                  const rec = asRec(att);
                  return <li key={String(rec.id ?? rec.name)}><span>{String(rec.name)}</span></li>;
                })}
              </ul>
            )}
          </section>
        </div>
      ) : tab === "personal" ? (
        <div className="context-sections" aria-label="Personal Intelligence Memory">
          <form className="personal-trait-form" onSubmit={(e) => void addPersonalTrait(e)}>
            <select
              aria-label="Personal intelligence category"
              value={traitCategory}
              onChange={(e) => setTraitCategory(e.target.value)}
            >
              {PERSONAL_CATEGORIES.map(([val, label]) => (
                <option key={val} value={val}>{label}</option>
              ))}
            </select>
            <input
              aria-label="Personal trait key"
              placeholder="Trait key (e.g. primary_goal, daily_habit)"
              value={traitKey}
              onChange={(e) => setTraitKey(e.target.value)}
            />
            <input
              aria-label="Personal trait value"
              placeholder="What OMNIS should remember about you..."
              value={traitValue}
              onChange={(e) => setTraitValue(e.target.value)}
            />
            <input
              aria-label="Personal trait reason"
              placeholder="Why (transparent provenance)"
              value={traitWhy}
              onChange={(e) => setTraitWhy(e.target.value)}
            />
            <button type="submit" className="primary-button" disabled={!traitKey.trim() || !traitValue.trim()}>
              Remember trait
            </button>
          </form>

          {personalTraits.length === 0 ? (
            <small className="muted">
              Talk naturally in chat (e.g., “My goal is…”, “I prefer…”, “Every morning I…”, “I usually…”) or add a trait above.
            </small>
          ) : (
            <ul className="personal-trait-list">
              {personalTraits.map((item) => {
                const rec = asRec(item);
                return (
                  <li key={String(rec.id)} className="personal-trait-item">
                    <div>
                      <span className="tag">{String(rec.category ?? "preference").replace(/_/g, " ")}</span>
                      <strong>{String(rec.key)}: {String(rec.value)}</strong>
                      <small>{String(rec.why)}</small>
                    </div>
                    <button type="button" onClick={() => void forgetTrait(String(rec.id))}>
                      Forget
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      ) : (
        <div className="context-sections" aria-label="OMNIS OS Brain State">
          <section className="context-block" aria-label="Running Executions">
            <header>
              <span>Running Executions</span>
              <b>{Array.isArray(osState?.running_executions) ? osState.running_executions.length : 0}</b>
            </header>
            {Array.isArray(osState?.running_executions) && osState.running_executions.length > 0 ? (
              <ul className="context-mini-list">
                {(osState.running_executions as Json[]).slice(0, 4).map((ex, i) => {
                  const rec = asRec(ex);
                  return <li key={`${String(rec.id ?? i)}`}><span>{String(rec.title ?? rec.id)} ({String(rec.state)})</span></li>;
                })}
              </ul>
            ) : <small>No active background executions.</small>}
          </section>

          <section className="context-block" aria-label="Recent Files">
            <header>
              <span>Recent Files</span>
              <b>{Array.isArray(osState?.recent_files) ? osState.recent_files.length : 0}</b>
            </header>
            {Array.isArray(osState?.recent_files) && osState.recent_files.length > 0 ? (
              <ul className="context-mini-list">
                {(osState.recent_files as Json[]).slice(0, 5).map((f, i) => {
                  const rec = asRec(f);
                  return <li key={`${String(rec.path ?? i)}`}><span>{String(rec.path)}</span></li>;
                })}
              </ul>
            ) : <small>No recent repository files indexed yet.</small>}
          </section>

          <section className="context-block" aria-label="Recent Events">
            <header>
              <span>Recent Events</span>
              <b>{Array.isArray(osState?.recent_events) ? osState.recent_events.length : 0}</b>
            </header>
            {Array.isArray(osState?.recent_events) && osState.recent_events.length > 0 ? (
              <ul className="context-mini-list">
                {(osState.recent_events as Json[]).slice(0, 4).map((ev, i) => {
                  const rec = asRec(ev);
                  return <li key={`${String(rec.id ?? i)}`}><span>{String(rec.event_type ?? "event")}</span></li>;
                })}
              </ul>
            ) : <small>No recent runtime events.</small>}
          </section>

          <section className="context-block" aria-label="Cross-Source Entity Graph">
            <header>
              <span>Person & Project Graph</span>
              <b>{entityNodes.length}</b>
            </header>
            {entityNodes.length > 0 ? (
              <ul className="context-mini-list">
                {entityNodes.slice(0, 5).map((ent, i) => (
                  <li key={`${String(ent.id ?? i)}`}>
                    <span>
                      <b>{String(ent.name)}</b> ({Number(ent.linked_sources_count ?? 1)} sources linked)
                    </span>
                  </li>
                ))}
              </ul>
            ) : <small>Connect Gmail/Calendar to link contacts across docs & missions.</small>}
          </section>

          <section className="context-block" aria-label="Recent Routing Decisions">
            <header>
              <span>Intent & Source Router</span>
              <b>{routingHistory.length}</b>
            </header>
            {routingHistory.length > 0 ? (
              <ul className="context-mini-list">
                {routingHistory.slice(0, 5).map((r, i) => (
                  <li key={`${String(r.id ?? i)}`}>
                    <span>
                      <b>{String(r.question_type)}</b>: {Array.isArray(r.queried_sources) ? (r.queried_sources as unknown[]).slice(0, 3).map(String).join(", ") : ""}
                    </span>
                  </li>
                ))}
              </ul>
            ) : <small>Send a prompt in Converse to inspect routing telemetry.</small>}
          </section>
        </div>
      )}
    </aside>
  );
}

export function UnifiedWorkflowCard({
  workflow,
  onUpdated,
}: {
  workflow: Rec;
  onUpdated?: () => void;
}) {
  const project = asRec(workflow.project);
  const mission = asRec(workflow.mission);
  const plan = asRec(workflow.plan);
  const initialTasks = ((workflow.tasks as Json[] | undefined) ?? []).map(asRec);
  const initialStages = ((workflow.stages as Json[] | undefined) ?? []).map(asRec);

  const [planState, setPlanState] = useState(String(plan.state ?? "AWAITING_APPROVAL"));
  const [progressPercent, setProgressPercent] = useState(Number(mission.progress_percent ?? 0));
  const [tasks, setTasks] = useState<Rec[]>(initialTasks);
  const [stages, setStages] = useState<Rec[]>(initialStages);
  const [summary, setSummary] = useState("");
  const [executing, setExecuting] = useState(false);
  const [error, setError] = useState("");

  const approveAndRun = async () => {
    setExecuting(true);
    setError("");
    try {
      const res = asRec(await api.approveAndExecuteWorkflow(String(plan.id), String(mission.id)));
      setPlanState(String(res.state ?? "COMPLETED"));
      setProgressPercent(Number(res.mission_progress_percent ?? 100));
      if (Array.isArray(res.stages)) setStages(res.stages.map(asRec));
      if (typeof res.summary === "string") setSummary(res.summary);
      setTasks((prev) => prev.map((t) => ({ ...t, status: "completed" })));
      await useAppStore.getState().refresh?.();
      onUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Workflow execution failed");
    } finally {
      setExecuting(false);
    }
  };

  const toggleTask = async (taskId: string, currentStatus: string) => {
    const nextStatus = currentStatus === "completed" ? "pending" : "completed";
    setTasks((prev) => prev.map((t) => (String(t.id) === taskId ? { ...t, status: nextStatus } : t)));
    try {
      await api.updateTask?.(taskId, nextStatus);
      await useAppStore.getState().refresh?.();
      onUpdated?.();
    } catch {
      /* ignore */
    }
  };

  return (
    <section className="unified-workflow-card" aria-label="Unified Agentic Workflow">
      <div className="unified-workflow-header">
        <div>
          <span className="eyebrow">UNIFIED INTELLIGENCE & AGENTIC WORKFLOW</span>
          <h4>{String(workflow.subject ?? project.name ?? "Unified Workspace")}</h4>
        </div>
        <span className="tag">{planState === "COMPLETED" ? "Verified & Completed" : "Awaiting Approval"}</span>
      </div>

      <div className="unified-pillars-summary">
        <div><span>Project</span><strong>{String(project.name)}</strong></div>
        <div><span>Mission</span><strong>{String(mission.title)} ({progressPercent}%)</strong></div>
        <div><span>Tasks</span><strong>{tasks.filter((t) => t.status === "completed").length}/{tasks.length} done</strong></div>
        <div><span>Plan</span><strong>{planState}</strong></div>
      </div>

      <ol className="unified-stage-pipeline" aria-label="Agentic workflow stages">
        {stages.map((s) => (
          <li key={String(s.stage)} className={`stage-${String(s.status)}`}>
            <b>{s.status === "completed" ? "✓" : s.status === "awaiting_approval" ? "!" : "·"}</b>
            <div>
              <strong>{String(s.stage)}</strong>
              <small>{String(s.detail)}</small>
            </div>
          </li>
        ))}
      </ol>

      <div className="unified-tasks-inline">
        <strong>Tracked Tasks (click to toggle without leaving chat)</strong>
        <ul>
          {tasks.map((t) => {
            const done = t.status === "completed";
            return (
              <li key={String(t.id)}>
                <label>
                  <input
                    type="checkbox"
                    checked={done}
                    onChange={() => void toggleTask(String(t.id), String(t.status))}
                  />
                  <span>{String(t.title)}</span>
                </label>
              </li>
            );
          })}
        </ul>
      </div>

      {error && <p className="attachment-error" role="alert">{error}</p>}
      {summary && <p className="unified-verified-summary">{summary}</p>}

      {planState !== "COMPLETED" && (
        <div className="unified-workflow-actions">
          <button
            type="button"
            className="primary-button"
            disabled={executing}
            onClick={() => void approveAndRun()}
          >
            {executing ? "Approving, executing & verifying…" : "Approve, Execute & Verify Workflow"}
          </button>
        </div>
      )}
    </section>
  );
}
