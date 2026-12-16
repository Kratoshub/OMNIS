import { type ChangeEvent, type DragEvent, type KeyboardEvent, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { spatialEase } from "../motion";
import { useCoreStore } from "../state/core-store";

interface ChartBar {
  label: string;
  value: number;
}

interface ChartDimension {
  column: string;
  unique_count: number;
  metric_column?: string | null;
  count_series: ChartBar[];
  metric_series: ChartBar[];
}

interface KpiItem {
  label: string;
  value: string;
  sub: string;
  accent?: string;
}

interface AiDataAnalysis {
  model: string;
  sql_source?: string;
  headline: string;
  detailed_analysis: string;
  key_findings: string[];
  recommendations: string[];
  follow_up_questions: string[];
}

interface DataProfile {
  filename: string;
  engine: string;
  analyzed_at?: string;
  row_count: number;
  column_count: number;
  columns: Array<{
    name: string;
    dtype: string;
    null_pct: number;
    unique_count: number;
    min?: number;
    max?: number;
    mean?: number;
    median?: number;
    sum?: number;
    min_date?: string;
    max_date?: string;
  }>;
  anomalies: Array<{ column: string; type: string; detail: string }>;
  kpis?: KpiItem[];
  chart_title?: string;
  chart_series: ChartBar[];
  chart_dimensions?: ChartDimension[];
  suggested_questions?: string[];
  answer_summary?: string;
  ai_analysis?: AiDataAnalysis | null;
  sample_rows?: Record<string, unknown>[];
  row_limit?: number;
  query_result?: { sql: string; sql_source?: string; columns: string[]; rows: Record<string, unknown>[]; row_count: number } | null;
}

const ANALYSIS_STAGES = [
  "Ingesting & Parsing Dataset",
  "Profiling Schema & Anomalies",
  "Generating & Executing Verified SQL",
  "Synthesizing Frontier AI Insights",
];

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const s = String(reader.result ?? "");
      resolve(s.includes(",") ? s.split(",")[1] : s);
    };
    reader.onerror = () => reject(new Error("Could not read dataset file."));
    reader.readAsDataURL(file);
  });
}

