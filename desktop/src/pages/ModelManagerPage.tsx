import { FormEvent, useEffect, useRef, useState } from "react";
import { api, type Json } from "../api/client";
import { OmniRoutePanel } from "../components/OmniRoutePanel";
import { useCoreStore } from "../state/core-store";

const TIER_META: Record<string, { label: string; fit: string }> = {
  lite: { label: "Lite Tier", fit: "8 GB+ RAM / CPU laptops · Fast 3B local models" },
  standard: { label: "Standard Tier", fit: "16 GB+ RAM / 6–8 GB GPU · Balanced 7B–8B coding & reasoning" },
  plus: { label: "Plus Tier", fit: "24 GB+ RAM / 12 GB+ GPU · High-precision 14B synthesis" },
};

export function ModelManagerPage() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const patchTelemetry = useCoreStore((s) => s.patchTelemetry);
  const telemetry = useCoreStore((s) => s.telemetry);

  const [profile, setProfile] = useState<Json | null>(null);
  const [onlineEnabled, setOnlineEnabled] = useState(false);
  const [providerUrl, setProviderUrl] = useState("https://api.openai.com/v1");
  const [onlineModel, setOnlineModel] = useState("gpt-4o-mini");
  const [apiKey, setApiKey] = useState("");
  const [maskedKey, setMaskedKey] = useState("");
  const [redactSample, setRedactSample] = useState("");
  const [redactPreview, setRedactPreview] = useState<string | null>(null);
  const [pullState, setPullState] = useState<{ active: boolean; model: string; percent: number; detail: string } | null>(null);
  const [notice, setNotice] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const load = async () => {
    try {
      const [prof, hyb] = await Promise.allSettled([api.systemProfile(), api.hybridStatus?.()]);
      if (prof.status === "fulfilled" && prof.value) setProfile(prof.value);
      if (hyb.status === "fulfilled" && hyb.value && typeof hyb.value === "object") {
        const rec = hyb.value as Record<string, unknown>;
        setOnlineEnabled(Boolean(rec.online_enabled));
        if (typeof rec.provider_url === "string" && rec.provider_url) setProviderUrl(rec.provider_url);
        if (typeof rec.model === "string" && rec.model) setOnlineModel(rec.model);
        if (typeof rec.masked_api_key === "string") setMaskedKey(rec.masked_api_key);
      }
    } catch {
      // keep existing
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const installTier = async (tier: string) => {
    if (pullState?.active) return;
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setNotice("");
    try {
      if (!ollamaReady) {
        setPullState({
          active: true,
          model: "Ollama Runtime",
          percent: 5,
          detail: "Installing & starting local Ollama engine (one-time)...",
        });
        setCoreState("WORKFLOW_EXECUTION", "Installing local Ollama engine...", 5);
        await api.streamOnboardingOllamaInstall((ev) => {
          if (ev.event_type === "ollama_status") {
            const pct = Math.max(5, Math.min(95, Math.round(Number(ev.percent ?? 15))));
            setPullState({
              active: true,
              model: "Ollama Runtime",
              percent: pct,
              detail: String(ev.detail ?? "Setting up Ollama runtime..."),
            });
            setCoreState("WORKFLOW_EXECUTION", String(ev.detail ?? "Installing Ollama..."), pct);
          }
        });
      }

      setPullState({ active: true, model: `${tier} tier`, percent: 2, detail: `Downloading ${tier} tier models...` });
      setCoreState("WORKFLOW_EXECUTION", `Downloading local Ollama ${tier} models...`, 5);
      await api.streamOnboardingModelInstall(
        tier,
        undefined,
        (ev) => {
          const job = ev.job as Record<string, unknown> | undefined;
          if (job && typeof job.model_name === "string") {
            const pct = Math.round(Number(job.percent ?? 0));
            setPullState({
              active: true,
              model: job.model_name,
              percent: pct,
              detail: String(job.status_detail ?? `Downloading ${job.model_name}`),
            });
            setCoreState("WORKFLOW_EXECUTION", `Pulling ${job.model_name} (${pct}%)`, pct);
          }
          if (ev.event_type === "complete") {
            setPullState(null);
            setNotice(`Installed ${tier} tier models successfully.`);
            setCoreState("SUCCESS", "Local models ready.");
            void load();
          }
        },
        ctrl.signal,
      );
    } catch (err) {
      setPullState(null);
      setNotice(err instanceof Error ? err.message : "Model installation interrupted.");
    }
  };

  const saveHybrid = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const payload: Json = {
        online_enabled: onlineEnabled,
        provider_url: providerUrl.trim(),
        model: onlineModel.trim(),
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const updated = await api.configureHybrid(payload);
      setApiKey("");
      if (typeof updated?.masked_api_key === "string") setMaskedKey(updated.masked_api_key);
      patchTelemetry({
        connectivityMode: onlineEnabled ? "hybrid" : "local",
        onlineProviderName: onlineEnabled ? onlineModel.trim() : "",
      });
      setNotice("Hybrid / Multi-API provider settings saved.");
      setCoreState("SUCCESS", "AI routing updated.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to save hybrid configuration.");
    }
  };

  const runRedaction = async () => {
    if (!redactSample.trim()) return;
    try {
      const res = await api.previewHybridRedaction(redactSample);
      setRedactPreview(String(res.sanitized_text ?? res.redacted_prompt ?? JSON.stringify(res)));
    } catch {
      setRedactPreview("Redaction preview unavailable.");
    }
  };

  const hw = (profile?.hardware ?? {}) as Record<string, unknown>;
  const ollama = (profile?.ollama ?? {}) as Record<string, unknown>;
  const tiers = (profile?.tiers ?? {}) as Record<string, Record<string, unknown>>;
  const recommended = String(profile?.recommended_tier ?? "standard");
  const installed = Array.isArray(ollama.installed_models)
    ? ollama.installed_models.map(String)
    : Array.isArray(ollama.models)
      ? ollama.models.map(String)
      : telemetry.installedModels;
  const displayRam = hw.ram_gb ?? telemetry.ramGb;
  const displayVram = hw.vram_gb ?? telemetry.vramGb;
  const displayCpu = hw.cpu_count ?? telemetry.cpuCount;
  const hwDetected = Boolean(displayRam);
  const ollamaReady = Boolean(ollama.reachable ?? telemetry.ollamaReachable);
  const hasAnyInstalledModel =
    ollamaReady
    && (installed.length > 0
      || Object.values(tiers).some(
        (t) => Array.isArray(t.models) && Array.isArray(t.missing) && t.models.length > t.missing.length,
      ));
  const allReady = ollamaReady && hasAnyInstalledModel;

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">LOCAL &amp; ONLINE AI ENGINE</p>
          <h1>Model Manager</h1>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <span className={`badge ${ollamaReady ? "badge-emerald" : "badge-amber"}`}>
            {ollamaReady ? "● Ollama Connected" : "○ Ollama Offline"}
          </span>
          <span className={`badge ${onlineEnabled ? "badge-cyan" : ""}`}>
            {onlineEnabled ? "Hybrid Multi-API Active" : "100% Local Mode"}
          </span>
        </div>
      </header>

      {/* 5-Step Luminous Setup Rail (Install -> Launch -> Hardware Detection -> Model Recommendation -> Ready) */}
      <section className="glass-panel omnis-setup-rail" aria-label="Setup readiness steps">
        {[
          { num: "01", label: "Install", status: "done" },
          { num: "02", label: "Launch", status: "done" },
          { num: "03", label: "Hardware Scan", status: hwDetected ? "done" : "active" },
          {
            num: "04",
            label: "Model Tier",
            status: hasAnyInstalledModel ? "done" : hwDetected ? "active" : "pending",
          },
          {
            num: "05",
            label: "Ready",
            status: allReady ? "done" : hasAnyInstalledModel ? "active" : "pending",
          },
        ].map((step) => (
          <div key={step.num} className={`omnis-setup-step ${step.status}`}>
            <small>{step.num}</small>
            <strong>{step.label}</strong>
          </div>
        ))}
      </section>

      {/* Hardware Telemetry Strip */}
      <div className="omnis-grid-4" style={{ marginBottom: 18 }}>
        <div className="glass-panel" style={{ padding: 16 }}>
          <p className="eyebrow">SYSTEM RAM</p>
          <strong style={{ fontSize: 22 }} className="mono">
            {displayRam ? `${String(displayRam)} GB` : "Detecting…"}
          </strong>
        </div>
        <div className="glass-panel" style={{ padding: 16 }}>
          <p className="eyebrow">GPU VRAM</p>
          <strong style={{ fontSize: 22 }} className="mono">
            {Number(displayVram ?? 0) > 0 ? `${String(displayVram)} GB` : "Integrated / CPU"}
          </strong>
        </div>
        <div className="glass-panel" style={{ padding: 16 }}>
          <p className="eyebrow">CPU THREADS</p>
          <strong style={{ fontSize: 22 }} className="mono">
            {displayCpu ? String(displayCpu) : "—"}
          </strong>
        </div>
        <div className="glass-panel glass-panel-gold" style={{ padding: 16 }}>
          <p className="eyebrow">RECOMMENDED TIER</p>
          <strong style={{ fontSize: 22, color: "var(--gold-bright)", textTransform: "capitalize" }}>
            {recommended}
          </strong>
        </div>
      </div>

      {pullState?.active && (
        <div className="glass-panel glass-panel-gold" style={{ padding: 16, marginBottom: 18 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <span>
              <strong>Pulling {pullState.model}</strong> · {pullState.percent}% — {pullState.detail}
            </span>
            <button
              type="button"
              className="btn-glass btn-danger"
              onClick={() => {
                void api.cancelOnboardingModelInstall?.();
                abortRef.current?.abort();
                setPullState(null);
              }}
            >
              Cancel
            </button>
          </div>
          <div className="omnis-progress-track">
            <div className="omnis-progress-fill" style={{ width: `${Math.max(4, pullState.percent)}%` }} />
          </div>
        </div>
      )}

      {notice && <p style={{ margin: "0 0 14px", fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

      {/* 3 Local Hardware Tier Cards */}
      <div className="omnis-grid-3" style={{ marginBottom: 22 }}>
        {["lite", "standard", "plus"].map((key) => {
          const info = tiers[key] ?? {};
          const models = Array.isArray(info.models) ? info.models.map(String) : [];
          const missing = Array.isArray(info.missing) ? info.missing.map(String) : [];
          const isRec = key === recommended;
          return (
            <section key={key} className={`glass-panel ${isRec ? "glass-panel-gold" : ""}`} style={{ padding: 18 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                <strong style={{ fontSize: 15 }}>{TIER_META[key]?.label ?? key}</strong>
                {isRec && <span className="badge badge-gold">Recommended</span>}
              </div>
              <p className="muted" style={{ margin: "0 0 12px", fontSize: 12 }}>{TIER_META[key]?.fit}</p>
              <div style={{ display: "grid", gap: 6, marginBottom: 14 }}>
                {models.map((m) => {
                  const isMissing = !ollamaReady || missing.includes(m) || (installed.length === 0 && missing.length === 0);
                  const statusLabel = !ollamaReady ? "Ollama Offline" : isMissing ? "Not Installed" : "Installed";
                  return (
                    <div key={m} style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                      <code className="mono">{m}</code>
                      <span style={{ color: isMissing ? "var(--amber)" : "var(--emerald)" }}>
                        {statusLabel}
                      </span>
                    </div>
                  );
                })}
              </div>
              <button
                type="button"
                className={isRec ? "btn-gold" : "btn-glass"}
                style={{ width: "100%" }}
                disabled={Boolean(pullState?.active) || (ollamaReady && missing.length === 0 && installed.length > 0)}
                onClick={() => void installTier(key)}
              >
                {!ollamaReady
                  ? `Install Ollama & ${TIER_META[key]?.label ?? key}`
                  : missing.length === 0 && installed.length > 0
                    ? "✓ Tier Ready"
                    : `Install ${missing.length || models.length} Missing Model(s)`}
              </button>
            </section>
          );
        })}
      </div>

      {/* Hybrid / Online Multi-API Shared-Context Routing */}
      <section className="glass-panel" style={{ padding: 20 }}>
        <p className="eyebrow">HYBRID &amp; ONLINE MULTI-API ROUTING (SHARED CONTEXT)</p>
        <h3 style={{ margin: "0 0 6px" }}>Connect Online AI Providers with Privacy Redaction</h3>
        <p className="muted" style={{ margin: "0 0 16px" }}>
          Route optionally to OpenAI, Anthropic, Google Gemini, or OmniRoute-compatible endpoints while keeping one
          unified local OMNIS memory &amp; PII redaction shield.
        </p>

        <form onSubmit={(e) => void saveHybrid(e)} style={{ display: "grid", gap: 12 }}>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={onlineEnabled}
              onChange={(e) => setOnlineEnabled(e.target.checked)}
            />
            Enable Hybrid Online Provider Routing
          </label>
          <div className="omnis-grid-3">
            <input
              className="glass-input"
              aria-label="Provider Base URL"
              placeholder="https://api.openai.com/v1"
              value={providerUrl}
              onChange={(e) => setProviderUrl(e.target.value)}
            />
            <input
              className="glass-input"
              aria-label="Online Model ID"
              placeholder="gpt-4o-mini / claude-3-7-sonnet / gemini-2.5-pro"
              value={onlineModel}
              onChange={(e) => setOnlineModel(e.target.value)}
            />
            <input
              className="glass-input"
              aria-label="API Key"
              type="password"
              placeholder={maskedKey ? `Saved (${maskedKey})` : "Enter provider API key"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <button type="submit" className="btn-gold">Save Routing Config</button>
            <input
              className="glass-input"
              style={{ flex: 1, minWidth: 220 }}
              placeholder="Test PII redaction preview (e.g. Email siva@example.com with sk-12345)"
              value={redactSample}
              onChange={(e) => setRedactSample(e.target.value)}
            />
            <button type="button" className="btn-glass" onClick={() => void runRedaction()}>
              Preview Redaction
            </button>
          </div>
          {redactPreview && (
            <div className="omnis-brain-section mono" style={{ fontSize: 11.5 }}>
              {redactPreview}
            </div>
          )}
        </form>

        {installed.length > 0 && (
          <div style={{ marginTop: 18, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <p className="eyebrow">INSTALLED LOCAL OLLAMA MODELS ({installed.length})</p>
            <div className="omnis-chip-row">
              {installed.map((m) => (
                <span key={m} className="badge badge-cyan mono">{m}</span>
              ))}
            </div>
          </div>
        )}
      </section>

      <OmniRoutePanel />
    </div>
  );
}
