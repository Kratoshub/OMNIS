import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, apiBaseUrl } from "../api/client";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";
import { AutonomousWorkflowCard } from "../components/AutonomousWorkflowCard";
import { useAppStore } from "../state/app-store";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" && !Array.isArray(v) ? (v as Rec) : {});

function navigateRoute(to: string) {
  if (window.location.protocol === "file:") {
    window.location.hash = `#${to}`;
  } else {
    window.history.pushState({}, "", to);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
}

export function WorkflowCenterPage() {
  const { projects, activeProjectId, eventCursor, setActiveProject, refresh } = useAppStore();
  const [workflows, setWorkflows] = useState<Rec[]>([]);
  const [objective, setObjective] = useState("");
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const list = await api.autonomousWorkflows?.(50);
      if (Array.isArray(list)) setWorkflows(list.map(asRec));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load workflows");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, eventCursor, projects.length]);

  useEffect(() => {
    const pollTimer = window.setInterval(() => {
      void load();
    }, 2200);
    return () => window.clearInterval(pollTimer);
  }, [load]);

  const launchObjective = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = objective.trim();
    if (!trimmed || launching) return;
    setLaunching(true);
    setError("");
    try {
      const created = await api.startAutonomousWorkflow(trimmed, { run_async: true });
      setObjective("");
      if (created && typeof created === "object") {
        setWorkflows((prev) => [asRec(created), ...prev.filter((w) => w.id !== asRec(created).id)]);
      }
      await refresh?.();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start autonomous workflow");
    } finally {
      setLaunching(false);
    }
  };

  const openProjectInChat = async (projectId: string, projectName: string) => {
    try {
      await api.setActiveProject(projectId);
      setActiveProject(projectId);
      await refresh?.();
    } catch {
      /* continue navigation */
    }
    navigateRoute(`/chat?ask=${encodeURIComponent(`Update my ${projectName} app to add `)}`);
  };

  const completedCount = workflows.filter((w) => w.state === "COMPLETED").length;
  const totalFixed = workflows.reduce((acc, w) => acc + Number(w.errors_fixed ?? 0), 0);
  const activeCount = workflows.filter((w) => w.state === "RUNNING" || w.state === "AWAITING_APPROVAL").length;

  return (
    <div className="page workflow-center-page">
      <PageHeader
        eyebrow="NIYANTRAKA · AUTONOMOUS ENGINE"
        title="Workflow Progress Center"
        action={
          <button type="button" className="secondary-button" onClick={() => navigateRoute("/projects")}>
            Open Projects ({projects.length}) →
          </button>
        }
      />

      <div className="stats-grid">
        <StatCard label="Total Workflows" value={workflows.length} detail={`${projects.length} registered workspace(s)`} />
        <StatCard label="Active / Gated" value={activeCount} detail="Running or awaiting approval" tone="amber" />
        <StatCard label="Completed (100%)" value={completedCount} detail="Verified across all gates" tone="green" />
        <StatCard label="Auto-Repaired Errors" value={totalFixed} detail="Healed without user prompts" tone="blue" />
      </div>

      <section className="panel" aria-label="Launch autonomous objective">
        <h2>Launch Autonomous Software Execution</h2>
        <p>Provide an objective once—OMNIS plans, selects specialized models, generates code with the Offline UI Pack, runs lint/typecheck/build/unittest/Chromium QA, self-heals defects, and verifies to 100%.</p>
        <form className="awf-launch-form" onSubmit={(e) => void launchObjective(e)}>
          <input
            aria-label="Autonomous objective"
            placeholder="e.g. Build a Pomodoro focus timer, Build a neon snake game, or Update my tracker..."
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
          />
          <button type="submit" className="primary-button" disabled={launching || !objective.trim()}>
            {launching ? "Executing Autonomously…" : "Execute Until Complete"}
          </button>
        </form>
        <div className="suggestions" style={{ marginTop: 10 }}>
          <button type="button" onClick={() => setObjective("Build a daily habit streak tracker.")}>Build a habit streak tracker</button>
          <button type="button" onClick={() => setObjective("Build a neon cyber brick breaker game.")}>Build a neon brick breaker game</button>
          <button type="button" onClick={() => setObjective("Build a personal expense analytics dashboard.")}>Build an expense dashboard</button>
        </div>
        {error && <p className="inline-action-error" role="alert">{error}</p>}
      </section>

      {projects.length > 0 && (
        <section className="panel" aria-label="Chat-built and registered workspaces">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">SYNCED FROM CONVERSE & PROJECTS</p>
              <h3>Built & Registered Workspaces ({projects.length})</h3>
            </div>
          </div>
          <div className="awf-gates-row" style={{ gap: 10, flexWrap: "wrap" }}>
            {projects.map((proj) => {
              const pName = String(proj.name ?? proj.id);
              const isAct = activeProjectId === proj.id || Boolean(proj.is_active);
              const linkedWfs = workflows.filter((w) => String(w.project_id ?? "") === proj.id);
              const previewPath = typeof proj.live_preview_url === "string" && proj.live_preview_url
                ? `${apiBaseUrl}${proj.live_preview_url}`
                : linkedWfs.find((w) => typeof w.live_preview_url === "string" && w.live_preview_url)
                  ? `${apiBaseUrl}${String(linkedWfs.find((w) => w.live_preview_url)?.live_preview_url)}`
                  : "";
              return (
                <div
                  key={proj.id}
                  className="awf-subpanel"
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    padding: "8px 12px",
                    border: isAct ? "1px solid rgba(91, 227, 211, 0.55)" : undefined,
                  }}
                >
                  <strong>{isAct ? "● " : ""}{pName}</strong>
                  <span className="plugin-scope-pill">{linkedWfs.length} workflow{linkedWfs.length === 1 ? "" : "s"}</span>
                  {previewPath && (
                    <a
                      href={previewPath}
                      target="_blank"
                      rel="noreferrer"
                      className="text-link"
                      style={{ margin: 0, padding: 0 }}
                    >
                      🚀 Live App ↗
                    </a>
                  )}
                  <button
                    type="button"
                    className="secondary-button"
                    style={{ padding: "4px 10px", minHeight: 28, fontSize: 12 }}
                    onClick={() => void openProjectInChat(proj.id, pName)}
                  >
                    Iterate in Chat
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {workflows.length === 0 ? (
        <EmptyState
          title="No autonomous workflows launched yet"
          purpose="Workflow Progress Center tracks multi-stage autonomous builds from 0% to 100% with live ETA, model routing, and self-healing telemetry."
          whyItMatters="You never need to type 'continue' or 'fix the errors'—OMNIS drives every subtask to verified completion."
          nextStep="Enter an objective above or ask Converse to 'Build a daily habit streak tracker.'"
        />
      ) : (
        <div className="awf-list">
          {workflows.map((wf) => (
            <AutonomousWorkflowCard
              key={String(wf.id)}
              workflow={wf}
              onUpdated={(updated) =>
                setWorkflows((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
              }
            />
          ))}
        </div>
      )}
    </div>
  );
}
