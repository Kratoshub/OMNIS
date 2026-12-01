import { Link } from "react-router-dom";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";
import { useAppStore } from "../state/app-store";
import { useEffect, useState } from "react";
import { api, type Json } from "../api/client";

export function IntelligencePage() {
  const { projects, memories, terminalRuns, eventCursor } = useAppStore();
  const [metrics, setMetrics] = useState<Json | null>(null);
  const [metricsLoading, setMetricsLoading] = useState(true);
  const [metricsError, setMetricsError] = useState("");
  useEffect(() => {
    setMetricsLoading(true);
    setMetricsError("");
    void api.intelligenceMetrics()
      .then(setMetrics)
      .catch((error: unknown) => setMetricsError(error instanceof Error ? error.message : "Trust telemetry could not be loaded."))
      .finally(() => setMetricsLoading(false));
  }, [terminalRuns.length, memories.length, projects.length, eventCursor]);
  const evidence = metrics?.evidence as Json | undefined;
  const reflection = metrics?.reflection as Json | undefined;
  const verification = metrics?.verification as Json | undefined;
  const routing = metrics?.routing as Json | undefined;
  const repair = metrics?.repair as Json | undefined;
  const trust = metrics?.trust as Json | undefined;
  const models = metrics?.models as Json | undefined;
  const hasTelemetry = Boolean(
    Number(trust?.verified_responses ?? 0) +
    Number(trust?.unverified_responses ?? 0) +
    Number(evidence?.evidence_count ?? 0) +
    Number(verification?.runs ?? 0) +
    Number(routing?.decisions ?? 0)
  );
  const percent = (value: unknown) => value === null || value === undefined || !Number.isFinite(Number(value)) || Number(value) <= 0
    ? "Building" : `${Math.round(Number(value) * 100)}%`;
  const number = (value: unknown) => value === null || value === undefined || !Number.isFinite(Number(value)) || Number(value) <= 0
    ? "Awaiting" : String(value);
  return <div className="page">
    <PageHeader eyebrow="INTELLIGENCE CENTER" title="How OMNIS understands" action={<span className="live-chip"><i /> Local intelligence</span>} />
    <p className="page-intro">Evidence, context, models, and verification behind every conclusion.</p>
    <div className="stats-grid">
      <StatCard label="Trust score" value={percent(trust?.trust_score)} detail={`${number(trust?.verified_responses)} verified responses`} tone="green" />
      <StatCard label="Repository confidence" value={percent(trust?.repository_confidence)} detail={`${percent(trust?.repository_grounding_rate)} grounding rate`} tone="blue" />
      <StatCard label="Mission confidence" value={percent(trust?.mission_confidence)} detail={`${percent(trust?.mission_grounding_rate)} grounding rate`} tone="amber" />
      <StatCard label="Memory confidence" value={percent(trust?.memory_confidence)} detail={`${number(trust?.average_evidence_count)} average evidence items`} />
    </div>
    <div className="stats-grid">
      <StatCard label="Repository understanding" value={projects.length || "Explore"} detail={projects.length ? "indexed workspaces" : "Register a workspace to ground repository answers"} />
      <StatCard label="Evidence coverage" value={percent(evidence?.coverage)} detail={`${number(evidence?.evidence_count)} evidence items`} tone="blue" />
      <StatCard label="Reflection quality" value={percent(reflection?.quality)} detail={`${number(reflection?.evaluated_responses)} evaluated responses`} tone="green" />
      <StatCard label="Verification success" value={percent(verification?.success_rate)} detail={`${number(verification?.runs)} recorded runs`} tone="amber" />
    </div>
    <section className="panel trust-panel"><div className="panel-heading"><div><p className="eyebrow">TRUST TELEMETRY</p><h2>Evidence-backed performance</h2></div><span className="live-chip"><i /> Backend recorded</span></div>
      <div className="trust-grid">
        <div className="signal"><span>Verified responses</span><strong>{number(trust?.verified_responses)}</strong></div>
        <div className="signal"><span>Unverified responses</span><strong>{number(trust?.unverified_responses)}</strong></div>
        <div className="signal"><span>Average evidence count</span><strong>{number(trust?.average_evidence_count)}</strong></div>
        <div className="signal"><span>Repair success rate</span><strong>{percent(trust?.repair_success_rate)}</strong></div>
        <div className="signal"><span>Reflection confidence</span><strong>{percent(trust?.reflection_confidence)}</strong></div>
        <div className="signal"><span>Historical accuracy</span><strong>{trust?.historical_accuracy_sample_count ? percent(trust.historical_accuracy) : "Awaiting outcomes"}</strong></div>
      </div>
      {metricsLoading && !metrics && <p className="muted">OMNIS is retrieving backend trust telemetry…</p>}
      {!metricsLoading && metricsError && <EmptyState title="Trust telemetry is temporarily unavailable" purpose="This page shows how well OMNIS grounds, verifies, and reflects on its responses." whyItMatters="Without backend telemetry, OMNIS cannot report these measurements accurately." nextStep="Check the backend connection and revisit this page to load recorded measurements." />}
      {!metricsLoading && !metricsError && !hasTelemetry && <EmptyState title="OMNIS is still collecting evidence and reasoning history" purpose="This page shows how well OMNIS grounds, verifies, and reflects on its responses." whyItMatters="These measures help distinguish evidence-backed intelligence from unsupported output; missing measurements are not treated as zero-confidence claims." nextStep="Ask OMNIS evidence-based questions and complete workflows so verified outcomes can contribute to telemetry." />}
    </section>
    <div className="intelligence-grid">
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">INTELLIGENCE SOURCES</p><h3>Grounding available now</h3></div></div>
        <div className="agent-row"><span className="agent-pulse active" /><div><strong>Model routing decisions</strong><small>Persisted model selections</small></div><b>{number(routing?.decisions)}</b></div>
        <div className="agent-row"><span className="agent-pulse active" /><div><strong>Fallback usage</strong><small>Routes that required fallback models</small></div><b>{percent(routing?.fallback_rate)}</b></div>
        <div className="agent-row"><span className="agent-pulse active" /><div><strong>Repair success</strong><small>Recorded repair outcomes</small></div><b>{percent(repair?.success_rate)}</b></div>
        <div className="agent-row"><span className="agent-pulse active" /><div><strong>Average model latency</strong><small>Observed inference latency</small></div><b>{models?.average_latency_ms == null || Number(models.average_latency_ms) <= 0 ? "Awaiting runs" : `${models.average_latency_ms} ms`}</b></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><p className="eyebrow">TRANSPARENCY</p><h3>Reasoning signals</h3></div></div>
        <div className="signal"><span>Evidence count</span><strong>{number(evidence?.evidence_count)}</strong></div>
        <div className="signal"><span>Average confidence</span><strong>{percent(evidence?.average_confidence)}</strong></div>
        <div className="signal"><span>Reflection quality</span><strong>{percent(reflection?.quality)}</strong></div>
        <Link className="text-link" to="/monitor">View execution evidence →</Link>
      </section>
    </div>
  </div>;
}