function formatCellValue(val: unknown): string {
  if (val === null || val === undefined || val === "") return "—";
  if (typeof val === "number") {
    if (Number.isInteger(val)) return val.toLocaleString();
    return Number(val.toFixed(2)).toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  const s = String(val);
  // Clean floating-point noise like 1095.4499999999998
  if (/^-?\d+\.\d{5,}$/.test(s)) {
    const n = Number(s);
    if (Number.isFinite(n)) return Number(n.toFixed(2)).toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return s;
}

function formatMetricBar(val: number): string {
  if (Math.abs(val) >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
  if (Number.isInteger(val)) return val.toLocaleString();
  return val.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export function DataAnalysisSkillPanel() {
  const telemetry = useCoreStore((s) => s.telemetry);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const [fileName, setFileName] = useState("");
  const [fileB64, setFileB64] = useState("");
  const [question, setQuestion] = useState("");
  const [sqlQuery, setSqlQuery] = useState("");
  const [rowLimit, setRowLimit] = useState<number>(50);
  const [profile, setProfile] = useState<DataProfile | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [stageIdx, setStageIdx] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [activeDimCol, setActiveDimCol] = useState<string>("__query__");
  const [chartMode, setChartMode] = useState<"metric" | "count">("metric");
  const [renderNonce, setRenderNonce] = useState(0);

  // Smooth stage progression animation while uploading or calculating
  useEffect(() => {
    if (!busy) return;
    setStageIdx(0);
    const id = window.setInterval(() => {
      setStageIdx((prev) => (prev < ANALYSIS_STAGES.length - 1 ? prev + 1 : prev));
    }, 260);
    return () => window.clearInterval(id);
  }, [busy]);

  const runAnalysis = async (name: string, b64: string, q = question, sql = sqlQuery, limit = rowLimit) => {
    if (!b64) return;
    setBusy(true);
    setError("");
    setNotice("");
    setCoreState("AI_THINKING", `Profiling ${name} locally with OMNIS Data Analysis...`);
    const started = performance.now();
    try {
      const res = (await api.analyzeDataset?.({
        filename: name,
        content_base64: b64,
        question: q,
        sql_query: sql,
        row_limit: limit,
      })) as unknown as DataProfile | undefined;

      // Ensure at least a brief smooth visual transition so users clearly feel the calculation phase
      const elapsed = performance.now() - started;
      if (elapsed < 420) {
        await new Promise((r) => window.setTimeout(r, 420 - elapsed));
      }
      setStageIdx(ANALYSIS_STAGES.length - 1);

      if (res) {
        setProfile(res);
        setRenderNonce((n) => n + 1);
        const hasQueryChart = Boolean((q.trim() || sql.trim()) && res.chart_title?.startsWith("Query Result:"));
        if (hasQueryChart) {
          setActiveDimCol("__query__");
        } else if (res.chart_dimensions && res.chart_dimensions.length > 0) {
          setActiveDimCol(res.chart_dimensions[0].column);
          setChartMode(res.chart_dimensions[0].metric_series.length > 0 ? "metric" : "count");
        } else {
          setActiveDimCol("__query__");
        }
      }
      setCoreState("SUCCESS", `Profiled ${name} (${res?.row_count?.toLocaleString() ?? 0} rows verified).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Data analysis failed.");
      setCoreState("ERROR", "Data analysis error.");
    } finally {
      setBusy(false);
    }
  };

  const ingestFile = async (file: File) => {
    try {
      setBusy(true);
      setError("");
      setQuestion("");
      setSqlQuery("");
      const b64 = await fileToBase64(file);
      setFileName(file.name);
      setFileB64(b64);
      await runAnalysis(file.name, b64, "", "");
    } catch (err) {
      setBusy(false);
      setError(err instanceof Error ? err.message : "Failed to read file.");
    }
  };

  const onFilePick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    await ingestFile(file);
    e.target.value = "";
  };

  const handleClearDataset = () => {
    setFileName("");
    setFileB64("");
    setQuestion("");
    setSqlQuery("");
    setProfile(null);
    setError("");
    setNotice("");
    setActiveDimCol("__query__");
    setCoreState("IDLE", "Dataset cleared from Data Analysis workspace.");
  };

  const handleExportPdf = async () => {
    if (!profile || exportBusy) return;
    setExportBusy(true);
    setError("");
    setNotice("");
    setCoreState("WORKFLOW_EXECUTION", `Exporting OMNIS Branded PDF for ${profile.filename}...`);
    try {
      const payloadProfile = {
        ...profile,
        chart_title: activeChartTitle,
        chart_series: activeSeries,
      };
      const res = await api.exportDataAnalysisPdf?.({
        filename: profile.filename,
        owner_name: telemetry.ownerName || "OMNIS Owner",
        question,
        sql_query: sqlQuery,
        row_limit: rowLimit,
        profile: payloadProfile,
      });
      const b64 = String(res?.content_base64 ?? "");
      if (!b64) {
        throw new Error("PDF export returned empty content.");
      }
      const dlName = String(res?.filename ?? `OMNIS_Data_Report_${profile.filename.replace(/\.[^.]+$/, "")}.pdf`);
      const binStr = window.atob(b64);
      const bytes = new Uint8Array(binStr.length);
      for (let i = 0; i < binStr.length; i += 1) {
        bytes[i] = binStr.charCodeAt(i);
      }
      const blob = new Blob([bytes], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = dlName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
      setNotice(`Exported 2-page Obsidian & Gold OMNIS PDF: ${dlName} (open in Edge/Chrome/PDF viewer for full dark styling)`);
      setCoreState("SUCCESS", `Exported ${dlName}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not export dataset PDF.");
      setCoreState("ERROR", "PDF export failed.");
    } finally {
      setExportBusy(false);
    }
  };

  const onDrop = async (e: DragEvent<HTMLElement>) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) await ingestFile(file);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !busy && fileB64) {
      e.preventDefault();
      void runAnalysis(fileName, fileB64, question, sqlQuery);
    }
  };

  // Resolve active chart series (either verified grouped query output OR selected interactive dimension)
  const dims = profile?.chart_dimensions ?? [];
  const selectedDim = dims.find((d) => d.column === activeDimCol) ?? null;
  const activeSeries: ChartBar[] = selectedDim
    ? (chartMode === "metric" && selectedDim.metric_series.length > 0
        ? selectedDim.metric_series
        : selectedDim.count_series)
    : (profile?.chart_series ?? []);
  const activeChartTitle = selectedDim
    ? (chartMode === "metric" && selectedDim.metric_column
        ? `Total ${selectedDim.metric_column} by ${selectedDim.column}`
        : `Records by ${selectedDim.column}`)
    : (profile?.chart_title ?? "Distribution Chart");
  const maxChart = Math.max(...activeSeries.map((c) => Math.abs(c.value)), 1);

  return (
    <section
      className="glass-panel glass-panel-gold"
      data-testid="workflow-data-analysis-skill"
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => void onDrop(e)}
      style={{
        padding: 20,
        display: "grid",
        gap: 14,
        minWidth: 0,
        maxWidth: "100%",
        overflow: "hidden",
        borderColor: dragOver ? "var(--gold-bright)" : undefined,
        boxShadow: dragOver ? "0 0 0 1px var(--gold-bright), 0 0 32px rgba(212,175,55,0.22)" : undefined,
        transition: "border-color 0.25s ease, box-shadow 0.25s ease",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ minWidth: 0 }}>
          <p className="eyebrow">STUDIO SKILL · LOCAL DATA ANALYSIS ENGINE</p>
          <h3 style={{ margin: "0 0 4px", fontSize: 16 }}>Data Analysis (CSV · Excel .xlsx · JSON · TSV · Parquet)</h3>
          <p className="muted" style={{ margin: 0, fontSize: 12 }}>
            Drag &amp; drop or upload any dataset for automatic schema profiling, anomaly checks, verified SQL/NL querying &amp; interactive Obsidian-glass charts — zero hallucinated numbers.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          {profile && (
            <>
              <button
                type="button"
                className="btn-glass"
                disabled={exportBusy || busy}
                onClick={() => void handleExportPdf()}
                style={{ borderColor: "var(--border-gold)", color: "var(--gold-bright)" }}
                data-testid="data-analysis-export-pdf-btn"
              >
                {exportBusy ? "Exporting PDF…" : "↓ Export PDF"}
              </button>
              <button
                type="button"
                className="btn-glass"
                disabled={busy}
                onClick={handleClearDataset}
                style={{ borderColor: "rgba(239,68,68,0.35)", color: "#fca5a5" }}
                data-testid="data-analysis-clear-btn"
              >
                ✕ Clear Dataset
              </button>
            </>
          )}
          <label className="btn-gold" style={{ cursor: busy ? "wait" : "pointer", opacity: busy ? 0.85 : 1 }}>
            {busy ? "Analyzing…" : fileName ? "↻ Replace Dataset" : "+ Upload Dataset"}
            <input
              type="file"
              accept=".csv,.tsv,.json,.xlsx,.parquet"
              style={{ display: "none" }}
              disabled={busy}
              onChange={(e) => void onFilePick(e)}
            />
          </label>
        </div>
      </div>

      {/* Animated Upload & Calculation Progress Bar */}
      <AnimatePresence mode="wait">
        {busy && (
          <motion.div
            key="data-calculating"
            initial={{ opacity: 0, y: -8, scale: 0.99 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.99 }}
            transition={{ duration: 0.24, ease: spatialEase }}
            style={{
              padding: "14px 16px",
              borderRadius: 14,
              background: "linear-gradient(135deg, rgba(34,211,238,0.08), rgba(212,175,55,0.08))",
              border: "1px solid rgba(212,175,55,0.34)",
              display: "grid",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <motion.span
                  animate={{ scale: [1, 1.35, 1], opacity: [0.65, 1, 0.65] }}
                  transition={{ duration: 1.1, repeat: Infinity, ease: "easeInOut" }}
                  style={{
                    width: 9,
                    height: 9,
                    borderRadius: "50%",
                    background: "var(--cyan)",
                    boxShadow: "0 0 12px var(--cyan)",
                    display: "inline-block",
                  }}
                />
                <strong style={{ fontSize: 12.5, color: "var(--text-primary)" }}>
                  {ANALYSIS_STAGES[stageIdx]} {fileName ? `· ${fileName}` : ""}
                </strong>
              </div>
              <span className="mono muted" style={{ fontSize: 11 }}>
                Stage {stageIdx + 1}/{ANALYSIS_STAGES.length} · Local Verified Engine
              </span>
            </div>

            <div style={{ position: "relative", height: 5, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
              <motion.div
                initial={{ width: "12%" }}
                animate={{ width: `${Math.round(((stageIdx + 1) / ANALYSIS_STAGES.length) * 100)}%` }}
                transition={{ duration: 0.35, ease: spatialEase }}
                style={{
                  height: "100%",
                  borderRadius: 999,
                  background: "linear-gradient(90deg, var(--cyan), var(--gold-bright))",
                  boxShadow: "0 0 14px rgba(34,211,238,0.45)",
                }}
              />
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {ANALYSIS_STAGES.map((label, i) => (
                <span
                  key={label}
                  className="mono"
                  style={{
                    fontSize: 10.5,
                    padding: "3px 8px",
                    borderRadius: 999,
                    border: "1px solid",
                    borderColor: i <= stageIdx ? "rgba(212,175,55,0.45)" : "rgba(255,255,255,0.08)",
                    color: i === stageIdx ? "var(--gold-bright)" : i < stageIdx ? "var(--emerald)" : "var(--text-muted)",
                    background: i === stageIdx ? "rgba(212,175,55,0.1)" : "transparent",
                    transition: "all 0.25s ease",
                  }}
                >
                  {i < stageIdx ? "✓ " : i === stageIdx ? "● " : ""}{label}
                </span>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Query Bar + 1-Click Suggested Questions */}
      {fileB64 && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: spatialEase }}
          style={{ display: "grid", gap: 8, minWidth: 0 }}
        >
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              className="glass-input"
              style={{ flex: 1, minWidth: 220 }}
              placeholder="Ask in plain English (e.g. how many sales are recorded, total Sales_Amount by Region)…"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={onKeyDown}
            />
            <input
              className="glass-input mono"
              style={{ flex: 1, minWidth: 220, fontSize: 11.5 }}
              placeholder="Optional SQL: SELECT Region, SUM(Sales_Amount) FROM dataset GROUP BY Region"
              value={sqlQuery}
              onChange={(e) => setSqlQuery(e.target.value)}
              onKeyDown={onKeyDown}
            />
            <button
              type="button"
              className="btn-gold"
              disabled={busy}
              onClick={() => void runAnalysis(fileName, fileB64, question, sqlQuery)}
            >
              {busy ? "Computing…" : "Run Verified Query"}
            </button>
          </div>

          {profile?.suggested_questions && profile.suggested_questions.length > 0 && (
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
              <span className="muted" style={{ fontSize: 11 }}>Quick queries:</span>
              {profile.suggested_questions.map((sq) => (
                <button
                  key={sq}
                  type="button"
                  className="btn-glass"
                  disabled={busy}
                  style={{ fontSize: 11, padding: "4px 10px" }}
                  onClick={() => {
                    setQuestion(sq);
                    setSqlQuery("");
                    void runAnalysis(fileName, fileB64, sq, "");
                  }}
                >
                  ✦ {sq}
                </button>
              ))}
            </div>
          )}
        </motion.div>
      )}

      {notice && (
        <motion.p
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          style={{ margin: 0, fontSize: 12, color: "var(--emerald)" }}
        >
          ✓ {notice}
        </motion.p>
      )}

      {error && (
        <motion.p
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          role="alert"
          style={{ margin: 0, fontSize: 12, color: "var(--crimson)" }}
        >
          {error}
        </motion.p>
      )}

      <AnimatePresence mode="wait">
        {profile && (
          <motion.div
            key={`${profile.filename}-${renderNonce}`}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.34, ease: spatialEase }}
            style={{ display: "grid", gap: 14, minWidth: 0, maxWidth: "100%" }}
          >
            {/* Status Chips */}
            <div className="omnis-chip-row">
              <span className="badge badge-gold">{profile.filename}</span>
              <span className="badge badge-cyan">{profile.row_count.toLocaleString()} rows · {profile.column_count} columns</span>
              <span className="badge">{profile.engine}</span>
              <span className={`badge ${profile.anomalies.length > 0 ? "badge-gold" : "badge-emerald"}`}>
                {profile.anomalies.length} anomaly alert(s)
              </span>
            </div>

            {/* Frontier AI Executive Intelligence & Verified Answer Card */}
            {(profile.ai_analysis || profile.answer_summary) && (
              <motion.div
                initial={{ opacity: 0, scale: 0.985, y: 6 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ duration: 0.3, ease: spatialEase }}
                data-testid="data-analysis-ai-insight"
                style={{
                  padding: "16px 18px",
                  borderRadius: 14,
                  background: "linear-gradient(135deg, rgba(212,175,55,0.12), rgba(34,211,238,0.08))",
                  border: "1px solid rgba(212,175,55,0.48)",
                  display: "grid",
                  gap: 10,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span className="eyebrow" style={{ color: "var(--gold-bright)", marginBottom: 0 }}>
                    ✦ {profile.ai_analysis ? "FRONTIER AI EXECUTIVE ANALYSIS" : "VERIFIED SQL ANSWER"}
                  </span>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {profile.ai_analysis?.model && (
                      <span className="badge badge-cyan mono" style={{ fontSize: 10.5 }}>
                        {profile.ai_analysis.model}
                      </span>
                    )}
                    <span className="badge badge-emerald mono" style={{ fontSize: 10.5 }}>
                      {profile.query_result?.sql_source === "frontier_ai" ? "AI SQL · 100% Verified" : "Verified Read-Only SQL"}
                    </span>
                  </div>
                </div>

                <strong style={{ fontSize: 14.5, color: "var(--text-primary)", lineHeight: 1.45 }}>
                  {profile.ai_analysis?.headline || profile.answer_summary}
                </strong>

                {profile.ai_analysis?.detailed_analysis && (
                  <p style={{ margin: 0, fontSize: 12.8, color: "var(--text-secondary)", lineHeight: 1.55 }}>
                    {profile.ai_analysis.detailed_analysis}
                  </p>
                )}

                {profile.ai_analysis && (profile.ai_analysis.key_findings.length > 0 || profile.ai_analysis.recommendations.length > 0) && (
                  <div className="omnis-grid-2" style={{ gap: 12, marginTop: 2 }}>
                    {profile.ai_analysis.key_findings.length > 0 && (
                      <div style={{ display: "grid", gap: 5, alignContent: "start" }}>
                        <span className="eyebrow" style={{ fontSize: 10, color: "var(--cyan)", marginBottom: 0 }}>
                          KEY VERIFIED FINDINGS
                        </span>
                        {profile.ai_analysis.key_findings.map((f, i) => (
                          <div key={i} style={{ fontSize: 12, color: "var(--text-primary)", lineHeight: 1.45 }}>
                            • {f}
                          </div>
                        ))}
                      </div>
                    )}
                    {profile.ai_analysis.recommendations.length > 0 && (
                      <div style={{ display: "grid", gap: 5, alignContent: "start" }}>
                        <span className="eyebrow" style={{ fontSize: 10, color: "var(--emerald)", marginBottom: 0 }}>
                          RECOMMENDATIONS
                        </span>
                        {profile.ai_analysis.recommendations.map((r, i) => (
                          <div key={i} style={{ fontSize: 12, color: "var(--text-secondary)", lineHeight: 1.45 }}>
                            → {r}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </motion.div>
            )}

            {/* Staggered KPI Summary Cards */}
            {profile.kpis && profile.kpis.length > 0 && (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: 10, minWidth: 0 }}>
                {profile.kpis.map((kpi, idx) => (
                  <motion.div
                    key={kpi.label}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.28, delay: idx * 0.06, ease: spatialEase }}
                    className="omnis-brain-section"
                    style={{ padding: "12px 14px", display: "grid", gap: 4, minWidth: 0 }}
                  >
                    <span className="eyebrow" style={{ fontSize: 10, marginBottom: 0 }}>{kpi.label}</span>
                    <strong
                      className="mono"
                      style={{
                        fontSize: 20,
                        color: kpi.accent === "gold" ? "var(--gold-bright)" : kpi.accent === "emerald" ? "var(--emerald)" : "var(--cyan)",
                      }}
                    >
                      {kpi.value}
                    </strong>
                    <span className="muted" style={{ fontSize: 11 }}>{kpi.sub}</span>
                  </motion.div>
                ))}
              </div>
            )}

            {/* Schema Profile + Interactive Animated Chart */}
            <div className="omnis-grid-2" style={{ minWidth: 0 }}>
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, delay: 0.12, ease: spatialEase }}
                className="omnis-brain-section"
                style={{ minWidth: 0 }}
              >
                <header><span>Schema Profile</span><b>{profile.columns.length} cols</b></header>
                <div style={{ display: "grid", gap: 6, maxHeight: 230, overflowY: "auto", paddingRight: 4 }}>
                  {profile.columns.map((c) => (
                    <div
                      key={c.name}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: 10,
                        fontSize: 11.5,
                        borderBottom: "1px solid var(--border)",
                        paddingBottom: 4,
                      }}
                    >
                      <span className="mono" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {c.name} <span className="muted">({c.dtype})</span>
                      </span>
                      <span className="muted mono" style={{ flexShrink: 0 }}>
                        {c.dtype === "numeric" || c.dtype === "identifier"
                          ? `mean=${formatMetricBar(c.mean ?? 0)} · [${c.min}..${c.max}]`
                          : c.dtype === "date" && c.min_date && c.max_date
                            ? `${c.min_date} → ${c.max_date}`
                            : `${c.unique_count} uniq · ${c.null_pct}% null`}
                      </span>
                    </div>
                  ))}
                </div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, delay: 0.18, ease: spatialEase }}
                className="omnis-brain-section"
                style={{ minWidth: 0, display: "grid", gap: 10, alignContent: "start" }}
              >
                <header>
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {activeChartTitle}
                  </span>
                  <b>VERIFIED</b>
                </header>

                {/* Interactive Dimension Switcher Pills + Sum/Count Toggle */}
                {dims.length > 0 && (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                    <div style={{ display: "flex", gap: 5, flexWrap: "wrap" }}>
                      {dims.map((d) => {
                        const active = activeDimCol === d.column;
                        return (
                          <button
                            key={d.column}
                            type="button"
                            className="btn-glass"
                            onClick={() => setActiveDimCol(d.column)}
                            style={{
                              fontSize: 10.5,
                              padding: "3px 8px",
                              borderColor: active ? "var(--gold-bright)" : undefined,
                              color: active ? "var(--gold-bright)" : undefined,
                              background: active ? "rgba(212,175,55,0.12)" : undefined,
                            }}
                          >
                            {d.column.replace(/_/g, " ")}
                          </button>
                        );
                      })}
                    </div>
                    {selectedDim && selectedDim.metric_series.length > 0 && (
                      <div style={{ display: "flex", gap: 4 }}>
                        {(["metric", "count"] as const).map((mode) => (
                          <button
                            key={mode}
                            type="button"
                            className="btn-glass"
                            onClick={() => setChartMode(mode)}
                            style={{
                              fontSize: 10,
                              padding: "2px 7px",
                              borderColor: chartMode === mode ? "var(--cyan)" : undefined,
                              color: chartMode === mode ? "var(--cyan)" : undefined,
                            }}
                          >
                            {mode === "metric" ? "Sum" : "Count"}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div style={{ display: "grid", gap: 8 }}>
                  {activeSeries.map((bar, idx) => {
                    const pct = Math.max(6, Math.round((Math.abs(bar.value) / maxChart) * 100));
                    return (
                      <div key={`${activeDimCol}-${chartMode}-${bar.label}`} style={{ display: "grid", gap: 3 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5 }}>
                          <span>{bar.label}</span>
                          <strong className="mono" style={{ color: "var(--cyan)" }}>
                            {formatMetricBar(bar.value)}
                          </strong>
                        </div>
                        <div style={{ height: 7, borderRadius: 999, background: "rgba(255,255,255,0.06)", overflow: "hidden" }}>
                          <motion.div
                            initial={{ width: "0%" }}
                            animate={{ width: `${pct}%` }}
                            transition={{ duration: 0.55, delay: idx * 0.055, ease: spatialEase }}
                            style={{
                              height: "100%",
                              borderRadius: 999,
                              background: "linear-gradient(90deg, var(--cyan), var(--gold-bright))",
                            }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </motion.div>
            </div>

            {profile.anomalies.length > 0 && (
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.28, delay: 0.2, ease: spatialEase }}
                className="omnis-brain-section"
                style={{ minWidth: 0 }}
              >
                <header><span>Detected Anomalies &amp; Data Quality Alerts</span><b>{profile.anomalies.length}</b></header>
                {profile.anomalies.map((a, i) => (
                  <p key={i} style={{ margin: "2px 0", fontSize: 12, color: "var(--gold-bright)" }}>• {a.detail}</p>
                ))}
              </motion.div>
            )}

            {/* Verified SQL Query Result OR Dataset Records Preview — Configurable Row Limit (25 / 50 / 100 / 250) */}
            {(() => {
              const hasSqlRes = Boolean(profile.query_result && profile.query_result.columns.length > 0);
              const tableCols = hasSqlRes
                ? profile.query_result!.columns
                : profile.columns.map((c) => c.name);
              const tableRows = hasSqlRes
                ? profile.query_result!.rows
                : (profile.sample_rows ?? []);
              if (tableRows.length === 0) return null;
              return (
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.32, delay: 0.22, ease: spatialEase }}
                  className="omnis-brain-section"
                  style={{ minWidth: 0, maxWidth: "100%", overflow: "hidden" }}
                >
                  <header style={{ flexWrap: "wrap", gap: 8 }}>
                    <span>{hasSqlRes ? "Verified SQL Query Result" : "Dataset Records Preview"}</span>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                      <span className="muted" style={{ fontSize: 10.5 }}>
                        Showing {tableRows.length.toLocaleString()} of {profile.row_count.toLocaleString()} (all rows calculated)
                      </span>
                      <div style={{ display: "flex", gap: 4 }}>
                        {[25, 50, 100, 250].map((lim) => (
                          <button
                            key={lim}
                            type="button"
                            className="btn-glass"
                            disabled={busy}
                            onClick={() => {
                              setRowLimit(lim);
                              void runAnalysis(fileName, fileB64, question, sqlQuery, lim);
                            }}
                            style={{
                              fontSize: 10,
                              padding: "2px 7px",
                              borderColor: rowLimit === lim ? "var(--gold-bright)" : undefined,
                              color: rowLimit === lim ? "var(--gold-bright)" : undefined,
                            }}
                          >
                            {lim}
                          </button>
                        ))}
                      </div>
                    </div>
                  </header>
                  {hasSqlRes && (
                    <p
                      className="muted mono"
                      style={{
                        margin: "0 0 10px",
                        fontSize: 10.5,
                        overflowX: "auto",
                        whiteSpace: "nowrap",
                        paddingBottom: 2,
                      }}
                    >
                      {profile.query_result!.sql}
                    </p>
                  )}
                  <div
                    style={{
                      width: "100%",
                      maxWidth: "100%",
                      overflowX: "auto",
                      maxHeight: 360,
                      overflowY: "auto",
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      background: "rgba(6, 9, 14, 0.55)",
                    }}
                  >
                    <table style={{ width: "max-content", minWidth: "100%", borderCollapse: "collapse", fontSize: 11.5 }}>
                      <thead style={{ position: "sticky", top: 0, background: "rgba(11, 16, 24, 0.96)", zIndex: 1 }}>
                        <tr>
                          {tableCols.map((col) => (
                            <th
                              key={col}
                              style={{
                                textAlign: "left",
                                padding: "7px 10px",
                                borderBottom: "1px solid var(--border-gold)",
                                color: "var(--gold-bright)",
                                whiteSpace: "nowrap",
                              }}
                            >
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {tableRows.slice(0, rowLimit).map((row, rIdx) => (
                          <motion.tr
                            key={rIdx}
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            transition={{ duration: 0.18, delay: Math.min(rIdx * 0.012, 0.24) }}
                          >
                            {tableCols.map((col) => (
                              <td
                                key={col}
                                style={{
                                  padding: "6px 10px",
                                  borderBottom: "1px solid var(--border)",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {formatCellValue(row[col])}
                              </td>
                            ))}
                          </motion.tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </motion.div>
              );
            })()}
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
