import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useMemo, useState } from "react";
import { PageHeader, EmptyState } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { api, type Json } from "../api/client";
import { cardVariants, motionEase, motionTransition } from "../motion";

const sections: Array<[string, string]> = [
  ["technology", "Technology"], ["ai", "AI"],
  ["research", "Research"], ["open_source", "Open Source"], ["cybersecurity", "Security"],
];
const stagger = { hidden: { opacity: 0, y: 12, scale: 0.97 }, visible: (index: number) => ({ opacity: 1, y: 0, scale: 1, transition: { ...motionTransition, delay: index * 0.08, ease: motionEase } }) };

export function WorldAwarenessPage() {
  const [data, setData] = useState<Json | null>(null);
  const [question, setQuestion] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [searching, setSearching] = useState(false);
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
    {!available && !loading && <section className="panel world-offline"><EmptyState title="World awareness is waiting for source reports" purpose="This page connects cited external reports to OMNIS's knowledge and missions." whyItMatters="A citation establishes where a report came from, not independent confirmation that every claim is true." nextStep="Connect to the internet and choose Sync World. Cached items remain labeled as source-reported." /><small>Last successful sync: {String(data?.last_sync ?? "A first sync is still needed")}</small></section>}
    <div className="world-query"><input value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => event.key === "Enter" && void query()} placeholder="Ask about AI, security, coding models..." disabled={loading || syncing} /><button onClick={() => void query()} disabled={searching || loading || syncing}>{searching ? <><LoadingSpinner /> Searching...</> : "Search cached source reports"}</button></div>
    {loading ? <WorldLoadingState /> : <motion.div className="world-grid" variants={{ visible: { transition: { staggerChildren: 0.08 } } }} initial="hidden" animate="visible">{sections.map(([key, title], index) => <motion.section layout className="panel intelligence-card" custom={index} variants={stagger} key={key} transition={motionTransition}><div className="panel-heading"><h3>{title}</h3><span>{topics?.[key]?.length ? topics[key].length : "Awaiting sources"}</span></div>{topics?.[key]?.length ? <AnimatePresence>{topics[key].slice(0, 5).map((item, itemIndex) => <WorldItem item={item} index={itemIndex} key={String(item.id)} />)}</AnimatePresence> : <WorldEmpty title={`${title} intelligence is not cached yet`} why="Cited reports in this topic help OMNIS identify changes that may affect its knowledge and work." next="Sync World when online; reports will retain their source-reported label unless independently corroborated." />}</motion.section>)}</motion.div>}
    <ScorePanel scores={scores} />
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">DISCOVERY</p><h3>Trending topics</h3></div></div>{items.length ? items.slice(0, 8).map((item) => <WorldItem item={item} key={String(item.id)} />) : <WorldEmpty title="Trends need cited observations" why="Topic movement is meaningful only when grounded in recent sources." next="Sync sources to let OMNIS compare emerging developments." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">READING LIST</p><h3>Recommended reading</h3></div></div>{items.filter((item) => Number(item.confidence ?? 0) >= 0.35).length ? items.filter((item) => Number(item.confidence ?? 0) >= 0.35).slice(0, 8).map((item) => <WorldItem item={item} key={String(item.id)} />) : <WorldEmpty title="Reading recommendations will follow source review" why="Recommendations point you to cited reports that may be relevant to your work." next="Sync sources to surface items with a conservative confidence estimate." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">MISSION RELEVANCE</p><h3>What affects missions</h3></div></div>{missionRelevant.length ? missionRelevant.map((item, index) => <ImpactFlow item={item} index={index} key={String(item.id)} />) : <WorldEmpty title="Mission impact is not established yet" why="This view connects source reports to active mission goals, so relevance is based on your recorded priorities." next="Create or update a mission and sync source reports." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">PROJECT RELEVANCE</p><h3>What affects projects</h3></div></div>{(data?.project_impact as Json[] | undefined)?.length ? (data?.project_impact as Json[]).map((item, index) => <ImpactFlow item={item} index={index} key={String(item.id)} />) : <WorldEmpty title="Project impact is still being evaluated" why="Project relevance can guide technology choices and repository research." next="Register projects with useful context, then sync source reports." />}</section></div>
    <section className="panel world-relevance"><div className="panel-heading"><div><p className="eyebrow">REPOSITORY IMPACT</p><h3>Repositories requiring attention</h3></div></div>{repositoryImpact.length ? repositoryImpact.map((item) => <StrategicItem item={item} field="risk_assessment" key={String(item.id)} />) : <WorldEmpty title="Repository impact awaits repository context" why="Repository-level recommendations require an explicit connection between a report and a registered codebase." next="Register and analyze a repository to enable evidence-based impact mapping." />}</section>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">DISCOVERIES</p><h3>High-impact intelligence</h3></div></div>{insights.length ? insights.slice(0, 8).map((item) => <IntelligenceItem item={item} key={String(item.id)} />) : <WorldEmpty title="Strategic insights are forming" why="Insights explain why a cited report may matter, rather than repeating headlines." next="Sync source reports and connect OMNIS projects or missions for relevant analysis." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">RECOMMENDATIONS</p><h3>Recommended actions</h3></div></div>{recommendations.length ? recommendations.slice(0, 8).map((item) => <RecommendationItem item={item} key={String(item.id)} />) : <WorldEmpty title="Actions follow established relevance" why="Recommendations use the report and your recorded project or mission context; they do not prove the report itself." next="Add mission or project context and sync world sources." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">OPPORTUNITIES</p><h3>Emerging opportunities</h3></div></div>{(data?.emerging_opportunities as Json[] | undefined)?.length ? (data?.emerging_opportunities as Json[]).slice(0, 8).map((item) => <StrategicItem item={item} field="opportunity_assessment" key={String(item.id)} />) : <WorldEmpty title="Opportunity signals are not established" why="Opportunity assessments need evidence that a development could improve your capabilities or goals." next="Sync source reports and keep project or mission context current." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">PERSONAL RELEVANCE</p><h3>Why this matters to you</h3></div></div>{personal.length ? personal.slice(0, 8).map((item) => <StrategicItem item={item} field="personal_relevance" key={String(item.id)} />) : <WorldEmpty title="Personal relevance needs your priorities" why="OMNIS relates source reports to explicit missions, goals, and projects rather than guessing what matters to you." next="Create a mission or register a project to personalize the analysis." />}</section></div>
    <div className="world-grid world-secondary"><section className="panel"><div className="panel-heading"><div><p className="eyebrow">WATCHLISTS</p><h3>Technology watchlist</h3></div></div>{(data?.technology_watchlist as Json[] | undefined)?.length ? (data?.technology_watchlist as Json[]).slice(0, 6).map((item) => <StrategicItem item={item} field="risk_assessment" key={String(item.id)} />) : <WorldEmpty title="Technology watchlist is being assembled" why="A watchlist helps track source-reported changes that may affect OMNIS's technology decisions." next="Sync sources to add reports for review." />}</section><section className="panel"><div className="panel-heading"><div><p className="eyebrow">RESEARCH</p><h3>Research watchlist</h3></div></div>{(data?.research_watchlist as Json[] | undefined)?.length ? (data?.research_watchlist as Json[]).slice(0, 6).map((item) => <StrategicItem item={item} field="risk_assessment" key={String(item.id)} />) : <WorldEmpty title="Research reports are not cached yet" why="Tracking cited research can surface methods and discoveries relevant to OMNIS." next="Sync sources; review the cited material before treating claims as confirmed." />}</section></div>
    <section className="panel world-relevance"><div className="panel-heading"><div><p className="eyebrow">MISSION AWARENESS</p><h3>Mission-relevant reports</h3></div></div>{missionRelevant.length ? missionRelevant.map((item) => <WorldItem item={item} key={String(item.id)} />) : <WorldEmpty title="No mission connection has been established yet" why="Mission awareness prioritizes source reports according to your recorded goals and commitments." next="Establish an active mission, then sync source reports for impact analysis." />}</section>
  </div>;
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

function WorldItem({ item, index = 0 }: { item: Json; index?: number }) {
  const verification = item.verification as Json | undefined;
  return <motion.article layout className="world-item" initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={{ ...motionTransition, delay: Math.min(index * 0.05, 0.15) }}><div><small className="world-answer-label">What happened</small><a href={String(item.link)} target="_blank" rel="noreferrer"><span className="source-icon">◈</span>{String(item.title)}</a><p>{String(item.summary)}</p><small>{String(item.source)} · {String(item.timestamp)} · confidence {formatWorldPercent(item.confidence)} · <b className="verification-badge">{String(verification?.verification_result ?? "source_reported")}</b></small></div><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></motion.article>;
}

function IntelligenceItem({ item }: { item: Json }) {
  return <motion.article layout className="world-item" initial="initial" whileInView="animate" viewport={{ once: true }} variants={cardVariants} transition={motionTransition}><strong>{String(item.insight ?? item.title)}</strong><p>{String(item.insight ?? item.summary)}</p><small>Relevance {formatWorldPercent(item.relevance)} · confidence {formatWorldPercent(item.confidence)} · based on source report</small><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></motion.article>;
}

function formatWorldPercent(value: unknown) {
  if (value === null || value === undefined || value === "") return "Not assessed";
  const numeric = Number(value);
  return Number.isFinite(numeric) ? `${Math.round(numeric * 100)}%` : "Not assessed";
}

function ImpactFlow({ item, index }: { item: Json; index: number }) {
  return <motion.article layout className="impact-flow" initial={{ opacity: 0, x: -8 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ ...motionTransition, delay: index * 0.05 }}>
    <div className="impact-node"><span>EVENT</span><strong>{String(item.title)}</strong></div><i>↓</i><div className="impact-node"><span>KNOWLEDGE GRAPH</span><strong>Connected evidence</strong></div><i>↓</i>    <div className="impact-node"><span>MISSION / PROJECT</span><strong>{String(item.personal_relevance || "Impact under analysis")}</strong></div><i>↓</i><div className="impact-node recommendation-node"><span>RECOMMENDATION</span><strong>{String(item.recommendation || "Monitor")}</strong></div><StrategicContextPanel assessment={item.strategic_context as Json | undefined} />
  </motion.article>;
}

function RecommendationItem({ item }: { item: Json }) {
  return <article className="world-item"><strong>{String(item.recommendation ?? "Monitor")}</strong><p>{String(item.recommendation_reason ?? "OMNIS will add reasoning when a source report is connected to a project or mission.")}</p><small>{String(item.title)} · confidence {formatWorldPercent(item.confidence)} · source-reported</small><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></article>;
}

function StrategicItem({ item, field }: { item: Json; field: string }) {
  return <article className="world-item"><strong>{String(item.title)}</strong><p>{String(item[field] ?? "OMNIS will add an assessment when cited evidence supports one.")}</p><small>Impact {formatWorldPercent(item.impact)} · priority {formatWorldPercent(item.priority)} · confidence {formatWorldPercent(item.confidence)} · source-reported</small><StrategicContextPanel assessment={item.strategic_context as Json | undefined} /></article>;
}
