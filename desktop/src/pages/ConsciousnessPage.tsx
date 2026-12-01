import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";
import { useAppStore } from "../state/app-store";
import { api, type Json } from "../api/client";
import { AnimatePresence, motion } from "framer-motion";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { motionTransition } from "../motion";

export function ConsciousnessPage() {
  const memories = useAppStore((state) => state.memories);
  const messages = useAppStore((state) => state.messages);
  const projects = useAppStore((state) => state.projects);
  const eventCursor = useAppStore((state) => state.eventCursor);
  const [summary, setSummary] = useState<Json | null>(null);
  const [insights, setInsights] = useState<Json[]>([]);
  const [patterns, setPatterns] = useState<Json[]>([]);
  const [learnings, setLearnings] = useState<Json[]>([]);
  const [reasoning, setReasoning] = useState<Json[]>([]);
  const [awareness, setAwareness] = useState<Json | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  useEffect(() => {
    setLoading(true);
    setLoadError("");
    void Promise.all([
      api.consciousnessSummary(), api.consciousnessInsights(),
      api.consciousnessPatterns(), api.consciousnessLearnings(),
      api.consciousnessReasoning(), api.consciousnessAwareness(),
    ]).then(([nextSummary, nextInsights, nextPatterns, nextLearnings, nextReasoning, nextAwareness]) => {
      setSummary(nextSummary); setInsights(nextInsights); setPatterns(nextPatterns);
      setLearnings(nextLearnings); setReasoning(nextReasoning); setAwareness(nextAwareness);
    }).catch((error: unknown) => {
      setLoadError(error instanceof Error ? error.message : "Consciousness records could not be loaded.");
    }).finally(() => setLoading(false));
  }, [memories.length, projects.length, eventCursor]);
  return <motion.div className="page" initial="hidden" animate="show" variants={{ hidden: {}, show: { transition: { staggerChildren: 0.06 } } }}>
    <PageHeader eyebrow="CONSCIOUSNESS" title="What OMNIS knows" action={<Link className="primary-button" to="/chat">Ask OMNIS <span>→</span></Link>} />
    <p className="page-intro">Conversations, learned knowledge, and long-term memory in one living context.</p>
    {loadError && <div className="notice">Consciousness data is unavailable: {loadError}. Check the backend connection and reload this page.</div>}
    <div className="stats-grid">
      <StatCard label="Conversations" value={messages.length || "Begin"} detail={messages.length ? "in this session" : "Start a conversation to build context"} />
      <StatCard label="Insights" value={Number(summary?.insight_count ?? insights.length) || "Observing"} detail="derived observations" tone="blue" />
      <StatCard label="Patterns" value={Number(summary?.pattern_count ?? patterns.length) || "Learning"} detail="repeated signals" tone="green" />
      <StatCard label="Reasoning records" value={Number(summary?.reasoning_count ?? reasoning.length) || "Building"} detail="grounded conclusions" tone="amber" />
    </div>
    <div className="consciousness-grid">
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">WHAT OMNIS UNDERSTANDS</p><h2>Derived insights</h2></div><Link to="/memory">Open memory →</Link></div>
        {insights.slice(0, 6).map((insight) => <div className="knowledge-row" key={String(insight.id)}><span className="knowledge-mark">◈</span><div><strong>{String(insight.title)}</strong><small>{String(insight.content)} · confidence {Number(insight.confidence ?? 0) > 0 ? `${Math.round(Number(insight.confidence) * 100)}%` : "Building from evidence"}</small></div></div>)}
        {loading && insights.length === 0 && <p className="muted">OMNIS is retrieving its insight records…</p>}
        {!loading && !loadError && insights.length === 0 && <EmptyState title="OMNIS has not observed enough information to derive insights yet" purpose="This space shows conclusions OMNIS can derive from remembered context and real project outcomes." whyItMatters="Insights help connect separate observations into useful, evidence-backed understanding." nextStep="Add a memory, register a project, or continue a conversation so OMNIS has evidence to learn from." action={<Link className="text-link" to="/memory">Add useful context →</Link>} />}
      </section>
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">WHAT OMNIS LEARNED</p><h3>Weekly learning</h3></div></div>
        {learnings.map((learning) => <div className="learning-card" key={String(learning.id)}><strong>{String(learning.period_type ?? "learning")} · {String(learning.summary)}</strong><small>{Number(learning.evidence_count ?? 0) > 0 ? `${String(learning.evidence_count)} persisted evidence items` : "Evidence is still accumulating"} · {String(learning.period_start).slice(0, 10)} to {String(learning.period_end).slice(0, 10)}</small></div>)}
        {loading && learnings.length === 0 && <p className="muted">OMNIS is retrieving its learning history…</p>}
        {!loading && !loadError && learnings.length === 0 && <EmptyState title="Learning history is taking shape" purpose="This view summarizes knowledge OMNIS has accumulated over time." whyItMatters="Recurring outcomes and memories reveal what is working and what needs attention." nextStep="Use OMNIS on a project or save meaningful context; learning summaries form from persisted evidence." action={<Link className="text-link" to="/chat">Continue a focused conversation →</Link>} />}
      </section>
    </div>
    <div className="consciousness-grid consciousness-lower">
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">REPEATED SIGNALS</p><h3>Patterns OMNIS is learning</h3></div></div>
        {patterns.slice(0, 6).map((pattern) => <div className="knowledge-row" key={String(pattern.id)}><span className="knowledge-mark">↻</span><div><strong>{String(pattern.description)}</strong><small>{String(pattern.pattern_type)} · {Number(pattern.occurrences ?? 0) > 0 ? `${String(pattern.occurrences)} occurrences` : "Signals are still accumulating"}</small></div></div>)}
        {loading && patterns.length === 0 && <p className="muted">OMNIS is checking for repeated signals…</p>}
        {!loading && !loadError && patterns.length === 0 && <EmptyState title="Patterns need repeated signals" purpose="This panel identifies recurring successes, failures, and project behaviors." whyItMatters="A pattern becomes useful only when it is supported by repeated observations." nextStep="Keep recording project and execution outcomes; OMNIS will surface patterns when evidence accumulates." />}
      </section>
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">GROUNDED REASONING</p><h3>How conclusions were formed</h3></div></div>
        {reasoning.slice(0, 5).map((record) => <div className="knowledge-row" key={String(record.id)}><span className="knowledge-mark">◇</span><div><strong>{String(record.summary)}</strong><small>{Number(record.evidence_count ?? 0) ? `${String(record.evidence_count)} evidence items` : "Evidence is still being gathered"} · confidence {Number(record.confidence ?? 0) > 0 ? `${Math.round(Number(record.confidence) * 100)}%` : "Building"}</small></div></div>)}
        {loading && reasoning.length === 0 && <p className="muted">OMNIS is retrieving its reasoning history…</p>}
        {!loading && !loadError && reasoning.length === 0 && <EmptyState title="Reasoning history is being established" purpose="This panel explains how OMNIS reaches conclusions from evidence." whyItMatters="A traceable reasoning history helps you assess confidence and understand decisions." nextStep="Ask OMNIS a project or mission question that uses available evidence." action={<Link className="text-link" to="/chat">Ask a grounded question →</Link>} />}
      </section>
    </div>
    <div className="consciousness-grid consciousness-lower">
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">KNOWLEDGE GRAPH</p><h3>Relationships OMNIS understands</h3></div></div>
        {awareness && ((awareness.knowledge_graph as Json | undefined)?.nodes as Json[] | undefined ?? []).length > 0
          ? <motion.div className="awareness-graph" initial="hidden" animate="show" variants={{ hidden: {}, show: { transition: { staggerChildren: 0.04 } } }}><AnimatePresence initial={false}>{((awareness.knowledge_graph as Json | undefined)?.nodes as Json[] | undefined ?? []).slice(0, 12).map((node) => <motion.div layout className={`awareness-node ${String(node.type)}`} key={String(node.id)} initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={motionTransition}><strong>{String(node.label)}</strong><small>{String(node.type)} · {String(node.detail)}</small></motion.div>)}</AnimatePresence></motion.div>
          : loading
            ? <p className="muted">OMNIS is connecting to its awareness records…</p>
            : awareness
            ? <EmptyState title="Knowledge connections are forming" purpose="The graph reveals how memories, projects, missions, and insights relate." whyItMatters="Relationships make scattered information useful as connected knowledge." nextStep="Add project and mission context; the graph will grow as OMNIS observes supported relationships." action={<Link className="text-link" to="/projects">Connect a project →</Link>} />
            : <p className="muted">Knowledge graph data is unavailable. Check the backend connection and reload this page.</p>}
      </section>
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">MISSION AWARENESS</p><h3>What should matter next</h3></div></div>
        {((awareness?.mission_timeline as Json[] | undefined) ?? []).slice(0, 5).map((event) => <article className="mission-update-card" key={String(event.id)}><div className="knowledge-row"><span className="knowledge-mark">◎</span><div><strong>{String(event.mission_title)} · {String(event.event_type)}</strong><small>{String(event.created_at).slice(0, 16)}</small></div></div><StrategicContextPanel assessment={event.strategic_context as Json | undefined} /></article>)}
        {loading && ((awareness?.mission_timeline as Json[] | undefined) ?? []).length === 0 && <p className="muted">OMNIS is retrieving mission activity…</p>}
        {!loading && !loadError && ((awareness?.mission_timeline as Json[] | undefined) ?? []).length === 0 && <EmptyState title="Mission awareness is ready for its first signal" purpose="This timeline shows meaningful changes in active mission work." whyItMatters="Mission events help OMNIS understand progress, decisions, and emerging blockers." nextStep="Create a mission or update a goal to establish a timeline." action={<Link className="text-link" to="/">Open Mission Center →</Link>} />}
      </section>
    </div>
  </motion.div>;
}
