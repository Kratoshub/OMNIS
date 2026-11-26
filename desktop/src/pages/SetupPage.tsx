import { useEffect, useState } from "react";
import { PageHeader } from "../components/Shell";
import { api, type Json } from "../api/client";

type Rec = Record<string, unknown>;
const asRec = (value: unknown): Rec => (value && typeof value === "object" ? (value as Rec) : {});

const TIER_COPY: Record<string, { name: string; fit: string }> = {
  lite: { name: "Lite", fit: "8 GB RAM, no GPU. Small 1–3B models; leans on retrieval and verification." },
  standard: { name: "Standard", fit: "16 GB RAM or a 6 GB GPU. 7–8B models; the everyday sweet spot." },
  plus: { name: "Plus", fit: "32 GB RAM or a 12 GB+ GPU. 14B models for the strongest local results." },
};

export function SetupPage() {
  const [profile, setProfile] = useState<Rec | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState("");

  const load = () => {
    setLoading(true);
    api.systemProfile()
      .then((data: Json) => { setProfile(asRec(data)); setError(""); })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Unable to read the system profile."))
      .finally(() => setLoading(false));
  };
  useEffect(load, []);

  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(text); } catch { setCopied(""); }
  };

  const hardware = asRec(profile?.hardware);
  const ollama = asRec(profile?.ollama);
  const tiers = asRec(profile?.tiers);
  const recommended = String(profile?.recommended_tier ?? "");
  const configured = String(profile?.configured_tier ?? "");
  const activeModels = Object.values(asRec(profile?.active_models)).map(asRec);
  const embedding = asRec(profile?.embedding_model);
  const cascade = asRec(profile?.cascade);
  const pullCommands = ((profile?.pull_commands as unknown[]) ?? []).map(String);
  const reachable = ollama.reachable === true;

  return <div className="page setup-page">
    <PageHeader eyebrow="FIRST-RUN SETUP" title="Fit OMNIS to this computer"
      action={<button className="primary-button" onClick={load} disabled={loading}>{loading ? "Checking…" : "Re-check"}</button>} />
    {error && <div className="notice" role="alert">{error}</div>}
    {!profile && !error && <p className="muted" role="status">Reading your hardware…</p>}
    {profile && <>
      <section className="setup-steps" aria-label="Setup progress">
        <div className={`setup-step ${reachable ? "done" : "todo"}`}><b>{reachable ? "✓" : "1"}</b><div><strong>Local model engine</strong>
          <small>{reachable ? "Ollama is running." : "Ollama is not reachable. Install it from ollama.com and start it."}</small></div></div>
        <div className="setup-step done"><b>✓</b><div><strong>Hardware detected</strong>
          <small>{String(hardware.ram_gb)} GB RAM · {Number(hardware.vram_gb) > 0 ? `${String(hardware.vram_gb)} GB GPU memory` : "no dedicated GPU"} · {String(hardware.cpu_count)} CPU threads</small></div></div>
        <div className={`setup-step ${pullCommands.length === 0 && reachable ? "done" : "todo"}`}><b>{pullCommands.length === 0 && reachable ? "✓" : "2"}</b><div><strong>Models for your tier</strong>
          <small>{!reachable ? "Start Ollama first." : pullCommands.length === 0 ? "Everything recommended is installed." : `${pullCommands.length} model(s) to download.`}</small></div></div>
      </section>

      <h2 className="setup-h2">Model tiers</h2>
      <div className="tier-grid">
        {Object.entries(tiers).map(([key, value]) => {
          const tier = asRec(value);
          const missing = ((tier.missing as unknown[]) ?? []).map(String);
          return <article key={key} className={`tier-card ${key === recommended ? "recommended" : ""}`} aria-label={`${TIER_COPY[key]?.name ?? key} tier`}>
            <header><h3>{TIER_COPY[key]?.name ?? key}</h3>
              {key === recommended && <span className="tag">Recommended for you</span>}
              {key === configured && <span className="tag amber">Active</span>}</header>
            <p>{TIER_COPY[key]?.fit}</p>
            <ul>{((tier.models as unknown[]) ?? []).map((m) => <li key={String(m)}><code>{String(m)}</code>{missing.includes(String(m)) && <em> · not installed</em>}</li>)}</ul>
          </article>;
        })}
      </div>

      {pullCommands.length > 0 && <section className="panel setup-pull">
        <div className="panel-heading"><div><p className="eyebrow">DOWNLOAD MODELS</p><h3>Run these in a terminal</h3></div></div>
        {pullCommands.map((command) => <div className="pull-row" key={command}>
          <code>{command}</code>
          <button type="button" onClick={() => void copy(command)}>{copied === command ? "Copied" : "Copy"}</button>
        </div>)}
        <p className="muted">OMNIS never downloads models on its own. After pulling, set <code>OMNIS_MODEL_TIER=auto</code> in <code>.env</code> and remove any pinned <code>OMNIS_DEFAULT_*_MODEL</code> lines so the tier can take effect.</p>
      </section>}

      <section className="panel">
        <div className="panel-heading"><div><p className="eyebrow">ACTIVE CONFIGURATION</p><h3>Which model does what</h3></div></div>
        <table className="model-table"><thead><tr><th>Role</th><th>Model</th><th>Status</th></tr></thead><tbody>
          {activeModels.map((item) => <tr key={String(item.role)}><td>{String(item.role)}</td><td><code>{String(item.model)}</code></td>
            <td className={item.installed ? "ok" : "bad"}>{item.installed ? "Installed" : reachable ? "Missing" : "Unknown"}</td></tr>)}
          <tr><td>Memory embeddings</td><td><code>{String(embedding.model)}</code></td>
            <td className={embedding.installed ? "ok" : "bad"}>{embedding.installed ? "Installed" : reachable ? "Missing" : "Unknown"}</td></tr>
        </tbody></table>
        <p className="muted">Smart escalation is <strong>{cascade.enabled ? "on" : "off"}</strong>
          {cascade.enabled ? <>: weak answers to hard questions are retried on <code>{String(cascade.escalation_model)}</code>.</> : "."}</p>
      </section>
    </>}
  </div>;
}
