import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useMemo, useState } from "react";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";
import { Link } from "react-router-dom";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { motionTransition } from "../motion";

type GraphNode = Json & { id: string; type: string; label: string; detail: string };
type GraphEdge = Json & { source: string; target: string; label: string };

const views = [
  ["architecture", "Architecture"],
  ["dependency", "Dependencies"],
  ["route", "Routes"],
  ["service", "Services"],
  ["database", "Database"],
  ["test", "Tests"],
];

export function ArchitecturePage() {
  const { projects, activeProjectId, eventCursor } = useAppStore();
  const [projectId, setProjectId] = useState(activeProjectId ?? projects[0]?.id ?? "");
  const [view, setView] = useState("architecture");
  const [query, setQuery] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [graph, setGraph] = useState<Json | null>(null);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [error, setError] = useState("");
  const [watcherNote, setWatcherNote] = useState("");
  const [scanning, setScanning] = useState(false);
  const [loading, setLoading] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (activeProjectId && projects.some((p) => p.id === activeProjectId)) {
      setProjectId(activeProjectId);
    } else if (!projectId && projects[0]?.id) {
      setProjectId(projects[0].id);
    }
  }, [activeProjectId, projectId, projects]);
  useEffect(() => {
    if (!projectId) {
      setGraph(null);
      setLoading(false);
      return;
    }
    setError("");
    setGraph(null);
    setLoading(true);
    void api.projectGraph(projectId, view, submittedQuery)
      .then(setGraph)
      .catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load architecture graph"))
      .finally(() => setLoading(false));
  }, [projectId, view, submittedQuery, reloadKey, eventCursor]);

  const syncExternalEdits = async () => {
    if (!projectId) return;
    setScanning(true);
    setWatcherNote("");
    try {
      const res = await api.watcherScan(projectId);
      const count = Number(res.changes_detected ?? 0);
      if (count > 0) {
        const events = Array.isArray(res.events) ? res.events : [];
        const ev = (events[0] ?? {}) as Record<string, unknown>;
        const added = Array.isArray(ev.added) ? ev.added.length : 0;
        const modified = Array.isArray(ev.modified) ? ev.modified.length : 0;
        const deleted = Array.isArray(ev.deleted) ? ev.deleted.length : 0;
        setWatcherNote(`Live watcher indexed external changes (+${added} added, ~${modified} modified, -${deleted} deleted).`);
      } else {
        setWatcherNote("Live watcher verified all files match their indexed SHA-256 hashes.");
      }
      setReloadKey((k) => k + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Watcher scan failed");
    } finally {
      setScanning(false);
    }
  };

  const nodes = (graph?.nodes as GraphNode[] | undefined) ?? [];
  const edges = (graph?.edges as GraphEdge[] | undefined) ?? [];
  const positions = useMemo(() => {
    const result = new Map<string, { x: number; y: number }>();
    nodes.forEach((node, index) => {
      const column = index % 5;
      const row = Math.floor(index / 5);
      result.set(node.id, { x: 110 + column * 190, y: 70 + row * 105 });
    });
    return result;
  }, [nodes]);
  const rows = Math.max(5, Math.ceil(nodes.length / 5));
  const projectName = projects.find((project) => project.id === projectId)?.name ?? "Select a project";

  return <div className="page architecture-page">
    <PageHeader eyebrow="REPOSITORY UNDERSTANDING" title="Architecture map" action={
      <div className="chat-header-actions">
        <span className="live-chip"><i /> File watcher active</span>
        {projectId && <button type="button" className="secondary-button" disabled={scanning} onClick={() => void syncExternalEdits()}>
          {scanning ? "Syncing…" : "Sync external edits"}
        </button>}
        <select aria-label="Project for architecture map" className="graph-project-select" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
          <option value="">Select project</option>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name ?? project.id}</option>)}
        </select>
      </div>
    } />
    {watcherNote && <div className="notice">{watcherNote}</div>}
    <p className="page-intro">Explore how files, symbols, services, routes, data, and tests connect inside {projectName}.</p>
    {!projectId ? <EmptyState title="Architecture begins with a repository" purpose="This map explains how a project's files, services, routes, dependencies, and tests connect." whyItMatters="Understanding these relationships helps OMNIS answer repository questions and assess changes safely." nextStep="Register a project and select it to build its architecture map." action={<Link className="text-link" to="/projects">Register a project →</Link>} /> : <>
      <div className="graph-toolbar">
        <div className="graph-tabs">{views.map(([key, label]) => <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}>{label}</button>)}</div>
        <form className="graph-query" onSubmit={(event) => { event.preventDefault(); setSubmittedQuery(query); }}>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Ask: what uses AuthService?" />
          <button type="submit">Explore</button>
        </form>
      </div>
      {error && <div className="notice">{error}</div>}
      <div className="stats-grid graph-stats">
        <StatCard label="Files" value={graph ? Number((graph.summary as Json | undefined)?.files ?? 0) : "Indexing"} detail="indexed source files" />
        <StatCard label="Symbols" value={graph ? Number((graph.summary as Json | undefined)?.symbols ?? 0) : "Indexing"} detail="classes, functions, routes" tone="blue" />
        <StatCard label="Dependencies" value={graph ? Number((graph.summary as Json | undefined)?.dependencies ?? 0) : "Discovering"} detail="packages and modules" tone="green" />
        <StatCard label="Relationships" value={graph ? Number((graph.summary as Json | undefined)?.relationships ?? 0) : "Connecting"} detail="known connections" tone="amber" />
      </div>
      <section className="graph-shell">
        <div className="graph-canvas" style={{ minHeight: `${Math.max(620, rows * 105 + 80)}px` }}>
          <svg viewBox={`0 0 1000 ${Math.max(620, rows * 105 + 80)}`} role="img" aria-label={`${view} architecture graph`}>
            <defs><marker id="graph-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#6d8eb7" /></marker></defs>
            <AnimatePresence initial={false}>{edges.map((edge, index) => {
              const from = positions.get(edge.source);
              const to = positions.get(edge.target);
              if (!from || !to) return null;
              return <motion.line key={`${edge.source}-${edge.target}-${index}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y} className={`graph-edge ${edge.type}`} markerEnd="url(#graph-arrow)" initial={{ opacity: 0, pathLength: 0 }} animate={{ opacity: 0.65, pathLength: 1 }} exit={{ opacity: 0, pathLength: 0 }} transition={motionTransition} />;
            })}</AnimatePresence>
            <AnimatePresence initial={false}>{nodes.map((node, index) => {
              const point = positions.get(node.id);
              if (!point) return null;
              return <motion.g key={node.id} className={`graph-node ${node.type} ${selected?.id === node.id ? "selected" : ""}`} transform={`translate(${point.x},${point.y})`} onClick={() => setSelected(node)} onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setSelected(node);
                }
              }} tabIndex={0} role="button" aria-label={`${node.type}: ${node.label}`} initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: selected?.id === node.id ? 1.035 : 1 }} exit={{ opacity: 0, scale: 0.96 }} whileHover={{ scale: 1.035 }} transition={{ ...motionTransition, delay: Math.min(index * 0.012, 0.16) }}>
                <rect x="-72" y="-25" width="144" height="50" rx="9" />
                <text x="0" y="-3" textAnchor="middle">{node.label.length > 20 ? `${node.label.slice(0, 19)}...` : node.label}</text>
                <text x="0" y="13" textAnchor="middle" className="node-kind">{node.type}</text>
              </motion.g>;
            })}</AnimatePresence>
          </svg>
          {graph && nodes.length === 0 && <div className="graph-empty"><EmptyState title={submittedQuery ? "This query has no indexed matches yet" : "Repository relationships are still being mapped"} purpose="This map connects source files and symbols so you can explore how the project is structured." whyItMatters="A reliable architecture view depends on indexed repository evidence, not assumptions." nextStep={submittedQuery ? "Try a broader term or analyze the project to refresh its index." : "Analyze the selected project to discover files, symbols, and dependencies."} action={<Link className="text-link" to="/projects">Open project analysis →</Link>} /></div>}
          {loading && <div className="graph-empty">OMNIS is loading indexed repository relationships…</div>}
          {error && <div className="graph-empty"><EmptyState title="Architecture evidence is temporarily unavailable" purpose="This map connects repository files, symbols, and dependencies to explain how the project is structured." whyItMatters="A reliable architecture view depends on indexed repository evidence, not assumptions." nextStep="Check the backend connection, then retry loading this project." action={<button className="text-link" onClick={() => setReloadKey((key) => key + 1)}>Retry architecture map →</button>} /></div>}
        </div>
        <motion.aside className="graph-inspector" layout transition={motionTransition}>
          <p className="eyebrow">EXPLORATION</p>
          <h2>{selected ? selected.label : "Select a node"}</h2>
          <p>{selected ? String(selected.detail) : "Select a file, service, route, dependency, or test to inspect its role in the repository."}</p>
          {selected && <div className="inspector-meta"><span>{String(selected.type)}</span>{selected.kind != null ? <span>{String(selected.kind)}</span> : null}</div>}
          {selected && <StrategicContextPanel assessment={selected.strategic_context as Json | undefined} />}
          {submittedQuery && <div className="query-result"><strong>Query focus</strong><small>{submittedQuery}</small><span>{Number((graph?.matches as unknown[] | undefined)?.length ?? 0) ? `${Number((graph?.matches as unknown[] | undefined)?.length)} matching nodes` : "OMNIS is still looking for a supported connection"}</span></div>}
        </motion.aside>
      </section>
    </>}
  </div>;
}
