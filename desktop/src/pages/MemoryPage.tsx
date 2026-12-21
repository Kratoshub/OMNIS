import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { api, type Json, type Memory } from "../api/client";
import { glassCardVariants } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { UserIntelligencePanel } from "../components/UserIntelligencePanel";

type BrainView = "clusters" | "graph" | "timeline" | "style" | "manage";
type FilterTab = "all" | "pinned" | "user" | "project";

function isNoiseMemory(content: string): boolean {
  const c = content.trim();
  return (
    c.startsWith("INSUFFICIENT EVIDENCE:")
    || c.startsWith("Welcome back. Morning Briefing:")
    || c.startsWith("Offline fallback:")
  );
}

function groupTimelineBucket(raw?: string): "Today" | "This Week" | "Earlier" {
  if (!raw) return "Earlier";
  const ms = Date.parse(raw);
  if (Number.isNaN(ms)) return "Earlier";
  const ageHrs = (Date.now() - ms) / 3_600_000;
  if (ageHrs <= 24) return "Today";
  if (ageHrs <= 168) return "This Week";
  return "Earlier";
}

export function MemoryPage() {
  const memories = useAppStore((s) => s.memories);
  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const refresh = useAppStore((s) => s.refresh);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const [view, setView] = useState<BrainView>("clusters");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Memory[] | null>(null);
  const [newContent, setNewContent] = useState("");
  const [filter, setFilter] = useState<FilterTab>("all");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [memHealth, setMemHealth] = useState<Record<string, unknown> | null>(null);
  const [compacting, setCompacting] = useState(false);

  const loadHealth = async () => {
    try {
      const h = await api.memoryHealth?.();
      if (h && typeof h === "object") setMemHealth(h);
    } catch {
      // ignore offline
    }
  };

  useEffect(() => {
    void loadHealth();
  }, [memories.length]);
  const [notice, setNotice] = useState("");
  const [insights, setInsights] = useState<Json[]>([]);
  const [learnings, setLearnings] = useState<Json[]>([]);
  const [kgData, setKgData] = useState<Json | null>(null);

  // Hydrate real Second Brain insights, learnings, and global knowledge graph
  useEffect(() => {
    let active = true;
    void Promise.allSettled([
      api.consciousnessInsights?.(),
      api.consciousnessLearnings?.(),
      api.consciousnessAwareness?.(),
    ]).then(([ins, lrn, awr]) => {
      if (!active) return;
      if (ins.status === "fulfilled" && Array.isArray(ins.value)) setInsights(ins.value.slice(0, 12));
      if (lrn.status === "fulfilled" && Array.isArray(lrn.value)) setLearnings(lrn.value.slice(0, 14));
      if (awr.status === "fulfilled" && awr.value && typeof awr.value === "object") {
        const kg = (awr.value as Record<string, unknown>).knowledge_graph;
        if (kg && typeof kg === "object") setKgData(kg as Json);
      }
    });
    return () => {
      active = false;
    };
  }, [memories.length]);

  const cleanMemories = useMemo(
    () => (results ?? memories).filter((m) => !isNoiseMemory(m.content ?? "")),
    [results, memories],
  );

  const displayed = useMemo(
    () =>
      cleanMemories.filter((m) => {
        if (filter === "pinned") return Boolean((m.provenance as Record<string, unknown> | undefined)?.pinned);
        if (filter === "user") return m.scope !== "project";
        if (filter === "project") return m.scope === "project";
        return true;
      }),
    [cleanMemories, filter],
  );

  const displayedTexts = useMemo(
    () => new Set(displayed.map((m) => (m.content ?? "").trim().toLowerCase())),
    [displayed],
  );
  const uniqueInsights = useMemo(
    () =>
      insights.filter((ins) => {
        const text = String(ins.summary ?? ins.content ?? ins.title ?? "").trim().toLowerCase();
        return text && !displayedTexts.has(text);
      }),
    [insights, displayedTexts],
  );

  const clusters = useMemo(() => {
    const pinned = cleanMemories.filter((m) => Boolean((m.provenance as Record<string, unknown> | undefined)?.pinned));
    const projectScoped = cleanMemories.filter((m) => m.scope === "project");
    const personal = cleanMemories.filter((m) => m.scope !== "project");
    const avgConf = cleanMemories.length
      ? Math.round((cleanMemories.reduce((sum, m) => sum + (m.confidence ?? 0.85), 0) / cleanMemories.length) * 100)
      : 0;
    return { pinned, projectScoped, personal, avgConf };
  }, [cleanMemories]);

  const timelineGroups = useMemo(() => {
    const groups: Record<"Today" | "This Week" | "Earlier", Memory[]> = {
      Today: [],
      "This Week": [],
      Earlier: [],
    };
    for (const m of cleanMemories) {
      const created = String((m as unknown as Record<string, unknown>).created_at ?? "");
      groups[groupTimelineBucket(created)].push(m);
    }
    return groups;
  }, [cleanMemories]);

  const kgNodes = Array.isArray(kgData?.nodes) ? (kgData.nodes as Record<string, unknown>[]) : [];
  const kgEdges = Array.isArray(kgData?.edges) ? (kgData.edges as Record<string, unknown>[]) : [];

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (!q) {
      setResults(null);
      return;
    }
    setCoreState("MEMORY_RETRIEVAL", `Searching Second Brain for "${q}"...`);
    try {
      const found = await api.memories(q);
      setResults(found);
      setNotice(`Found ${found.length} grounded memory node(s).`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Memory search failed.");
    }
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const text = newContent.trim();
    if (!text) return;
    try {
      await api.createMemory(text, filter === "project" ? (activeProjectId ?? undefined) : undefined);
      setNewContent("");
      setResults(null);
      setNotice("Memory anchored in your local Second Brain.");
      setCoreState("SUCCESS", "Memory recorded.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to store memory.");
    }
  };

  const handleSaveEdit = async (id: string) => {
    if (!editValue.trim()) return;
    try {
      await api.updateMemory(id, { content: editValue.trim() });
      setEditingId(null);
      setNotice("Memory updated.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Update failed.");
    }
  };

  const handlePin = async (m: Memory) => {
    const prov = (m.provenance ?? {}) as Record<string, unknown>;
    const pinned = !Boolean(prov.pinned);
    try {
      await api.updateMemory(m.id, { provenance: { ...prov, pinned } });
      await refresh();
    } catch {
      // ignore
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteMemory(id);
      setResults((prev) => (prev ? prev.filter((x) => x.id !== id) : null));
      setNotice("Memory node removed.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const handleCompactMemory = async () => {
    if (!api.compactMemoryBank || compacting) return;
    setCompacting(true);
    setCoreState("MEMORY_RETRIEVAL", "Compacting Second Brain & reclaiming SQLite storage…");
    try {
      const res = await api.compactMemoryBank();
      if (res?.health && typeof res.health === "object") {
        setMemHealth(res.health as Record<string, unknown>);
      }
      const noise = Number(res?.noise_removed ?? 0);
      const dups = Number(res?.duplicates_removed ?? 0);
      const logs = Number(res?.logs_trimmed ?? 0);
      const orphans = Number(res?.orphans_removed ?? 0);
      const savedMb = Number(res?.space_reclaimed_mb ?? 0);
      setNotice(
        `Memory Bank compacted: removed ${noise} noise, ${dups} duplicates, ${logs} old logs, ${orphans} orphan symbols` +
          (savedMb > 0 ? ` · reclaimed ${savedMb} MB.` : "."),
      );
      setCoreState("SUCCESS", "Second Brain compacted cleanly.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Compaction failed.");
      setCoreState("ERROR", "Memory compaction failed.");
    } finally {
      setCompacting(false);
    }
  };

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">SECOND BRAIN · LIVING KNOWLEDGE NETWORK</p>
          <h1>Memory Bank</h1>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <span className="badge badge-gold">{cleanMemories.length} Memory Nodes</span>
          {clusters.avgConf > 0 && <span className="badge badge-cyan">{clusters.avgConf}% Avg Confidence</span>}
          {memHealth && (
            <span
              className={`badge ${
                String(memHealth.health_status) === "OPTIMAL"
                  ? "badge-emerald"
                  : String(memHealth.health_status) === "HIGH_GROWTH"
                    ? "badge-amber"
                    : "badge-cyan"
              }`}
            >
              DB: {String(memHealth.db_size_mb ?? 0)} MB
            </span>
          )}
        </div>
      </header>

      {memHealth && (
        <section
          className="glass-panel"
          data-testid="memory-health-panel"
          style={{
            padding: "12px 16px",
            marginBottom: 14,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 14,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "grid", gap: 6, flex: "1 1 320px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <span className="eyebrow" style={{ margin: 0, color: "var(--cyan)" }}>
                SELF-MAINTAINING STORAGE HEALTH
              </span>
              <span className="mono" style={{ fontSize: 11, color: "rgba(225,235,248,0.8)" }}>
                {String(memHealth.total_memories ?? 0)} / {String(memHealth.soft_cap ?? 2500)} soft cap ·{" "}
                {String(memHealth.permanent_memories ?? 0)} permanent ·{" "}
                {String(memHealth.cleanable_total ?? 0)} noise/duplicates
              </span>
            </div>
            <div style={{ height: 5, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden", maxWidth: 420 }}>
              <div
                style={{
                  width: `${Math.max(2, Math.min(100, Number(memHealth.usage_percent ?? 0)))}%`,
                  height: "100%",
                  background:
                    Number(memHealth.usage_percent ?? 0) > 80
                      ? "linear-gradient(90deg, #f59e0b, #ef4444)"
                      : "linear-gradient(90deg, #38e8ff, #d8b863)",
                }}
              />
            </div>
          </div>
          <button
            type="button"
            className="btn-gold"
            style={{ padding: "7px 14px", fontSize: 12 }}
            disabled={compacting}
            onClick={() => void handleCompactMemory()}
          >
            {compacting ? "Compacting & Vacuuming…" : "✦ Compact & Clean Memory"}
          </button>
        </section>
      )}

      {/* Semantic Search + Instant Anchor Composer */}
      <div className="omnis-grid-2" style={{ marginBottom: 18 }}>
        <form className="glass-panel" style={{ padding: 14, display: "flex", gap: 8 }} onSubmit={(e) => void handleSearch(e)}>
          <input
            className="glass-input"
            placeholder="Search memories semantically…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              if (!e.target.value.trim()) setResults(null);
            }}
          />
          <button type="submit" className="btn-glass">Search</button>
        </form>

        <form className="glass-panel glass-panel-gold" style={{ padding: 14, display: "flex", gap: 8 }} onSubmit={(e) => void handleCreate(e)}>
          <input
            className="glass-input"
            placeholder="Store a preference, decision, or architectural fact…"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
          />
          <button type="submit" className="btn-gold" disabled={!newContent.trim()}>
            Remember
          </button>
        </form>
      </div>

      {/* Second Brain View Switcher */}
      <div className="omnis-tabs" role="tablist" aria-label="Second Brain views">
        {(
          [
            ["clusters", "Clusters & Insights"],
            ["graph", `Knowledge Graph (${kgNodes.length})`],
            ["timeline", "Learning Timeline"],
            ["style", "User Intelligence"],
            ["manage", `All Records (${cleanMemories.length})`],
          ] as Array<[BrainView, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={view === id}
            className={`omnis-tab ${view === id ? "active" : ""}`}
            onClick={() => setView(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {notice && <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

      {/* VIEW 1: Living Memory Clusters + Recent Insights + Connected Records */}
      {view === "clusters" && (
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 16, minWidth: 0 }}>
          {/* Visual Cluster Cards */}
          <div className="omnis-grid-4">
            <button
              type="button"
              className={`glass-panel omnis-cluster-card ${filter === "pinned" ? "glass-panel-gold" : ""}`}
              onClick={() => setFilter(filter === "pinned" ? "all" : "pinned")}
            >
              <p className="eyebrow">PINNED CORE</p>
              <strong style={{ fontSize: 24 }}>{clusters.pinned.length}</strong>
              <span className="muted">Anchored beliefs &amp; rules</span>
            </button>
            <button
              type="button"
              className={`glass-panel omnis-cluster-card ${filter === "project" ? "glass-panel-gold" : ""}`}
              onClick={() => setFilter(filter === "project" ? "all" : "project")}
            >
              <p className="eyebrow">PROJECT MEMORY</p>
              <strong style={{ fontSize: 24 }}>{clusters.projectScoped.length}</strong>
              <span className="muted">Linked across {projects.length} project(s)</span>
            </button>
            <button
              type="button"
              className={`glass-panel omnis-cluster-card ${filter === "user" ? "glass-panel-gold" : ""}`}
              onClick={() => setFilter(filter === "user" ? "all" : "user")}
            >
              <p className="eyebrow">PERSONAL CONTEXT</p>
              <strong style={{ fontSize: 24 }}>{clusters.personal.length}</strong>
              <span className="muted">Preferences &amp; goals</span>
            </button>
            <button
              type="button"
              className="glass-panel omnis-cluster-card"
              onClick={() => setView("graph")}
            >
              <p className="eyebrow">GRAPH ENTITIES</p>
              <strong style={{ fontSize: 24, color: "var(--cyan)" }}>{kgNodes.length}</strong>
              <span className="muted">{kgEdges.length} semantic connections ↗</span>
            </button>
          </div>

          {/* Recent Synthesized Insights (unique from raw memory rows so zero duplicate lines) */}
          {uniqueInsights.length > 0 && (
            <section className="glass-panel glass-panel-gold" style={{ padding: 18 }}>
              <p className="eyebrow">RECENT INSIGHTS &amp; CONNECTIONS</p>
              <div style={{ display: "grid", gap: 8, marginTop: 8 }}>
                {uniqueInsights.slice(0, 4).map((ins, i) => (
                  <div key={String(ins.id ?? i)} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 12.5 }}>
                    <span className="live-dot gold" />
                    <span>{String(ins.summary ?? ins.content ?? ins.title ?? "Recorded insight")}</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Filter Pills */}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            {(
              [
                ["all", "All Nodes"],
                ["pinned", "Pinned"],
                ["user", "Personal"],
                ["project", "Project & Architecture"],
              ] as Array<[FilterTab, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={`glass-pill ${filter === id ? "active" : ""}`}
                onClick={() => setFilter(id)}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Grounded Memory Nodes with Visual Confidence Meter & Provenance */}
          {displayed.length === 0 ? (
            <div className="glass-panel" style={{ padding: 40, textAlign: "center" }}>
              <p className="eyebrow">LOCAL-FIRST SECOND BRAIN</p>
              <h3 style={{ margin: "4px 0 8px" }}>No matching memory nodes yet</h3>
              <p className="muted" style={{ margin: 0 }}>
                Anchor a preference or architectural decision above to watch your Second Brain grow.
              </p>
            </div>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr)", gap: 12, minWidth: 0 }}>
              {displayed.map((m) => {
                const pinned = Boolean((m.provenance as Record<string, unknown> | undefined)?.pinned);
                const isEditing = editingId === m.id;
                const confPct = Math.round((m.confidence ?? 0.85) * 100);
                const cleanText = String(m.content ?? "")
                  .replace(/^#{1,6}\s+/gm, "")
                  .replace(/\*\*([^*]+)\*\*/g, "$1")
                  .replace(/`([^`]+)`/g, "$1")
                  .trim();
                return (
                  <motion.article
                    key={m.id}
                    className={`glass-panel ${pinned ? "glass-panel-gold" : ""}`}
                    style={{ padding: 18, minWidth: 0, overflow: "hidden" }}
                    variants={glassCardVariants}
                    initial="initial"
                    animate="animate"
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 8, flexWrap: "wrap" }}>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                        <span className="badge badge-cyan">{(m.scope ?? "user").toUpperCase()}</span>
                        <span className="badge">{m.source}</span>
                        {pinned && <span className="badge badge-gold">Pinned</span>}
                        <span className="omnis-confidence-pill" title="Memory grounding confidence">
                          <span className="omnis-confidence-track">
                            <span className="omnis-confidence-fill" style={{ width: `${Math.min(100, Math.max(10, confPct))}%` }} />
                          </span>
                          <span className="mono">{confPct}%</span>
                        </span>
                      </div>
                      <div style={{ display: "flex", gap: 6 }}>
                        <button
                          type="button"
                          className="btn-glass"
                          style={{ padding: "4px 9px", fontSize: 11 }}
                          onClick={() => void handlePin(m)}
                        >
                          {pinned ? "Unpin" : "Pin"}
                        </button>
                        <button
                          type="button"
                          className="btn-glass"
                          style={{ padding: "4px 9px", fontSize: 11 }}
                          onClick={() => {
                            setEditingId(m.id);
                            setEditValue(m.content ?? "");
                          }}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn-glass btn-danger"
                          style={{ padding: "4px 9px", fontSize: 11 }}
                          onClick={() => void handleDelete(m.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>

                    {isEditing ? (
                      <div style={{ display: "flex", gap: 8 }}>
                        <input
                          className="glass-input"
                          aria-label="Edit memory"
                          value={editValue}
                          onChange={(e) => setEditValue(e.target.value)}
                        />
                        <button type="button" className="btn-gold" onClick={() => void handleSaveEdit(m.id)}>
                          Save
                        </button>
                        <button type="button" className="btn-glass" onClick={() => setEditingId(null)}>
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <p
                        style={{
                          margin: 0,
                          fontSize: 13.5,
                          lineHeight: 1.58,
                          overflowWrap: "anywhere",
                          wordBreak: "break-word",
                          whiteSpace: "pre-wrap",
                        }}
                      >
                        {cleanText}
                      </p>
                    )}
                  </motion.article>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* VIEW 2: Knowledge Graph & Project Connections */}
      {view === "graph" && (
        <div style={{ display: "grid", gap: 14 }}>
          <div className="omnis-grid-2">
            <section className="glass-panel glass-panel-gold" style={{ padding: 18 }}>
              <p className="eyebrow">CONNECTED KNOWLEDGE ENTITIES</p>
              {kgNodes.length > 0 ? (
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 10 }}>
                  {kgNodes.slice(0, 32).map((n, i) => (
                    <span key={String(n.id ?? i)} className={`badge ${n.type === "identity" || n.type === "creator" ? "badge-gold" : "badge-cyan"}`}>
                      {String(n.label ?? n.name ?? n.id ?? "entity")} · {String(n.type ?? "node")}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="muted">Knowledge graph nodes populate automatically as you analyze projects and store memories.</p>
              )}
            </section>
            <section className="glass-panel" style={{ padding: 18 }}>
              <p className="eyebrow">PROJECT CONNECTIONS</p>
              {projects.length > 0 ? (
                <div style={{ display: "grid", gap: 8, marginTop: 10 }}>
                  {projects.slice(0, 6).map((p) => (
                    <Link key={p.id} to="/brain" className="omnis-thread-item" style={{ textDecoration: "none" }}>
                      <strong>◈ {p.name}</strong>
                      <span className="muted" style={{ fontSize: 11 }}>Open in Project Brain ↗</span>
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="muted">Import a repository in Project Brain to link project memories.</p>
              )}
            </section>
          </div>
          {kgEdges.length > 0 && (
            <section className="glass-panel" style={{ padding: 18 }}>
              <p className="eyebrow">SEMANTIC RELATIONSHIPS ({kgEdges.length})</p>
              <div style={{ display: "grid", gap: 6, marginTop: 8 }}>
                {kgEdges.slice(0, 18).map((e, i) => (
                  <div key={i} className="muted mono" style={{ fontSize: 11.5 }}>
                    {String(e.source ?? "?")} <span style={{ color: "var(--gold-bright)" }}>—[{String(e.relation ?? "connected")}]→</span> {String(e.target ?? "?")}
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      {/* VIEW 3: Chronological Learning Timeline */}
      {view === "timeline" && (
        <div style={{ display: "grid", gap: 16 }}>
          {(["Today", "This Week", "Earlier"] as const).map((bucket) => {
            const list = timelineGroups[bucket];
            if (list.length === 0) return null;
            return (
              <section key={bucket} className="glass-panel" style={{ padding: 18 }}>
                <p className="eyebrow">{bucket.toUpperCase()} · {list.length} MEMORIES</p>
                <div className="omnis-timeline-list" style={{ marginTop: 10 }}>
                  {list.slice(0, 12).map((m) => (
                    <div key={m.id} className="omnis-timeline-item">
                      <span className={`live-dot ${m.scope === "project" ? "gold" : "cyan"}`} />
                      <div>
                        <p style={{ margin: "0 0 3px", fontSize: 13 }}>{m.content}</p>
                        <span className="muted mono" style={{ fontSize: 10.5 }}>
                          {m.source} · Confidence {Math.round((m.confidence ?? 0.85) * 100)}%
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
          {learnings.length > 0 && (
            <section className="glass-panel glass-panel-gold" style={{ padding: 18 }}>
              <p className="eyebrow">CONSCIOUSNESS LEARNINGS ({learnings.length})</p>
              <div className="omnis-timeline-list" style={{ marginTop: 10 }}>
                {learnings.slice(0, 10).map((item, i) => (
                  <div key={String(item.id ?? i)} className="omnis-timeline-item">
                    <span className="live-dot emerald" />
                    <span style={{ fontSize: 12.5 }}>{String(item.summary ?? item.content ?? item.title ?? "Recorded learning")}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
          {cleanMemories.length === 0 && learnings.length === 0 && (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="eyebrow">CHRONOLOGICAL LEARNING</p>
              <h3>No timeline entries yet</h3>
              <p className="muted">Your conversations, architectural decisions, and learnings will build a chronological graph here.</p>
            </div>
          )}
        </div>
      )}

      {/* VIEW 3.5: Transparent Local User Intelligence */}
      {view === "style" && <UserIntelligencePanel />}

      {/* VIEW 4: Direct Full Records Management */}
      {view === "manage" && (
        <div style={{ display: "grid", gap: 10 }}>
          {cleanMemories.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <h3>No stored records yet</h3>
            </div>
          ) : (
            cleanMemories.map((m) => (
              <div key={m.id} className="glass-panel" style={{ padding: 14, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div style={{ minWidth: 0 }}>
                  <span className="badge" style={{ marginRight: 8 }}>{m.source}</span>
                  <span style={{ fontSize: 13 }}>{m.content}</span>
                </div>
                <button
                  type="button"
                  className="btn-glass btn-danger"
                  style={{ padding: "4px 10px", fontSize: 11, flexShrink: 0 }}
                  onClick={() => void handleDelete(m.id)}
                >
                  Delete
                </button>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
