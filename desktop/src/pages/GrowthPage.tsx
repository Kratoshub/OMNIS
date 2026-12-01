import { useEffect, useState } from "react";
import { EmptyState, PageHeader, StatCard, useAppStore } from "../components/Shell";
import { api, type GrowthReport } from "../api/client";

const countLabel = (value: number, empty = "Awaiting records") =>
  value > 0 ? new Intl.NumberFormat().format(value) : empty;

const rateLabel = (value: number | null, samples: number) =>
  value === null || samples === 0 ? "Awaiting outcomes" : `${Math.round(value * 100)}%`;

function GrowthLineChart({
  report,
}: {
  report: GrowthReport;
}) {
  const series = [
    { key: "knowledge" as const, label: "Knowledge records", color: "#5be3d3" },
    { key: "mission" as const, label: "Mission activity", color: "#7c9cff" },
    { key: "world" as const, label: "World events", color: "#f1bd72" },
  ];
  const max = Math.max(...report.evolution_graph.flatMap((day) => series.map((item) => day[item.key])));
  if (!max) {
    return <EmptyState
      title="OMNIS is beginning its growth record"
      purpose="The evolution graph traces recorded knowledge, mission activity, and verified world awareness over the last 30 days."
      whyItMatters="A visible trend needs dated records; OMNIS will not infer growth from its current totals."
      nextStep="Save knowledge, update a mission, or sync verified world information to begin the timeline."
    />;
  }
  const coords = (value: number, index: number) => ({
    x: 34 + index * (932 / Math.max(report.evolution_graph.length - 1, 1)),
    y: 198 - (value / max) * 172,
  });
  const pathFor = (key: (typeof series)[number]["key"]) =>
    report.evolution_graph.map((day, index) => {
      const { x, y } = coords(day[key], index);
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");

  return <div className="growth-chart-wrap">
    <div className="growth-legend">{series.map((item) =>
      <span key={item.key}><i style={{ backgroundColor: item.color }} />{item.label}</span>,
    )}</div>
    <svg className="growth-chart" viewBox="0 0 1000 230" role="img" aria-label="Thirty-day cumulative growth graph">
      {[0, 1, 2, 3].map((line) => <line
        key={line} x1="34" x2="966" y1={26 + line * 57} y2={26 + line * 57} className="growth-gridline"
      />)}
      {series.map((item) => <path
        key={item.key} d={pathFor(item.key)} fill="none" stroke={item.color} className="growth-line"
      />)}
      <text x="34" y="221">{report.period_start.slice(5)}</text>
      <text x="910" y="221">{report.period_end.slice(5)}</text>
    </svg>
  </div>;
}

function ConfidenceChart({ report }: { report: GrowthReport }) {
  const { points } = report.confidence_trends;
  if (!points.length) {
    return <p className="growth-muted">Confidence history will appear after OMNIS records reasoning, repair, or insight confidence.</p>;
  }
  const start = Date.parse(`${report.period_start}T00:00:00Z`);
  const days = Math.max(report.evolution_graph.length - 1, 1);
  const path = points.map((point, index) => {
    const elapsed = (Date.parse(`${point.date}T00:00:00Z`) - start) / 86_400_000;
    const x = 28 + Math.min(Math.max(elapsed / days, 0), 1) * 544;
    const y = 124 - point.average * 100;
    return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  return <div className="growth-confidence-chart">
    <svg viewBox="0 0 600 150" role="img" aria-label="Confidence trend from recorded samples">
      {[0, 1, 2].map((line) => <line
        key={line} x1="28" x2="572" y1={24 + line * 50} y2={24 + line * 50} className="growth-gridline"
      />)}
      <path d={path} fill="none" stroke="#7c9cff" className="growth-line" />
      {points.map((point) => {
        const elapsed = (Date.parse(`${point.date}T00:00:00Z`) - start) / 86_400_000;
        const x = 28 + Math.min(Math.max(elapsed / days, 0), 1) * 544;
        const y = 124 - point.average * 100;
        return <circle key={point.date} cx={x} cy={y} r="3.5" fill="#a8bfff">
          <title>{`${point.date}: ${Math.round(point.average * 100)}% (${point.samples} samples)`}</title>
        </circle>;
      })}
    </svg>
    <div className="growth-chart-labels"><span>{report.period_start}</span><span>{report.period_end}</span></div>
  </div>;
}

function ProgressMetric({
  label, value, detail, rate,
}: {
  label: string;
  value: string;
  detail: string;
  rate: number | null;
}) {
  return <div className="growth-progress-row">
    <div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>
    <span className={`growth-progress-track ${rate === null ? "unassessed" : ""}`}>
      <i style={{ width: rate === null ? "0%" : `${Math.max(0, Math.min(rate * 100, 100))}%` }} />
    </span>
  </div>;
}

export function GrowthPage() {
  const projectsCount = useAppStore((s) => s.projects?.length ?? 0);
  const memoriesCount = useAppStore((s) => s.memories?.length ?? 0);
  const eventCursor = useAppStore((s) => s.eventCursor);
  const [report, setReport] = useState<GrowthReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    void api.growth()
      .then((result) => { if (active) setReport(result); })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Growth telemetry could not be loaded.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [projectsCount, memoriesCount, eventCursor]);

  if (loading && !report) {
    return <div className="page growth-page" tabIndex={0}><PageHeader eyebrow="GROWTH ENGINE" title="How OMNIS is growing" />
      <section className="panel growth-loading" role="status">Reading recorded learning and evolution history…</section>
    </div>;
  }
  if (error || !report) {
    return <div className="page growth-page" tabIndex={0}><PageHeader eyebrow="GROWTH ENGINE" title="How OMNIS is growing" />
      <EmptyState
        title="Growth telemetry is temporarily unavailable"
        purpose="The Growth Engine summarizes persisted knowledge, mission, repository, awareness, and verification records."
        whyItMatters="Without backend records, OMNIS cannot report its progress accurately."
        nextStep="Check the local backend connection and return to reload the recorded growth history."
      />
    </div>;
  }

  const velocity = report.learning_velocity;
  const velocityValue = velocity.change === null
    ? "Awaiting history"
    : velocity.recent === 0 ? "No recent growth" : `${countLabel(velocity.recent)} / 7 days`;
  const velocityDetail = velocity.change === null
    ? "Not enough dated knowledge records to compare weeks"
    : `${velocity.change > 0 ? "+" : ""}${velocity.change} vs. the previous 7 days`;
  const progress = report.mission_growth.progress;
  const repository = report.repository_understanding;
  const repositoryFacts = repository.files + repository.symbols + repository.dependencies;
  const dateLabel = (timestamp: string) => {
    const parsed = new Date(timestamp);
    return Number.isNaN(parsed.getTime()) ? timestamp : parsed.toLocaleString();
  };

  return <div className="page growth-page" tabIndex={0}>
    <PageHeader eyebrow="GROWTH ENGINE" title="How OMNIS is growing" action={<span className="live-chip"><i /> Recorded over 30 days</span>} />
    <p className="page-intro">A grounded view of learning, mission progress, repository understanding, awareness, and trust—built only from OMNIS records.</p>
    <div className="stats-grid growth-kpis">
      <StatCard label="Knowledge count" value={countLabel(report.knowledge_count.total)} detail="Memories, insights, and graph entities" tone="blue" />
      <StatCard label="Learning velocity" value={velocityValue} detail={velocityDetail} tone="green" />
      <StatCard label="Mission progress" value={progress === null ? "Awaiting goals" : `${Math.round(progress)}%`} detail={`${countLabel(report.mission_growth.completed_goals, "No completed goals")} of ${countLabel(report.mission_growth.goals, "No goals yet")} goals complete`} tone="amber" />
      <StatCard label="Repository understanding" value={countLabel(repositoryFacts, "Not indexed")} detail={`${countLabel(repository.projects, "No projects")} workspaces · ${countLabel(repository.files, "No files")} files`} />
      <StatCard label="World awareness" value={countLabel(report.world_awareness.events, "Awaiting events")} detail={`${countLabel(report.world_awareness.verified_events, "No verified events")} verified · ${countLabel(report.world_awareness.insights, "No insights")} insights`} tone="blue" />
    </div>

    <section className="panel growth-panel">
      <div className="panel-heading"><div><p className="eyebrow">EVOLUTION GRAPH</p><h2>Recorded growth across 30 days</h2></div><small>{report.period_start} — {report.period_end}</small></div>
      <p className="growth-muted">Cumulative records within this window. Repository inventory is shown as a current snapshot because historical scans are not stored.</p>
      <GrowthLineChart report={report} />
    </section>

    <div className="growth-grid">
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">AWARENESS PROGRESS</p><h2>Evidence and verification</h2></div></div>
        <ProgressMetric
          label="World source verification"
          value={rateLabel(report.world_awareness.verified_rate, report.world_awareness.events)}
          detail={`${countLabel(report.world_awareness.verified_events, "No verified events")} verified out of ${countLabel(report.world_awareness.events, "no recorded events")}`}
          rate={report.world_awareness.verified_rate}
        />
        <ProgressMetric
          label="Response verification"
          value={rateLabel(report.verification_success.rate, report.verification_success.attempts)}
          detail={`${countLabel(report.verification_success.passed, "No passed responses")} passed from ${countLabel(report.verification_success.attempts, "no recorded responses")}`}
          rate={report.verification_success.rate}
        />
        <ProgressMetric
          label="Repair success"
          value={rateLabel(report.repair_success.rate, report.repair_success.attempts)}
          detail={`${countLabel(report.repair_success.successful, "No successful repairs")} successful from ${countLabel(report.repair_success.attempts, "no recorded repairs")}`}
          rate={report.repair_success.rate}
        />
      </section>
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">CONFIDENCE TRENDS</p><h2>Confidence from recorded samples</h2></div></div>
        <div className="growth-confidence-summary">
          <strong>{report.confidence_trends.average === null ? "Awaiting samples" : `${Math.round(report.confidence_trends.average * 100)}%`}</strong>
          <span>{report.confidence_trends.trend.replaceAll("_", " ")} · {countLabel(report.confidence_trends.sample_count, "no samples")}</span>
        </div>
        <ConfidenceChart report={report} />
      </section>
    </div>

    <div className="growth-grid growth-lower">
      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">MISSION GROWTH</p><h2>Purpose becoming progress</h2></div></div>
        <div className="growth-mission-summary">
          <strong>{countLabel(report.mission_growth.active_missions, "No active mission")}</strong><span>active missions</span>
          <strong>{countLabel(report.mission_growth.goals, "No goals yet")}</strong><span>tracked goals</span>
          <strong>{countLabel(report.mission_growth.activity_events, "No activity yet")}</strong><span>mission updates</span>
        </div>
        <p className="growth-muted">Progress is calculated from completed goals; missions without goals remain unassessed.</p>
      </section>
      <section className="panel growth-timeline-panel">
        <div className="panel-heading"><div><p className="eyebrow">LEARNING TIMELINE</p><h2>Recent recorded growth</h2></div></div>
        {report.learning_timeline.length ? <ol
          className="growth-timeline"
          aria-label="Learning timeline entries"
          tabIndex={0}
        >
          {report.learning_timeline.map((item, index) => <li key={`${item.kind}-${item.timestamp}-${index}`}>
            <span className={`growth-timeline-mark ${item.kind}`} />
            <div><small>{item.kind.replaceAll("_", " ")} · {dateLabel(item.timestamp)}</small><strong>{item.title || "Recorded update"}</strong>
              {item.summary && <p>{item.summary}</p>}</div>
          </li>)}
        </ol> : <EmptyState
          title="The learning timeline is ready for its first record"
          purpose="This timeline makes OMNIS learning and mission awareness visible as they happen."
          whyItMatters="A dated record lets you see what changed and when."
          nextStep="Store a memory, record an insight, or update a mission to begin."
        />}
      </section>
    </div>
  </div>;
}
