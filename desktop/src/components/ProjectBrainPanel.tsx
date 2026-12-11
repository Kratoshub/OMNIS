import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";

export function ProjectBrainPanel() {
  const open = useCoreStore((s) => s.projectBrainOpen);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const setActiveProject = useAppStore((s) => s.setActiveProject);
  const addProjectToState = useAppStore((s) => s.addProjectToState);
  const memories = useAppStore((s) => s.memories);
  const tasks = useAppStore((s) => s.tasks);
  const approvals = useAppStore((s) => s.approvals);

  const selectedId = activeProjectId ?? projects[0]?.id;
  const activeProject = projects.find((p) => p.id === selectedId);

  const [architecture, setArchitecture] = useState<Json | null>(null);
  const [graphSummary, setGraphSummary] = useState<Record<string, number> | null>(null);
  const [summaryText, setSummaryText] = useState<string>("");
  const [analyzing, setAnalyzing] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [importName, setImportName] = useState("");
  const [importPath, setImportPath] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  useEffect(() => {
    if (!open || !selectedId) return;
    let active = true;
    setStatusMsg("");

    void Promise.allSettled([
      api.projectArchitecture?.(selectedId),
      api.projectGraph?.(selectedId),
      api.projectSummary?.(selectedId),
    ]).then(([archRes, graphRes, sumRes]) => {
      if (!active) return;
      if (archRes.status === "fulfilled" && archRes.value) {
        setArchitecture(archRes.value);
      } else {
        setArchitecture(null);
      }
      if (graphRes.status === "fulfilled" && graphRes.value && typeof graphRes.value === "object") {
        const s = (graphRes.value as Record<string, unknown>).summary;
        if (s && typeof s === "object") {
          setGraphSummary(s as Record<string, number>);
        } else {
          setGraphSummary(null);
        }
      }
      if (sumRes.status === "fulfilled" && sumRes.value && typeof sumRes.value === "object") {
        const val = sumRes.value as Record<string, unknown>;
        setSummaryText(String(val.summary ?? val.overview ?? ""));
      } else {
        setSummaryText("");
      }
    });

    return () => {
      active = false;
    };
  }, [open, selectedId]);

  const handleAnalyze = async () => {
    if (!selectedId || analyzing) return;
    setAnalyzing(true);
    setCoreState("MEMORY_RETRIEVAL", "Indexing repository architecture and dependencies...");
    try {
      const result = await api.analyzeProject(selectedId);
      setArchitecture(result);
      setStatusMsg("Repository knowledge graph refreshed.");
      setCoreState("SUCCESS", "Project Brain updated.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not analyze repository.");
      setCoreState("ERROR", "Repository analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleImportSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const name = importName.trim();
    const path = importPath.trim();
    if (!name) return;
    setAnalyzing(true);
    try {
      const created = await api.createProject(name, path || undefined);
      addProjectToState(created);
      await setActiveProject(created.id);
      if (path) {
        await api.analyzeProject(created.id).catch(() => {});
      }
      setImportName("");
      setImportPath("");
      setShowImport(false);
      setStatusMsg(`Imported "${created.name}" into Project Brain.`);
      setCoreState("SUCCESS", `Imported ${created.name}.`);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to import repository.");
    } finally {
      setAnalyzing(false);
    }
  };

  const languages = Array.isArray(architecture?.languages) ? architecture.languages.map(String) : [];
  const frameworks = Array.isArray(architecture?.frameworks) ? architecture.frameworks.map(String) : [];
  const dependencies = Array.isArray(architecture?.dependencies)
    ? architecture.dependencies.map(String).slice(0, 10)
    : [];
  const entryPoints = Array.isArray(architecture?.entry_points)
    ? architecture.entry_points.map(String).slice(0, 4)
    : [];

  const projectMemories = memories.slice(0, 4);
  const openTasks = tasks.filter((t) => String(t.status ?? "") !== "completed").slice(0, 4);

  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          className="v2-brain-drawer"
          aria-label="Project Brain"
          data-testid="project-brain-panel"
          initial={{ opacity: 0, x: 28 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 28 }}
          transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="v2-brain-header">
            <div>
              <h3>Project Brain</h3>
              <small>Live Architecture &amp; Decision Memory</small>
            </div>
            <button
              type="button"
              className="v2-icon-pill"
              onClick={() => toggleProjectBrain(false)}
              aria-label="Close Project Brain"
            >
              ×
            </button>
          </div>

          <div className="v2-brain-body">
            {projects.length > 0 ? (
              <div style={{ display: "flex", gap: 6 }}>
                <select
                  className="v2-brain-select"
                  aria-label="Active project in Project Brain"
                  value={selectedId ?? ""}
                  onChange={(e) => void setActiveProject(e.target.value)}
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="v2-icon-pill"
                  disabled={analyzing}
                  onClick={() => void handleAnalyze()}
                  title="Re-scan repository architecture"
                >
                  {analyzing ? "…" : "↻"}
                </button>
              </div>
            ) : (
              <div className="v2-brain-card">
                <header>
                  <span>No Active Repository</span>
                </header>
                <p className="muted" style={{ margin: "0 0 10px" }}>
                  Import an existing local folder so OMNIS can map its architecture, dependencies, and decisions.
                </p>
              </div>
            )}

            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="v2-icon-pill"
                style={{ flex: 1, justifyContent: "center" }}
                onClick={() => setShowImport((v) => !v)}
              >
                {showImport ? "Cancel Import" : "+ Import Existing Repo"}
              </button>
              <Link to="/architecture" className="v2-icon-pill" style={{ textDecoration: "none" }}>
                Graph →
              </Link>
            </div>

            {showImport && (
              <form className="v2-brain-card" onSubmit={(e) => void handleImportSubmit(e)} style={{ display: "grid", gap: 8 }}>
                <header>
                  <span>Import Repository</span>
                </header>
                <input
                  className="v2-brain-select"
                  placeholder="Project name (e.g. Payments API)"
                  value={importName}
                  onChange={(e) => setImportName(e.target.value)}
                  required
                />
                <input
                  className="v2-brain-select"
                  placeholder="Local folder path (e.g. C:\code\my-app)"
                  value={importPath}
                  onChange={(e) => setImportPath(e.target.value)}
                />
                <button type="submit" className="primary-button" disabled={analyzing}>
                  {analyzing ? "Indexing…" : "Import & Analyze"}
                </button>
              </form>
            )}

            {statusMsg && <p className="muted" style={{ margin: 0 }}>{statusMsg}</p>}

            {/* 1. Architecture */}
            <section className="v2-brain-card">
              <header>
                <span>Architecture</span>
                <b>{languages.length + frameworks.length}</b>
              </header>
              {languages.length > 0 || frameworks.length > 0 ? (
                <div className="v2-brain-chips">
                  {[...languages, ...frameworks].map((item) => (
                    <span key={item} className="v2-brain-chip">
                      {item}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>
                  {activeProject ? "Click ↻ to index architecture." : "Select or import a project."}
                </p>
              )}
              {entryPoints.length > 0 && (
                <p className="muted" style={{ margin: "8px 0 0", fontSize: 10.5 }}>
                  Entry: <code>{entryPoints.join(", ")}</code>
                </p>
              )}
            </section>

            {/* 2. Dependencies */}
            <section className="v2-brain-card">
              <header>
                <span>Dependencies</span>
                <b>{dependencies.length}</b>
              </header>
              {dependencies.length > 0 ? (
                <div className="v2-brain-chips">
                  {dependencies.map((dep) => (
                    <span key={dep} className="v2-brain-chip">
                      {dep}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>No indexed dependencies yet.</p>
              )}
            </section>

            {/* 3. History & Knowledge Graph */}
            <section className="v2-brain-card">
              <header>
                <span>Knowledge Graph</span>
                <b>{graphSummary?.files ?? 0} files</b>
              </header>
              <p className="muted" style={{ margin: 0, lineHeight: 1.5 }}>
                {summaryText ||
                  (graphSummary
                    ? `${graphSummary.files ?? 0} files · ${graphSummary.symbols ?? 0} symbols · ${graphSummary.relationships ?? 0} relationships indexed.`
                    : "Run analysis to generate a live codebase knowledge map.")}
              </p>
            </section>

            {/* 4. Decisions & Memory */}
            <section className="v2-brain-card">
              <header>
                <span>Decisions &amp; Memory</span>
                <b>{memories.length}</b>
              </header>
              {projectMemories.length > 0 ? (
                <ul className="v2-brain-list">
                  {projectMemories.map((mem, idx) => (
                    <li key={String(mem.id ?? idx)}>{String(mem.content ?? "")}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted" style={{ margin: 0 }}>No recorded architectural decisions yet.</p>
              )}
            </section>

            {/* 5. Risks & Approvals */}
            <section className="v2-brain-card">
              <header>
                <span>Risks &amp; Gates</span>
                <b>{approvals.length}</b>
              </header>
              {approvals.length > 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  {approvals.length} pending approval gate(s) require your review before execution.{" "}
                  <Link to="/approvals" style={{ color: "var(--v2-gold-bright)" }}>
                    Review →
                  </Link>
                </p>
              ) : (
                <p className="muted" style={{ margin: 0 }}>No active safety gates or blockers.</p>
              )}
            </section>

            {/* 6. Open Tasks */}
            <section className="v2-brain-card">
              <header>
                <span>Open Tasks</span>
                <b>{openTasks.length}</b>
              </header>
              {openTasks.length > 0 ? (
                <ul className="v2-brain-list">
                  {openTasks.map((task, idx) => (
                    <li key={String(task.id ?? idx)}>{String(task.title ?? "Untitled task")}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted" style={{ margin: 0 }}>All tracked tasks are complete.</p>
              )}
            </section>
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
