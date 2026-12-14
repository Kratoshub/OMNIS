import { FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api, type Json } from "../api/client";
import { drawerSlideVariants } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { extractLabelList } from "../utils/format";

export function ProjectBrainDrawer() {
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

  const selectedId = activeProjectId ?? projects[0]?.id ?? null;
  const activeProject = projects.find((p) => p.id === selectedId);

  const [arch, setArch] = useState<Json | null>(null);
  const [graphSummary, setGraphSummary] = useState<Record<string, number> | null>(null);
  const [summaryText, setSummaryText] = useState("");
  const [repairRate, setRepairRate] = useState<number | null>(null);
  const [liveStatus, setLiveStatus] = useState<Json | null>(null);
  const [busy, setBusy] = useState(false);
  const [runnerBusy, setRunnerBusy] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [importName, setImportName] = useState("");
  const [importPath, setImportPath] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!open || !selectedId) return;
    let active = true;
    setNotice("");
    void Promise.allSettled([
      api.projectArchitecture?.(selectedId),
      api.projectGraph?.(selectedId),
      api.projectSummary?.(selectedId),
      api.repairHistory?.(selectedId),
      api.liveAppStatus?.(selectedId),
    ]).then(([archRes, graphRes, sumRes, repRes, liveRes]) => {
      if (!active) return;
      setArch(archRes.status === "fulfilled" && archRes.value ? archRes.value : null);
      if (graphRes.status === "fulfilled" && graphRes.value && typeof graphRes.value === "object") {
        const s = (graphRes.value as Record<string, unknown>).summary;
        setGraphSummary(s && typeof s === "object" ? (s as Record<string, number>) : null);
      } else {
        setGraphSummary(null);
      }
      if (sumRes.status === "fulfilled" && sumRes.value && typeof sumRes.value === "object") {
        const val = sumRes.value as Record<string, unknown>;
        setSummaryText(String(val.summary ?? val.overview ?? ""));
      } else {
        setSummaryText("");
      }
      if (repRes.status === "fulfilled" && repRes.value) {
        setRepairRate(repRes.value.success_rate);
      } else {
        setRepairRate(null);
      }
      setLiveStatus(liveRes.status === "fulfilled" && liveRes.value ? liveRes.value : null);
    });
    return () => {
      active = false;
    };
  }, [open, selectedId]);

  const handleAnalyze = async () => {
    if (!selectedId || busy) return;
    setBusy(true);
    setCoreState("MEMORY_RETRIEVAL", "Indexing architecture, dependencies, and symbols...");
    try {
      const res = await api.analyzeProject(selectedId);
      setArch(res);
      setNotice("Repository architecture refreshed.");
      setCoreState("SUCCESS", "Project Brain synchronized.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Repository analysis failed.");
      setCoreState("ERROR", "Analysis failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleImport = async (e: FormEvent) => {
    e.preventDefault();
    const path = importPath.trim().replace(/^["']+|["']+$/g, "").trim();
    const name =
      importName.trim()
      || path.replace(/[\\/]+$/, "").split(/[\\/]/).filter(Boolean).pop()
      || "";
    if (!name || busy) return;
    setBusy(true);
    setCoreState("AI_THINKING", `Importing ${name} into Project Brain...`);
    try {
      const created = await api.createProject(name, path || undefined);
      addProjectToState(created);
      setActiveProject(created.id);
      if (path) await api.analyzeProject(created.id).catch(() => {});
      setImportName("");
      setImportPath("");
      setShowImport(false);
      setNotice(`Imported "${created.name}" into Project Brain.`);
      setCoreState("SUCCESS", `Imported ${created.name}.`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Failed to import repository.");
      setCoreState("ERROR", "Import failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleRunner = async (start: boolean) => {
    if (!selectedId || runnerBusy) return;
    setRunnerBusy(true);
    setNotice("");
    const detectedLabel = String(liveStatus?.runtime_label ?? "Live App");
    if (start) {
      setCoreState("WORKFLOW_EXECUTION", `Launching ${detectedLabel}...`);
    }
    try {
      const res = start ? await api.startLiveApp?.(selectedId) : await api.stopLiveApp?.(selectedId);
      if (res) setLiveStatus(res);
      const url = String((res as Record<string, unknown> | undefined)?.url ?? "");
      const lastErr = String((res as Record<string, unknown> | undefined)?.last_error ?? "");
      if (start && url) {
        window.open(url, "_blank", "noopener,noreferrer");
        setNotice(`Live app running at ${url}`);
        setCoreState("SUCCESS", `Running at ${url}`);
      } else if (start && lastErr) {
        setNotice(lastErr);
        setCoreState("ERROR", "Live app failed to start.");
      } else if (!start) {
        setNotice("Live app stopped.");
        setCoreState("IDLE", "Live app stopped.");
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Live Runner command failed.");
      setCoreState("ERROR", "Live Runner failed.");
    } finally {
      setRunnerBusy(false);
    }
  };

  const activeProjRec = (activeProject ?? null) as Record<string, unknown> | null;
  const languages = extractLabelList(arch?.languages, activeProjRec?.languages);
  const frameworks = extractLabelList(arch?.frameworks, activeProjRec?.frameworks);
  const dependencies = extractLabelList(arch?.dependencies).slice(0, 12);
  const entryPoints = extractLabelList(arch?.entry_points).slice(0, 4);
  const activeProjNameLow = (activeProject?.name ?? "").trim().toLowerCase();
  const openTasks = tasks
    .filter((t) => {
      if (String(t.status ?? "").toLowerCase() === "completed") return false;
      if (!selectedId) return true;
      const tPid = String((t as Record<string, unknown>).project_id ?? "");
      if (tPid && tPid === selectedId) return true;
      const hay = `${String(t.title ?? "")} ${String(t.description ?? "")}`.toLowerCase();
      return Boolean(activeProjNameLow) && activeProjNameLow.length >= 3 && hay.includes(activeProjNameLow);
    })
    .slice(0, 5);
  const meaningfulMemories = memories.filter((m) => {
    const text = (m.content ?? "").trim();
    if (!text) return false;
    if (
      text.startsWith("INSUFFICIENT EVIDENCE:")
      || text.startsWith("Welcome back.")
      || text.startsWith("Offline fallback:")
      || text.startsWith("I couldn't verify a reliable answer")
    ) {
      return false;
    }
    if (!selectedId) return true;
    const mPid = String((m as unknown as Record<string, unknown>).project_id ?? "");
    if (mPid && mPid === selectedId) return true;
    return Boolean(activeProjNameLow) && activeProjNameLow.length >= 3 && text.toLowerCase().includes(activeProjNameLow);
  });
  const projectMemories = meaningfulMemories.slice(0, 5);
  const appRunning = Boolean(liveStatus?.running);
  const appUrl = String(liveStatus?.url ?? "");
  const runtimeLabel = String(liveStatus?.runtime_label ?? "");

  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          className="omnis-brain-drawer"
          aria-label="Project Brain"
          data-testid="project-brain-drawer"
          variants={drawerSlideVariants}
          initial="initial"
          animate="animate"
          exit="exit"
        >
          <div className="omnis-brain-drawer-head">
            <div>
              <h3>PROJECT BRAIN</h3>
              <span className="muted" style={{ fontSize: 11 }}>
                Architecture · Decisions · Risks · Health
              </span>
            </div>
            <button
              type="button"
              className="btn-glass"
              style={{ padding: "5px 10px" }}
              onClick={() => toggleProjectBrain(false)}
              aria-label="Close Project Brain"
            >
              ×
            </button>
          </div>

          <div className="omnis-brain-drawer-body">
            {projects.length > 0 ? (
              <div style={{ display: "flex", gap: 6 }}>
                <select
                  className="glass-select"
                  aria-label="Select active project"
                  value={selectedId ?? ""}
                  onChange={(e) => setActiveProject(e.target.value)}
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn-glass"
                  disabled={busy}
                  onClick={() => void handleAnalyze()}
                  title="Analyze repository architecture"
                >
                  {busy ? "…" : "↻"}
                </button>
              </div>
            ) : (
              <div className="omnis-brain-section">
                <header><span>Workspace</span></header>
                <p className="muted" style={{ margin: 0 }}>
                  Import an existing repository or build a new app to populate Project Brain.
                </p>
              </div>
            )}

            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="btn-glass"
                style={{ flex: 1 }}
                onClick={() => setShowImport((v) => !v)}
              >
                {showImport ? "Cancel" : "+ Import Repository"}
              </button>
              <Link
                to="/projects"
                className="btn-glass"
                onClick={() => toggleProjectBrain(false)}
              >
                Full View →
              </Link>
            </div>

            {showImport && (
              <form className="omnis-brain-section" onSubmit={(e) => void handleImport(e)} style={{ display: "grid", gap: 8 }}>
                <header><span>Import Existing Repository</span></header>
                <input
                  className="glass-input"
                  placeholder="Project name (e.g. Helios Engine)"
                  value={importName}
                  onChange={(e) => setImportName(e.target.value)}
                  required
                />
                <input
                  className="glass-input"
                  placeholder="Local folder path (optional)"
                  value={importPath}
                  onChange={(e) => setImportPath(e.target.value)}
                />
                <button type="submit" className="btn-gold" disabled={busy}>
                  {busy ? "Indexing…" : "Import & Analyze"}
                </button>
              </form>
            )}

            {notice && <p className="muted" style={{ margin: 0, color: "var(--gold-bright)" }}>{notice}</p>}

            {/* Project Health & Generated App */}
            <section className="omnis-brain-section">
              <header>
                <span>Project Health &amp; Live App</span>
                <b>{appRunning ? "RUNNING" : activeProject ? "INDEXED" : "IDLE"}</b>
              </header>
              <div className="omnis-chip-row">
                <span className={`badge ${appRunning ? "badge-emerald" : ""}`}>
                  {appRunning ? "● Live Runner Active" : "○ Runner Idle"}
                </span>
                {runtimeLabel && (
                  <span className="badge badge-cyan">{runtimeLabel}</span>
                )}
                {repairRate !== null && (
                  <span className="badge badge-gold">
                    Repair Rate {Math.round(repairRate * 100)}%
                  </span>
                )}
                {graphSummary && (
                  <span className="badge badge-cyan">
                    {graphSummary.files ?? 0} files · {graphSummary.symbols ?? 0} symbols
                  </span>
                )}
              </div>
              {activeProject && (
                <div style={{ display: "flex", gap: 6, marginTop: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className={appRunning ? "btn-glass btn-danger" : "btn-glass"}
                    style={{ padding: "5px 10px", fontSize: 11 }}
                    disabled={runnerBusy}
                    onClick={() => void handleToggleRunner(!appRunning)}
                  >
                    {runnerBusy
                      ? (appRunning ? "Stopping…" : "Launching…")
                      : (appRunning ? "■ Stop App" : "▶ Launch App")}
                  </button>
                  {appRunning && appUrl && (
                    <button
                      type="button"
                      className="btn-gold"
                      style={{ padding: "5px 10px", fontSize: 11 }}
                      onClick={() => window.open(appUrl, "_blank", "noopener,noreferrer")}
                    >
                      Open ↗
                    </button>
                  )}
                </div>
              )}
              {summaryText && (
                <p className="muted" style={{ margin: "8px 0 0", lineHeight: 1.5 }}>{summaryText}</p>
              )}
            </section>

            {/* Architecture */}
            <section className="omnis-brain-section">
              <header>
                <span>Architecture Stack</span>
                <b>{languages.length + frameworks.length}</b>
              </header>
              {languages.length > 0 || frameworks.length > 0 ? (
                <div className="omnis-chip-row">
                  {[...languages, ...frameworks].map((item) => (
                    <span key={item} className="omnis-chip">{item}</span>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>Click ↻ to scan repository stack.</p>
              )}
              {entryPoints.length > 0 && (
                <p className="muted mono" style={{ margin: "8px 0 0", fontSize: 10.5 }}>
                  Entry: {entryPoints.join(", ")}
                </p>
              )}
            </section>

            {/* Dependencies */}
            <section className="omnis-brain-section">
              <header>
                <span>Dependencies</span>
                <b>{dependencies.length}</b>
              </header>
              {dependencies.length > 0 ? (
                <div className="omnis-chip-row">
                  {dependencies.map((d) => (
                    <span key={d} className="omnis-chip mono">{d}</span>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>No indexed dependencies yet.</p>
              )}
            </section>

            {/* Decisions & Memory */}
            <section className="omnis-brain-section">
              <header>
                <span>Decisions &amp; Memory</span>
                <b>{meaningfulMemories.length}</b>
              </header>
              {projectMemories.length > 0 ? (
                <div style={{ display: "grid", gap: 7 }}>
                  {projectMemories.map((m) => (
                    <div key={m.id} className="muted" style={{ fontSize: 11.5, borderTop: "1px solid var(--border)", paddingTop: 6 }}>
                      {m.content}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>No stored decisions or memories yet.</p>
              )}
            </section>

            {/* Risks, Technical Debt & Approvals */}
            <section className="omnis-brain-section">
              <header>
                <span>Risks &amp; Approval Gates</span>
                <b>{approvals.length}</b>
              </header>
              {approvals.length > 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  {approvals.length} privileged gate(s) awaiting decision.{" "}
                  <Link to="/activity" style={{ color: "var(--gold-bright)" }} onClick={() => toggleProjectBrain(false)}>
                    Review →
                  </Link>
                </p>
              ) : (
                <p className="muted" style={{ margin: 0 }}>Zero unresolved gates or blockers.</p>
              )}
            </section>

            {/* Active Tasks */}
            <section className="omnis-brain-section">
              <header>
                <span>Active Tasks</span>
                <b>{openTasks.length}</b>
              </header>
              {openTasks.length > 0 ? (
                <div style={{ display: "grid", gap: 6 }}>
                  {openTasks.map((t, i) => (
                    <div key={String(t.id ?? i)} className="muted" style={{ fontSize: 11.5 }}>
                      · {String(t.title ?? "Untitled task")}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>All tracked tasks complete.</p>
              )}
            </section>
          </div>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
