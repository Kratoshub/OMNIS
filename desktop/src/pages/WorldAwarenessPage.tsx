import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, EmptyState } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { api, type Json } from "../api/client";
import { cardVariants, motionEase, motionTransition } from "../motion";

const sections: Array<[string, string]> = [
  ["technology", "Technology"], ["ai", "AI"],
  ["research", "Research"], ["open_source", "Open Source"], ["cybersecurity", "Security"],
];
const stagger = {
  hidden: { opacity: 0, y: 12, scale: 0.97 },
  visible: (index: number) => ({
    opacity: 1,
    y: 0,
    scale: 1,
    transition: { ...motionTransition, delay: index * 0.08, ease: motionEase },
  }),
};

type ReaderLens = "brief" | "impact" | "provenance";

export function WorldAwarenessPage() {
  const [data, setData] = useState<Json | null>(null);
  const [question, setQuestion] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [searching, setSearching] = useState(false);

  // Next-Gen Animated Intelligence Tab Deck state
  const [openTabs, setOpenTabs] = useState<Json[]>([]);
  const [activeTabId, setActiveTabId] = useState<string | null>(null);
  const [activeLens, setActiveLens] = useState<ReaderLens>("brief");

  const load = async () => {
    setLoading(true);
    try { setData(await api.worldAwareness()); }
    catch (error) { setMessage(error instanceof Error ? error.message : "World awareness unavailable"); }
    finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, []);

  const sync = async () => {
    setSyncing(true);
    setMessage("Checking configured feeds. New items will be labeled as source-reported, not independently verified.");
    try {
      const result = await api.syncWorldAwareness();
      setData(result);
      setMessage(result.errors && Array.isArray(result.errors) && result.errors.length
        ? `Sync completed with ${result.errors.length} source warning(s).`
        : Number(result.items_added ?? 0) > 0
          ? `${String(result.items_added)} source-reported item(s) added; none are marked independently verified.`
          : "Sources were checked; no new source reports were added. Existing intelligence remains available.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "World awareness unavailable"); }
    finally { setSyncing(false); }
  };

  const query = async () => {
    if (!question.trim()) return;
    setSearching(true);
    setMessage("Searching cached source reports...");
    try { setData(await api.queryWorldAwareness(question.trim())); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Query unavailable"); }
    finally { setSearching(false); }
  };

  const openInNextGenTab = useCallback((item: Json) => {
    const id = String(item.id ?? item.link ?? item.title ?? Date.now());
    const normalized: Json = { ...item, id };
    setOpenTabs((prev) => {
      if (prev.some((tab) => String(tab.id) === id)) return prev;
      return [...prev.slice(-5), normalized];
    });
    setActiveTabId(id);
    setActiveLens("brief");
  }, []);

  const closeTab = useCallback((id: string) => {
    setOpenTabs((prev) => {
      const idx = prev.findIndex((t) => String(t.id) === id);
      const next = prev.filter((t) => String(t.id) !== id);
      setActiveTabId((curr) => {
        if (curr !== id) return curr;
        if (next.length === 0) return null;
        const fallback = next[Math.max(0, idx - 1)] ?? next[0];
        return String(fallback.id);
      });
      return next;
    });
  }, []);

  const closeAllTabs = useCallback(() => {
    setActiveTabId(null);
  }, []);

  useEffect(() => {
    if (!activeTabId) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setActiveTabId(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTabId]);

  const topics = data?.topics as Record<string, Json[]> | undefined;
  const items = (data?.items as Json[] | undefined) ?? [];
  const missionRelevant = (data?.mission_relevant as Json[] | undefined) ?? [];
  const insights = (data?.insights as Json[] | undefined) ?? [];
  const recommendations = (data?.recommendations as Json[] | undefined) ?? [];
  const personal = (data?.personal_relevance as Json[] | undefined) ?? [];
  const projectImpact = (data?.project_impact as Json[] | undefined) ?? [];
  const repositoryImpact = projectImpact.filter(
    (item) => Array.isArray(item.affected_repositories) && item.affected_repositories.length > 0,
  );
  const available = data?.status === "AVAILABLE" || data?.status === "SYNCED";

  const activeTabItem = useMemo(
    () => openTabs.find((tab) => String(tab.id) === activeTabId) ?? null,
    [openTabs, activeTabId],
  );

  // Match active item with any enriched insight record for mission/project impact
  const matchedInsight = useMemo(() => {
    if (!activeTabItem) return null;
    const targetId = String(activeTabItem.id ?? "");
    const targetLink = String(activeTabItem.link ?? "");
    return insights.find(
      (ins) => String(ins.event_id ?? ins.id ?? "") === targetId || (targetLink && String(ins.link ?? "") === targetLink),
    ) ?? null;
  }, [activeTabItem, insights]);

  const cycleReport = useCallback((delta: number) => {
    const pool = items.length ? items : openTabs;
    if (!pool.length || !activeTabItem) return;
    const currentIndex = pool.findIndex((entry) => String(entry.id) === String(activeTabItem.id));
    const nextIndex = currentIndex >= 0
      ? (currentIndex + delta + pool.length) % pool.length
      : 0;
    const nextItem = pool[nextIndex];
    if (nextItem) openInNextGenTab(nextItem);
  }, [activeTabItem, items, openInNextGenTab, openTabs]);

  const scores = useMemo(() => [
    ["World Awareness", items.length ? Math.min(100, 40 + items.length * 3) : null],
    ["Mission Awareness", missionRelevant.length ? Math.min(100, 45 + missionRelevant.length * 8) : null],
    ["Knowledge Coverage", insights.length ? Math.min(100, 35 + insights.length * 5) : null],
    ["Trust Score", insights.length ? Math.round(insights.reduce((sum, item) => sum + Number(item.confidence ?? 0), 0) / insights.length * 100) : null],
    ["Independent Verification", items.length ? Math.round(items.filter((item) => item.verification_status === "verified").length / items.length * 100) : null],
  ] as Array<[string, number | null]>, [insights, items, missionRelevant]);

  return <div className="page">
    <div className="intelligence-field" aria-hidden="true" />
    <PageHeader eyebrow="STRATEGIC AWARENESS" title="Understand what changed—and what it means" action={<button className="primary-button" onClick={() => void sync()} disabled={syncing || loading}>{syncing ? <><LoadingSpinner /> Syncing feeds...</> : <>Sync world <span>↗</span></>}</button>} />
    {message && <div className="notice">{message}</div>}

    {/* Docked Tab Strip when tabs are minimized */}
    {openTabs.length > 0 && !activeTabItem && (
      <motion.div
        className="world-docked-tabbar"
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        aria-label="Minimized intelligence tabs"
      >
        <span className="eyebrow">OPEN INTELLIGENCE TABS ({openTabs.length})</span>
        <div className="world-docked-pills">
          {openTabs.map((tab) => (
            <button
              key={String(tab.id)}
              type="button"
              className="world-docked-pill"
              onClick={() => setActiveTabId(String(tab.id))}
            >
              <span>◈ {String(tab.title).slice(0, 42)}</span>
            </button>
          ))}
        </div>
      </motion.div>
    )}

    {/* NEXT-GEN ANIMATED INTELLIGENCE TAB THEATER */}
    <AnimatePresence>
      {activeTabItem && (
        <NextGenWorldTabTheater
          item={activeTabItem}
          matchedInsight={matchedInsight}
          openTabs={openTabs}
          activeLens={activeLens}
          onSelectTab={(id) => setActiveTabId(id)}
          onCloseTab={closeTab}
          onMinimize={closeAllTabs}
          onChangeLens={setActiveLens}
          onCycle={cycleReport}
        />
      )}
    </AnimatePresence>

    {!available && !loading && <section className="panel world-offline"><EmptyState title="World awareness is waiting for source reports" purpose="This page connects cited external reports to OMNIS's knowledge and missions." whyItMatters="A citation establishes where a report came from, not independent confirmation that every claim is true." nextStep="Connect to the internet and choose Sync World. Cached items remain labeled as source-reported." /><small>Last successful sync: {String(data?.last_sync ?? "A first sync is still needed")}</small></section>}
    <div className="world-query"><input value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => event.key === "Enter" && void query()} placeholder="Ask about AI, security, coding models..." disabled={loading || syncing} /><button onClick={() => void query()} disabled={searching || loading || syncing}>{searching ? <><LoadingSpinner /> Searching...</> : "Search cached source reports"}</button></div>
    {loading ? <WorldLoadingState /> : <motion.div className="world-grid" variants={{ visible: { transition: { staggerChildren: 0.08 } } }} initial="hidden" animate="visible">{sections.map(([key, title], index) => <motion.section layout className="panel intelligence-card" custom={index} variants={stagger} key={key} transition={motionTransition}><div className="panel-heading"><h3>{title}</h3><span>{topics?.[key]?.length ? topics[key].length : "Awaiting sources"}</span></div>{topics?.[key]?.length ? <AnimatePresence>{topics[key].slice(0, 5).map((item, itemIndex) => <WorldItem item={item} index={itemIndex} onOpen={openInNextGenTab} key={String(item.id)} />)}</AnimatePresence> : <WorldEmpty title={`${title} intelligence is not cached yet`} why="Cited reports in this topic help OMNIS identify changes that may affect its knowledge and work." next="Sync World when online; reports will retain their source-reported label unless independently corroborated." />}</motion.section>)}</motion.div>}
    <ScorePanel scores={scores} />
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">DISCOVERY</p><h3>Trending topics</h3></div></div>{items.length ? items.slice(0, 8).map((item) => <WorldItem item={item} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Trends need cited observations" why="Topic movement is meaningful only when grounded in recent sources." next="Sync sources to let OMNIS compare emerging developments." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">READING LIST</p><h3>Recommended reading</h3></div></div>{items.filter((item) => Number(item.confidence ?? 0) >= 0.35).length ? items.filter((item) => Number(item.confidence ?? 0) >= 0.35).slice(0, 8).map((item) => <WorldItem item={item} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Reading recommendations will follow source review" why="Recommendations point you to cited reports that may be relevant to your work." next="Sync sources to surface items with a conservative confidence estimate." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">MISSION RELEVANCE</p><h3>What affects missions</h3></div></div>{missionRelevant.length ? missionRelevant.map((item, index) => <ImpactFlow item={item} index={index} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Mission impact is not established yet" why="This view connects source reports to active mission goals, so relevance is based on your recorded priorities." next="Create or update a mission and sync source reports." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">PROJECT RELEVANCE</p><h3>What affects projects</h3></div></div>{(data?.project_impact as Json[] | undefined)?.length ? (data?.project_impact as Json[]).map((item, index) => <ImpactFlow item={item} index={index} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Project impact is still being evaluated" why="Project relevance can guide technology choices and repository research." next="Register projects with useful context, then sync source reports." />}</section></div>
    <section className="panel world-relevance"><div className="panel-heading"><div><p className="eyebrow">REPOSITORY IMPACT</p><h3>Repositories requiring attention</h3></div></div>{repositoryImpact.length ? repositoryImpact.map((item) => <StrategicItem item={item} field="risk_assessment" onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Repository impact awaits repository context" why="Repository-level recommendations require an explicit connection between a report and a registered codebase." next="Register and analyze a repository to enable evidence-based impact mapping." />}</section>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">DISCOVERIES</p><h3>High-impact intelligence</h3></div></div>{insights.length ? insights.slice(0, 8).map((item) => <IntelligenceItem item={item} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Strategic insights are forming" why="Insights explain why a cited report may matter, rather than repeating headlines." next="Sync source reports and connect OMNIS projects or missions for relevant analysis." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">RECOMMENDATIONS</p><h3>Recommended actions</h3></div></div>{recommendations.length ? recommendations.slice(0, 8).map((item) => <RecommendationItem item={item} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Actions follow established relevance" why="Recommendations use the report and your recorded project or mission context; they do not prove the report itself." next="Add mission or project context and sync world sources." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">OPPORTUNITIES</p><h3>Emerging opportunities</h3></div></div>{(data?.emerging_opportunities as Json[] | undefined)?.length ? (data?.emerging_opportunities as Json[]).slice(0, 8).map((item) => <StrategicItem item={item} field="opportunity_assessment" onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Opportunity signals are not established" why="Opportunity assessments need evidence that a development could improve your capabilities or goals." next="Sync source reports and keep project or mission context current." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">PERSONAL RELEVANCE</p><h3>Why this matters to you</h3></div></div>{personal.length ? personal.slice(0, 8).map((item) => <StrategicItem item={item} field="personal_relevance" onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Personal relevance needs your priorities" why="OMNIS relates source reports to explicit missions, goals, and projects rather than guessing what matters to you." next="Create a mission or register a project to personalize the analysis." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">WATCHLISTS</p><h3>Technology watchlist</h3></div></div>{(data?.technology_watchlist as Json[] | undefined)?.length ? (data?.technology_watchlist as Json[]).slice(0, 6).map((item) => <StrategicItem item={item} field="risk_assessment" onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Technology watchlist is being assembled" why="A watchlist helps track source-reported changes that may affect OMNIS's technology decisions." next="Sync sources to add reports for review." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">RESEARCH</p><h3>Research watchlist</h3></div></div>{(data?.research_watchlist as Json[] | undefined)?.length ? (data?.research_watchlist as Json[]).slice(0, 6).map((item) => <StrategicItem item={item} field="risk_assessment" onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="Research reports are not cached yet" why="Tracking cited research can surface methods and discoveries relevant to OMNIS." next="Sync sources; review the cited material before treating claims as confirmed." />}</section></div>
    <section className="panel world-relevance"><div className="panel-heading"><div><p className="eyebrow">MISSION AWARENESS</p><h3>Mission-relevant reports</h3></div></div>{missionRelevant.length ? missionRelevant.map((item) => <WorldItem item={item} onOpen={openInNextGenTab} key={String(item.id)} />) : <WorldEmpty title="No mission connection has been established yet" why="Mission awareness prioritizes source reports according to your recorded goals and commitments." next="Establish an active mission, then sync source reports for impact analysis." />}</section>
  </div>;
}

function NextGenWorldTabTheater({
  item,
  matchedInsight,
  openTabs,
  activeLens,
  onSelectTab,
  onCloseTab,
  onMinimize,
  onChangeLens,
  onCycle,
}: {
  item: Json;
  matchedInsight: Json | null;
  openTabs: Json[];
  activeLens: ReaderLens;
  onSelectTab: (id: string) => void;
  onCloseTab: (id: string) => void;
  onMinimize: () => void;
  onChangeLens: (lens: ReaderLens) => void;
  onCycle: (delta: number) => void;
}) {
  const verification = item.verification as Json | undefined;
  const verificationLabel = String(
    verification?.verification_result ?? item.verification_status ?? "source_reported",
  );
  const confidencePct = Math.max(0, Math.min(100, Math.round(Number(item.confidence ?? 0.5) * 100)));
  const relevancePct = Math.max(
    0,
    Math.min(100, Math.round(Number(matchedInsight?.relevance ?? item.relevance ?? 0.45) * 100)),
  );
  const topicLabel = String(item.topic ?? matchedInsight?.topic ?? "intelligence").replace(/_/g, " ").toUpperCase();
  const title = String(item.title ?? item.insight ?? "Intelligence Signal");
  const summary = String(item.summary ?? item.insight ?? "No summary text cached for this signal.");
  const source = String(item.source ?? matchedInsight?.source ?? "External Feed");
  const timestamp = String(item.timestamp ?? matchedInsight?.timestamp ?? "Recent");
  const link = String(item.link ?? matchedInsight?.link ?? "");
  const chatPrompt = encodeURIComponent(
    `Analyze how "${title}" (${source}) affects my active missions and projects.`,
  );

  return (
    <motion.div
      className="world-reader-backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.2 }}
      onClick={onMinimize}
    >
      <motion.section
        className="world-nextgen-tab-shell"
        role="dialog"
        aria-modal="true"
        aria-label="Next-Gen Intelligence Reader"
        initial={{ opacity: 0, y: 24, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 18, scale: 0.97 }}
        transition={{ type: "spring", stiffness: 360, damping: 30 }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Browser-Grade Animated Tab Strip */}
        <div className="world-tab-strip-header">
          <div className="world-tab-strip" role="tablist" aria-label="Open intelligence tabs">
            {openTabs.map((tab) => {
              const tabId = String(tab.id);
              const isSelected = tabId === String(item.id);
              return (
                <div
                  key={tabId}
                  className={`world-browser-tab ${isSelected ? "active" : ""}`}
                >
                  {isSelected && (
                    <motion.span
                      layoutId="world-active-tab-glow"
                      className="world-tab-active-bg"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    />
                  )}
                  <button
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    className="world-browser-tab-select"
                    onClick={() => onSelectTab(tabId)}
                  >
                    <span className="source-icon">◈</span>
                    <span className="world-browser-tab-title">{String(tab.title ?? "Signal")}</span>
                  </button>
                  <button
                    type="button"
                    className="world-browser-tab-close"
                    aria-label={`Close tab ${String(tab.title ?? "Signal")}`}
                    onClick={() => onCloseTab(tabId)}
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
          <div className="world-tab-window-controls">
            <button type="button" className="secondary-button" onClick={() => onCycle(-1)} aria-label="Previous signal">
              ← Prev
            </button>
            <button type="button" className="secondary-button" onClick={() => onCycle(1)} aria-label="Next signal">
              Next →
            </button>
            <button type="button" className="secondary-button" onClick={onMinimize} aria-label="Close intelligence reader">
              Minimize ✕
            </button>
          </div>
        </div>

        {/* Animated Signal Hero */}
        <AnimatePresence mode="wait">
          <motion.div
            key={String(item.id)}
            className="world-nextgen-body"
            initial={{ opacity: 0, x: 14 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -14 }}
            transition={{ duration: 0.22, ease: "easeOut" }}
          >
            <div className="world-reader-hero">
              <div className="world-reader-badges">
                <span className="tag">{topicLabel}</span>
                <span className={`tag ${verificationLabel === "verified" ? "green" : "amber"}`}>
                  {verificationLabel}
                </span>
                <small className="world-reader-meta">{source} · {timestamp}</small>
              </div>
              <h2>{title}</h2>

              <div className="world-telemetry-bars">
                <div className="world-telemetry-meter">
                  <div><span>Epistemic Confidence</span><strong>{confidencePct}%</strong></div>
                  <div className="world-meter-track">
                    <motion.span
                      initial={{ width: 0 }}
                      animate={{ width: `${confidencePct}%` }}
                      transition={{ duration: 0.45, ease: "easeOut" }}
                    />
                  </div>
                </div>
                <div className="world-telemetry-meter">
                  <div><span>Strategic Relevance</span><strong>{relevancePct}%</strong></div>
                  <div className="world-meter-track violet">
                    <motion.span
                      initial={{ width: 0 }}
                      animate={{ width: `${relevancePct}%` }}
                      transition={{ duration: 0.45, delay: 0.06, ease: "easeOut" }}
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Sub-Lens Switcher */}
            <div className="world-lens-switcher" role="tablist" aria-label="Intelligence analysis lenses">
              {([
                ["brief", "Executive Brief"],
                ["impact", "Mission & Code Impact"],
                ["provenance", "Trust & Provenance"],
              ] as Array<[ReaderLens, string]>).map(([lensKey, lensLabel]) => {
                const active = activeLens === lensKey;
                return (
                  <button
                    key={lensKey}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    className={`world-lens-btn ${active ? "active" : ""}`}
                    onClick={() => onChangeLens(lensKey)}
                  >
                    {active && (
                      <motion.span
                        layoutId="world-lens-pill"
                        className="world-lens-pill"
                        transition={{ type: "spring", stiffness: 420, damping: 32 }}
                      />
                    )}
                    <span className="world-lens-text">{lensLabel}</span>
                  </button>
                );
              })}
            </div>

            {/* Animated Lens Body */}
            <AnimatePresence mode="wait">
              {activeLens === "brief" && (
                <motion.div
                  key="lens-brief"
                  className="world-lens-panel"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                >
                  <p className="world-editorial-lead">{summary}</p>
                  {Boolean(matchedInsight?.insight) && (
                    <div className="world-synthesis-callout">
                      <span className="eyebrow">OMNIS STRATEGIC SYNTHESIS</span>
                      <p>{String(matchedInsight?.insight)}</p>
                    </div>
                  )}
                  <StrategicContextPanel
                    assessment={(item.strategic_context ?? matchedInsight?.strategic_context) as Json | undefined}
                  />
                </motion.div>
              )}

              {activeLens === "impact" && (
                <motion.div
                  key="lens-impact"
                  className="world-lens-panel"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                >
                  <div className="world-impact-cards">
                    <article className="world-impact-box">
                      <span className="eyebrow">RECOMMENDED ACTION</span>
                      <strong>{String(matchedInsight?.recommendation ?? item.recommendation ?? "Monitor & correlate with active architecture")}</strong>
                      <p>{String(matchedInsight?.recommendation_reason ?? "OMNIS maps external developments against your registered repositories and active mission milestones.")}</p>
                    </article>
                    <article className="world-impact-box">
                      <span className="eyebrow">RISK & OPPORTUNITY</span>
                      <strong>{String(matchedInsight?.risk_assessment || item.risk_assessment || "Low immediate disruption risk")}</strong>
                      <p>{String(matchedInsight?.opportunity_assessment || item.opportunity_assessment || "Evaluate potential capability upgrades during next planning cycle.")}</p>
                    </article>
                    <article className="world-impact-box">
                      <span className="eyebrow">PERSONAL & MISSION RELEVANCE</span>
                      <strong>{String(matchedInsight?.personal_relevance || item.personal_relevance || "Ready to link to active mission")}</strong>
                      <p>Confidence {confidencePct}% · Relevance {relevancePct}%</p>
                    </article>
                  </div>
                </motion.div>
              )}

              {activeLens === "provenance" && (
                <motion.div
                  key="lens-provenance"
                  className="world-lens-panel"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.18 }}
                >
                  <div className="world-provenance-grid">
                    <div>
                      <span className="eyebrow">SOURCE AUTHORITY</span>
                      <strong>{source}</strong>
                    </div>
                    <div>
                      <span className="eyebrow">VERIFICATION STATE</span>
                      <strong>{verificationLabel}</strong>
                    </div>
                    <div>
                      <span className="eyebrow">CAPTURED TIMESTAMP</span>
                      <strong>{timestamp}</strong>
                    </div>
                    <div>
                      <span className="eyebrow">CITATION URI</span>
                      <strong>{link || "Cached local intelligence record"}</strong>
                    </div>
                  </div>
                  <p className="world-epistemic-note">
                    OMNIS enforces strict epistemic hygiene: source-reported items cite their origin transparently and are never treated as confirmed ground truth without independent corroboration.
                  </p>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Footer Action Dock */}
            <div className="world-reader-footer">
              <Link className="primary-button" to={`/chat?ask=${chatPrompt}`}>
                Analyze impact in OMNIS Chat →
              </Link>
              {link && /^https?:\/\//i.test(link) && (
                <a
                  className="secondary-button"
                  href={link}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Open original source ↗
                </a>
              )}
            </div>
          </motion.div>
        </AnimatePresence>
      </motion.section>
    </motion.div>
  );
}

function LoadingSpinner() { return <span className="loading-spinner" aria-hidden="true" />; }

function WorldLoadingState() {
  return <div className="world-grid world-loading" aria-live="polite"><section className="panel"><LoadingSpinner /><strong>Loading cached source reports...</strong><small>Reports are not labeled independently verified.</small></section><section className="panel"><LoadingSpinner /><strong>Preparing topic summaries...</strong><small>Citations remain available for review.</small></section></div>;
}

function WorldEmpty({ title, why, next }: { title: string; why: string; next: string }) {
  return <EmptyState title={title} purpose="World intelligence connects cited source reports to the topics and priorities shown in this section." whyItMatters={why} nextStep={next} />;
}

function ScorePanel({ scores }: { scores: Array<[string, number | null]> }) {
  return <section className="panel intelligence-scores"><div className="panel-heading"><div><p className="eyebrow">SYSTEM AWARENESS</p><h3>OMNIS is learning</h3></div><span className="intelligence-pulse" /></div><div className="score-grid">{scores.map(([label, value], index) => <motion.div className="score-card" key={label} initial={{ opacity: 0, y: 8 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: index * 0.08, duration: 0.28 }}><span>{label}</span><strong>{value === null ? "Awaiting data" : <AnimatedNumber value={value} />}</strong><small>{value === null ? "No source reports are available" : "independent corroboration of cached reports"}</small></motion.div>)}</div></section>;
}

function AnimatedNumber({ value }: { value: number }) {
  return <motion.span initial={{ opacity: 0 }} animate={{ opacity: 1 }} key={value}>{value}</motion.span>;
}

function WorldItem({ item, index = 0, onOpen }: { item: Json; index?: number; onOpen: (item: Json) => void }) {
  const verification = item.verification as Json | undefined;
  return (
    <motion.article
      layout
      className="world-item world-item-interactive"
      initial="initial"
      animate="animate"
      exit="exit"
      whileHover={{ y: -2, transition: { duration: 0.15 } }}
      variants={cardVariants}
      transition={{ ...motionTransition, delay: Math.min(index * 0.05, 0.15) }}
      onClick={() => onOpen(item)}
    >
      <div>
        <small className="world-answer-label">What happened · Click to open reader tab</small>
        <button
          type="button"
          className="world-item-title-btn"
          onClick={(e) => {
            e.stopPropagation();
            onOpen(item);
          }}
        >
          <span className="source-icon">◈</span>
          <span>{String(item.title)}</span>
        </button>
        <p>{String(item.summary)}</p>
        <small>
          {String(item.source)} · {String(item.timestamp)} · confidence {formatWorldPercent(item.confidence)} ·{" "}
          <b className="verification-badge">{String(verification?.verification_result ?? "source_reported")}</b>
        </small>
      </div>
      <StrategicContextPanel assessment={item.strategic_context as Json | undefined} />
    </motion.article>
  );
}

function IntelligenceItem({ item, onOpen }: { item: Json; onOpen: (item: Json) => void }) {
  return (
    <motion.article
      layout
      className="world-item world-item-interactive"
      initial="initial"
      whileInView="animate"
      viewport={{ once: true }}
      whileHover={{ y: -2 }}
      variants={cardVariants}
      transition={motionTransition}
      onClick={() => onOpen(item)}
    >
      <button type="button" className="world-item-title-btn" onClick={(e) => { e.stopPropagation(); onOpen(item); }}>
        <span className="source-icon">✦</span>
        <span>{String(item.insight ?? item.title)}</span>
      </button>
      <p>{String(item.summary ?? item.insight)}</p>
      <small>Relevance {formatWorldPercent(item.relevance)} · confidence {formatWorldPercent(item.confidence)} · based on source report</small>
      <StrategicContextPanel assessment={item.strategic_context as Json | undefined} />
    </motion.article>
  );
}

function formatWorldPercent(value: unknown) {
  if (value === null || value === undefined || value === "") return "Not assessed";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${Math.round(numeric * 100)}%` : "Not assessed";
}

function ImpactFlow({ item, index, onOpen }: { item: Json; index: number; onOpen: (item: Json) => void }) {
  return <motion.article layout className="impact-flow world-item-interactive" onClick={() => onOpen(item)} initial={{ opacity: 0, x: -8 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ ...motionTransition, delay: index * 0.05 }}>
    <div className="impact-node"><span>EVENT</span><strong>{String(item.title)}</strong></div><i>↓</i><div className="impact-node"><span>KNOWLEDGE GRAPH</span><strong>Connected evidence</strong></div><i>↓</i><div className="impact-node"><span>MISSION / PROJECT</span><strong>{String(item.personal_relevance || "Impact under analysis")}</strong></div><i>↓</i><div className="impact-node recommendation-node"><span>RECOMMENDATION</span><strong>{String(item.recommendation || "Monitor")}</strong></div><StrategicContextPanel assessment={item.strategic_context as Json | undefined} />
  </motion.article>;
}

function RecommendationItem({ item, onOpen }: { item: Json; onOpen: (item: Json) => void }) {
  return <article className="world-item world-item-interactive" onClick={() => onOpen(item)}><button type="button" className="world-item-title-btn" onClick={(e) => { e.stopPropagation(); onOpen(item); }}><span className="source-icon">↗</span><span>{String(item.recommendation ?? "Monitor")}</span></button><p>{String(item.recommendation_reason ?? "OMNIS will add reasoning when a source report is connected to a project or mission.")}</p><small>{String(item.title)} · confidence {formatWorldPercent(item.confidence)} · source-reported</small><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></article>;
}

function StrategicItem({ item, field, onOpen }: { item: Json; field: string; onOpen: (item: Json) => void }) {
  return <article className="world-item world-item-interactive" onClick={() => onOpen(item)}><button type="button" className="world-item-title-btn" onClick={(e) => { e.stopPropagation(); onOpen(item); }}><span className="source-icon">◈</span><span>{String(item.title)}</span></button><p>{String(item[field] ?? "OMNIS will add an assessment when cited evidence supports one.")}</p><small>Impact {formatWorldPercent(item.impact)} · priority {formatWorldPercent(item.priority)} · confidence {formatWorldPercent(item.confidence)} · source-reported</small><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></article>;
}
