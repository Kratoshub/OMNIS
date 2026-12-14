import { FormEvent, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { api, type Json } from "../api/client";
import { glassCardVariants } from "../motion";
import { useCoreStore } from "../state/core-store";

interface WorldEvent {
  id?: string;
  title?: string;
  summary?: string;
  source?: string;
  category?: string;
  url?: string;
  link?: string;
  published_at?: string;
  fetched_at?: string;
}

export function WorldAwarenessPage() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const [data, setData] = useState<Json | null>(null);
  const [query, setQuery] = useState("");
  const [queryResult, setQueryResult] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState("");

  const load = async () => {
    try {
      const res = await api.worldAwareness?.();
      setData(res ?? null);
    } catch {
      setData(null);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleSync = async () => {
    if (syncing) return;
    setSyncing(true);
    setNotice("");
    setCoreState("MEMORY_RETRIEVAL", "Syncing live World Awareness feeds...");
    try {
      const res = await api.syncWorldAwareness?.();
      if (res) setData(res);
      setNotice("Live online news feeds synchronized cleanly.");
      setCoreState("SUCCESS", "World Awareness synchronized.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not sync online feeds (check internet connection).");
      setCoreState("ERROR", "World sync failed.");
    } finally {
      setSyncing(false);
    }
  };

  const handleQuery = async (e: FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (!q) {
      setQueryResult("");
      return;
    }
    try {
      const res = await api.queryWorldAwareness?.(q);
      const answer = String(res?.answer ?? res?.summary ?? "");
      setQueryResult(answer || "No matching live world items found for that query yet — try clicking Sync Latest News.");
    } catch {
      setQueryResult("Unable to query World Awareness right now.");
    }
  };

  const rawEvents = Array.isArray(data?.events) ? (data.events as WorldEvent[]) : [];
  const categories = ["all", ...Array.from(new Set(rawEvents.map((e) => String(e.category || "General").trim()).filter(Boolean)))];
  const filteredEvents = rawEvents.filter((ev) => {
    if (categoryFilter !== "all" && String(ev.category || "General").trim() !== categoryFilter) return false;
    if (query.trim()) {
      const hay = `${ev.title ?? ""} ${ev.summary ?? ""} ${ev.source ?? ""}`.toLowerCase();
      return hay.includes(query.trim().toLowerCase());
    }
    return true;
  });

  const lastSynced = String(data?.last_synced_at ?? data?.updated_at ?? "");

  return (
    <div className="omnis-page-container" data-testid="world-awareness-page">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">WORLD AWARENESS LAYER · CURATED LIVE INTELLIGENCE FEED</p>
          <h1>World Awareness</h1>
          <span className="muted mono" style={{ fontSize: 11 }}>
            {rawEvents.length} verified live feed item(s){lastSynced ? ` · Last synced: ${new Date(lastSynced).toLocaleString()}` : " · Strictly separated from offline model weights"}
          </span>
        </div>
        <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSync()}>
          {syncing ? "Syncing Feeds…" : "↻ Sync Latest News"}
        </button>
      </header>

      {/* Live Search & Category Filters */}
      <section className="glass-panel glass-panel-gold" style={{ padding: 16, marginBottom: 16, display: "grid", gap: 10 }}>
        <form onSubmit={(e) => void handleQuery(e)} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input
            className="glass-input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="Filter or ask World Awareness about live tech, AI, and global news…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn-gold">Query Feed</button>
          {query && (
            <button type="button" className="btn-glass" onClick={() => { setQuery(""); setQueryResult(""); }}>
              Clear
            </button>
          )}
        </form>

        <div className="omnis-chip-row">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`omnis-ctx-chip ${categoryFilter === cat ? "active" : ""}`}
              style={{
                borderColor: categoryFilter === cat ? "var(--gold-bright)" : undefined,
                color: categoryFilter === cat ? "var(--gold-bright)" : undefined,
              }}
              onClick={() => setCategoryFilter(cat)}
            >
              {cat === "all" ? `All (${rawEvents.length})` : cat}
            </button>
          ))}
        </div>

        {notice && <p style={{ margin: 0, fontSize: 12, color: "var(--gold-bright)" }}>{notice}</p>}
        {queryResult && (
          <div className="omnis-brain-section" style={{ marginTop: 4 }}>
            <header><span>World Awareness Synthesis</span><b>VERIFIED FEED</b></header>
            <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.55 }}>{queryResult}</p>
          </div>
        )}
      </section>

      {/* Live News & Intelligence Cards */}
      {filteredEvents.length === 0 ? (
        <section className="glass-panel" style={{ padding: 40, textAlign: "center" }}>
          <p className="eyebrow">LIVE WORLD FEED</p>
          <h3 style={{ margin: "0 0 6px" }}>No synced news items in view</h3>
          <p className="muted" style={{ margin: "0 0 16px" }}>
            Click <strong>Sync Latest News</strong> above to fetch fresh online articles &amp; briefings cleanly (prompt-injection sanitized by OMNIS Firewall).
          </p>
          <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSync()}>
            {syncing ? "Syncing…" : "↻ Sync Live News Now"}
          </button>
        </section>
      ) : (
        <div className="omnis-grid-2" style={{ gap: 14 }}>
          {filteredEvents.slice(0, 30).map((ev, idx) => {
            const link = ev.url || ev.link || "";
            return (
              <motion.article
                key={ev.id ?? `${ev.title}-${idx}`}
                className="glass-panel"
                variants={glassCardVariants}
                initial="initial"
                animate="animate"
                style={{ padding: 18, display: "grid", gap: 8, alignContent: "start" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span className="badge badge-cyan">{ev.category || "Live News"}</span>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {ev.source || "Online Feed"}
                  </span>
                </div>
                <h3 style={{ margin: 0, fontSize: 14.5, lineHeight: 1.38 }}>{ev.title || "Untitled Briefing"}</h3>
                {ev.summary && (
                  <p className="muted" style={{ margin: 0, fontSize: 12.2, lineHeight: 1.55 }}>
                    {ev.summary.slice(0, 240)}{ev.summary.length > 240 ? "…" : ""}
                  </p>
                )}
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 4 }}>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {ev.published_at ? new Date(ev.published_at).toLocaleDateString() : "Live"}
                  </span>
                  {link && (
                    <button
                      type="button"
                      className="btn-glass"
                      style={{ padding: "4px 10px", fontSize: 11 }}
                      onClick={() => window.open(link, "_blank", "noopener,noreferrer")}
                    >
                      Read Source ↗
                    </button>
                  )}
                </div>
              </motion.article>
            );
          })}
        </div>
      )}
    </div>
  );
}
