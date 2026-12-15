import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api, getApiBaseUrl, type Json, type RepairHistory } from "../api/client";
import { spatialEase } from "../motion";
import { ProjectConstellation } from "../components/ProjectConstellation";
import { StructuredMemoryCard } from "../components/StructuredMemoryCard";
import { DeepRepoPanel } from "../components/DeepRepoPanel";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { extractLabelList } from "../utils/format";

type BrainLens = "overview" | "architecture" | "graph" | "memory" | "risks";

export function ProjectsPage() {
  const navigate = useNavigate();
  const {
    projects,
    memories,
    tasks,
    approvals,
    activeProjectId,
    setActiveProject,
    addProjectToState,
    removeProjectFromState,
    refresh,
  } = useAppStore();
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const telemetry = useCoreStore((s) => s.telemetry);

  const selectedId = activeProjectId ?? projects[0]?.id ?? null;
  const activeProject = projects.find((p) => p.id === selectedId);

  const [lens, setLens] = useState<BrainLens>("overview");
  const [newName, setNewName] = useState("");
  const [newPath, setNewPath] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [graphFilter, setGraphFilter] = useState("");
  const [arch, setArch] = useState<Json | null>(null);
  const [graph, setGraph] = useState<Json | null>(null);
  const [summary, setSummary] = useState<Json | null>(null);
  const [symbols, setSymbols] = useState<Json[]>([]);
  const [repairHistory, setRepairHistory] = useState<RepairHistory | null>(null);
  const [liveStatus, setLiveStatus] = useState<Json | null>(null);
  const [busy, setBusy] = useState(false);
  const [runnerBusy, setRunnerBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [importStage, setImportStage] = useState<string | null>(null);
  const [importError, setImportError] = useState("");

  useEffect(() => {
    if (!selectedId) {
      setArch(null);
      setGraph(null);
      setSummary(null);
      setSymbols([]);
      setRepairHistory(null);
      setLiveStatus(null);
      return;
    }
    let active = true;
    void Promise.allSettled([
      api.projectArchitecture?.(selectedId),
      api.projectGraph?.(selectedId),
      api.projectSummary?.(selectedId),
      api.projectSymbols?.(selectedId),
      api.repairHistory?.(selectedId),
      api.liveAppStatus?.(selectedId),
    ]).then(([a, g, s, sym, rep, l]) => {
      if (!active) return;
      setArch(a.status === "fulfilled" ? (a.value ?? null) : null);
      setGraph(g.status === "fulfilled" ? (g.value ?? null) : null);
      setSummary(s.status === "fulfilled" ? (s.value ?? null) : null);
      setSymbols(sym.status === "fulfilled" && Array.isArray(sym.value) ? sym.value.slice(0, 24) : []);
      setRepairHistory(rep.status === "fulfilled" ? (rep.value ?? null) : null);
      setLiveStatus(l.status === "fulfilled" ? (l.value ?? null) : null);
    });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const cleanedPath = newPath.trim().replace(/^["']+|["']+$/g, "").trim();
    const derivedName =
      newName.trim()
      || cleanedPath.replace(/[\\/]+$/, "").split(/[\\/]/).filter(Boolean).pop()
      || "";
    if (!derivedName || busy) return;
    setBusy(true);
    setNotice("");
    setImportError("");
    setImportStage(`Registering "${derivedName}" workspace…`);
    setCoreState("AI_THINKING", `Importing ${derivedName} into Project Brain...`);
    try {
      const created = await api.createProject(derivedName, cleanedPath || undefined);
      addProjectToState(created);
      setActiveProject(created.id);
      setNewName("");
      setNewPath("");

      setImportStage(`Indexing ${created.name} architecture, dependencies & AST…`);
      setCoreState("MEMORY_RETRIEVAL", `Understanding ${created.name} codebase...`);
      try {
        const res = await api.analyzeProject(created.id);
        setArch(res);
      } catch {
        // Non-fatal if empty workspace; still refresh graph & summary
      }

      setImportStage(`Mapping ${created.name} Knowledge Graph & context…`);
      const [g, s, sym] = await Promise.allSettled([
        api.projectGraph?.(created.id),
        api.projectSummary?.(created.id),
        api.projectSymbols?.(created.id),
      ]);
      if (g.status === "fulfilled" && g.value) setGraph(g.value);
      if (s.status === "fulfilled" && s.value) setSummary(s.value);
      if (sym.status === "fulfilled" && Array.isArray(sym.value)) setSymbols(sym.value.slice(0, 24));
      await refresh();

      setNotice(`Imported and indexed "${created.name}" into Project Brain.`);
      setCoreState("SUCCESS", `${created.name} understood and indexed.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to register project.";
      setImportError(msg);
      setNotice(msg);
      setCoreState("ERROR", "Repository import failed.");
    } finally {
      setImportStage(null);
      setBusy(false);
    }
  };

  const handleAnalyze = async () => {
    if (!selectedId || busy) return;
    setBusy(true);
    setCoreState("MEMORY_RETRIEVAL", "Indexing repository AST, dependencies & knowledge graph...");
    try {
      const res = await api.analyzeProject(selectedId);
      setArch(res);
      const [g, s, sym] = await Promise.allSettled([
        api.projectGraph?.(selectedId),
        api.projectSummary?.(selectedId),
        api.projectSymbols?.(selectedId),
      ]);
      if (g.status === "fulfilled" && g.value) setGraph(g.value);
      if (s.status === "fulfilled" && s.value) setSummary(s.value);
      if (sym.status === "fulfilled" && Array.isArray(sym.value)) setSymbols(sym.value.slice(0, 24));
      setNotice("Repository architecture, symbols & knowledge graph synchronized.");
      setCoreState("SUCCESS", "Repository indexed.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Analysis failed.");
      setCoreState("ERROR", "Analysis failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleRecordDecision = async (e: FormEvent) => {
    e.preventDefault();
    const text = decisionNote.trim();
    if (!text || !selectedId) return;
    try {
      await api.createMemory(text, selectedId);
      setDecisionNote("");
      setNotice("Architectural decision anchored in Project Brain memory.");
      setCoreState("SUCCESS", "Decision recorded.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not record decision.");
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!window.confirm(`Remove project "${name}" from OMNIS?`)) return;
    try {
      await api.deleteProject(id);
      removeProjectFromState(id);
      await refresh();
      setNotice(`Removed "${name}".`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleRunner = async (start: boolean) => {
    if (!selectedId || runnerBusy) return;
    setRunnerBusy(true);
    setNotice("");
    const detectedLabel = String(liveStatus?.runtime_label ?? "Live App");
    if (start) {
      setCoreState("WORKFLOW_EXECUTION", `Launching ${detectedLabel} for ${activeProject?.name ?? "workspace"}...`);
    }
    try {
      const res = start ? await api.startLiveApp?.(selectedId) : await api.stopLiveApp?.(selectedId);
      if (res) setLiveStatus(res);
      const url = String((res as Record<string, unknown> | undefined)?.url ?? "");
      const label = String((res as Record<string, unknown> | undefined)?.runtime_label ?? detectedLabel);
      const lastErr = String((res as Record<string, unknown> | undefined)?.last_error ?? "");
      if (start && url) {
        window.open(url, "_blank", "noopener,noreferrer");
        setNotice(`${label} running live at ${url}`);
        setCoreState("SUCCESS", `${activeProject?.name ?? "App"} live on ${url}`);
      } else if (start && lastErr) {
        setNotice(lastErr);
        setCoreState("ERROR", "Live runner failed to become healthy.");
      } else if (!start) {
        setNotice(`Stopped ${label}.`);
        setCoreState("IDLE", "Live app stopped.");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      if (start && msg.includes("backend/server.py")) {
        const baseUrl = getApiBaseUrl().replace(/\/+$/, "");
        window.open(`${baseUrl}/system/projects/${selectedId}/preview/index.html`, "_blank", "noopener,noreferrer");
        setNotice("Opened static web app preview.");
        return;
      }
      setNotice(msg || "Live Runner command failed.");
      setCoreState("ERROR", "Live runner command failed.");
    } finally {
      setRunnerBusy(false);
    }
  };

  const rawNodes = Array.isArray(graph?.nodes) ? (graph.nodes as Record<string, unknown>[]) : [];
  const rawEdges = Array.isArray(graph?.edges) ? (graph.edges as Record<string, unknown>[]) : [];
  const graphSummary = (graph?.summary ?? {}) as Record<string, number>;
  const filteredNodes = rawNodes
    .filter((n) => !graphFilter.trim() || String(n.label ?? n.path ?? n.name ?? "").toLowerCase().includes(graphFilter.toLowerCase()))
    .slice(0, 24);
  const activeProjRec = (activeProject ?? null) as Record<string, unknown> | null;
  const langs = extractLabelList(arch?.languages, activeProjRec?.languages);
  const frameworks = extractLabelList(arch?.frameworks, activeProjRec?.frameworks);
  const entryPoints = extractLabelList(arch?.entry_points);
  const deps = extractLabelList(arch?.dependencies).slice(0, 24);
  const running = Boolean(liveStatus?.running);
  const liveUrl = String(liveStatus?.url ?? "");
  const runtimeLabel = String(liveStatus?.runtime_label ?? "");
  const summaryText = String(summary?.summary ?? summary?.overview ?? "");

  const activeProjNameLow = (activeProject?.name ?? "").trim().toLowerCase();
  const seenMemoryKeys = new Set<string>();
  const projectMemories = memories.filter((m) => {
    const content = (m.content ?? "").trim();
    if (!content) return false;
    if (
      content.startsWith("INSUFFICIENT EVIDENCE:")
      || content.startsWith("Welcome back. Morning Briefing:")
      || content.startsWith("Welcome back. Evening Briefing:")
      || content.startsWith("Welcome back. Afternoon Briefing:")
      || content.startsWith("The current local time is")
      || content.includes("I couldn't verify a reliable answer")
    ) {
      return false;
    }
    // Exclude casual general-chat turns previously saved under an active project_id
    const srcLow = String(m.source ?? "").toLowerCase();
    const typeLow = String(m.type ?? "").toLowerCase();
    if (srcLow === "agent_experience" && typeLow === "conversation") {
      const low = content.toLowerCase();
      const mentionsProject = activeProjNameLow.length >= 3 && low.includes(activeProjNameLow);
      const isEngineeringSubstance = /\b(architecture|database|schema|endpoint|api|backend|frontend|workflow|repository|codebase|decision|risk|deploy|sqlite|fastapi|react|module|component)\b/i.test(content);
      if (!mentionsProject && !isEngineeringSubstance) {
        return false;
      }
    }
    if (selectedId) {
      const memProjId = String((m as unknown as Record<string, unknown>).project_id ?? "").trim();
      if (memProjId) {
        if (memProjId !== selectedId) return false;
      } else if (!(m.scope === "project" && activeProjNameLow.length >= 3 && content.toLowerCase().includes(activeProjNameLow))) {
        return false;
      }
    }
    const dedupKey = content.toLowerCase().replace(/\s+/g, " ").slice(0, 140);
    if (seenMemoryKeys.has(dedupKey)) return false;
    seenMemoryKeys.add(dedupKey);
    return true;
  });

  const openTasks = tasks.filter((t) => {
    if (String(t.status ?? "").toLowerCase() === "completed") return false;
    if (!selectedId) return true;
    const taskRec = t as unknown as Record<string, unknown>;
    const taskProjId = String(taskRec.project_id ?? "").trim();
    if (taskProjId) return taskProjId === selectedId;
    const title = String(t.title ?? "").trim();
    if (title.startsWith("[Gmail]")) return false;
    if (activeProjNameLow.length >= 3 && title.toLowerCase().includes(activeProjNameLow)) {
      return true;
    }
    return false;
  });
  const repairRatePct =
    repairHistory && typeof repairHistory.success_rate === "number"
      ? Math.round(repairHistory.success_rate * 100)
      : null;
  const repairRecords = Array.isArray(repairHistory?.records) ? repairHistory.records : [];

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">FIRST-CLASS PROJECT INTELLIGENCE · ECOSYSTEM &amp; ARCHITECTURE</p>
          <h1>Project Brain</h1>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <button
            type="button"
            className={`badge ${
              telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
                ? "badge-cyan"
                : telemetry.connectivityMode === "online"
                  ? "badge-gold"
                  : "badge-emerald"
            }`}
            style={{ cursor: "pointer" }}
            onClick={() => navigate("/models")}
            title="Shared Context Envelope synced with OmniRoute & Local Ollama"
          >
            {telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
              ? "● Synced · OmniRoute"
              : telemetry.connectivityMode === "online"
                ? "○ OmniRoute Setup ↗"
                : "● Synced · Local Core"}
          </button>
          <span className="badge badge-gold">{projects.length} Workspaces</span>
          <span className="badge badge-cyan">{rawNodes.length} Graph Nodes</span>
        </div>
      </header>

      <div className="omnis-two-col">
        {/* Left: Workspace Directory + Import Existing Repo */}
        <section className="glass-panel" style={{ padding: 18 }}>
          <p className="eyebrow">IMPORT OR CREATE WORKSPACE</p>
          <form onSubmit={(e) => void handleCreate(e)} style={{ display: "grid", gap: 8, marginBottom: 16 }}>
            <input
              className="glass-input"
              placeholder="Project name (auto-filled from folder)"
              value={newName}
              onChange={(e) => {
                setNewName(e.target.value);
                if (importError) setImportError("");
              }}
            />
            <input
              className="glass-input"
              placeholder="Existing repo folder path (optional)"
              value={newPath}
              onChange={(e) => {
                setNewPath(e.target.value);
                if (importError) setImportError("");
              }}
            />
            <button type="submit" className="btn-gold" disabled={busy || (!newName.trim() && !newPath.trim())}>
              {importStage ? "Importing & Understanding…" : "+ Register / Import Repository"}
            </button>
            <AnimatePresence initial={false}>
              {importStage && (
                <motion.div
                  key="import-progress"
                  data-testid="project-import-progress"
                  initial={{ opacity: 0, y: -6, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: -6, scale: 0.98 }}
                  transition={{ duration: 0.28, ease: spatialEase }}
                  style={{
                    padding: "10px 12px",
                    borderRadius: 12,
                    border: "1px solid var(--border-cyan)",
                    background: "linear-gradient(135deg, rgba(56, 232, 255, 0.08), rgba(216, 184, 99, 0.07))",
                    display: "grid",
                    gap: 6,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <motion.span
                      animate={{ scale: [1, 1.35, 1], opacity: [0.65, 1, 0.65] }}
                      transition={{ duration: 1.2, repeat: Infinity, ease: "easeInOut" }}
                      style={{
                        width: 7,
                        height: 7,
                        borderRadius: "50%",
                        background: "var(--cyan)",
                        boxShadow: "0 0 10px var(--cyan)",
                        flexShrink: 0,
                      }}
                    />
                    <span className="eyebrow" style={{ margin: 0, color: "var(--cyan)", fontSize: 10 }}>
                      OMNIS IS UNDERSTANDING REPOSITORY
                    </span>
                  </div>
                  <span style={{ fontSize: 12, color: "var(--text-primary)" }}>{importStage}</span>
                  <div style={{ height: 3, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                    <motion.div
                      animate={{ x: ["-100%", "140%"] }}
                      transition={{ duration: 1.35, repeat: Infinity, ease: "easeInOut" }}
                      style={{
                        width: "48%",
                        height: "100%",
                        borderRadius: 999,
                        background: "linear-gradient(90deg, transparent, var(--cyan), var(--gold-bright), transparent)",
                      }}
                    />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            {importError && (
              <p role="alert" style={{ margin: 0, fontSize: 11.5, color: "var(--crimson)" }}>
                {importError}
              </p>
            )}
          </form>

          <p className="eyebrow">WORKSPACES</p>
          <div style={{ display: "grid", gap: 6 }}>
            {projects.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`omnis-thread-item ${p.id === selectedId ? "active" : ""}`}
                onClick={() => {
                  setActiveProject(p.id);
                  void api.setActiveProject(p.id).catch(() => {});
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <strong style={{ display: "block", fontSize: 13 }}>{p.name}</strong>
                  {p.path && (
                    <span className="muted mono" style={{ fontSize: 10, display: "block", overflow: "hidden", textOverflow: "ellipsis" }}>
                      {p.path}
                    </span>
                  )}
                </div>
                {p.id === selectedId && <span className="badge badge-gold">Active</span>}
              </button>
            ))}
            {projects.length === 0 && (
              <p className="muted">No repositories registered yet.</p>
            )}
          </div>
        </section>

        {/* Right: Deep Project Intelligence Ecosystem */}
        <section className="glass-panel glass-panel-gold" style={{ padding: 22 }}>
          {!activeProject ? (
            <div style={{ textAlign: "center", padding: "48px 16px" }}>
              <p className="eyebrow">PROJECT BRAIN</p>
              <h3>Select or import a repository</h3>
              <p className="muted">
                Inspect project health, architecture, dependencies, knowledge graph relationships, decisions, risks, and timeline.
              </p>
            </div>
          ) : (
            <div style={{ display: "grid", gap: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <p className="eyebrow">ACTIVE PROJECT INTELLIGENCE</p>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 4 }}>
                    <h2 style={{ margin: 0, fontSize: 22 }}>{activeProject.name}</h2>
                    {runtimeLabel && (
                      <span className={`badge ${running ? "badge-emerald" : "badge-cyan"}`}>
                        {running ? `● ${runtimeLabel}` : runtimeLabel}
                      </span>
                    )}
                  </div>
                  {activeProject.path && <span className="muted mono">{activeProject.path}</span>}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button type="button" className="btn-gold" disabled={busy} onClick={() => void handleAnalyze()}>
                    {busy ? "Analyzing…" : "↻ Analyze Architecture"}
                  </button>
                  <button
                    type="button"
                    className={running ? "btn-glass btn-danger" : "btn-glass"}
                    disabled={runnerBusy}
                    onClick={() => void handleRunner(!running)}
                  >
                    {runnerBusy
                      ? (running ? "Stopping…" : "Launching…")
                      : (running ? "■ Stop Live App" : "▶ Launch Live App")}
                  </button>
                  {running && liveUrl && (
                    <button
                      type="button"
                      className="btn-gold"
                      onClick={() => window.open(liveUrl, "_blank", "noopener,noreferrer")}
                    >
                      Open Preview ↗
                    </button>
                  )}
                  <button type="button" className="btn-glass" onClick={() => navigate("/workspace")}>
                    Open in Chat
                  </button>
                  <button
                    type="button"
                    className="btn-glass btn-danger"
                    onClick={() => void handleDelete(activeProject.id, activeProject.name ?? "project")}
                  >
                    Delete
                  </button>
                </div>
              </div>

              {notice && <p style={{ margin: 0, fontSize: 12, color: "var(--gold-bright)" }}>{notice}</p>}

              {/* Ecosystem Intelligence Lenses */}
              <div className="omnis-tabs" style={{ marginBottom: 0 }} role="tablist" aria-label="Project Brain intelligence lenses">
                {(
                  [
                    ["overview", "Health & Constellation"],
                    ["architecture", "Architecture & Deps"],
                    ["graph", `Knowledge Graph (${rawNodes.length})`],
                    ["memory", `Decisions & Memory (${projectMemories.length})`],
                    ["risks", `Risks, Debt & Timeline`],
                  ] as Array<[BrainLens, string]>
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={lens === id}
                    className={`omnis-tab ${lens === id ? "active" : ""}`}
                    onClick={() => setLens(id)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {/* Lens 1: Project Health, Repository Understanding & Neural Constellation */}
              {lens === "overview" && (
                <div style={{ display: "grid", gap: 14 }}>
                  <div className="omnis-grid-4">
                    <div className="omnis-brain-section">
                      <header><span>Live Runner</span><b>{running ? "ON" : "IDLE"}</b></header>
                      <strong style={{ fontSize: 13, color: running ? "var(--emerald)" : "var(--text-secondary)" }}>
                        {running ? "Active & Serving" : "Ready to Launch"}
                      </strong>
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Files Indexed</span><b>{graphSummary.files ?? rawNodes.length}</b></header>
                      <strong style={{ fontSize: 13 }}>{graphSummary.symbols ?? symbols.length} symbols</strong>
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Repair Health</span><b>{repairRatePct !== null ? `${repairRatePct}%` : "N/A"}</b></header>
                      <strong style={{ fontSize: 13 }}>{repairRecords.length} repair run(s)</strong>
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Risk Gates</span><b>{approvals.length}</b></header>
                      <strong style={{ fontSize: 13, color: approvals.length > 0 ? "var(--amber)" : "var(--emerald)" }}>
                        {approvals.length > 0 ? "Needs Review" : "All Clear"}
                      </strong>
                    </div>
                  </div>

                  {summaryText && (
                    <div className="omnis-brain-section">
                      <header><span>Repository Understanding</span><b>VERIFIED</b></header>
                      <p className="muted" style={{ margin: 0, lineHeight: 1.55 }}>{summaryText}</p>
                    </div>
                  )}

                  <div className="omnis-brain-section">
                    <header>
                      <span>Project Brain Neural Constellation</span>
                      <b>{rawNodes.length} nodes · {rawEdges.length} relationships</b>
                    </header>
                    <ProjectConstellation
                      projectName={activeProject.name ?? "Workspace"}
                      graph={graph}
                      architecture={arch}
                      memoryCount={projectMemories.length}
                    />
                  </div>

                  {projects.length > 0 && (
                    <div>
                      <p className="eyebrow" style={{ marginBottom: 10 }}>GENERATED &amp; REGISTERED WORKSPACE GALLERY</p>
                      <div className="omnis-gallery-grid">
                        {projects.slice(0, 6).map((proj) => (
                          <div key={proj.id} className="omnis-app-tile">
                            <div className="omnis-app-tile-preview">
                              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                                <span className="live-dot cyan" />
                                <span className="mono" style={{ fontSize: 9.5, color: "var(--gold-bright)" }}>
                                  {proj.id === selectedId ? "ACTIVE" : "LOCAL"}
                                </span>
                              </div>
                              <strong style={{ fontSize: 13 }}>{proj.name}</strong>
                            </div>
                            <div style={{ display: "flex", gap: 6 }}>
                              <button
                                type="button"
                                className="btn-glass"
                                style={{ flex: 1, padding: "5px 8px", fontSize: 11 }}
                                onClick={() => setActiveProject(proj.id)}
                              >
                                Inspect
                              </button>
                              <button
                                type="button"
                                className="btn-gold"
                                style={{ flex: 1, padding: "5px 8px", fontSize: 11 }}
                                onClick={() => {
                                  setActiveProject(proj.id);
                                  navigate("/workspace");
                                }}
                              >
                                Open
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Lens 2: Architecture, Dependencies, Deep Repo AST & Surgical Edits */}
              {lens === "architecture" && (
                <div style={{ display: "grid", gap: 14 }}>
                  <DeepRepoPanel projectId={activeProject.id} projectName={activeProject.name ?? "Workspace"} />
                  <div className="omnis-grid-2">
                    <div className="omnis-brain-section">
                      <header><span>Languages &amp; Frameworks</span><b>{langs.length + frameworks.length}</b></header>
                      <div className="omnis-chip-row">
                        {[...langs, ...frameworks].length > 0
                          ? [...langs, ...frameworks].map((item) => <span key={item} className="badge badge-cyan">{item}</span>)
                          : <span className="muted">Click Analyze Architecture to detect stack.</span>}
                      </div>
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Entry Points</span><b>{entryPoints.length}</b></header>
                      <div className="omnis-chip-row">
                        {entryPoints.length > 0
                          ? entryPoints.map((ep) => <span key={ep} className="omnis-chip mono">{ep}</span>)
                          : <span className="muted">No entry points detected yet.</span>}
                      </div>
                    </div>
                  </div>

                  <div className="omnis-brain-section">
                    <header><span>Dependencies</span><b>{deps.length}</b></header>
                    <div className="omnis-chip-row">
                      {deps.length > 0
                        ? deps.map((d) => <span key={d} className="omnis-chip mono">{d}</span>)
                        : <span className="muted">No external dependencies indexed yet.</span>}
                    </div>
                  </div>

                  <div className="omnis-brain-section">
                    <header><span>Indexed AST Symbols</span><b>{symbols.length}</b></header>
                    {symbols.length > 0 ? (
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 8 }}>
                        {symbols.map((sym, idx) => (
                          <div key={String(sym.id ?? idx)} className="omnis-chip mono" style={{ display: "flex", justifyContent: "space-between", borderRadius: 8, padding: "6px 10px" }}>
                            <span>{String(sym.name ?? sym.symbol ?? "symbol")}</span>
                            <span style={{ color: "var(--cyan)" }}>{String(sym.kind ?? "def")}</span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="muted" style={{ margin: 0 }}>Run Analyze Architecture to extract classes, routes, and functions.</p>
                    )}
                  </div>
                </div>
              )}

              {/* Lens 3: Knowledge Graph & Relationships */}
              {lens === "graph" && (
                <div style={{ display: "grid", gap: 14 }}>
                  <input
                    className="glass-input"
                    placeholder="Filter graph nodes, modules, or files…"
                    value={graphFilter}
                    onChange={(e) => setGraphFilter(e.target.value)}
                  />
                  <div className="omnis-grid-2">
                    <div className="omnis-brain-section">
                      <header><span>Knowledge Nodes</span><b>{filteredNodes.length}</b></header>
                      {filteredNodes.length > 0 ? (
                        <div style={{ display: "grid", gap: 6, maxHeight: 280, overflowY: "auto" }}>
                          {filteredNodes.map((n, i) => (
                            <div key={String(n.id ?? i)} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "5px 0", borderBottom: "1px solid var(--border)" }}>
                              <span className="mono">{String(n.label ?? n.path ?? n.name ?? "node")}</span>
                              <span className="badge">{String(n.type ?? n.kind ?? "module")}</span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="muted" style={{ margin: 0 }}>Run Analyze Architecture to populate knowledge graph nodes.</p>
                      )}
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Relationships &amp; Edges</span><b>{rawEdges.length}</b></header>
                      {rawEdges.length > 0 ? (
                        <div style={{ display: "grid", gap: 6, maxHeight: 280, overflowY: "auto" }}>
                          {rawEdges.slice(0, 24).map((edge, i) => (
                            <div key={i} className="muted mono" style={{ fontSize: 11, padding: "4px 0", borderBottom: "1px solid var(--border)" }}>
                              {String(edge.source ?? "?")} <span style={{ color: "var(--gold-bright)" }}>→ {String(edge.relation ?? edge.type ?? "links")} →</span> {String(edge.target ?? "?")}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="muted" style={{ margin: 0 }}>No cross-file dependency relationships indexed yet.</p>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Lens 4: Decisions & Connected Memory Network */}
              {lens === "memory" && (
                <div style={{ display: "grid", gap: 14 }}>
                  <form onSubmit={(e) => void handleRecordDecision(e)} style={{ display: "flex", gap: 8 }}>
                    <input
                      className="glass-input"
                      placeholder={`Record an architectural decision for ${activeProject.name}…`}
                      value={decisionNote}
                      onChange={(e) => setDecisionNote(e.target.value)}
                    />
                    <button type="submit" className="btn-gold" disabled={!decisionNote.trim()}>
                      Anchor Decision
                    </button>
                  </form>

                  <div className="omnis-brain-section">
                    <header>
                      <span>Project Memory Network &amp; Decisions</span>
                      <b>{projectMemories.length} connected</b>
                    </header>
                    {projectMemories.length > 0 ? (
                      <div style={{ display: "grid", gap: 10 }}>
                        {projectMemories.slice(0, 12).map((m) => (
                          <StructuredMemoryCard key={m.id} memory={m} />
                        ))}
                      </div>
                    ) : (
                      <p className="muted" style={{ margin: 0 }}>
                        No decisions anchored yet. Record a decision above or inspect your full{" "}
                        <Link to="/memory" style={{ color: "var(--gold-bright)" }}>Second Brain →</Link>
                      </p>
                    )}
                  </div>
                </div>
              )}

              {/* Lens 5: Risks, Technical Debt, Active Tasks & Workspace Timeline */}
              {lens === "risks" && (
                <div style={{ display: "grid", gap: 14 }}>
                  <div className="omnis-grid-2">
                    <div className="omnis-brain-section">
                      <header><span>Risks &amp; Governance Gates</span><b>{approvals.length}</b></header>
                      {approvals.length > 0 ? (
                        <p className="muted" style={{ margin: 0 }}>
                          {approvals.length} privileged gate(s) awaiting review.{" "}
                          <Link to="/activity" style={{ color: "var(--gold-bright)" }}>Open Governance Queue →</Link>
                        </p>
                      ) : (
                        <p className="muted" style={{ margin: 0 }}>Zero unresolved governance blockers or policy violations.</p>
                      )}
                    </div>
                    <div className="omnis-brain-section">
                      <header><span>Technical Debt &amp; Repair Signals</span><b>{repairRecords.length}</b></header>
                      <p className="muted" style={{ margin: 0 }}>
                        {repairRatePct !== null
                          ? `Historical self-repair success rate: ${repairRatePct}% across ${repairRecords.length} attempt(s).`
                          : "No automated repair regressions recorded for this workspace."}
                      </p>
                    </div>
                  </div>

                  <div className="omnis-brain-section">
                    <header><span>Active Tasks &amp; Timeline</span><b>{openTasks.length} open</b></header>
                    {openTasks.length > 0 || repairRecords.length > 0 ? (
                      <div className="omnis-timeline-list">
                        {openTasks.slice(0, 6).map((t, i) => (
                          <div key={String(t.id ?? i)} className="omnis-timeline-item">
                            <span className="live-dot cyan" />
                            <div>
                              <strong style={{ fontSize: 12.5 }}>{String(t.title ?? "Active task")}</strong>
                              <span className="muted" style={{ display: "block", fontSize: 11 }}>
                                Status: {String(t.status ?? "open")}
                              </span>
                            </div>
                          </div>
                        ))}
                        {repairRecords.slice(0, 5).map((r) => (
                          <div key={r.id} className="omnis-timeline-item">
                            <span className={`live-dot ${r.outcome === "succeeded" ? "emerald" : "amber"}`} />
                            <div>
                              <strong style={{ fontSize: 12.5 }}>Self-Repair ({r.category}): {r.repair || r.outcome}</strong>
                              <span className="muted mono" style={{ display: "block", fontSize: 10.5 }}>
                                {r.created_at}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="muted" style={{ margin: 0 }}>Timeline is clear — no open debt items or failed repair attempts.</p>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
