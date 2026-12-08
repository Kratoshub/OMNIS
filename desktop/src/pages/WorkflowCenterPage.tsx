import { ChangeEvent, FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  api,
  apiBaseUrl,
  type ChatAttachment,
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
  const [projectName, setProjectName] = useState("");
  const [objective, setObjective] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<File[]>([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState("");

  const encodeFileBase64 = (file: File): Promise<ChatAttachment> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const raw = typeof reader.result === "string" ? reader.result : "";
        const base64 = raw.includes(",") ? raw.split(",")[1] : raw;
        resolve({ name: file.name, content_base64: base64 });
      };
      reader.onerror = () => reject(new Error(`Could not read ${file.name}`));
      reader.readAsDataURL(file);
    });

  const handleAttachFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(event.target.files ?? []);
    if (picked.length > 0) {
      setAttachedFiles((prev) => [...prev, ...picked].slice(0, 6));
    }
    event.target.value = "";
  };

  useEffect(() => {
    const rawSearch = window.location.protocol === "file:"
      ? (window.location.hash.split("?")[1] || "")
      : window.location.search.replace(/^\?/, "");
    if (!rawSearch) return;
    const params = new URLSearchParams(rawSearch);
    const qName = params.get("name");
    const qBrief = params.get("brief");
    if (qName) setProjectName(qName);
    if (qBrief) setObjective(qBrief);
  }, []);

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
    const cleanName = projectName.trim();
    if ((!trimmed && attachedFiles.length === 0) || launching) return;
    setLaunching(true);
    setError("");
    try {
      const encodedAttachments = attachedFiles.length
        ? await Promise.all(attachedFiles.map(encodeFileBase64))
        : undefined;
      const created = await api.startAutonomousWorkflow(trimmed || `Build ${cleanName || "attached specification"}`, {
        run_async: true,
        project_name: cleanName || undefined,
        project_brief: trimmed || undefined,
        attachments: encodedAttachments,
      });
      setProjectName("");
      setObjective("");
      setAttachedFiles([]);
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
        <h2>Workflow Center Studio</h2>
        <p>Separate your product name from its requirements—OMNIS analyzes domain intelligence, designs a relational SQLAlchemy schema, builds a multi-page SaaS UI with Chart.js, verifies CRUD &amp; cascade tests, and launches it locally.</p>
        <form className="awf-launch-form" style={{ display: "grid", gap: 12 }} onSubmit={(e) => void launchObjective(e)}>
          <div style={{ display: "grid", gap: 6 }}>
            <label htmlFor="wf-project-name" style={{ fontSize: 12, fontWeight: 600, color: "var(--muted)" }}>
              Project Name
            </label>
            <input
              id="wf-project-name"
              aria-label="Project Name"
              placeholder="e.g. FoundryOS, CampusHub, NovaStore"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
            />
          </div>
          <div style={{ display: "grid", gap: 6 }}>
            <label htmlFor="wf-project-brief" style={{ fontSize: 12, fontWeight: 600, color: "var(--muted)" }}>
              Project Brief
            </label>
            <textarea
              id="wf-project-brief"
              aria-label="Project Brief"
              rows={3}
              placeholder="Describe what you're building, who uses it, and what workflows matter..."
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              style={{
                width: "100%",
                padding: "10px 12px",
                borderRadius: 10,
                border: "1px solid var(--border)",
                background: "var(--surface)",
                color: "var(--text)",
                fontFamily: "inherit",
                resize: "vertical",
              }}
            />
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".md,.txt,.json,.csv,.pdf,.docx,.png,.jpg,.jpeg,.py,.ts,.tsx,.js,.html,.css,.sql,.yaml,.yml"
                style={{ display: "none" }}
                onChange={handleAttachFiles}
              />
              <button
                type="button"
                className="secondary-button"
                onClick={() => fileInputRef.current?.click()}
                disabled={launching}
              >
                📎 Attach Files (PRD, PDF, CSV, Mockup)
              </button>
              {attachedFiles.map((file, idx) => (
                <span key={`${file.name}-${idx}`} className="tag" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  {file.name}
                  <button
                    type="button"
                    aria-label={`Remove ${file.name}`}
                    style={{ background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}
                    onClick={() => setAttachedFiles((prev) => prev.filter((_, i) => i !== idx))}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
            <button type="submit" className="primary-button" disabled={launching || (!objective.trim() && attachedFiles.length === 0)}>
              {launching ? "Executing Autonomously…" : "Execute Until Complete"}
            </button>
          </div>
        </form>
        <div className="suggestions" style={{ marginTop: 10 }}>
          <button
            type="button"
            onClick={() => {
              setProjectName("FoundryOS");
              setObjective("A startup operating system that helps founders manage teams, projects, investors, runway, funding rounds, and milestones.");
            }}
          >
            FoundryOS · Startup OS
          </button>
          <button
            type="button"
            onClick={() => {
              setProjectName("CampusHub");
              setObjective("A university study platform for students and professors to manage subjects, assignments, materials, and announcements.");
            }}
          >
            CampusHub · University Platform
          </button>
          <button
            type="button"
            onClick={() => {
              setProjectName("NovaStore");
              setObjective("An e-commerce operations platform for managing products, inventory, customer accounts, orders, and order items.");
            }}
          >
            NovaStore · E-Commerce
          </button>
          <button
            type="button"
            onClick={() => {
              setProjectName("MedFlow");
              setObjective("A hospital clinic scheduling system for doctors, patients, and daily appointments.");
            }}
          >
            MedFlow · Hospital Clinic
          </button>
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
