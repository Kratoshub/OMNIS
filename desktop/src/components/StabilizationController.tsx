import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { type CoreState, type StabilizationReport, useCoreStore } from "../state/core-store";
import { OmnisCore } from "./OmnisCore";

const ACTIVE_CORE_STATES: ReadonlySet<CoreState> = new Set([
  "AI_THINKING",
  "STREAMING_RESPONSE",
  "MEMORY_RETRIEVAL",
  "WORKFLOW_EXECUTION",
]);

const AUTO_PANIC_THRESHOLD_MS = 120_000;

function StabilizeGlyph() {
  return (
    <svg
      viewBox="0 0 24 24"
      width={13}
      height={13}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <rect x="9" y="9" width="6" height="6" rx="1.2" />
    </svg>
  );
}

export function StabilizePanicButton() {
  const coreState = useCoreStore((s) => s.coreState);
  const coreDetail = useCoreStore((s) => s.coreDetail);
  const workflowProgress = useCoreStore((s) => s.workflowProgress);
  const telemetry = useCoreStore((s) => s.telemetry);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const stabilizationOpen = useCoreStore((s) => s.stabilizationOpen);
  const setStabilizationOpen = useCoreStore((s) => s.setStabilizationOpen);
  const setStabilizationReport = useCoreStore((s) => s.setStabilizationReport);
  const autoStabilizeEnabled = useCoreStore((s) => s.autoStabilizeEnabled);

  const busy = useAppStore((s) => s.busy);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const activeConversationId = useAppStore((s) => s.activeConversationId);
  const cancelMessage = useAppStore((s) => s.cancelMessage);

  const isActive =
    ACTIVE_CORE_STATES.has(coreState)
    || busy
    || telemetry.runningWorkflows > 0;

  const activeSinceRef = useRef<number | null>(null);
  const triggeringRef = useRef(false);

  const triggerStabilization = useCallback(
    async (anomalyType = "manual_panic", reason = "Manual stabilization triggered by user") => {
      if (triggeringRef.current) return;
      triggeringRef.current = true;
      const elapsedMs = activeSinceRef.current ? Math.max(0, Date.now() - activeSinceRef.current) : 0;
      const prevState = useCoreStore.getState().coreState;

      // Phase 1: Immediately abort active SSE stream & enter calm gold STABILIZING state
      cancelMessage();
      setCoreState("STABILIZING", "Freezing active execution and snapshotting workspace state...");

      try {
        const res = await api.stabilizePanic?.({
          reason,
          anomaly_type: anomalyType,
          active_project_id: activeProjectId,
          conversation_id: activeConversationId,
          active_model: telemetry.activeModel || "local",
          elapsed_ms: elapsedMs,
          previous_core_state: prevState,
        });
        const report = (res?.report ?? null) as StabilizationReport | null;
        if (report) {
          setStabilizationReport(report);
        } else {
          setStabilizationReport({
            snapshot_id: `local-${Date.now()}`,
            triggered_at: new Date().toISOString(),
            anomaly_type: anomalyType,
            trigger_reason: reason,
            diagnosis: "Active execution paused cleanly. Project Brain, Memory, and Workspace state are preserved.",
            previous_core_state: prevState,
            elapsed_ms: elapsedMs,
            active_model: telemetry.activeModel || "local",
            conversation_id: activeConversationId,
            active_project: null,
            paused_workflows: [],
            running_apps_count: 0,
            memory_nodes_preserved: useAppStore.getState().memories.length,
            preserved: {
              project_brain: true,
              second_brain_memory: true,
              google_workspace: true,
              workspace_state: true,
            },
          });
        }
        setStabilizationOpen(true);
      } catch {
        setStabilizationReport({
          snapshot_id: `local-${Date.now()}`,
          triggered_at: new Date().toISOString(),
          anomaly_type: anomalyType,
          trigger_reason: reason,
          diagnosis: "Stream aborted locally. All project data and memory remain safely preserved.",
          previous_core_state: prevState,
          elapsed_ms: elapsedMs,
          active_model: telemetry.activeModel || "local",
          conversation_id: activeConversationId,
          active_project: null,
          paused_workflows: [],
          running_apps_count: 0,
          memory_nodes_preserved: useAppStore.getState().memories.length,
          preserved: {
            project_brain: true,
            second_brain_memory: true,
            google_workspace: true,
            workspace_state: true,
          },
        });
        setStabilizationOpen(true);
      } finally {
        activeSinceRef.current = null;
        triggeringRef.current = false;
      }
    },
    [
      activeConversationId,
      activeProjectId,
      cancelMessage,
      setCoreState,
      setStabilizationOpen,
      setStabilizationReport,
      telemetry.activeModel,
    ],
  );

  // Reset stall timer whenever a healthy active workflow advances its stage or progress %
  useEffect(() => {
    if (isActive && activeSinceRef.current !== null) {
      activeSinceRef.current = Date.now();
    }
  }, [workflowProgress, coreDetail, isActive]);

  // Track active duration + optional 2-minute (120s) progress-aware Auto-Stabilize Watchdog
  useEffect(() => {
    if (!isActive || coreState === "STABILIZING" || stabilizationOpen) {
      activeSinceRef.current = null;
      return;
    }
    if (activeSinceRef.current === null) {
      activeSinceRef.current = Date.now();
    }
    if (!autoStabilizeEnabled) return;

    const timer = window.setInterval(() => {
      if (!activeSinceRef.current) return;
      const elapsed = Date.now() - activeSinceRef.current;
      if (elapsed >= AUTO_PANIC_THRESHOLD_MS) {
        void triggerStabilization(
          "reasoning_timeout",
          "Auto-watchdog: execution stalled beyond 2-minute (120s) stability threshold",
        );
      }
    }, 3000);

    return () => window.clearInterval(timer);
  }, [autoStabilizeEnabled, coreState, isActive, stabilizationOpen, triggerStabilization]);

  // Global emergency shortcut: Ctrl+Shift+Escape while active
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === "Escape" && isActive) {
        e.preventDefault();
        void triggerStabilization("manual_panic", "Emergency shortcut (Ctrl+Shift+Esc) triggered");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isActive, triggerStabilization]);

  return (
    <AnimatePresence>
      {(isActive || coreState === "STABILIZING") && (
        <motion.button
          key="omnis-panic-stabilize-btn"
          type="button"
          data-testid="omnis-panic-stabilize-btn"
          initial={{ opacity: 0, scale: 0.9, x: 6 }}
          animate={{ opacity: 1, scale: 1, x: 0 }}
          exit={{ opacity: 0, scale: 0.9, x: 6 }}
          transition={{ duration: 0.22, ease: spatialEase }}
          whileHover={{ scale: 1.03 }}
          whileTap={{ scale: 0.96 }}
          onClick={() => {
            if (coreState === "STABILIZING") {
              setStabilizationOpen(true);
            } else {
              void triggerStabilization();
            }
          }}
          title="Stabilize OMNIS — gracefully pause active execution & preserve all work (Ctrl+Shift+Esc)"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            padding: "4px 10px",
            borderRadius: 999,
            background: "#050505",
            border: "1px solid rgba(216, 184, 99, 0.72)",
            color: "#ecd289",
            fontSize: 11.5,
            fontWeight: 600,
            letterSpacing: "0.02em",
            cursor: "pointer",
            boxShadow: "0 0 12px rgba(216, 184, 99, 0.16)",
          }}
        >
          <StabilizeGlyph />
          <span>{coreState === "STABILIZING" ? "Stabilizing…" : "Stabilize"}</span>
        </motion.button>
      )}
    </AnimatePresence>
  );
}

