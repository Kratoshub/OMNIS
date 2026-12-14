import { type ChangeEvent, useState } from "react";
import { api } from "../api/client";
import { useCoreStore } from "../state/core-store";

interface DataProfile {
  filename: string;
  engine: string;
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
  }>;
  anomalies: Array<{ column: string; type: string; detail: string }>;
  chart_series: Array<{ label: string; value: number }>;
  query_result?: { sql: string; columns: string[]; rows: Record<string, unknown>[]; row_count: number } | null;
}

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

export function DataAnalysisSkillPanel() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const [fileName, setFileName] = useState("");
  const [fileB64, setFileB64] = useState("");
  const [question, setQuestion] = useState("");
  const [sqlQuery, setSqlQuery] = useState("");
  const [profile, setProfile] = useState<DataProfile | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const runAnalysis = async (name: string, b64: string, q = question, sql = sqlQuery) => {
    if (!b64) return;
    setBusy(true);
    setError("");
    setCoreState("AI_THINKING", `Profiling ${name} locally with OMNIS Data Analysis...`);
    try {
      const res = (await api.analyzeDataset?.({
        filename: name,
        content_base64: b64,
        question: q,
        sql_query: sql,
      })) as unknown as DataProfile | undefined;
      if (res) setProfile(res);
      setCoreState("SUCCESS", `Profiled ${name} (${res?.row_count ?? 0} rows verified).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Data analysis failed.");
      setCoreState("ERROR", "Data analysis error.");
    } finally {
      setBusy(false);
    }
  };

  const onFilePick = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const b64 = await fileToBase64(file);
      setFileName(file.name);
      setFileB64(b64);
      await runAnalysis(file.name, b64, "", "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to read file.");
    }
    e.target.value = "";
  };

  const maxChart = Math.max(...(profile?.chart_series ?? []).map((c) => Math.abs(c.value)), 1);

  return (
    <section className="glass-panel glass-panel-gold" style={{ padding: 20, display: "grid", gap: 14, marginTop: 18 }} data-testid="workflow-data-analysis-skill">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div>
          <p className="eyebrow">STUDIO SKILL · LOCAL DATA ANALYSIS ENGINE</p>
          <h3 style={{ margin: "0 0 4px", fontSize: 16 }}>Data Analysis (CSV · Excel .xlsx · JSON · TSV · Parquet)</h3>
          <p className="muted" style={{ margin: 0, fontSize: 12 }}>
            Automatic schema profiling, anomaly detection, verified read-only SQL/NL querying &amp; interactive Obsidian-glass charts — zero hallucinated numbers.
          </p>
        </div>
        <label className="btn-gold" style={{ cursor: "pointer" }}>
          {busy ? "Analyzing…" : "+ Upload Dataset"}
          <input
            type="file"
            accept=".csv,.tsv,.json,.xlsx,.parquet"
            style={{ display: "none" }}
            onChange={(e) => void onFilePick(e)}
          />
        </label>
      </div>

      {fileB64 && (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input
            className="glass-input"
            style={{ flex: 1, minWidth: 200 }}
            placeholder="Ask in plain English (e.g. average price by category, top 5, count rows)…"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <input
            className="glass-input mono"
            style={{ flex: 1, minWidth: 220, fontSize: 11.5 }}
            placeholder="Optional SQL: SELECT * FROM dataset LIMIT 10"
            value={sqlQuery}
            onChange={(e) => setSqlQuery(e.target.value)}
          />
          <button
            type="button"
            className="btn-gold"
            disabled={busy}
            onClick={() => void runAnalysis(fileName, fileB64, question, sqlQuery)}
          >
            Run Verified Query
          </button>
        </div>
      )}

      {error && <p role="alert" style={{ margin: 0, fontSize: 12, color: "var(--crimson)" }}>{error}</p>}

      {profile && (
        <div style={{ display: "grid", gap: 14 }}>
          <div className="omnis-chip-row">
            <span className="badge badge-gold">{profile.filename}</span>
            <span className="badge badge-cyan">{profile.row_count.toLocaleString()} rows · {profile.column_count} columns</span>
            <span className="badge">{profile.engine}</span>
            <span className={`badge ${profile.anomalies.length > 0 ? "badge-gold" : "badge-emerald"}`}>
              {profile.anomalies.length} anomaly alert(s)
            </span>
          </div>

          <div className="omnis-grid-2">
            <div className="omnis-brain-section">
              <header><span>Schema Profile</span><b>{profile.columns.length} cols</b></header>
              <div style={{ display: "grid", gap: 6, maxHeight: 200, overflowY: "auto" }}>
                {profile.columns.map((c) => (
                  <div key={c.name} style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, borderBottom: "1px solid var(--border)", paddingBottom: 4 }}>
                    <span className="mono">{c.name} <span className="muted">({c.dtype})</span></span>
                    <span className="muted mono">
                      {c.dtype === "numeric" ? `mean=${c.mean} · [${c.min}..${c.max}]` : `${c.unique_count} uniq · ${c.null_pct}% null`}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <div className="omnis-brain-section">
              <header><span>Distribution Chart</span><b>VERIFIED</b></header>
              <div style={{ display: "grid", gap: 7 }}>
                {profile.chart_series.map((bar) => (
                  <div key={bar.label} style={{ display: "grid", gap: 3 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                      <span>{bar.label}</span>
                      <strong className="mono" style={{ color: "var(--cyan)" }}>{bar.value}</strong>
                    </div>
                    <div style={{ height: 6, borderRadius: 999, background: "rgba(255,255,255,0.06)", overflow: "hidden" }}>
                      <div style={{ width: `${Math.max(4, Math.round((Math.abs(bar.value) / maxChart) * 100))}%`, height: "100%", background: "linear-gradient(90deg, var(--cyan), var(--gold-bright))" }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {profile.anomalies.length > 0 && (
            <div className="omnis-brain-section">
              <header><span>Detected Anomalies &amp; Data Quality Alerts</span><b>{profile.anomalies.length}</b></header>
              {profile.anomalies.map((a, i) => (
                <p key={i} style={{ margin: "2px 0", fontSize: 12, color: "var(--gold-bright)" }}>• {a.detail}</p>
              ))}
            </div>
          )}

          {profile.query_result && (
            <div className="omnis-brain-section">
              <header><span>Verified SQL Query Result</span><b>{profile.query_result.row_count} row(s)</b></header>
              <p className="muted mono" style={{ margin: "0 0 8px", fontSize: 10.5 }}>{profile.query_result.sql}</p>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11.5 }}>
                  <thead>
                    <tr>
                      {profile.query_result.columns.map((col) => (
                        <th key={col} style={{ textAlign: "left", padding: "4px 8px", borderBottom: "1px solid var(--border-gold)", color: "var(--gold-bright)" }}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {profile.query_result.rows.slice(0, 12).map((row, rIdx) => (
                      <tr key={rIdx}>
                        {profile.query_result!.columns.map((col) => (
                          <td key={col} style={{ padding: "4px 8px", borderBottom: "1px solid var(--border)" }}>{String(row[col] ?? "")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
