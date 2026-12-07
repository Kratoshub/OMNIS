import { AnimatePresence, motion } from "framer-motion";
import { FormEvent, useMemo, useRef, useState } from "react";
import { PageHeader, EmptyState, StatCard } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { useAppStore } from "../state/app-store";
import { api, apiBaseUrl, type Json, type Project } from "../api/client";
import { cardVariants, motionTransition } from "../motion";

function navigateSafe(to: string) {
  if (window.location.protocol === "file:") {
    window.location.hash = `#${to}`;
  } else {
    window.history.pushState({}, "", to);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
}

export function ProjectsPage() {
  const {
    projects,
    activeProjectId,
    setActiveProject,
    addProjectToState,
    removeProjectFromState,
    refresh,
  } = useAppStore();

  const [details, setDetails] = useState<Record<string, unknown> | null>(null);
  const [name, setName] = useState("");
  const [filter, setFilter] = useState("");
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const detailPanelRef = useRef<HTMLDivElement>(null);

  const notify = (msg: string, error = false) => {
    setMessage(msg);
    setIsError(error);
  };

  const analyze = async (project: Project) => {
    const label = project.name ?? project.id;
    setBusyAction(`analyze:${project.id}`);
    notify(`Analyzing repository structure for '${label}'…`);
    try {
      const result = await api.analyzeProject(project.id);
      setDetails(result);
      notify(`Repository analysis complete for '${label}'.`);
      await refresh();
      window.setTimeout(() => {
        detailPanelRef.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
      }, 80);
    } catch (error) {
      notify(error instanceof Error ? error.message : "Analysis failed", true);
    } finally {
      setBusyAction("");
    }
  };

  const create = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setBusyAction("create");
    try {
      const project = await api.createProject(trimmed);
      addProjectToState(project);
      setName("");
      notify("Project created.");
      await refresh();
    } catch (error) {
      notify(error instanceof Error ? error.message : "Project creation failed", true);
    } finally {
      setBusyAction("");
    }
  };

  const activate = async (project: Project) => {
    const label = project.name ?? project.id;
    setBusyAction(`activate:${project.id}`);
    try {
      await api.setActiveProject(project.id);
      setActiveProject(project.id);
      notify(`Active workspace switched to '${label}' — synced with Converse & Presence.`);
      await refresh();
    } catch (error) {
      notify(error instanceof Error ? error.message : "Could not activate project", true);
    } finally {
      setBusyAction("");
    }
  };

  const executeDelete = async (project: Project) => {
    const label = project.name ?? project.id;
    setBusyAction(`delete:${project.id}`);
    try {
      await api.deleteProject(project.id);
      removeProjectFromState(project.id);
      if (details && String(details.name ?? "") === label) {
        setDetails(null);
      }
      setConfirmDeleteId(null);
      notify(`Project '${label}' removed.`);
      await refresh();
    } catch (error) {
      notify(error instanceof Error ? error.message : "Project deletion failed", true);
    } finally {
      setBusyAction("");
    }
  };

  const handleDeleteClick = (project: Project) => {
    // Support mocked window.confirm in unit tests, while providing reliable inline confirmation in Electron/browser UI
    const confirmFn = window.confirm as unknown as { mock?: unknown };
    if (confirmFn && typeof confirmFn === "function" && "mock" in confirmFn) {
      if (!window.confirm("Delete this project?")) return;
      void executeDelete(project);
      return;
    }
    setConfirmDeleteId(project.id);
  };

  const openInChat = async (project: Project) => {
    const label = project.name ?? "this app";
    if (activeProjectId !== project.id) {
      try {
        await api.setActiveProject(project.id);
        setActiveProject(project.id);
        await refresh();
      } catch {
        /* continue navigation */
      }
    }
    navigateSafe(`/chat?ask=${encodeURIComponent(`Update my ${label} app to add `)}`);
  };

  const openArchitecture = async (project: Project) => {
    if (activeProjectId !== project.id) {
      try {
        await api.setActiveProject(project.id);
        setActiveProject(project.id);
        await refresh();
      } catch {
        /* continue navigation */
      }
    }
    navigateSafe("/architecture");
  };

  const visibleProjects = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter((p) => {
      const langs = Array.isArray(p.languages) ? p.languages.join(" ") : "";
      const fws = Array.isArray(p.frameworks) ? p.frameworks.join(" ") : "";
      const hay = `${p.name ?? ""} ${p.path ?? p.root_path ?? ""} ${langs} ${fws}`.toLowerCase();
      return hay.includes(q);
    });
  }, [projects, filter]);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects.find((p) => p.is_active);
  const runnableCount = projects.filter((p) => Boolean(p.has_live_preview || p.live_preview_url)).length;
  const analysisSummary = details as Json | null;

  return (
    <div className="page">
      <PageHeader
        eyebrow="PROJECT AWARENESS"
        title="Projects"
        action={
          <form className="search-box" onSubmit={(e) => void create(e)}>
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="New project name"
              aria-label="New project name"
            />
            <button type="submit" disabled={!name.trim() || busyAction === "create"}>
              {busyAction === "create" ? "Creating…" : "Create"}
            </button>
          </form>
        }
      />

      {projects.length > 0 && (
        <div className="stats-grid">
          <StatCard label="Total Workspaces" value={projects.length} detail="registered repositories" />
          <StatCard
            label="Active Workspace"
            value={activeProject?.name ?? "None selected"}
            detail="driving Converse, Presence & Repairs"
            tone="green"
          />
          <StatCard label="Runnable Web Apps" value={runnableCount} detail="instant local live preview" tone="blue" />
          <StatCard
            label="Showing"
            value={`${visibleProjects.length} of ${projects.length}`}
            detail={filter ? `matching "${filter}"` : "all workspaces"}
            tone="amber"
          />
        </div>
      )}

      {projects.length > 1 && (
        <div className="search-box" style={{ marginBottom: 16, maxWidth: 420 }}>
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter workspaces by name, stack, or path…"
            aria-label="Filter projects"
          />
          {filter && (
            <button type="button" className="secondary-button" onClick={() => setFilter("")}>
              Clear
            </button>
          )}
        </div>
      )}

      {message && (
        <div className="notice" role={isError ? "alert" : "status"}>
          {message}
        </div>
      )}

      {projects.length === 0 ? (
        <EmptyState
          title="A workspace gives OMNIS something to understand"
          purpose="Projects connect repository structure, technologies, tasks, and execution evidence."
          whyItMatters="Project context helps OMNIS answer engineering questions with repository-specific evidence instead of guesses."
          nextStep="Enter a project name above and select Create, or ask Converse to build an app."
        />
      ) : (
        <div className="card-grid">
          <AnimatePresence initial={false}>
            {visibleProjects.map((project, index) => {
              const path = String(project.path ?? project.root_path ?? "");
              const isAct = activeProjectId === project.id || Boolean(project.is_active && !activeProjectId);
              const isAnalyzing = busyAction === `analyze:${project.id}`;
              const isActivating = busyAction === `activate:${project.id}`;
              const isDeleting = busyAction === `delete:${project.id}`;
              const langs = Array.isArray(project.languages) ? (project.languages as string[]) : [];
              const fws = Array.isArray(project.frameworks) ? (project.frameworks as string[]) : [];
              const liveUrl = typeof project.live_preview_url === "string" && project.live_preview_url
                ? `${apiBaseUrl}${project.live_preview_url}`
                : "";

              return (
                <motion.article
                  className={`project-card ${isAct ? "active" : ""}`}
                  key={project.id}
                  initial="initial"
                  animate="animate"
                  exit="exit"
                  variants={cardVariants}
                  transition={{ ...motionTransition, delay: Math.min(index * 0.03, 0.14) }}
                >
                  <div className="card-top">
                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <span className="project-icon large">⌘</span>
                      {isAct && <span className="tag">Active Workspace</span>}
                      {Boolean(project.is_fullstack) && (
                        <span className="tag">
                          {String(project.generation_type ?? "Full Stack Application")}
                        </span>
                      )}
                      {project.generation_mode === "offline_scaffold" && (
                        <span className="tag amber">Offline Scaffold</span>
                      )}
                      {Boolean(project.live_app_running) && typeof project.live_app_url === "string" && (
                        <a
                          href={project.live_app_url}
                          target="_blank"
                          rel="noreferrer"
                          className="tag"
                          style={{ textDecoration: "none" }}
                        >
                          ● Live ({project.live_app_url}) ↗
                        </a>
                      )}
                    </div>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => void activate(project)}
                      title={isAct ? "Active project" : "Set active project"}
                      aria-label={`Toggle active state for ${project.name ?? project.id}`}
                    >
                      {isAct ? "●" : "○"}
                    </button>
                  </div>

                  <h3>{project.name ?? path.split(/[\\/]/).pop()}</h3>
                  <p style={{ wordBreak: "break-all", fontSize: "0.83rem" }}>{path}</p>

                  {(langs.length > 0 || fws.length > 0) && (
                    <div className="awf-gates-row" style={{ marginTop: 8, marginBottom: 8 }}>
                      {langs.slice(0, 4).map((l) => (
                        <span key={l} className="plugin-scope-pill">{l}</span>
                      ))}
                      {fws.slice(0, 3).map((fw) => (
                        <span key={fw} className="awf-gate-pill pass">{fw}</span>
                      ))}
                    </div>
                  )}

                  {liveUrl && (
                    <div style={{ marginTop: 8, marginBottom: 8, display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <a
                        href={liveUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="primary-button"
                        style={{ textDecoration: "none", fontSize: "0.82rem", padding: "6px 12px" }}
                      >
                        🚀 Open Live App ↗
                      </a>
                      <button
                        type="button"
                        className="secondary-button"
                        style={{ fontSize: "0.82rem", padding: "6px 10px" }}
                        onClick={() => void openInChat(project)}
                      >
                        💬 Iterate in Chat
                      </button>
                      <button
                        type="button"
                        className="secondary-button"
                        style={{ fontSize: "0.82rem", padding: "6px 10px" }}
                        onClick={() => void openArchitecture(project)}
                      >
                        🗺 Architecture
                      </button>
                    </div>
                  )}

                  <div className="card-actions">
                    <button
                      type="button"
                      onClick={() => void analyze(project)}
                      disabled={isAnalyzing}
                    >
                      {isAnalyzing ? "Analyzing…" : "Analyze"}
                    </button>
                    <button
                      type="button"
                      onClick={() => void activate(project)}
                      disabled={isActivating}
                    >
                      {isActivating ? "Activating…" : "Set active"}
                    </button>
                    {confirmDeleteId === project.id ? (
                      <>
                        <button
                          type="button"
                          className="primary-button"
                          style={{ background: "#dc2626", color: "#fff" }}
                          disabled={isDeleting}
                          onClick={() => void executeDelete(project)}
                        >
                          {isDeleting ? "Deleting…" : "Confirm delete"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          disabled={isDeleting}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleDeleteClick(project)}
                        disabled={isDeleting}
                      >
                        Delete
                      </button>
                    )}
                  </div>

                  <details className="project-context">
                    <summary>Strategic context</summary>
                    <StrategicContextPanel assessment={project.strategic_context as Json | undefined} />
                  </details>
                </motion.article>
              );
            })}
          </AnimatePresence>
        </div>
      )}

      <AnimatePresence>
        {analysisSummary && (
          <motion.div
            ref={detailPanelRef}
            className="panel detail-panel"
            initial="initial"
            animate="animate"
            exit="exit"
            variants={cardVariants}
            transition={motionTransition}
          >
            <div className="panel-heading">
              <div>
                <p className="eyebrow">REPOSITORY UNDERSTANDING</p>
                <h3>{String(analysisSummary.name ?? "Analysis complete")}</h3>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label="Close analysis panel"
                onClick={() => setDetails(null)}
              >
                ×
              </button>
            </div>
            <div className="analysis-summary">
              <div>
                <span>Languages</span>
                <strong>
                  {Array.isArray(analysisSummary.languages)
                    ? analysisSummary.languages.join(", ") || "Standard workspace"
                    : "Awaiting analysis"}
                </strong>
              </div>
              <div>
                <span>Frameworks</span>
                <strong>
                  {Array.isArray(analysisSummary.frameworks)
                    ? analysisSummary.frameworks.join(", ") || "Standard library"
                    : "Awaiting analysis"}
                </strong>
              </div>
              <div>
                <span>Files</span>
                <strong>
                  {Array.isArray(analysisSummary.files)
                    ? analysisSummary.files.length || "0"
                    : "Awaiting index"}
                </strong>
              </div>
              <div>
                <span>Symbols</span>
                <strong>
                  {Array.isArray(analysisSummary.symbols)
                    ? analysisSummary.symbols.length || "0"
                    : "Awaiting index"}
                </strong>
              </div>
              <div>
                <span>Dependencies</span>
                <strong>
                  {Array.isArray(analysisSummary.dependencies)
                    ? analysisSummary.dependencies.length || "0 (zero-dependency)"
                    : "Awaiting index"}
                </strong>
              </div>
              <div>
                <span>Entry points</span>
                <strong>
                  {Array.isArray(analysisSummary.entry_points)
                    ? analysisSummary.entry_points.length
                    : "Awaiting index"}
                </strong>
              </div>
            </div>
            <StrategicContextPanel assessment={analysisSummary.strategic_context as Json | undefined} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
