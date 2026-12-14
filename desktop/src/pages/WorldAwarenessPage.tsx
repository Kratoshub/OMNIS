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
  topic?: string;
  category?: string;
  url?: string;
  link?: string;
  timestamp?: string;
  published_at?: string;
  recommendation?: string;
  recommendation_reason?: string;
  personal_relevance?: string;
  opportunity_assessment?: string;
  insight?: string;
  confidence?: number;
  impact?: number;
}

function formatTopicLabel(raw: string): string {
  const clean = raw.trim().toLowerCase();
  if (!clean) return "General";
  if (clean === "ai") return "AI";
  return clean
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function formatTimestamp(raw: string): string {
  if (!raw) return "Live";
  const normalized = raw.includes("T") ? raw : raw.replace(" ", "T") + "Z";
  const dt = new Date(normalized);
  if (!Number.isNaN(dt.getTime())) {
    return dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  }
  return raw.slice(0, 16);
}

export function WorldAwarenessPage() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const [data, setData] = useState<Json | null>(null);
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [queryItems, setQueryItems] = useState<WorldEvent[] | null>(null);
  const [queryBusy, setQueryBusy] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [onlyMissionRelevant, setOnlyMissionRelevant] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [notice, setNotice] = useState("");
  const [syncErrors, setSyncErrors] = useState<string[]>([]);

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
    setSyncErrors([]);
    setCoreState("MEMORY_RETRIEVAL", "Syncing live World Awareness feeds...");
    try {
      const res = await api.syncWorldAwareness?.();
      if (res) {
        setData(res);
        const added = Number((res as Record<string, unknown>).items_added ?? 0);
        const total = Array.isArray((res as Record<string, unknown>).items)
          ? ((res as Record<string, unknown>).items as unknown[]).length
          : 0;
        const errs = Array.isArray((res as Record<string, unknown>).errors)
          ? ((res as Record<string, unknown>).errors as unknown[]).map(String)
          : [];
        setSyncErrors(errs);
        setNotice(
          added > 0
            ? `Synced cleanly — added ${added} new verified briefing(s) (${total} live stories total).`
            : `Feeds checked — all ${total} verified stories are already up to date.`,
        );
      } else {
        setNotice("Live online news feeds synchronized cleanly.");
      }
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
      setActiveQuery("");
      setQueryItems(null);
      return;
    }
    setQueryBusy(true);
    setNotice("");
    setCoreState("MEMORY_RETRIEVAL", `Searching verified world intelligence for "${q}"…`);
    try {
      const res = await api.queryWorldAwareness?.(q);
      const matched = Array.isArray(res?.items)
        ? (res.items as WorldEvent[])
        : Array.isArray(res?.events)
          ? (res.events as WorldEvent[])
          : [];
      setActiveQuery(q);
      setQueryItems(matched);
      setNotice(
        matched.length > 0
          ? `Ranked ${matched.length} verified briefing(s) matching "${q}".`
          : `No verified stories matched "${q}" yet — click Sync Latest News to pull fresh feeds.`,
      );
      setCoreState("SUCCESS", `World Awareness search complete (${matched.length} results).`);
    } catch {
      setNotice("Unable to query World Awareness right now.");
      setCoreState("ERROR", "World Awareness query failed.");
    } finally {
      setQueryBusy(false);
    }
  };

  const allItems: WorldEvent[] = Array.isArray(data?.items)
    ? (data.items as WorldEvent[])
    : Array.isArray(data?.events)
      ? (data.events as WorldEvent[])
      : [];

  const missionRelevantIds = new Set(
    (Array.isArray(data?.mission_relevant) ? (data.mission_relevant as WorldEvent[]) : [])
      .map((item) => String(item.id ?? ""))
      .filter(Boolean),
  );

  const sourceList = queryItems !== null ? queryItems : allItems;
  const rawTopics = Array.from(
    new Set(allItems.map((e) => String(e.topic || e.category || "general").trim().toLowerCase()).filter(Boolean)),
  );
  const categories = ["all", ...rawTopics];

  const filteredEvents = sourceList.filter((ev) => {
    const evTopic = String(ev.topic || ev.category || "general").trim().toLowerCase();
    if (categoryFilter !== "all" && evTopic !== categoryFilter) return false;
    if (onlyMissionRelevant && ev.id && !missionRelevantIds.has(String(ev.id))) return false;
    if (query.trim() && queryItems === null) {
      const hay = `${ev.title ?? ""} ${ev.summary ?? ""} ${ev.source ?? ""} ${evTopic}`.toLowerCase();
      return hay.includes(query.trim().toLowerCase());
    }
    return true;
  });

  const lastSynced = String(data?.last_sync ?? data?.last_synced_at ?? data?.updated_at ?? "");
  const trends = Array.isArray(data?.emerging_trends)
    ? (data.emerging_trends as Array<{ topic?: string; event_count?: number }>)
    : [];

  return (
    <div className="omnis-page-container" data-testid="world-awareness-page">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">WORLD AWARENESS LAYER · VERIFIED LIVE INTELLIGENCE FEED</p>
          <h1>World Awareness</h1>
          <span className="muted mono" style={{ fontSize: 11 }}>
            {allItems.length} verified briefing(s)
            {missionRelevantIds.size > 0 ? ` · ${missionRelevantIds.size} project/mission relevant` : ""}
            {lastSynced ? ` · Last synced: ${formatTimestamp(lastSynced)}` : " · Strictly separated from offline model weights"}
          </span>
        </div>
        <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSync()}>
          {syncing ? "Syncing Feeds…" : "↻ Sync Latest News"}
        </button>
      </header>

      {/* Live Search, Topic Filters & Trend Strip */}
      <section className="glass-panel glass-panel-gold" style={{ padding: 16, marginBottom: 16, display: "grid", gap: 10 }}>
        <form onSubmit={(e) => void handleQuery(e)} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input
            className="glass-input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="Filter or query live AI, cybersecurity, science, open-source & programming news…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              if (!e.target.value.trim()) {
                setActiveQuery("");
                setQueryItems(null);
              }
            }}
          />
          <button type="submit" className="btn-gold" disabled={queryBusy}>
            {queryBusy ? "Searching…" : "Query Feed"}
          </button>
          {(query || activeQuery) && (
            <button
              type="button"
              className="btn-glass"
              onClick={() => {
                setQuery("");
                setActiveQuery("");
                setQueryItems(null);
                setNotice("");
              }}
            >
              Clear
            </button>
          )}
        </form>

        <div className="omnis-chip-row" style={{ alignItems: "center" }}>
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
              {cat === "all" ? `All (${sourceList.length})` : formatTopicLabel(cat)}
            </button>
          ))}
          {missionRelevantIds.size > 0 && (
            <button
              type="button"
              className={`omnis-ctx-chip ${onlyMissionRelevant ? "active" : ""}`}
              style={{
                borderColor: onlyMissionRelevant ? "var(--cyan)" : undefined,
                color: onlyMissionRelevant ? "var(--cyan)" : undefined,
              }}
              onClick={() => setOnlyMissionRelevant((v) => !v)}
            >
              ✦ Project Relevant ({missionRelevantIds.size})
            </button>
          )}
        </div>

        {trends.length > 0 && (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", fontSize: 11 }}>
            <span className="eyebrow" style={{ margin: 0, fontSize: 9.5 }}>TRENDING TOPICS:</span>
            {trends.slice(0, 6).map((t) => (
              <span key={String(t.topic)} className="badge badge-cyan mono" style={{ fontSize: 10 }}>
                {formatTopicLabel(String(t.topic ?? ""))} ({Number(t.event_count ?? 0)})
              </span>
            ))}
          </div>
        )}

        {notice && (
          <p style={{ margin: 0, fontSize: 12, color: "var(--gold-bright)" }}>{notice}</p>
        )}
        {syncErrors.length > 0 && (
          <p className="muted" style={{ margin: 0, fontSize: 11 }}>
            Feed notes: {syncErrors.slice(0, 2).join(" · ")}
          </p>
        )}
      </section>

      {/* Live News & Intelligence Cards */}
      {filteredEvents.length === 0 ? (
        <section className="glass-panel" style={{ padding: 40, textAlign: "center" }}>
          <p className="eyebrow">LIVE WORLD FEED</p>
          <h3 style={{ margin: "0 0 6px" }}>No matching briefings in view</h3>
          <p className="muted" style={{ margin: "0 0 16px" }}>
            {allItems.length > 0
              ? "Try clearing your search or switching topic filters above."
              : "Click Sync Latest News above to fetch verified online articles & briefings cleanly."}
          </p>
          <button type="button" className="btn-gold" disabled={syncing} onClick={() => void handleSync()}>
            {syncing ? "Syncing…" : "↻ Sync Live News Now"}
          </button>
        </section>
      ) : (
        <div className="omnis-grid-2" style={{ gap: 14 }} data-testid="world-awareness-cards">
          {filteredEvents.slice(0, 40).map((ev, idx) => {
            const link = ev.url || ev.link || "";
            const topicLabel = formatTopicLabel(String(ev.topic || ev.category || "Live News"));
            const isRelevant = Boolean(ev.id && missionRelevantIds.has(String(ev.id)));
            const dateLabel = formatTimestamp(String(ev.timestamp || ev.published_at || ""));
            return (
              <motion.article
                key={ev.id ?? `${ev.title}-${idx}`}
                className={`glass-panel ${isRelevant ? "glass-panel-gold" : ""}`}
                variants={glassCardVariants}
                initial="initial"
                animate="animate"
                style={{ padding: 18, display: "grid", gap: 8, alignContent: "start" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                    <span className="badge badge-cyan">{topicLabel}</span>
                    {ev.recommendation && (
                      <span className="badge badge-gold">{ev.recommendation}</span>
                    )}
                    {isRelevant && (
                      <span className="badge badge-emerald">✦ Project Signal</span>
                    )}
                  </div>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {ev.source || "Online Feed"}
                  </span>
                </div>

                <h3 style={{ margin: 0, fontSize: 14.5, lineHeight: 1.38 }}>{ev.title || "Untitled Briefing"}</h3>

                {ev.summary && (
                  <p className="muted" style={{ margin: 0, fontSize: 12.2, lineHeight: 1.55 }}>
                    {ev.summary.slice(0, 260)}{ev.summary.length > 260 ? "…" : ""}
                  </p>
                )}

                {(ev.personal_relevance || ev.opportunity_assessment) && (
                  <p style={{ margin: 0, fontSize: 11.5, color: "var(--gold-bright)", lineHeight: 1.45 }}>
                    {ev.personal_relevance || ev.opportunity_assessment}
                  </p>
                )}

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 4 }}>
                  <span className="muted mono" style={{ fontSize: 10.5 }}>
                    {dateLabel}
                    {typeof ev.confidence === "number" ? ` · ${Math.round(ev.confidence * 100)}% verified` : ""}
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
