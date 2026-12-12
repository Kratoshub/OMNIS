import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, getApiBaseUrl, type Json } from "../api/client";
import { ProjectConstellation } from "../components/ProjectConstellation";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";

export function ProjectsPage() {
  const navigate = useNavigate();
  const {
    projects,
    memories,
    activeProjectId,
    setActiveProject,
    addProjectToState,
    removeProjectFromState,
    refresh,
  } = useAppStore();
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const selectedId = activeProjectId ?? projects[0]?.id ?? null;
  const activeProject = projects.find((p) => p.id === selectedId);

  const [newName, setNewName] = useState("");
  const [newPath, setNewPath] = useState("");
  const [arch, setArch] = useState<Json | null>(null);
  const [graph, setGraph] = useState<Json | null>(null);
  const [liveStatus, setLiveStatus] = useState<Json | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!selectedId) {
      setArch(null);
      setGraph(null);
      setLiveStatus(null);
      return;
    }
    let active = true;
    void Promise.allSettled([
      api.projectArchitecture?.(selectedId),
      api.projectGraph?.(selectedId),
      api.liveAppStatus?.(selectedId),
    ]).then(([a, g, l]) => {
      if (!active) return;
      setArch(a.status === "fulfilled" ? (a.value ?? null) : null);
      setGraph(g.status === "fulfilled" ? (g.value ?? null) : null);
      setLiveStatus(l.status === "fulfilled" ? (l.value ?? null) : null);
    });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const clean = newName.trim();
    if (!clean || busy) return;
    setBusy(true);
    setNotice("");
    try {
      const created = await api.createProject(clean, newPath.trim() || undefined);
      addProjectToState(created);
      setActiveProject(created.id);
      setNewName("");
      setNewPath("");
      setNotice(`Registered workspace "${created.name}".`);
      setCoreState("SUCCESS", `Registered ${created.name}.`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to register project.");
    } finally {
      setBusy(false);
    }
  };

  const handleAnalyze = async () => {
    if (!selectedId || busy) return;
    setBusy(true);
    setCoreState("MEMORY_RETRIEVAL", "Indexing repository AST & dependency graph...");
    try {
      const res = await api.analyzeProject(selectedId);
      setArch(res);
      const g = await api.projectGraph?.(selectedId).catch(() => null);
      if (g) setGraph(g);
      setNotice("Repository architecture & dependency graph updated.");
      setCoreState("SUCCESS", "Repository indexed.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Analysis failed.");
      setCoreState("ERROR", "Analysis failed.");
    } finally {
      setBusy(false);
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
    if (!selectedId) return;
    setNotice("");
    try {
      const res = start ? await api.startLiveApp?.(selectedId) : await api.stopLiveApp?.(selectedId);
      if (res) setLiveStatus(res);
      const url = String((res as Record<string, unknown> | undefined)?.url ?? "");
      if (start && url) window.open(url, "_blank", "noopener,noreferrer");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      if (start && msg.includes("backend/server.py")) {
        const baseUrl = getApiBaseUrl().replace(/\/+$/, "");
        window.open(`${baseUrl}/system/projects/${selectedId}/preview/index.html`, "_blank", "noopener,noreferrer");
        setNotice("Opened static web app preview.");
        return;
      }
      setNotice(msg || "Live Runner command failed.");
    }
  };

  const nodes = Array.isArray(graph?.nodes) ? (graph.nodes as Record<string, unknown>[]).slice(0, 12) : [];
  const langs = Array.isArray(arch?.languages) ? arch.languages.map(String) : [];
  const frameworks = Array.isArray(arch?.frameworks) ? arch.frameworks.map(String) : [];
  const deps = Array.isArray(arch?.dependencies) ? arch.dependencies.map(String).slice(0, 16) : [];
  const running = Boolean(liveStatus?.running);

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">FIRST-CLASS PROJECT INTELLIGENCE · WORKSPACES &amp; ARCHITECTURE</p>
          <h1>Project Brain</h1>
        </div>
        <span className="badge badge-gold">{projects.length} Registered Workspaces</span>
      </header>

      <div className="omnis-two-col">
        {/* Left: Workspace Directory + Import Existing Repo */}
        <section className="glass-panel" style={{ padding: 18 }}>
          <p className="eyebrow">IMPORT OR CREATE WORKSPACE</p>
          <form onSubmit={(e) => void handleCreate(e)} style={{ display: "grid", gap: 8, marginBottom: 16 }}>
            <input
              className="glass-input"
              placeholder="Project name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            <input
              className="glass-input"
              placeholder="Existing repo folder path (optional)"
              value={newPath}
              onChange={(e) => setNewPath(e.target.value)}
            />
            <button type="submit" className="btn-gold" disabled={busy || !newName.trim()}>
              + Register / Import Repository
            </button>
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

        {/* Right: Deep Project Intelligence Studio */}
        <section className="glass-panel glass-panel-gold" style={{ padding: 22 }}>
          {!activeProject ? (
            <div style={{ textAlign: "center", padding: "48px 16px" }}>
              <p className="eyebrow">PROJECT BRAIN</p>
              <h3>Select or import a repository</h3>
              <p className="muted">
                Inspect architecture layers, dependencies, interactive knowledge graph nodes, and live app previews.
              </p>
            </div>
          ) : (
            <div style={{ display: "grid", gap: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <p className="eyebrow">ACTIVE WORKSPACE</p>
                  <h2 style={{ margin: "0 0 4px", fontSize: 22 }}>{activeProject.name}</h2>
                  {activeProject.path && <span className="muted mono">{activeProject.path}</span>}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button type="button" className="btn-gold" disabled={busy} onClick={() => void handleAnalyze()}>
                    {busy ? "Analyzing…" : "↻ Analyze Architecture"}
                  </button>
                  <button
                    type="button"
                    className="btn-glass"
                    onClick={() => void handleRunner(!running)}
                  >
                    {running ? "■ Stop Live App" : "▶ Launch Live App"}
                  </button>
                  <button type="button" className="btn-glass" onClick={() => navigate("/workspace")}>
                    Open in Workspace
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

              <div className="omnis-grid-2">
                <div className="omnis-brain-section">
                  <header><span>Languages &amp; Frameworks</span><b>{langs.length + frameworks.length}</b></header>
                  <div className="omnis-chip-row">
                    {[...langs, ...frameworks].length > 0
                      ? [...langs, ...frameworks].map((item) => <span key={item} className="badge badge-cyan">{item}</span>)
                      : <span className="muted">Run Analyze Architecture to detect stack.</span>}
                  </div>
                </div>
                <div className="omnis-brain-section">
                  <header><span>Dependencies</span><b>{deps.length}</b></header>
                  <div className="omnis-chip-row">
                    {deps.length > 0
                      ? deps.map((d) => <span key={d} className="omnis-chip mono">{d}</span>)
                      : <span className="muted">No indexed dependencies yet.</span>}
                  </div>
                </div>
              </div>

              {/* Interactive Luminous Project Brain Constellation */}
              <div className="omnis-brain-section">
                <header>
                  <span>Project Brain Neural Constellation</span>
                  <b>{nodes.length} indexed nodes</b>
                </header>
                <ProjectConstellation
                  projectName={activeProject.name ?? "Workspace"}
                  graph={graph}
                  architecture={arch}
                  memoryCount={memories.length}
                />
              </div>

              {/* Frosted Glass Workspace Gallery Wall */}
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
        </section>
      </div>
    </div>
  );
}
