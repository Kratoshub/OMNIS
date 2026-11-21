import type { Json } from "../api/client";

type StrategicAssessment = {
  why_this_matters?: string;
  technology_relevance?: {
    level?: string;
    assessment?: string;
    matches?: Array<Record<string, unknown>>;
  };
  potential_impact?: { level?: string; score?: number | null; basis?: string };
  mission_impact?: { assessment?: string; items?: Array<Record<string, unknown>> };
  project_impact?: { assessment?: string; items?: Array<Record<string, unknown>> };
  repository_impact?: { assessment?: string; items?: Array<Record<string, unknown>> };
  risk?: { level?: string; assessment?: string };
  opportunity?: { level?: string; assessment?: string };
  recommendation?: { action?: string; reason?: string };
  priority?: { level?: string; score?: number | null; basis?: string };
  confidence?: { value?: number | null; basis?: string };
  evidence?: Array<Record<string, unknown>>;
};

function text(value: unknown, fallback = "Not established from available evidence") {
  return typeof value === "string" && value.trim() ? value : fallback;
}

function recordNames(items: Array<Record<string, unknown>> | undefined, field: string) {
  if (!items?.length) return "No direct link established";
  return items.map((item) => String(item[field] ?? item.path ?? item.id ?? "Related record")).join(", ");
}

function percentage(value: number | null | undefined) {
  return value == null || !Number.isFinite(value) ? "Not assessed" : `${Math.round(value * 100)}%`;
}

export function StrategicContextPanel({ assessment }: { assessment: Json | undefined }) {
  if (!assessment) {
    return <section className="strategic-context" aria-label="Strategic context">
      <h4>Strategic context</h4>
      <p>The API response did not include a strategic assessment for this record. If this appears across records after an update, restart the OMNIS backend and reload. Impact, risk, and priority are not inferred without an assessment.</p>
    </section>;
  }
  const context = assessment as StrategicAssessment;
  const evidence = context.evidence ?? [];
  return <section className="strategic-context" aria-label="Strategic context">
    <h4>Strategic context</h4>
    <p className="strategic-why"><strong>Why this matters</strong>{text(context.why_this_matters)}</p>
    <div className="strategic-impact-grid">
      {context.technology_relevance && <p><strong>Technology relevance · {text(context.technology_relevance.level, "Not assessed")}</strong>{text(context.technology_relevance.assessment)}{Boolean(context.technology_relevance.matches?.length) && <small>{context.technology_relevance.matches?.map((item) => `${String(item.technology)} · ${String(item.project)}`).join(", ")}</small>}</p>}
      <p><strong>Mission impact</strong>{text(context.mission_impact?.assessment)}<small>{recordNames(context.mission_impact?.items, "title")}</small></p>
      <p><strong>Project impact</strong>{text(context.project_impact?.assessment)}<small>{recordNames(context.project_impact?.items, "name")}</small></p>
      <p><strong>Repository impact</strong>{text(context.repository_impact?.assessment)}<small>{recordNames(context.repository_impact?.items, "path")}</small></p>
    </div>
    <div className="strategic-judgments">
      <p><strong>Risk · {text(context.risk?.level, "Not assessed")}</strong>{text(context.risk?.assessment)}</p>
      <p><strong>Opportunity · {text(context.opportunity?.level, "Not assessed")}</strong>{text(context.opportunity?.assessment)}</p>
      <p><strong>Recommendation · {text(context.recommendation?.action, "Not assessed")}</strong>{text(context.recommendation?.reason)}</p>
    </div>
    <div className="strategic-scores">
      <span>Priority <b>{text(context.priority?.level, "Unrated")}{context.priority?.score != null ? ` · ${percentage(context.priority.score)}` : ""}</b><small>{text(context.priority?.basis)}</small></span>
      {context.potential_impact && <span>Potential impact <b>{text(context.potential_impact.level, "Not assessed")}{context.potential_impact.score != null ? ` · ${percentage(context.potential_impact.score)}` : ""}</b><small>{text(context.potential_impact.basis)}</small></span>}
      <span>Confidence <b>{percentage(context.confidence?.value)}</b><small>{text(context.confidence?.basis)}</small></span>
    </div>
    {evidence.length > 0 && <div className="strategic-evidence"><strong>Evidence</strong>{evidence.slice(0, 4).map((item, index) => {
      const url = typeof item.url === "string" ? item.url : undefined;
      const label = text(item.source, "OMNIS record");
      return <small key={`${label}-${index}`}>{url ? <a href={url} target="_blank" rel="noreferrer">{label}</a> : label}{item.name ? ` · ${String(item.name)}` : ""}{item.path ? ` · ${String(item.path)}` : ""}{item.timestamp ? ` · ${String(item.timestamp)}` : ""}</small>;
    })}</div>}
  </section>;
}
