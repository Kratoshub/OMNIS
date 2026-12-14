import { useEffect, useState } from "react";
import { api, getApiBaseUrl } from "../api/client";
import { useCoreStore } from "../state/core-store";

interface AnalyticSnapshot {
  last_updated: string;
  date_range: { start: string; end: string };
  install: {
    installed_at: string;
    installed_date: string;
    days_active: number;
    min_days_for_pdf: number;
    pdf_export_unlocked: boolean;
    days_remaining_for_pdf: number;
  };
  kpis: {
    projects_count: number;
    memories_count: number;
    workflows_total: number;
    workflows_completed: number;
    workflows_running: number;
    workflows_failed: number;
    google_connected: boolean;
    google_items_synced: number;
    routing_mode: string;
    ponytail_tokens_saved: number;
    pii_redacted_count: number;
    stabilization_events: number;
  };
  domain_breakdown: Array<{ label: string; value: number; accent: string }>;
  timeline: Array<{ date: string; label: string; events: number }>;
  projects_summary: Array<{ id: string; name: string; languages: string[]; frameworks: string[] }>;
}

export function AnalyticIntelligenceView() {
  const telemetry = useCoreStore((s) => s.telemetry);
  const setCoreState = useCoreStore((s) => s.setCoreState);

  const [data, setData] = useState<AnalyticSnapshot | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const load = async (sDate?: string, eDate?: string) => {
    setBusy(true);
    try {
      const res = (await api.analyticOverview?.(sDate || undefined, eDate || undefined)) as unknown as AnalyticSnapshot | undefined;
      if (res) {
        setData(res);
        if (!sDate && res.date_range?.start) setStartDate(res.date_range.start);
        if (!eDate && res.date_range?.end) setEndDate(res.date_range.end);
      }
    } catch {
      setNotice("Could not load OMNIS Analytic Intelligence.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleExportPdf = async () => {
    if (!data || exportBusy) return;
    if (!data.install.pdf_export_unlocked) {
      setNotice(
        `Branded PDF Export unlocks after ${data.install.min_days_for_pdf} days of OMNIS usage (${data.install.days_remaining_for_pdf} day(s) remaining · Installed ${data.install.installed_date}).`,
      );
      return;
    }
    setExportBusy(true);
    setNotice("");
    setCoreState("WORKFLOW_EXECUTION", "Rendering OMNIS Branded Analytic Intelligence PDF...");
    try {
      const base = getApiBaseUrl().replace(/\/+$/, "");
      const userId = localStorage.getItem("omnis.user_id") ?? "desktop-user";
      const resp = await fetch(`${base}/system/analytics/export-pdf`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: userId,
          owner_name: telemetry.ownerName || "OMNIS Owner",
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        }),
      });
      if (!resp.ok) {
        const errObj = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
        throw new Error(String(errObj.detail ?? `Export failed (${resp.status})`));
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `OMNIS_Analytic_Intelligence_${startDate || "report"}_to_${endDate || "now"}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      setNotice("Downloaded OMNIS Branded Analytic Intelligence PDF.");
      setCoreState("SUCCESS", "Branded PDF report exported.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "PDF export failed.");
      setCoreState("ERROR", "PDF export blocked.");
    } finally {
      setExportBusy(false);
    }
  };

  const formattedUpdated = data?.last_updated
    ? new Date(data.last_updated).toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })
    : "Syncing…";

  const bars = data?.domain_breakdown ?? [];
  const maxBar = Math.max(...bars.map((b) => b.value), 1);
  const timeline = data?.timeline ?? [];
  const maxEv = Math.max(...timeline.map((t) => t.events), 1);

  return (
    <div style={{ display: "grid", gap: 16 }} data-testid="omnis-analytic-intelligence">
      {/* Header & Controls: Date Range, Live Timestamp, Refresh & 7-Day-Gated Export PDF */}
      <section className="glass-panel glass-panel-gold" style={{ padding: 20, display: "grid", gap: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div>
            <p className="eyebrow">OMNIS ANALYTIC INTELLIGENCE · LIVE E2E ENVIRONMENT TELEMETRY</p>
            <h2 style={{ margin: "0 0 4px", fontSize: 19 }}>Work Progress, Knowledge Growth &amp; Runtime Analytics</h2>
            <span className="muted mono" style={{ fontSize: 11 }}>
              Tracking since install: <strong>{data?.install.installed_date ?? "—"}</strong> ({data?.install.days_active ?? 0}d active) · Last updated: <strong>{formattedUpdated}</strong>
            </span>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <button type="button" className="btn-glass" disabled={busy} onClick={() => void load(startDate, endDate)}>
              {busy ? "Syncing…" : "↻ Refresh"}
            </button>
            <button
              type="button"
              className="btn-gold"
              data-testid="export-analytics-pdf-btn"
              disabled={exportBusy || !data}
              onClick={() => void handleExportPdf()}
              title={
                data?.install.pdf_export_unlocked
                  ? "Download OMNIS-branded PDF report with charts & progress"
                  : `Minimum 7 days of OMNIS usage required (${data?.install.days_remaining_for_pdf ?? 7} day(s) remaining)`
              }
            >
              {exportBusy
                ? "Rendering PDF…"
                : data?.install.pdf_export_unlocked
                  ? "↓ Export PDF"
                  : `🔒 Export PDF (${data?.install.days_remaining_for_pdf ?? 7}d left)`}
            </button>
          </div>
        </div>

        {/* Custom User Date Range Picker + 7-Day Eligibility Notice */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", paddingTop: 6, borderTop: "1px solid var(--border)" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <span className="muted" style={{ fontSize: 12 }}>Report Range:</span>
            <input
              type="date"
              className="glass-input mono"
              aria-label="Analytics start date"
              style={{ width: 150, padding: "5px 8px", fontSize: 11.5 }}
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <span className="muted" style={{ fontSize: 12 }}>to</span>
            <input
              type="date"
              className="glass-input mono"
              aria-label="Analytics end date"
              style={{ width: 150, padding: "5px 8px", fontSize: 11.5 }}
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
            <button type="button" className="btn-glass" style={{ padding: "5px 10px", fontSize: 11 }} onClick={() => void load(startDate, endDate)}>
              Apply Range
            </button>
          </div>
          {data && !data.install.pdf_export_unlocked && (
            <span className="badge badge-gold">
              PDF Export unlocks after 7 days of usage (Day {Math.min(7, data.install.days_active + 1)} of 7)
            </span>
          )}
        </div>

        {notice && <p style={{ margin: 0, fontSize: 12, color: "var(--gold-bright)" }}>{notice}</p>}
      </section>

      {/* Live KPI Cards */}
      {data && (
        <>
          <div className="omnis-grid-4">
            <div className="glass-panel" style={{ padding: 16 }}>
              <p className="eyebrow">WORKSPACES</p>
              <strong style={{ fontSize: 24, color: "var(--gold-bright)" }}>{data.kpis.projects_count}</strong>
              <span className="muted" style={{ display: "block", fontSize: 11.5 }}>Active &amp; indexed repos</span>
            </div>
            <div className="glass-panel" style={{ padding: 16 }}>
              <p className="eyebrow">SECOND BRAIN</p>
              <strong style={{ fontSize: 24, color: "var(--cyan)" }}>{data.kpis.memories_count}</strong>
              <span className="muted" style={{ display: "block", fontSize: 11.5 }}>Verified memory nodes</span>
            </div>
            <div className="glass-panel" style={{ padding: 16 }}>
              <p className="eyebrow">WORKFLOWS</p>
              <strong style={{ fontSize: 24, color: "var(--emerald)" }}>
                {data.kpis.workflows_completed}/{data.kpis.workflows_total}
              </strong>
              <span className="muted" style={{ display: "block", fontSize: 11.5 }}>
                {data.kpis.workflows_running} running · {data.kpis.workflows_failed} failed
              </span>
            </div>
            <div className="glass-panel" style={{ padding: 16 }}>
              <p className="eyebrow">PONYTAIL SAVINGS</p>
              <strong style={{ fontSize: 24, color: "var(--gold-bright)" }}>{data.kpis.ponytail_tokens_saved}</strong>
              <span className="muted" style={{ display: "block", fontSize: 11.5 }}>
                Tokens saved · {data.kpis.pii_redacted_count} PII scrubbed
              </span>
            </div>
          </div>

          {/* Interactive Obsidian-Glass Charts: Domain Distribution + 7-Day Activity Trend */}
          <div className="omnis-grid-2">
            <section className="glass-panel" style={{ padding: 18 }}>
              <p className="eyebrow">ECOSYSTEM INTELLIGENCE DISTRIBUTION</p>
              <div style={{ display: "grid", gap: 10, marginTop: 10 }}>
                {bars.map((b) => {
                  const pct = Math.max(4, Math.round((b.value / maxBar) * 100));
                  const barColor =
                    b.accent === "gold" ? "var(--gold-bright)" : b.accent === "emerald" ? "var(--emerald)" : "var(--cyan)";
                  return (
                    <div key={b.label} style={{ display: "grid", gap: 4 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                        <span>{b.label}</span>
                        <strong className="mono" style={{ color: barColor }}>{b.value}</strong>
                      </div>
                      <div style={{ height: 8, borderRadius: 999, background: "rgba(255,255,255,0.06)", overflow: "hidden" }}>
                        <div style={{ width: `${pct}%`, height: "100%", borderRadius: 999, background: barColor, transition: "width 0.4s ease" }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            <section className="glass-panel" style={{ padding: 18 }}>
              <p className="eyebrow">7-DAY ACTIVITY TREND GRAPH</p>
              <svg viewBox="0 0 360 140" style={{ width: "100%", height: 155, marginTop: 6 }} role="img" aria-label="7-day activity trend graph">
                <defs>
                  <linearGradient id="omnisTrendGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#38e8ff" stopOpacity="0.35" />
                    <stop offset="100%" stopColor="#38e8ff" stopOpacity="0.0" />
                  </linearGradient>
                </defs>
                {(() => {
                  const pts = timeline.map((t, idx) => {
                    const x = 24 + (idx / Math.max(1, timeline.length - 1)) * 312;
                    const y = 110 - (t.events / maxEv) * 82;
                    return { ...t, x, y };
                  });
                  const poly = pts.map((p) => `${p.x},${p.y}`).join(" ");
                  const area = pts.length > 0 ? `${pts[0].x},110 ${poly} ${pts[pts.length - 1].x},110` : "";
                  return (
                    <>
                      {area && <polygon points={area} fill="url(#omnisTrendGrad)" />}
                      {pts.length >= 2 && (
                        <polyline points={poly} fill="none" stroke="#38e8ff" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
                      )}
                      {pts.map((p) => (
                        <g key={p.date}>
                          <circle cx={p.x} cy={p.y} r="4" fill="#ecd289" stroke="#050505" strokeWidth="1.5" />
                          <text x={p.x} y={130} textAnchor="middle" fill="#8b97a8" fontSize="9">{p.label}</text>
                          <text x={p.x} y={p.y - 8} textAnchor="middle" fill="#ecd289" fontSize="9">{p.events}</text>
                        </g>
                      ))}
                    </>
                  );
                })()}
              </svg>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
