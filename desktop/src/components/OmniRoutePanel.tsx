import { useEffect, useState } from "react";
import { api, type Json } from "../api/client";
import { type ConnectivityMode, useCoreStore } from "../state/core-store";

interface OmniRouteState {
  mode: ConnectivityMode;
  omniroute_url: string;
  omniroute_dashboard_url: string;
  omniroute_reachable: boolean;
  omniroute_installed: boolean;
  npm_available: boolean;
  managed_process_running: boolean;
  discovered_models: string[];
  quota_exhausted: boolean;
  quota_reset_at: string | null;
  fallback_active: boolean;
  fallback_reason: string;
  ponytail_stats: { total_tokens_saved: number; total_pii_redacted: number };
  shared_envelope: {
    envelope_id: string;
    project_name: string;
    active_model: string;
    completed_stages: string[];
    handoff_history: Array<{ from_model: string; to_model: string; reason: string; timestamp: string }>;
  };
}

export function OmniRoutePanel() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const patchTelemetry = useCoreStore((s) => s.patchTelemetry);

  const [state, setState] = useState<OmniRouteState | null>(null);
  const [plugins, setPlugins] = useState<Json[]>([]);
  const [setupBusy, setSetupBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [ponytailInput, setPonytailInput] = useState("");
  const [ponytailResult, setPonytailResult] = useState<Record<string, unknown> | null>(null);

  const load = async () => {
    try {
      const [st, pls] = await Promise.allSettled([
        api.omnirouteStatus?.(),
        api.plugins?.(true),
      ]);
      if (st.status === "fulfilled" && st.value) {
        const s = st.value as unknown as OmniRouteState;
        setState(s);
        patchTelemetry({ connectivityMode: s.mode });
      }
      if (pls.status === "fulfilled" && Array.isArray(pls.value)) {
        setPlugins(pls.value);
      }
    } catch {
      // keep existing
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const switchMode = async (mode: ConnectivityMode) => {
    setNotice("");
    try {
      const updated = (await api.setOmnirouteMode?.(mode)) as unknown as OmniRouteState | undefined;
      if (updated) {
        setState(updated);
        patchTelemetry({
          connectivityMode: updated.mode,
          onlineProviderName:
            updated.mode === "online"
              ? (updated.omniroute_reachable ? "OmniRoute Free-Tier" : "Setup OmniRoute")
              : updated.mode === "hybrid"
                ? "Hybrid Paid BYOK"
                : "",
        });
      }
      setCoreState("SUCCESS", `Routing switched to ${mode.toUpperCase()} mode.`);
      setNotice(
        mode === "local"
          ? "Local Mode active — 100% offline Ollama."
          : mode === "online"
            ? "Online Free-Tier Mode active — uses OmniRoute with automatic Local Ollama fallback."
            : "Hybrid Paid BYOK Mode active — uses your encrypted paid keys + local PII redaction.",
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not change routing mode.");
    }
  };

  const handleOneClickSetup = async () => {
    if (setupBusy) return;
    setSetupBusy(true);
    setNotice("");
    setCoreState("WORKFLOW_EXECUTION", "Setting up and connecting local OmniRoute gateway...");
    try {
      const res = await api.setupOmniroute?.();
      if (res?.status) setState(res.status as unknown as OmniRouteState);
      setNotice(String(res?.message ?? "OmniRoute setup complete."));
      setCoreState(res?.ok ? "SUCCESS" : "IDLE", String(res?.message ?? "OmniRoute checked."));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "OmniRoute setup failed.");
      setCoreState("ERROR", "OmniRoute setup failed.");
    } finally {
      setSetupBusy(false);
    }
  };

  const handlePonytailPreview = async () => {
    if (!ponytailInput.trim()) return;
    try {
      const res = await api.ponytailPreview?.(ponytailInput);
      if (res) setPonytailResult(res as Record<string, unknown>);
    } catch {
      setNotice("Ponytail preview unavailable.");
    }
  };

  const togglePlugin = async (pluginId: string, enabled: boolean) => {
    try {
      await api.configurePlugin(pluginId, { enabled });
      setNotice(`Plugin "${pluginId}" ${enabled ? "enabled" : "disabled"}.`);
      void load();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not update plugin.");
    }
  };

  return (
    <div style={{ display: "grid", gap: 18, marginTop: 18 }} data-testid="omniroute-ponytail-panel">
      {/* 3-Mode Intelligence Router & 1-Click OmniRoute Gateway */}
      <section className="glass-panel glass-panel-gold" style={{ padding: 22, display: "grid", gap: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div>
            <p className="eyebrow">3-MODE INTELLIGENCE ROUTER · ZERO SERVERS · SHARED CONTEXT HANDOFF</p>
            <h2 style={{ margin: "0 0 4px", fontSize: 18 }}>Local · Online (Free-Tier OmniRoute) · Hybrid (Paid BYOK)</h2>
            <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
              Online mode routes Chat &amp; Workflow Studio across free frontier tiers via local OmniRoute, automatically falling back to Ollama with one Canonical Shared Context window.
            </p>
          </div>
          <div className="omnis-mode-group" role="group" aria-label="3-mode intelligence router">
            {(
              [
                ["local", "Local (Ollama)"],
                ["online", "Online (Free-Tier)"],
                ["hybrid", "Hybrid (Paid BYOK)"],
              ] as Array<[ConnectivityMode, string]>
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                className={`omnis-mode-btn ${(state?.mode ?? "local") === m ? "active" : ""}`}
                onClick={() => void switchMode(m)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {notice && <p style={{ margin: 0, fontSize: 12.5, color: "var(--gold-bright)" }}>{notice}</p>}

        {/* Live OmniRoute Status & 1-Click Setup */}
        <div className="omnis-grid-2" style={{ gap: 12 }}>
          <div className="omnis-brain-section">
            <header>
              <span>OmniRoute Free-Tier Gateway</span>
              <b>{state?.omniroute_reachable ? "LIVE" : state?.omniroute_installed ? "STOPPED" : "READY TO INSTALL"}</b>
            </header>
            <div className="omnis-chip-row" style={{ marginBottom: 8 }}>
              <span className={`badge ${state?.omniroute_reachable ? "badge-emerald" : "badge-gold"}`}>
                {state?.omniroute_reachable ? "● Connected (:20128)" : "○ Local Fallback Active"}
              </span>
              <span className="badge badge-cyan mono">
                {state?.discovered_models?.length ?? 0} gateway model(s)
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn-gold"
                disabled={setupBusy}
                onClick={() => void handleOneClickSetup()}
              >
                {setupBusy
                  ? "Setting up OmniRoute…"
                  : state?.omniroute_reachable
                    ? "↻ Re-Sync OmniRoute"
                    : "✦ 1-Click Setup & Start OmniRoute"}
              </button>
              {state?.omniroute_reachable && state.omniroute_dashboard_url && (
                <button
                  type="button"
                  className="btn-glass"
                  onClick={() => window.open(state.omniroute_dashboard_url, "_blank", "noopener,noreferrer")}
                >
                  Open Dashboard ↗
                </button>
              )}
            </div>
            {state?.fallback_active && state.fallback_reason && (
              <p className="muted" style={{ margin: "8px 0 0", fontSize: 11.5, color: "var(--gold-bright)" }}>
                {state.fallback_reason}
              </p>
            )}
          </div>

          {/* Canonical Shared Context Handoff Envelope & Ponytail Stats */}
          <div className="omnis-brain-section">
            <header>
              <span>Ponytail Compression &amp; Shared Context Envelope</span>
              <b>{state?.ponytail_stats?.total_tokens_saved ?? 0} tokens saved</b>
            </header>
            <div className="omnis-chip-row" style={{ marginBottom: 8 }}>
              <span className="badge badge-cyan mono">
                Envelope: {(state?.shared_envelope?.envelope_id ?? "init").slice(0, 8)}
              </span>
              <span className="badge badge-emerald">
                {state?.ponytail_stats?.total_pii_redacted ?? 0} PII redacted
              </span>
              <span className="badge badge-gold">
                {state?.shared_envelope?.handoff_history?.length ?? 0} seamless handoff(s)
              </span>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              <input
                className="glass-input"
                style={{ flex: 1, fontSize: 11.5 }}
                placeholder="Test Ponytail compression + PII redaction…"
                value={ponytailInput}
                onChange={(e) => setPonytailInput(e.target.value)}
              />
              <button type="button" className="btn-glass" onClick={() => void handlePonytailPreview()}>
                Compress
              </button>
            </div>
            {ponytailResult && (
              <p className="mono" style={{ margin: "6px 0 0", fontSize: 11, color: "var(--cyan)" }}>
                Saved {String(ponytailResult.saved_percent ?? 0)}% tokens ({String(ponytailResult.original_tokens_est ?? 0)} →{" "}
                {String(ponytailResult.compressed_tokens_est ?? 0)}) · PII scrubbed: {String(ponytailResult.pii_redacted_count ?? 0)}
              </p>
            )}
          </div>
        </div>
      </section>

      {/* Modular Plugin Manager (app/plugins) */}
      <section className="glass-panel" style={{ padding: 20, display: "grid", gap: 12 }} data-testid="plugin-manager-section">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <p className="eyebrow">MODULAR EXTENSIONS · PERMISSION-GATED</p>
            <h3 style={{ margin: 0, fontSize: 16 }}>OMNIS Plugin Manager</h3>
          </div>
          <span className="badge badge-gold">{plugins.length} Registered</span>
        </div>
        {plugins.length > 0 ? (
          <div className="omnis-grid-2" style={{ gap: 10 }}>
            {plugins.map((p) => {
              const id = String(p.id ?? p.name ?? "");
              const enabled = Boolean(p.enabled);
              return (
                <div
                  key={id}
                  style={{
                    padding: "10px 12px",
                    borderRadius: 10,
                    border: "1px solid var(--border)",
                    background: "rgba(255,255,255,0.02)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 10,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <strong style={{ fontSize: 13 }}>{String(p.name ?? id)}</strong>
                    <span className="muted" style={{ display: "block", fontSize: 11.5 }}>
                      {String(p.description ?? "OMNIS modular plugin")}
                    </span>
                  </div>
                  <button
                    type="button"
                    className={enabled ? "btn-gold" : "btn-glass"}
                    style={{ padding: "5px 10px", fontSize: 11, flexShrink: 0 }}
                    onClick={() => void togglePlugin(id, !enabled)}
                  >
                    {enabled ? "Enabled" : "Enable"}
                  </button>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="muted" style={{ margin: 0 }}>Core plugins loading from runtime registry.</p>
        )}
      </section>
    </div>
  );
}
