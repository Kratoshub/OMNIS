import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  apiBaseUrl,
  type Json,
  type ModelDownloadJobRecord,
  type WorkflowCapabilitiesResponse,
} from "../api/client";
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
  const [capabilities, setCapabilities] = useState<WorkflowCapabilitiesResponse | null>(null);
  const [installingModels, setInstallingModels] = useState(false);
  const [installJobs, setInstallJobs] = useState<ModelDownloadJobRecord[]>([]);
  const [installNotice, setInstallNotice] = useState("");
  const installAbortRef = useRef<AbortController | null>(null);
  const [objective, setObjective] = useState("");
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState("");

  const loadCapabilities = useCallback(async () => {
    try {
      const caps = await api.workflowCapabilities?.();
      if (caps) setCapabilities(caps);
    } catch {
      /* keep page usable */
    }
  }, []);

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
    void loadCapabilities();
  }, [load, loadCapabilities, eventCursor, projects.length]);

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

  const startRecommendedModelInstall = async () => {
    if (!capabilities || installingModels) return;
    setInstallingModels(true);
    setInstallNotice("");
    setError("");
    const controller = new AbortController();
    installAbortRef.current = controller;
    try {
      await api.streamOnboardingModelInstall(
        capabilities.recommended_tier || "standard",
        undefined,
        (event: Json) => {
          const job = event.job as ModelDownloadJobRecord | undefined;
          if (job && job.model_name) {
            setInstallJobs((current) => {
              const idx = current.findIndex((j) => j.model_name === job.model_name);
              if (idx >= 0) {
                const next = [...current];
                next[idx] = job;
                return next;
              }
              return [...current, job];
            });
          }
          if (event.event_type === "complete" && event.all_succeeded === true) {
            setInstallNotice("Recommended local coding model installed. AI Synthesis Mode is now unlocked.");
          }
        },
        controller.signal,
      );
      await loadCapabilities();
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(err instanceof Error ? err.message : "Failed to install recommended models.");
      }
    } finally {
      installAbortRef.current = null;
      setInstallingModels(false);
    }
  };

  return (
    <div className="page workflow-center-page">
      <PageHeader
        eyebrow="NIYANTRAKA · AUTONOMOUS ENGINE"
        title="Workflow Progress Center"
        action={
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            {capabilities && (
              <span
                className={`tag ${capabilities.has_coding_model ? "" : "amber"}`}
                data-testid="workflow-center-mode-badge"
              >
                {capabilities.has_coding_model ? "AI Synthesis Mode" : "Offline Scaffold Mode"}
              </span>
            )}
            <button type="button" className="secondary-button" onClick={() => navigateRoute("/projects")}>
              Open Projects ({projects.length}) →
            </button>
          </div>
        }
      />

      {capabilities && !capabilities.has_coding_model && (
        <section
          className="notice"
          role="status"
          data-testid="offline-workflow-banner"
          style={{ display: "grid", gap: 10 }}
        >
          <div>
            <strong>⚠ Offline Project Generation Mode</strong>
            <p style={{ margin: "6px 0 4px" }}>
              No local coding model is currently installed. OMNIS is generating a deterministic
              scaffold using local templates rather than AI synthesis. Install a coding model to
              unlock intelligent project generation.
            </p>
            <small className="muted">
              Recommended model: <code>{capabilities.recommended_coding_model}</code> · Download
              size: ~{capabilities.recommended_coding_size_gb.toFixed(1)} GB · Estimated storage:{" "}
              ~{capabilities.estimated_storage_gb.toFixed(1)} GB ({capabilities.disk_free_gb.toFixed(1)} GB free)
            </small>
          </div>
          {installNotice && <strong>{installNotice}</strong>}
          {installJobs.length > 0 && (
            <div style={{ display: "grid", gap: 6 }}>
              {installJobs.map((job) => (
                <div key={job.model_name} style={{ fontSize: 12 }}>
                  <code>{job.model_name}</code> — {job.status} ({Math.round(job.percent || 0)}%) · {job.status_detail}
                </div>
              ))}
            </div>
          )}
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            {capabilities.ollama_reachable ? (
              <button
                type="button"
                className="primary-button"
                disabled={installingModels}
                onClick={() => void startRecommendedModelInstall()}
              >
                {installingModels ? "Installing Recommended Models…" : "Install Recommended Models"}
              </button>
            ) : (
              <button
                type="button"
                className="primary-button"
                onClick={() => navigateRoute("/setup")}
              >
                Install Ollama &amp; Recommended Models →
              </button>
            )}
            <button
              type="button"
              className="secondary-button"
              onClick={() => void loadCapabilities()}
            >
              Re-check Local Models
            </button>
          </div>
        </section>
      )}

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
