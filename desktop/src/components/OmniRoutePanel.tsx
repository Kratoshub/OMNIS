import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api, type Json } from "../api/client";
import { spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import {
  type ConnectivityMode,
  type OmniRouteConnectionPhase,
  useCoreStore,
} from "../state/core-store";

interface SetupStepItem {
  id: string;
  label: string;
}

interface SetupProgress {
  active: boolean;
  stage: string;
  status: "idle" | "running" | "needs_user_action" | "connected" | "error";
  step_index: number;
  total_steps: number;
  percent: number;
  message: string;
  error: string;
  started_at: string | null;
  updated_at: string | null;
}

interface OmniRouteGuidance {
  title: string;
  summary: string;
  next_action: "wait" | "start_gateway" | "paste_api_key" | "connect_provider" | "ready";
  dashboard_url?: string;
  steps: string[];
}

interface OmniRouteState {
  mode: ConnectivityMode;
  omniroute_url: string;
  omniroute_dashboard_url: string;
  omniroute_reachable: boolean;
  omniroute_auth_required?: boolean;
  has_omniroute_api_key?: boolean;
  omniroute_installed: boolean;
  npm_available: boolean;
  managed_process_running: boolean;
  connection_phase?: OmniRouteConnectionPhase;
  provider_ready?: boolean;
  discovered_models: string[];
  active_gateway_model?: string;
  guidance?: OmniRouteGuidance;
  setup_steps?: SetupStepItem[];
  setup_progress?: SetupProgress;
  log_tail?: string[];
  quota_exhausted: boolean;
  quota_reset_at: string | null;
  fallback_active: boolean;
  fallback_reason: string;
  ponytail_stats: { total_tokens_saved: number; total_pii_redacted: number };
  shared_envelope: {
    envelope_id: string;
    project_id?: string | null;
    project_name: string;
    active_model: string;
    completed_stages: string[];
    handoff_history: Array<{ from_model: string; to_model: string; reason: string; timestamp: string }>;
  };
  synced_workflow?: {
    workflow_id: string;
    project_name: string;
    current_stage: string;
    progress_percent: number;
    model_used: string;
  } | null;
  last_sync_at?: string | null;
  sync_targets?: {
    core: boolean;
    chat: boolean;
    projects: boolean;
    workflow_studio: boolean;
  };
}

const DEFAULT_STEPS: SetupStepItem[] = [
  { id: "checking_environment", label: "Inspect Environment & OmniRoute CLI" },
  { id: "installing_cli", label: "Install OmniRoute Runtime (if needed)" },
  { id: "starting_gateway", label: "Launch Local OmniRoute Gateway (:20128)" },
  { id: "discovering_models", label: "Verify Health & Discover Free-Tier Models" },
  { id: "syncing_ecosystem", label: "Sync Living Core, Projects & Workflow Studio" },
];

export function OmniRoutePanel() {
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const patchTelemetry = useCoreStore((s) => s.patchTelemetry);
  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;

  const [state, setState] = useState<OmniRouteState | null>(null);
  const [plugins, setPlugins] = useState<Json[]>([]);
  const [setupBusy, setSetupBusy] = useState(false);
  const [keyInput, setKeyInput] = useState("");
  const [keyBusy, setKeyBusy] = useState(false);
  const [oauthBusy, setOauthBusy] = useState<string | null>(null);
  const [showLogs, setShowLogs] = useState(false);
  const [notice, setNotice] = useState("");
  const [ponytailInput, setPonytailInput] = useState("");
  const [ponytailResult, setPonytailResult] = useState<Record<string, unknown> | null>(null);

  const prevPhaseRef = useRef<string | null>(null);

  const applyStatusToCore = useCallback(
    (s: OmniRouteState) => {
      const phase = (s.connection_phase ?? (s.omniroute_reachable ? "connected" : "disconnected")) as OmniRouteConnectionPhase;
      const models = Array.isArray(s.discovered_models) ? s.discovered_models : [];
      const activeGwModel = s.active_gateway_model || models[0] || "";
      patchTelemetry({
        connectivityMode: s.mode,
        omnirouteReachable: s.omniroute_reachable,
        omniroutePhase: phase,
        omnirouteModelsCount: models.length,
        omnirouteActiveModel: activeGwModel,
        onlineProviderName:
          s.mode === "online"
            ? phase === "connected"
              ? `OmniRoute · ${activeGwModel || `${models.length} model(s)`}`
              : phase === "starting"
                ? "OmniRoute Booting…"
                : phase === "auth_required"
                  ? "OmniRoute · Link Key"
                  : phase === "awaiting_provider"
                    ? "OmniRoute · Connect Provider"
                    : "OmniRoute · Local Fallback"
            : s.mode === "hybrid"
              ? "Hybrid Paid BYOK"
              : "",
      });

      const prog = s.setup_progress;
      if (prog?.active) {
        setCoreState("WORKFLOW_EXECUTION", prog.message || "Setting up local OmniRoute gateway…", prog.percent);
      } else if (prevPhaseRef.current && prevPhaseRef.current !== "connected" && phase === "connected") {
        setCoreState(
          "SUCCESS",
          `OmniRoute connected & synced (${models.length} model(s)) across Core, Projects & Studio.`,
        );
        setNotice(`Connected! Synced ${models.length} OmniRoute model(s) across Living Core, Projects & Workflow Studio.`);
      } else if (prog?.status === "error" && prevPhaseRef.current === "starting") {
        setCoreState("ERROR", prog.error || prog.message || "OmniRoute setup encountered an issue.");
        setNotice(prog.error || prog.message || "OmniRoute setup failed.");
      }
      prevPhaseRef.current = phase;
    },
    [patchTelemetry, setCoreState],
  );

  const load = useCallback(
    async (forceProbe = false) => {
      try {
        const [st, pls] = await Promise.allSettled([
          api.omnirouteStatus?.(forceProbe),
          api.plugins?.(true),
        ]);
        if (st.status === "fulfilled" && st.value) {
          const s = st.value as unknown as OmniRouteState;
          setState(s);
          applyStatusToCore(s);
          setSetupBusy(Boolean(s.setup_progress?.active));
        }
        if (pls.status === "fulfilled" && Array.isArray(pls.value)) {
          setPlugins(pls.value);
        }
      } catch {
        // preserve last valid state
      }
    },
    [applyStatusToCore],
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  // Live auto-polling:
  // - Every 650ms while guided setup pipeline is actively running (real smooth process loading!)
  // - Every 2500ms while waiting on user to paste API key or finish OAuth provider login
  const setupActive = Boolean(state?.setup_progress?.active);
  const phase: OmniRouteConnectionPhase =
    state?.connection_phase
    ?? (setupActive ? "starting" : state?.omniroute_reachable ? "connected" : "disconnected");

  useEffect(() => {
    if (!setupActive && phase !== "auth_required" && phase !== "awaiting_provider") return;
    const intervalMs = setupActive ? 650 : 2500;
    const timer = window.setInterval(() => {
      void api.omnirouteStatus?.(true)
        .then((res) => {
          if (!res) return;
          const s = res as unknown as OmniRouteState;
          setState(s);
          applyStatusToCore(s);
          setSetupBusy(Boolean(s.setup_progress?.active));
        })
        .catch(() => {});
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [setupActive, phase, applyStatusToCore]);

  // Keep Canonical Shared Context Envelope synced whenever active project changes
  useEffect(() => {
    if (!activeProject) return;
    if (state?.shared_envelope?.project_id === activeProject.id) return;
    void api.syncOmnirouteContext?.({
      project_id: activeProject.id,
      project_name: activeProject.name,
    })
      .then((res) => {
        if (res) {
          const s = res as unknown as OmniRouteState;
          setState(s);
          applyStatusToCore(s);
        }
      })
      .catch(() => {});
  }, [activeProject, state?.shared_envelope?.project_id, applyStatusToCore]);

  const switchMode = async (mode: ConnectivityMode) => {
    setNotice("");
    try {
      const updated = (await api.setOmnirouteMode?.(mode)) as unknown as OmniRouteState | undefined;
      if (updated) {
        setState(updated);
        applyStatusToCore(updated);
      }
      setCoreState("SUCCESS", `Routing switched to ${mode.toUpperCase()} mode.`);
      setNotice(
        mode === "local"
          ? "Local Mode active — 100% offline Ollama."
          : mode === "online"
            ? updated?.connection_phase === "connected"
              ? "Online Free-Tier Mode active — OmniRoute connected & synced with automatic Ollama fallback."
              : "Online Free-Tier Mode selected — follow the guided setup below to connect OmniRoute (Local Ollama remains active as backup)."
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
    setShowLogs(true);
    setCoreState("WORKFLOW_EXECUTION", "Initializing 1-Click local OmniRoute gateway setup…", 10);
    try {
      const res = await api.setupOmniroute?.(true, true);
      if (res?.status) {
        const s = res.status as unknown as OmniRouteState;
        setState(s);
        applyStatusToCore(s);
        if (!s.setup_progress?.active) {
          setSetupBusy(false);
        }
      }
      if (res?.message) setNotice(String(res.message));
    } catch (err) {
      setSetupBusy(false);
      const msg = err instanceof Error ? err.message : "OmniRoute setup failed.";
      setNotice(msg);
      setCoreState("ERROR", msg);
    }
  };

  const handleSaveApiKey = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = keyInput.trim();
    if (!cleaned || keyBusy) return;
    setKeyBusy(true);
    setNotice("");
    setCoreState("MEMORY_RETRIEVAL", "Encrypting OmniRoute local key & verifying models…");
    try {
      const updated = (await api.saveOmnirouteApiKey?.(cleaned)) as unknown as OmniRouteState | undefined;
      if (updated) {
        setState(updated);
        applyStatusToCore(updated);
        setKeyInput("");
        if (updated.connection_phase === "connected") {
          setNotice(`Authenticated & synced ${updated.discovered_models.length} live OmniRoute model(s)!`);
        } else if (updated.connection_phase === "auth_required") {
          setNotice("Key saved, but OmniRoute returned 401 — verify the API key from Dashboard → API Keys.");
        } else if (updated.connection_phase === "awaiting_provider") {
          setNotice("API key verified! Now connect a free-tier provider (Step 2 below) and OMNIS will auto-sync.");
        }
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Unable to save OmniRoute key.");
      setCoreState("ERROR", "Failed to verify OmniRoute key.");
    } finally {
      setKeyBusy(false);
    }
  };

  const handleOAuthConnect = async (providerId: string, label: string) => {
    if (oauthBusy) return;
    setOauthBusy(providerId);
    setNotice("");
    setCoreState("MEMORY_RETRIEVAL", `Opening ${label} sign-in via OmniRoute…`);
    try {
      const res = await api.launchOmnirouteOAuth?.(providerId);
      setNotice(String(res?.message ?? `Opened ${label} sign-in. Complete login in your browser — OMNIS is listening!`));
    } catch (err) {
      setNotice(err instanceof Error ? err.message : `Could not start ${label} login. Use Open Dashboard ↗ instead.`);
    } finally {
      setOauthBusy(null);
    }
  };

  const handleStopGateway = async () => {
    setNotice("");
    try {
      const updated = (await api.stopOmniroute?.()) as unknown as OmniRouteState | undefined;
      if (updated) {
        setState(updated);
        applyStatusToCore(updated);
      }
      setNotice("OmniRoute gateway stopped cleanly. Local Ollama remains active.");
      setCoreState("IDLE", "OmniRoute gateway stopped.");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not stop OmniRoute gateway.");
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
      void load(false);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not update plugin.");
    }
  };

  const steps = state?.setup_steps?.length ? state.setup_steps : DEFAULT_STEPS;
  const progress = state?.setup_progress;
  const activeStepIndex = progress?.step_index ?? 0;
  const progressPct = progress?.percent ?? 0;
  const logTail = state?.log_tail ?? [];
  const dashboardUrl = state?.omniroute_dashboard_url || "http://127.0.0.1:20128/dashboard";
  const discoveredModels = state?.discovered_models ?? [];

  const statusLabel =
    phase === "connected"
      ? "CONNECTED & SYNCED"
      : phase === "starting"
        ? `STARTING · ${progressPct}%`
        : phase === "auth_required"
          ? "LIVE · KEY REQUIRED"
          : phase === "awaiting_provider"
            ? "LIVE · CONNECT PROVIDER"
            : state?.omniroute_installed
              ? "STOPPED"
              : "READY TO INSTALL";

  return (
    <div style={{ display: "grid", gap: 18, marginTop: 18 }} data-testid="omniroute-ponytail-panel">
      {/* 3-Mode Intelligence Router & Guided OmniRoute Gateway */}
      <section className="glass-panel glass-panel-gold" style={{ padding: 22, display: "grid", gap: 16 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
          <div>
            <p className="eyebrow">3-MODE INTELLIGENCE ROUTER · ZERO SERVERS · SHARED CONTEXT HANDOFF</p>
            <h2 style={{ margin: "0 0 4px", fontSize: 18 }}>Local · Online (Free-Tier OmniRoute) · Hybrid (Paid BYOK)</h2>
            <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
              Online mode routes Chat, Project Brain &amp; Workflow Studio across free frontier tiers via local OmniRoute,
              automatically falling back to Ollama with one Canonical Shared Context window.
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

        {notice && (
          <div
            role="status"
            style={{
              padding: "9px 12px",
              borderRadius: 10,
              border: "1px solid rgba(216, 184, 99, 0.28)",
              background: "rgba(216, 184, 99, 0.08)",
              fontSize: 12.2,
              color: "var(--gold-bright)",
            }}
          >
            {notice}
          </div>
        )}

        {/* Animated Multi-Stage Process Loading Screen (visible during active setup OR error recovery) */}
        <AnimatePresence initial={false}>
          {(setupActive || progress?.status === "error") && (
            <motion.div
              key="omniroute-process-loader"
              data-testid="omniroute-setup-loader"
              initial={{ opacity: 0, y: -8, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.985 }}
              transition={{ duration: 0.28, ease: spatialEase }}
              style={{
                padding: 16,
                borderRadius: 14,
                border:
                  progress?.status === "error"
                    ? "1px solid rgba(239, 68, 68, 0.42)"
                    : "1px solid rgba(56, 232, 255, 0.34)",
                background:
                  progress?.status === "error"
                    ? "rgba(239, 68, 68, 0.07)"
                    : "linear-gradient(135deg, rgba(56, 232, 255, 0.07), rgba(216, 184, 99, 0.06))",
                display: "grid",
                gap: 12,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span
                    className={`live-dot ${progress?.status === "error" ? "crimson" : "cyan"}`}
                    style={{ width: 9, height: 9 }}
                  />
                  <div>
                    <strong style={{ fontSize: 13.5, display: "block" }}>
                      {progress?.status === "error"
                        ? "OmniRoute Setup Paused — Action Needed"
                        : "Configuring & Syncing Local OmniRoute Gateway"}
                    </strong>
                    <span className="muted" style={{ fontSize: 12 }}>
                      {progress?.message || "Preparing local OmniRoute engine…"}
                    </span>
                  </div>
                </div>
                <span className="mono badge badge-cyan" style={{ fontSize: 11.5 }}>
                  {progressPct}%
                </span>
              </div>

              {/* Luminous Progress Bar */}
              <div
                style={{
                  height: 6,
                  borderRadius: 999,
                  background: "rgba(255, 255, 255, 0.07)",
                  overflow: "hidden",
                }}
              >
                <motion.div
                  initial={{ width: "8%" }}
                  animate={{ width: `${Math.max(8, progressPct)}%` }}
                  transition={{ duration: 0.35, ease: spatialEase }}
                  style={{
                    height: "100%",
                    borderRadius: 999,
                    background:
                      progress?.status === "error"
                        ? "linear-gradient(90deg, #ef4444, #f59e0b)"
                        : "linear-gradient(90deg, var(--cyan), var(--gold-bright))",
                    boxShadow: "0 0 14px rgba(56, 232, 255, 0.45)",
                  }}
                />
              </div>

              {/* Live 5-Step Process Checklist */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
                  gap: 8,
                }}
              >
                {steps.map((st, idx) => {
                  const stepNum = idx + 1;
                  const done = stepNum < activeStepIndex || (!setupActive && progress?.status === "connected");
                  const current = stepNum === activeStepIndex && setupActive;
                  const errored = stepNum === activeStepIndex && progress?.status === "error";
                  return (
                    <div
                      key={st.id}
                      style={{
                        padding: "8px 10px",
                        borderRadius: 10,
                        border: current
                          ? "1px solid rgba(56, 232, 255, 0.42)"
                          : done
                            ? "1px solid rgba(34, 197, 94, 0.3)"
                            : errored
                              ? "1px solid rgba(239, 68, 68, 0.45)"
                              : "1px solid rgba(255, 255, 255, 0.07)",
                        background: current
                          ? "rgba(56, 232, 255, 0.08)"
                          : done
                            ? "rgba(34, 197, 94, 0.06)"
                            : "rgba(0, 0, 0, 0.24)",
                        display: "flex",
                        alignItems: "center",
                        gap: 8,
                        fontSize: 11.5,
                      }}
                    >
                      <span
                        className="mono"
                        style={{
                          width: 20,
                          height: 20,
                          borderRadius: "50%",
                          display: "inline-flex",
                          alignItems: "center",
                          justifyContent: "center",
                          flexShrink: 0,
                          fontSize: 10.5,
                          fontWeight: 700,
                          background: done
                            ? "rgba(34, 197, 94, 0.2)"
                            : current
                              ? "rgba(56, 232, 255, 0.2)"
                              : errored
                                ? "rgba(239, 68, 68, 0.2)"
                                : "rgba(255, 255, 255, 0.06)",
                          color: done
                            ? "var(--emerald)"
                            : current
                              ? "var(--cyan)"
                              : errored
                                ? "var(--crimson)"
                                : "var(--text-muted)",
                        }}
                      >
                        {done ? "✓" : errored ? "!" : stepNum}
                      </span>
                      <span style={{ color: current || done ? "var(--text-primary)" : "var(--text-muted)" }}>
                        {st.label}
                      </span>
                    </div>
                  );
                })}
              </div>

              {logTail.length > 0 && (
                <div>
                  <button
                    type="button"
                    className="omnis-btn-subtle"
                    style={{ fontSize: 11, padding: "2px 6px", marginBottom: showLogs ? 6 : 0 }}
                    onClick={() => setShowLogs((v) => !v)}
                  >
                    {showLogs ? "▾ Hide Live Gateway Output" : `▸ Show Live Gateway Output (${logTail.length} lines)`}
                  </button>
                  {showLogs && (
                    <pre
                      className="mono"
                      style={{
                        margin: 0,
                        padding: 10,
                        borderRadius: 10,
                        background: "rgba(3, 5, 10, 0.85)",
                        border: "1px solid rgba(255, 255, 255, 0.08)",
                        fontSize: 10.8,
                        color: "var(--text-secondary)",
                        maxHeight: 130,
                        overflowY: "auto",
                        whiteSpace: "pre-wrap",
                      }}
                    >
                      {logTail.join("\n")}
                    </pre>
                  )}
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Interactive Guided Connection Journey (when Gateway is LIVE and awaiting API key or provider login) */}
        <AnimatePresence initial={false}>
          {(phase === "auth_required" || phase === "awaiting_provider") && !setupActive && (
            <motion.div
              key="omniroute-guided-steps"
              data-testid="omniroute-guided-onboarding"
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.25, ease: spatialEase }}
              style={{
                padding: 16,
                borderRadius: 14,
                border: "1px solid rgba(216, 184, 99, 0.36)",
                background: "linear-gradient(135deg, rgba(216, 184, 99, 0.08), rgba(56, 232, 255, 0.05))",
                display: "grid",
                gap: 12,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <div>
                  <p className="eyebrow" style={{ margin: "0 0 2px", color: "var(--gold-bright)" }}>
                    GUIDED CONNECTION · AUTO-SYNC LISTENING
                  </p>
                  <strong style={{ fontSize: 14 }}>
                    {state?.guidance?.title || "Finish Connecting OmniRoute"}
                  </strong>
                  <p className="muted" style={{ margin: "3px 0 0", fontSize: 12 }}>
                    {state?.guidance?.summary}
                  </p>
                </div>
                <span className="badge badge-cyan" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <span className="live-dot cyan" /> Auto-detecting every 2.5s
                </span>
              </div>

              {/* 3-Step Visual Progress Row */}
              <div style={{ display: "grid", gap: 8 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                  <span className="badge badge-emerald">✓ Step 1</span>
                  <span>Local OmniRoute Gateway is LIVE on 127.0.0.1:20128</span>
                </div>

                <div style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12 }}>
                  <span className="badge badge-gold">→ Step 2</span>
                  <div style={{ display: "grid", gap: 8, flex: 1 }}>
                    {(state?.guidance?.steps ?? []).map((line, i) => (
                      <span key={i} className="muted" style={{ lineHeight: 1.45 }}>
                        {i + 1}. {line}
                      </span>
                    ))}

                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                      <button
                        type="button"
                        className="btn-gold"
                        onClick={() => window.open(dashboardUrl, "_blank", "noopener,noreferrer")}
                      >
                        Open OmniRoute Dashboard ↗
                      </button>
                      <button
                        type="button"
                        className="btn-glass"
                        disabled={oauthBusy !== null}
                        onClick={() => void handleOAuthConnect("gemini", "Google Gemini")}
                      >
                        {oauthBusy === "gemini" ? "Opening Gemini…" : "Connect Google Gemini"}
                      </button>
                      <button
                        type="button"
                        className="btn-glass"
                        disabled={oauthBusy !== null}
                        onClick={() => void handleOAuthConnect("copilot", "GitHub Copilot")}
                      >
                        {oauthBusy === "copilot" ? "Opening Copilot…" : "Connect GitHub Copilot"}
                      </button>
                      <button
                        type="button"
                        className="btn-glass"
                        disabled={oauthBusy !== null}
                        onClick={() => void handleOAuthConnect("codex", "OpenAI Codex")}
                      >
                        {oauthBusy === "codex" ? "Opening Codex…" : "Connect Codex"}
                      </button>
                    </div>

                    {phase === "auth_required" && (
                      <form
                        onSubmit={(e) => void handleSaveApiKey(e)}
                        style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 2 }}
                      >
                        <input
                          type="password"
                          className="glass-input"
                          style={{ flex: "1 1 240px", fontSize: 12 }}
                          placeholder="Paste OmniRoute Local API Key (from Dashboard → API Keys)…"
                          aria-label="OmniRoute Local API Key"
                          value={keyInput}
                          onChange={(e) => setKeyInput(e.target.value)}
                        />
                        <button
                          type="submit"
                          className="btn-gold"
                          disabled={keyBusy || !keyInput.trim()}
                        >
                          {keyBusy ? "Verifying…" : "Connect & Verify Key"}
                        </button>
                      </form>
                    )}
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                  <span className="badge badge-cyan">○ Step 3</span>
                  <span className="muted">
                    Auto-syncing Living Core, Project Brain ({activeProject?.name || "Active Workspace"}) &amp; Workflow Studio once models appear…
                  </span>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Live OmniRoute Status & Ecosystem Sync Grid */}
        <div className="omnis-grid-2" style={{ gap: 12 }}>
          <div className="omnis-brain-section">
            <header>
              <span>OmniRoute Free-Tier Gateway</span>
              <b>{statusLabel}</b>
            </header>
            <div className="omnis-chip-row" style={{ marginBottom: 10 }}>
              <span
                className={`badge ${
                  phase === "connected"
                    ? "badge-emerald"
                    : state?.omniroute_reachable
                      ? "badge-cyan"
                      : "badge-gold"
                }`}
              >
                {phase === "connected"
                  ? "● Connected (:20128)"
                  : state?.omniroute_reachable
                    ? "● Gateway Live (:20128)"
                    : "○ Local Fallback Active"}
              </span>
              <span className="badge badge-cyan mono">
                {discoveredModels.length} gateway model(s)
              </span>
            </div>

            {discoveredModels.length > 0 && (
              <div className="omnis-chip-row" style={{ marginBottom: 10 }}>
                {discoveredModels.slice(0, 6).map((m) => (
                  <span key={m} className="badge badge-emerald mono" style={{ fontSize: 10.5 }}>
                    {m}
                  </span>
                ))}
                {discoveredModels.length > 6 && (
                  <span className="badge badge-gold mono" style={{ fontSize: 10.5 }}>
                    +{discoveredModels.length - 6} more
                  </span>
                )}
              </div>
            )}

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn-gold"
                disabled={setupBusy}
                onClick={() => void handleOneClickSetup()}
              >
                {setupBusy
                  ? `Setting up OmniRoute (${progressPct}%)…`
                  : state?.omniroute_reachable
                    ? "↻ Re-Sync OmniRoute"
                    : "✦ 1-Click Setup & Start OmniRoute"}
              </button>
              {state?.omniroute_reachable && (
                <>
                  <button
                    type="button"
                    className="btn-glass"
                    onClick={() => window.open(dashboardUrl, "_blank", "noopener,noreferrer")}
                  >
                    Open Dashboard ↗
                  </button>
                  <button
                    type="button"
                    className="btn-glass"
                    onClick={() => void handleStopGateway()}
                  >
                    Stop
                  </button>
                </>
              )}
            </div>

            {/* Live Ecosystem Sync Strip (Core · Projects · Workflow Studio · Chat) */}
            <div
              data-testid="omniroute-ecosystem-sync"
              style={{
                marginTop: 10,
                paddingTop: 10,
                borderTop: "1px solid rgba(255, 255, 255, 0.07)",
                display: "flex",
                gap: 6,
                flexWrap: "wrap",
                alignItems: "center",
              }}
            >
              <span className="eyebrow" style={{ margin: 0, fontSize: 9.5 }}>SYNCED:</span>
              <span className="badge badge-emerald" style={{ fontSize: 10 }}>✓ Living Core</span>
              <span className="badge badge-emerald" style={{ fontSize: 10 }}>✓ Chat Waterfall</span>
              <span
                className={`badge ${state?.shared_envelope?.project_name ? "badge-emerald" : "badge-gold"}`}
                style={{ fontSize: 10 }}
              >
                {state?.shared_envelope?.project_name
                  ? `✓ Project: ${state.shared_envelope.project_name}`
                  : "○ Project Ready"}
              </span>
              <span className="badge badge-emerald" style={{ fontSize: 10 }}>
                ✓ Workflow Studio
                {state?.synced_workflow?.current_stage
                  ? ` (${state.synced_workflow.current_stage})`
                  : ""}
              </span>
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
            <p className="muted" style={{ margin: "0 0 8px", fontSize: 11.5 }}>
              Active Context:{" "}
              <strong style={{ color: "var(--text-primary)" }}>
                {state?.shared_envelope?.project_name || activeProject?.name || "General Workspace"}
              </strong>{" "}
              · Active Model:{" "}
              <span className="mono" style={{ color: "var(--cyan)" }}>
                {state?.shared_envelope?.active_model || "local"}
              </span>
            </p>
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
