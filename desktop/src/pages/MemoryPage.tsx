import { FormEvent, useState } from "react";
import { motion } from "framer-motion";
import { api, type Memory } from "../api/client";
import { glassCardVariants } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";

type FilterTab = "all" | "pinned" | "user" | "project";

export function MemoryPage() {
  const memories = useAppStore((s) => s.memories);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const refresh = useAppStore((s) => s.refresh);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Memory[] | null>(null);
  const [newContent, setNewContent] = useState("");
  const [filter, setFilter] = useState<FilterTab>("all");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [notice, setNotice] = useState("");

  const displayed = (results ?? memories).filter((m) => {
    if (filter === "pinned") return Boolean((m.provenance as Record<string, unknown> | undefined)?.pinned);
    if (filter === "user") return m.scope !== "project";
    if (filter === "project") return m.scope === "project";
    return true;
  });

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (!q) {
      setResults(null);
      return;
    }
    setCoreState("MEMORY_RETRIEVAL", `Searching second brain for "${q}"...`);
    try {
      const found = await api.memories(q);
      setResults(found);
      setNotice(`Found ${found.length} grounded memory record(s).`);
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
      setNotice("Memory stored in local Second Brain.");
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
      setNotice("Memory deleted.");
      await refresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">SECOND BRAIN</p>
          <h1>Memory Bank</h1>
        </div>
        <span className="badge badge-gold">{memories.length} Stored Memories</span>
      </header>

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

      <div className="omnis-tabs" role="tablist" aria-label="Memory filters">
        {(
          [
            ["all", "All Memories"],
            ["pinned", "Pinned"],
            ["user", "Personal"],
            ["project", "Project & Architecture"],
          ] as Array<[FilterTab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={filter === id}
            className={`omnis-tab ${filter === id ? "active" : ""}`}
            onClick={() => setFilter(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {notice && <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

      {displayed.length === 0 ? (
        <div className="glass-panel" style={{ padding: 40, textAlign: "center" }}>
          <p className="eyebrow">LOCAL-FIRST MEMORY</p>
          <h3 style={{ margin: "4px 0 8px" }}>No matching memories yet</h3>
          <p className="muted" style={{ margin: 0 }}>
            Store preferences, architectural decisions, or converse in Workspace to build your persistent Second Brain.
          </p>
        </div>
      ) : (
        <div style={{ display: "grid", gap: 12 }}>
          {displayed.map((m) => {
            const pinned = Boolean((m.provenance as Record<string, unknown> | undefined)?.pinned);
            const isEditing = editingId === m.id;
            return (
              <motion.article
                key={m.id}
                className={`glass-panel ${pinned ? "glass-panel-gold" : ""}`}
                style={{ padding: 18 }}
                variants={glassCardVariants}
                initial="initial"
                animate="animate"
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 8 }}>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span className="badge badge-cyan">{(m.scope ?? "user").toUpperCase()}</span>
                    <span className="badge">{m.source}</span>
                    {pinned && <span className="badge badge-gold">Pinned</span>}
                    <span className="muted mono" style={{ fontSize: 11 }}>
                      Confidence {Math.round((m.confidence ?? 0.8) * 100)}%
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
                  <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.58 }}>{m.content}</p>
                )}
              </motion.article>
            );
          })}
        </div>
      )}
    </div>
  );
}
