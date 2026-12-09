import { useEffect, useState, type FormEvent } from "react";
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
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState("");

  // Personal profile state
  const [personalEntries, setPersonalEntries] = useState<Json[]>([]);
  const [prefKey, setPrefKey] = useState("");
  const [prefValue, setPrefValue] = useState("");
  const [prefWhy, setPrefWhy] = useState("");

  // Hybrid online mode state
  const [hybrid, setHybrid] = useState<Rec | null>(null);
  const [onlineEnabled, setOnlineEnabled] = useState(false);
  const [providerUrl, setProviderUrl] = useState("https://api.openai.com/v1");
  const [onlineModel, setOnlineModel] = useState("gpt-4o-mini");
  const [apiKey, setApiKey] = useState("");
  const [redactionInput, setRedactionInput] = useState("");
  const [redactionPreview, setRedactionPreview] = useState<Rec | null>(null);

  const load = () => {
    setLoading(true);
    api.systemProfile()
      .then((data: Json) => { setProfile(asRec(data)); setError(""); })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Unable to read the system profile."))
      .finally(() => setLoading(false));
    void api.personalProfile?.()
      ?.then((list) => setPersonalEntries(Array.isArray(list) ? list : []))
      .catch(() => setPersonalEntries([]));
    void api.hybridStatus?.()
      ?.then((status) => {
        const rec = asRec(status);
        setHybrid(rec);
        setOnlineEnabled(Boolean(rec.online_enabled));
        if (typeof rec.provider_url === "string") setProviderUrl(rec.provider_url);
        if (typeof rec.model === "string") setOnlineModel(rec.model);
      })
      .catch(() => setHybrid(null));
  };
  useEffect(load, []);

  const copy = async (text: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(text); } catch { setCopied(""); }
  };

  const savePreference = async (event: FormEvent) => {
    event.preventDefault();
    if (!prefKey.trim() || !prefValue.trim()) return;
    try {
      await api.upsertPersonalProfile(prefKey.trim(), prefValue.trim(), prefWhy.trim() || "Explicit user preference");
      setPrefKey("");
      setPrefValue("");
      setPrefWhy("");
      setNotice("Personal preference saved.");
      const list = await api.personalProfile();
      setPersonalEntries(Array.isArray(list) ? list : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save preference.");
    }
  };

  const forgetPreference = async (id: string) => {
    try {
      await api.forgetPersonalProfile(id);
      setPersonalEntries((current) => current.filter((item) => String(item.id) !== id));
      setNotice("Preference forgotten.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to forget preference.");
    }
  };

  const saveHybrid = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const payload: Json = {
        online_enabled: onlineEnabled,
        provider_url: providerUrl,
        model: onlineModel,
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const updated = await api.configureHybrid(payload);
      setHybrid(asRec(updated));
      setApiKey("");
      setNotice("Hybrid online configuration saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update hybrid settings.");
    }
  };

  const runRedactionPreview = async () => {
    if (!redactionInput.trim()) return;
    try {
      const result = await api.previewHybridRedaction(redactionInput);
      setRedactionPreview(asRec(result));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to preview redaction.");
    }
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
      action={<div style={{ display: "flex", gap: 10 }}>
        <button
          type="button"
          className="secondary-button"
          onClick={() => window.dispatchEvent(new CustomEvent("omnis:open-onboarding"))}
        >
          Launch First-Run Wizard
        </button>
        <button className="primary-button" onClick={load} disabled={loading}>{loading ? "Checking…" : "Re-check"}</button>
      </div>} />
    {error && <div className="notice" role="alert">{error}</div>}
    {notice && <div className="notice" role="status">{notice}</div>}
    {!profile && !error && <p className="muted">Reading your hardware…</p>}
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
        <div className="panel-heading">
          <div><p className="eyebrow">DOWNLOAD MODELS</p><h3>Missing recommended models ({pullCommands.length})</h3></div>
          <button
            type="button"
            className="primary-button"
            onClick={() => window.dispatchEvent(new CustomEvent("omnis:open-onboarding"))}
          >
            Auto-Install Missing Models
          </button>
        </div>
        {pullCommands.map((command) => <div className="pull-row" key={command}>
          <code>{command}</code>
          <button type="button" onClick={() => void copy(command)}>{copied === command ? "Copied" : "Copy"}</button>
        </div>)}
        <p className="muted">OMNIS automatically downloads missing recommended models when Ollama is running, or you can run the commands above manually in a terminal.</p>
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

      <section className="panel" aria-label="Personal profile">
        <div className="panel-heading"><div><p className="eyebrow">S · SARVAJÑA PERSONALIZATION</p><h3>Editable personal profile</h3></div></div>
        <form className="setup-form-row" onSubmit={(event) => void savePreference(event)}>
          <input aria-label="Preference key" placeholder="Key (e.g. coding_style)" value={prefKey} onChange={(e) => setPrefKey(e.target.value)} />
          <input aria-label="Preference value" placeholder="Value (e.g. Strict TypeScript, pure functions)" value={prefValue} onChange={(e) => setPrefValue(e.target.value)} />
          <input aria-label="Why OMNIS should know this" placeholder="Why (optional)" value={prefWhy} onChange={(e) => setPrefWhy(e.target.value)} />
          <button type="submit" className="primary-button" disabled={!prefKey.trim() || !prefValue.trim()}>Save preference</button>
        </form>
        {personalEntries.length === 0 ? <p className="muted">No personal profile entries saved yet.</p> : <table className="model-table">
          <thead><tr><th>Key</th><th>Preference</th><th>Why</th><th>Action</th></tr></thead>
          <tbody>
            {personalEntries.map((entry) => <tr key={String(entry.id)}>
              <td><code>{String(entry.key)}</code></td>
              <td>{String(entry.value)}</td>
              <td>{String(entry.why)}</td>
              <td><button type="button" onClick={() => void forgetPreference(String(entry.id))}>Forget</button></td>
            </tr>)}
          </tbody>
        </table>}
      </section>

      <section className="panel" aria-label="Hybrid online mode">
        <div className="panel-heading"><div><p className="eyebrow">PRIVACY ROUTER & BYOK</p><h3>Hybrid online mode (optional)</h3></div>
          <span className="tag">{hybrid?.online_enabled ? "Online enabled" : "Local-only (default)"}</span></div>
        <form className="setup-form-row" onSubmit={(event) => void saveHybrid(event)}>
          <label className="checkbox-inline">
            <input type="checkbox" checked={onlineEnabled} onChange={(e) => setOnlineEnabled(e.target.checked)} />
            Allow consented online escalation
          </label>
          <input aria-label="Online provider URL" value={providerUrl} onChange={(e) => setProviderUrl(e.target.value)} placeholder="https://api.openai.com/v1" />
          <input aria-label="Online model" value={onlineModel} onChange={(e) => setOnlineModel(e.target.value)} placeholder="gpt-4o-mini" />
          <input aria-label="BYOK API key" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={hybrid?.masked_api_key ? `Saved (${String(hybrid.masked_api_key)})` : "sk-..."} />
          <button type="submit" className="primary-button">Save hybrid config</button>
        </form>
        <div className="setup-form-row">
          <input aria-label="Prompt to test privacy redaction" value={redactionInput} onChange={(e) => setRedactionInput(e.target.value)} placeholder="Test redaction: e.g. Email alice@example.com with key sk-1234567890abcdefghij" />
          <button type="button" onClick={() => void runRedactionPreview()} disabled={!redactionInput.trim()}>Preview redaction</button>
        </div>
        {redactionPreview && <div className="redaction-preview" data-testid="redaction-result">
          <strong>Sanitized output ({String(redactionPreview.redacted_count)} redacted):</strong> <code>{String(redactionPreview.sanitized_text)}</code>
        </div>}
      </section>
    </>}
  </div>;
}
