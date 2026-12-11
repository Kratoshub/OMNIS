import { useEffect, useState } from "react";
import { api, apiBaseUrl, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" && !Array.isArray(v) ? (v as Rec) : {});
const asArr = (v: unknown): Rec[] => (Array.isArray(v) ? v.map(asRec) : []);

export function AutonomousWorkflowCard({
  workflow: initialWorkflow,
  onUpdated,
}: {
  workflow: Rec;
  onUpdated?: (wf: Rec) => void;
}) {
  const [wf, setWf] = useState<Rec>(initialWorkflow);
  const [busyAction, setBusyAction] = useState("");
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    setWf(initialWorkflow);
  }, [initialWorkflow]);

  const wfId = String(wf.id ?? "");
  const objective = String(wf.objective ?? "Autonomous Objective");
  const projectName = wf.project_name ? String(wf.project_name) : "";
  const state = String(wf.state ?? "RUNNING");
  const currentStage = String(wf.current_stage ?? "Planning");
  const currentSubtask = String(wf.current_subtask ?? "");
  const progress = Number(wf.progress_percent ?? 0);
  const recommendedModel = String(wf.recommended_model ?? "Offline Scaffold");
  const activeModel = String(wf.active_model ?? recommendedModel);
  const tasksComplete = Number(wf.tasks_complete ?? 0);
  const tasksRemaining = Number(wf.tasks_remaining ?? 0);
  const successRate = Number(wf.success_rate ?? 100);
  const errorsDetected = Number(wf.errors_detected ?? 0);
  const errorsFixed = Number(wf.errors_fixed ?? 0);
  const startedDisplay = String(wf.started_display ?? wf.started_at ?? "");
  const startedAtRaw = typeof wf.started_at === "string" ? wf.started_at : "";
  const updatedAtRaw = typeof wf.updated_at === "string" ? wf.updated_at : "";
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    if (state !== "RUNNING") return;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [state]);

  const formatStopwatch = (totalSeconds: number): string => {
    const secs = Math.max(0, Math.floor(totalSeconds));
    if (secs < 60) return `${secs}s`;
    if (secs < 3600) return `${Math.floor(secs / 60)}m ${String(secs % 60).padStart(2, "0")}s`;
    const hrs = Math.floor(secs / 3600);
    const mins = Math.floor((secs % 3600) / 60);
    return `${hrs}h ${String(mins).padStart(2, "0")}m ${String(secs % 60).padStart(2, "0")}s`;
  };

  const workedForDisplay = (() => {
    const startMs = startedAtRaw ? Date.parse(startedAtRaw) : Number.NaN;
    if (!Number.isNaN(startMs)) {
      const endMs = state === "RUNNING"
        ? nowMs
        : (updatedAtRaw && !Number.isNaN(Date.parse(updatedAtRaw)) ? Date.parse(updatedAtRaw) : nowMs);
      return formatStopwatch((endMs - startMs) / 1000);
    }
    if (typeof wf.worked_for_display === "string" && wf.worked_for_display) return wf.worked_for_display;
    return "0s";
  })();
  const deadlineBreached = Boolean(wf.deadline_breached);
  const blockerReason = wf.blocker_reason ? String(wf.blocker_reason) : "";

  const stages = asArr(wf.stages);
  const modelDecisions = asArr(wf.model_decisions);
  const validationRuns = asArr(wf.validation_runs);
  const repairHistory = asArr(wf.repair_history);
  const proactiveUpdates = asArr(wf.proactive_updates);
  const pluginExecutions = asArr(wf.plugin_executions);
  const artifacts = Array.isArray(wf.artifacts) ? (wf.artifacts as Json[]).map(String) : [];
  const synthesisBlueprint = wf.synthesis_blueprint && typeof wf.synthesis_blueprint === "object"
    ? asRec(wf.synthesis_blueprint)
    : null;
  const stage1Obj = synthesisBlueprint ? asRec(synthesisBlueprint.stage_1_objective) : null;
  const stage2Arch = synthesisBlueprint ? asRec(synthesisBlueprint.stage_2_architecture) : null;
  const interfaceContract = synthesisBlueprint ? asRec(synthesisBlueprint.interface_contract) : null;
  const uiPack = wf.ui_pack && typeof wf.ui_pack === "object" ? asRec(wf.ui_pack) : null;
  const activeUiTheme = String(uiPack?.theme ?? stage2Arch?.ui_theme ?? "");
  const generationMode = String(
    wf.generation_mode ?? (synthesisBlueprint ? "ai_synthesis" : "offline_scaffold"),
  );
  const aiSynthesisActive = generationMode === "ai_synthesis";
  const scaffoldDomain = wf.scaffold_domain ? String(wf.scaffold_domain) : "";
  const provenanceNotice = wf.provenance_notice ? String(wf.provenance_notice) : "";
  const generationType = String(wf.generation_type ?? (aiSynthesisActive ? "Full Stack Application" : "Offline Domain Scaffold"));
  const architectureSummary = String(wf.architecture_summary ?? (aiSynthesisActive ? "Frontend + Backend + Database" : "Deterministic Local Template"));
  const modelUsed = String(wf.model_used ?? (aiSynthesisActive ? activeModel : "None (Offline Scaffold)"));
  const isFullstack = Boolean(wf.is_fullstack);
  const projectId = wf.project_id ? String(wf.project_id) : "";
  const liveAppUrl = typeof wf.live_app_url === "string" && wf.live_app_url ? wf.live_app_url : "";
  const liveAppRunning = Boolean(wf.live_app_running);
  const pagesList = Array.isArray(wf.pages) ? wf.pages : [];
  const endpointsList = Array.isArray(wf.endpoints) ? wf.endpoints : [];

  const launchLiveFullstackApp = async (restart = false) => {
    if (!projectId) return;
    setBusyAction(restart ? "restart-app" : "start-app");
    setActionError("");
    try {
      const res = await api.startLiveApp?.(projectId, restart);
      const url = res && typeof res.url === "string" ? res.url : "";
      if (url) {
        setWf((prev) => ({ ...prev, live_app_running: true, live_app_url: url, live_app_port: res?.port }));
        window.open(url, "_blank", "noopener,noreferrer");
      }
      await useAppStore.getState().refresh?.();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to start live full-stack app");
    } finally {
      setBusyAction("");
    }
  };

  const stopLiveFullstackApp = async () => {
    if (!projectId) return;
    setBusyAction("stop-app");
    setActionError("");
    try {
      await api.stopLiveApp?.(projectId);
      setWf((prev) => ({ ...prev, live_app_running: false, live_app_url: null, live_app_port: null }));
      await useAppStore.getState().refresh?.();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to stop live full-stack app");
    } finally {
      setBusyAction("");
    }
  };
  const livePreviewUrl = typeof wf.live_preview_url === "string" && wf.live_preview_url
    ? `${apiBaseUrl}${wf.live_preview_url}`
    : "";
  const liveScreenshotUrl = typeof wf.live_screenshot_url === "string" && wf.live_screenshot_url
    ? `${apiBaseUrl}${wf.live_screenshot_url}?v=${encodeURIComponent(String(wf.updated_at ?? ""))}`
    : "";

  const latestValidation = validationRuns.at(-1);
  const latestGates = latestValidation ? asRec(latestValidation.gates) : {};

  const runControl = async (op: "pause" | "resume" | "cancel") => {
    if (!wfId) return;
    setBusyAction(op);
    setActionError("");
    try {
      let next: Json | undefined;
      if (op === "pause") next = await api.pauseAutonomousWorkflow?.(wfId);
      else if (op === "resume") next = await api.resumeAutonomousWorkflow?.(wfId);
      else next = await api.cancelAutonomousWorkflow?.(wfId);
      if (next && typeof next === "object") {
        const updated = asRec(next);
        setWf(updated);
        onUpdated?.(updated);
      }
      await useAppStore.getState().refresh?.();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Workflow control failed");
    } finally {
      setBusyAction("");
    }
  };

  return (
    <section className="awf-card" aria-label="Workflow Progress Center">
      <div className="awf-header">
        <div>
          <span className="eyebrow">
            AUTONOMOUS EXECUTION ENGINE{projectName ? ` · WORKSPACE: ${projectName.toUpperCase()}` : ""}
          </span>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 6 }}>
            <span
              className={`tag ${aiSynthesisActive ? "" : "amber"}`}
              data-testid="workflow-generation-mode"
              title={provenanceNotice || "Live local coding model synthesis"}
            >
              {aiSynthesisActive
                ? "AI Synthesis Mode"
                : `Offline Scaffold Mode${scaffoldDomain ? ` · ${scaffoldDomain.replace(/_/g, " ")}` : ""}`}
            </span>
            <span className="tag" data-testid="workflow-generation-type">{generationType}</span>
            <small className="muted" data-testid="workflow-provenance-meta">
              Generated Using: <code>{modelUsed}</code> · Architecture: <strong>{architectureSummary}</strong>
              {pagesList.length > 0 ? ` · ${pagesList.length} pages` : ""}
              {endpointsList.length > 0 ? ` · ${endpointsList.length} API routes` : ""}
            </small>
            {isFullstack && projectId && (
              <span style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                <button
                  type="button"
                  className="primary-button"
                  style={{ padding: "5px 10px", fontSize: 11 }}
                  disabled={Boolean(busyAction)}
                  onClick={() => void launchLiveFullstackApp(false)}
                >
                  {busyAction === "start-app"
                    ? "Starting Server…"
                    : liveAppRunning && liveAppUrl
                      ? `Open Live Full-Stack App (${liveAppUrl}) ↗`
                      : "Launch Full-Stack App ↗"}
                </button>
                {liveAppRunning && (
                  <>
                    <button
                      type="button"
                      className="secondary-button"
                      style={{ padding: "4px 8px", fontSize: 11 }}
                      disabled={Boolean(busyAction)}
                      onClick={() => void launchLiveFullstackApp(true)}
                    >
                      Restart
                    </button>
                    <button
                      type="button"
                      className="secondary-button"
                      style={{ padding: "4px 8px", fontSize: 11 }}
                      disabled={Boolean(busyAction)}
                      onClick={() => void stopLiveFullstackApp()}
                    >
                      Stop
                    </button>
                  </>
                )}
              </span>
            )}
          </div>
          <h3>{objective}</h3>
        </div>
        <div className="awf-header-right">
          {state === "COMPLETED" && isFullstack && projectId ? (
            <button
              type="button"
              className="primary-button awf-open-app-btn"
              disabled={Boolean(busyAction)}
              onClick={() => void launchLiveFullstackApp(false)}
            >
              {busyAction === "start-app" ? "Starting Server…" : "🚀 Open Live App ↗"}
            </button>
          ) : livePreviewUrl && state === "COMPLETED" ? (
            <a
              href={livePreviewUrl}
              target="_blank"
              rel="noreferrer"
              className="primary-button awf-open-app-btn"
            >
              🚀 Open Live App ↗
            </a>
          ) : null}
          <span className={`awf-state-badge ${state.toLowerCase()}`}>{state.replace(/_/g, " ")}</span>
          <strong className="awf-percent">{progress}%</strong>
        </div>
      </div>

      <div
        className="awf-progress-track"
        role="progressbar"
        aria-label="Workflow completion percentage"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
      >
        <div className="awf-progress-fill" style={{ width: `${Math.min(100, Math.max(0, progress))}%` }} />
      </div>

      {stages.length > 0 && (
        <div className="awf-stage-rail" aria-label="Execution stages">
          {stages.map((st) => {
            const stName = String(st.name ?? "");
            const stPct = Number(st.target_percent ?? 0);
            const stStatus = String(st.status ?? "pending");
            return (
              <div key={stName} className={`awf-stage-step ${stStatus}`}>
                <b>{stName}</b>
                <small>{stPct}% · {String(st.recommended_model ?? "")}</small>
              </div>
            );
          })}
        </div>
      )}

      {deadlineBreached && (
        <div className="awf-breach-banner" role="alert">
          <strong>Workflow exceeded estimated completion time.</strong>
          <span>
            Current status: {currentStage} ({progress}%) · Blocker: {blockerReason || "Extended verification"} · Worked for: {workedForDisplay}
          </span>
        </div>
      )}

      <div className="awf-metrics-grid">
        <div className="awf-metric">
          <span>Current Stage</span>
          <strong>{currentStage}</strong>
          <small>{currentSubtask}</small>
        </div>
        <div className="awf-metric">
          <span>Model Being Used</span>
          <strong>{activeModel}</strong>
          <small>{generationMode === "offline_scaffold" ? "Offline deterministic scaffold" : "Active local Ollama model"}</small>
        </div>
        <div className="awf-metric">
          <span>Task Progress</span>
          <strong>{tasksComplete} complete · {tasksRemaining} remaining</strong>
          <small>{artifacts.length} workspace file(s) generated</small>
        </div>
        <div className="awf-metric">
          <span>Self-Healing & Quality</span>
          <strong>{successRate}% success rate</strong>
          <small>Errors detected: {errorsDetected} · Errors fixed: {errorsFixed}</small>
        </div>
      </div>

      <div className="awf-eta-strip" aria-label="Workflow stopwatch">
        <span>Started: <b>{startedDisplay}</b></span>
        <span data-testid="workflow-worked-for">
          Worked for: <b>{workedForDisplay}</b>{state === "COMPLETED" ? " (Completed)" : state === "RUNNING" ? " · running…" : ""}
        </span>
        <div className="awf-controls">
          {state === "RUNNING" && (
            <button type="button" className="secondary-button" disabled={!!busyAction} onClick={() => void runControl("pause")}>
              Pause
            </button>
          )}
          {(state === "PAUSED" || state === "AWAITING_APPROVAL") && (
            <button type="button" className="primary-button" disabled={!!busyAction} onClick={() => void runControl("resume")}>
              {state === "AWAITING_APPROVAL" ? "Approve & Continue" : "Resume"}
            </button>
          )}
          {state !== "COMPLETED" && state !== "CANCELLED" && (
            <button type="button" className="secondary-button" disabled={!!busyAction} onClick={() => void runControl("cancel")}>
              Cancel
            </button>
          )}
        </div>
      </div>

      {Object.keys(latestGates).length > 0 && (
        <div className="awf-gates-row" aria-label="Validation gates">
          {Object.entries(latestGates).map(([gateKey, gateVal]) => {
            const g = asRec(gateVal);
            const gStatus = String(g.status ?? "PASS");
            return (
              <span key={gateKey} className={`awf-gate-pill ${gStatus.toLowerCase()}`}>
                {gateKey.replace(/_/g, " ")}: <b>{gStatus}</b>
              </span>
            );
          })}
          {activeUiTheme && (
            <span className="awf-gate-pill pass">
              UI Pack: <b>{activeUiTheme}</b>
            </span>
          )}
        </div>
      )}

      {stage1Obj && (
        <div className="awf-subpanel awf-synthesis-panel" aria-label="Synthesized project blueprint">
          <strong>
            8-Stage Synthesis Blueprint · <code>{String(stage1Obj.application_type ?? "bespoke_app")}</code> ({String(stage1Obj.business_domain ?? "")})
          </strong>
          {Array.isArray(stage1Obj.user_requirements) && stage1Obj.user_requirements.length > 0 && (
            <div className="awf-gates-row" style={{ marginTop: 6 }}>
              {(stage1Obj.user_requirements as unknown[]).slice(0, 5).map((req, idx) => (
                <span key={`req-${idx}`} className="plugin-scope-pill">{String(req)}</span>
              ))}
            </div>
          )}
          {interfaceContract && Array.isArray(interfaceContract.required_dom_ids) && (
            <small style={{ display: "block", marginTop: 6, color: "#94a3b8" }}>
              Locked DOM Contract IDs: {(interfaceContract.required_dom_ids as unknown[]).map((id) => `#${String(id)}`).join(", ")}
            </small>
          )}
        </div>
      )}

      {liveScreenshotUrl && state === "COMPLETED" && (
        <div className="awf-subpanel awf-preview-box" aria-label="Live browser verification preview">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong>Verified Browser Render Snapshot</strong>
            {livePreviewUrl && (
              <a href={livePreviewUrl} target="_blank" rel="noreferrer" className="text-link" style={{ margin: 0, padding: 0 }}>
                Launch interactive app in browser ↗
              </a>
            )}
          </div>
          <img
            src={liveScreenshotUrl}
            alt={`Verified browser preview of ${objective}`}
            className="awf-preview-img"
            loading="eager"
          />
        </div>
      )}

      {repairHistory.length > 0 && (
        <div className="awf-subpanel" aria-label="Self-healing repair log">
          <strong>Self-Healing Repair History</strong>
          <ul>
            {repairHistory.map((rep, idx) => (
              <li key={`rep-${idx}`}>
                <span>{String(rep.patch_summary)}</span>
                <b className="awf-gate-pill pass">{String(rep.outcome)}</b>
              </li>
            ))}
          </ul>
        </div>
      )}

      {pluginExecutions.length > 0 && (
        <div className="awf-subpanel" aria-label="Plugin execution chain">
          <strong>OS Plugin Execution & Verification Proof ({pluginExecutions.length} capabilities run)</strong>
          <ul className="awf-mini-list">
            {pluginExecutions.map((pe, idx) => {
              const ev = asRec(pe.evidence);
              const proofNote = ev.commit_sha
                ? `Git SHA: ${String(ev.commit_sha)}`
                : ev.screenshot_path
                  ? `Snapshot: ${String(ev.screenshot_path)}`
                  : ev.tables
                    ? `DB tables: ${(ev.tables as unknown[]).map(String).join(", ")}`
                    : ev.dockerfile_sha256
                      ? `Dockerfile sha256: ${String(ev.dockerfile_sha256)}`
                      : `Verified (${Number(pe.latency_ms ?? 0)} ms)`;
              return (
                <li key={String(pe.id ?? `pe-${idx}`)}>
                  <span>
                    <b>{String(pe.plugin_id)}.{String(pe.action_name)}</b> · <small>{proofNote}</small>
                  </span>
                  <b className={`awf-gate-pill ${String(pe.status).toLowerCase() === "success" ? "pass" : "fail"}`}>
                    {String(pe.status)}
                  </b>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {modelDecisions.length > 0 && (
        <details className="awf-details">
          <summary>Multi-Model Routing Decisions ({modelDecisions.length} stage assignments)</summary>
          <ul className="awf-mini-list">
            {modelDecisions.map((md, idx) => (
              <li key={`md-${idx}`}>
                <b>{String(md.stage)}</b> → <code>{String(md.recommended_model)}</code>
                <small>{String(md.rationale ?? "")}</small>
              </li>
            ))}
          </ul>
        </details>
      )}

      {proactiveUpdates.length > 0 && (
        <div className="awf-subpanel" aria-label="Proactive status updates">
          <strong>Proactive Status Stream</strong>
          <ul className="awf-mini-list">
            {proactiveUpdates.map((up, idx) => (
              <li key={String(up.id ?? idx)}>
                <span>{String(up.message)}</span>
                <small>{Number(up.progress_percent ?? 0)}%</small>
              </li>
            ))}
          </ul>
        </div>
      )}

      {actionError && <p className="inline-action-error" role="alert">{actionError}</p>}
    </section>
  );
}