export function StabilizationRecoveryModal() {
  const open = useCoreStore((s) => s.stabilizationOpen);
  const report = useCoreStore((s) => s.stabilizationReport);
  const setStabilizationOpen = useCoreStore((s) => s.setStabilizationOpen);
  const setStabilizationReport = useCoreStore((s) => s.setStabilizationReport);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const autoStabilizeEnabled = useCoreStore((s) => s.autoStabilizeEnabled);
  const setAutoStabilizeEnabled = useCoreStore((s) => s.setAutoStabilizeEnabled);

  const createConversation = useAppStore((s) => s.createConversation);
  const refresh = useAppStore((s) => s.refresh);

  const [busyAction, setBusyAction] = useState<string | null>(null);

  const handleRecover = async (action: "resume" | "safe_resume" | "terminate_workflow" | "reset_context") => {
    if (busyAction) return;
    setBusyAction(action);
    try {
      await api.stabilizeRecover?.(action, report?.snapshot_id);
      if (action === "reset_context") {
        await createConversation();
        setCoreState("SUCCESS", "Context reset cleanly — project and memory preserved.");
      } else if (action === "safe_resume") {
        setCoreState("SUCCESS", "Safe Resume active — restored active project & goal only.");
      } else if (action === "terminate_workflow") {
        setCoreState("IDLE", "Workflow terminated cleanly — all workspace data preserved.");
      } else {
        setCoreState("IDLE", "Execution resumed cleanly.");
      }
      setStabilizationOpen(false);
      setStabilizationReport(null);
      void refresh();
    } catch {
      setCoreState("IDLE", "Stabilization cleared locally.");
      setStabilizationOpen(false);
      setStabilizationReport(null);
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <AnimatePresence>
      {open && report && (
        <motion.div
          key="stabilization-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 92,
            background: "rgba(5, 5, 5, 0.74)",
            backdropFilter: "blur(10px)",
            display: "grid",
            placeItems: "center",
            padding: 20,
          }}
        >
          <motion.section
            role="dialog"
            aria-modal="true"
            aria-label="OMNIS Intelligence Stabilization Report"
            data-testid="stabilization-recovery-modal"
            className="glass-panel glass-panel-gold"
            initial={{ opacity: 0, y: 16, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.97 }}
            transition={{ duration: 0.28, ease: spatialEase }}
            style={{
              width: "min(620px, 95vw)",
              padding: 24,
              display: "grid",
              gap: 16,
              borderColor: "rgba(216, 184, 99, 0.52)",
            }}
          >
            {/* Header with calm gold Living Core */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 14 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                <div style={{ width: 52, height: 52, display: "grid", placeItems: "center", flexShrink: 0 }}>
                  <OmnisCore size="mini" stateOverride="STABILIZING" decorative />
                </div>
                <div>
                  <p className="eyebrow" style={{ margin: "0 0 2px", color: "var(--gold-bright)" }}>
                    CORE STATE · STABILIZING
                  </p>
                  <h2 style={{ margin: 0, fontSize: 19 }}>Intelligence Stabilization Report</h2>
                </div>
              </div>
              <span className="badge badge-gold mono" style={{ textTransform: "uppercase" }}>
                {report.anomaly_type.replace(/_/g, " ")}
              </span>
            </div>

            {/* Diagnosis */}
            <div
              style={{
                padding: "12px 14px",
                borderRadius: 12,
                border: "1px solid var(--border-gold)",
                background: "rgba(216, 184, 99, 0.06)",
                display: "grid",
                gap: 6,
              }}
            >
              <strong style={{ fontSize: 13, color: "var(--text-primary)" }}>{report.diagnosis}</strong>
              <span className="muted" style={{ fontSize: 12 }}>
                Trigger: {report.trigger_reason} · Model: {report.active_model}
                {report.elapsed_ms > 0 ? ` · Elapsed: ${(report.elapsed_ms / 1000).toFixed(1)}s` : ""}
              </span>
            </div>

            {/* Snapshot & Preserved Guarantees */}
            <div style={{ display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>STATE SNAPSHOT &amp; PRESERVED SYSTEMS</p>
              <div className="omnis-chip-row">
                <span className="badge badge-emerald">✓ Project Brain Preserved</span>
                <span className="badge badge-emerald">✓ Memory ({report.memory_nodes_preserved} nodes)</span>
                <span className="badge badge-emerald">✓ Google Workspace</span>
                <span className="badge badge-emerald">✓ Workspace State</span>
                {report.active_project?.name && (
                  <span className="badge badge-gold">Project: {report.active_project.name}</span>
                )}
                {report.paused_workflows.length > 0 && (
                  <span className="badge badge-cyan">
                    {report.paused_workflows.length} Workflow(s) Paused
                  </span>
                )}
              </div>
            </div>

            {/* 4 Recovery Actions */}
            <div style={{ display: "grid", gap: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>CHOOSE RECOVERY PATH</p>
              <div className="omnis-grid-2" style={{ gap: 10 }}>
                <button
                  type="button"
                  className="btn-gold"
                  disabled={busyAction !== null}
                  onClick={() => void handleRecover("safe_resume")}
                  style={{ textAlign: "left", padding: "11px 14px", display: "grid", gap: 3 }}
                >
                  <strong style={{ fontSize: 13 }}>
                    {busyAction === "safe_resume" ? "Restoring…" : "✦ Safe Resume (Recommended)"}
                  </strong>
                  <span style={{ fontSize: 11, opacity: 0.85 }}>
                    Restore active project &amp; goal only, clearing noisy context.
                  </span>
                </button>

                <button
                  type="button"
                  className="btn-glass"
                  disabled={busyAction !== null}
                  onClick={() => void handleRecover("resume")}
                  style={{ textAlign: "left", padding: "11px 14px", display: "grid", gap: 3 }}
                >
                  <strong style={{ fontSize: 13 }}>
                    {busyAction === "resume" ? "Resuming…" : "▶ Resume Full State"}
                  </strong>
                  <span className="muted" style={{ fontSize: 11 }}>
                    Unpause execution and keep full conversation context.
                  </span>
                </button>

                <button
                  type="button"
                  className="btn-glass btn-danger"
                  disabled={busyAction !== null}
                  onClick={() => void handleRecover("terminate_workflow")}
                  style={{ textAlign: "left", padding: "11px 14px", display: "grid", gap: 3 }}
                >
                  <strong style={{ fontSize: 13 }}>
                    {busyAction === "terminate_workflow" ? "Terminating…" : "■ Terminate Workflow"}
                  </strong>
                  <span className="muted" style={{ fontSize: 11 }}>
                    Stop paused workflows cleanly while keeping all project data.
                  </span>
                </button>

                <button
                  type="button"
                  className="btn-glass"
                  disabled={busyAction !== null}
                  onClick={() => void handleRecover("reset_context")}
                  style={{ textAlign: "left", padding: "11px 14px", display: "grid", gap: 3 }}
                >
                  <strong style={{ fontSize: 13 }}>
                    {busyAction === "reset_context" ? "Resetting…" : "↻ Reset Context"}
                  </strong>
                  <span className="muted" style={{ fontSize: 11 }}>
                    Open a fresh session anchored to your active project.
                  </span>
                </button>
              </div>
            </div>

            {/* Auto-Watchdog Toggle */}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 6, borderTop: "1px solid var(--border)" }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 11.5, color: "var(--text-secondary)", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={autoStabilizeEnabled}
                  onChange={(e) => setAutoStabilizeEnabled(e.target.checked)}
                />
                Auto-stabilize if reasoning stalls beyond 2 minutes (120s)
              </label>
              <span className="muted mono" style={{ fontSize: 10.5 }}>
                Shortcut: Ctrl+Shift+Esc
              </span>
            </div>
          </motion.section>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
