import { FormEvent, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api, getApiBaseUrl, type ChatAttachment, type Json } from "../api/client";
import { glassCardVariants } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { DataAnalysisSkillPanel } from "../components/DataAnalysisSkillPanel";

const NINE_STAGES = [
  { key: "idea", num: "01", label: "Idea" },
  { key: "plan", num: "02", label: "Plan" },
  { key: "architecture", num: "03", label: "Architecture" },
  { key: "database", num: "04", label: "Database" },
  { key: "backend", num: "05", label: "Backend" },
  { key: "frontend", num: "06", label: "Frontend" },
  { key: "testing", num: "07", label: "Testing" },
  { key: "verification", num: "08", label: "Verification" },
  { key: "launch", num: "09", label: "Launch" },
];

const BLUEPRINTS = [
  { name: "FoundryOS", brief: "Build a Startup Operating System with teams, projects, milestones, funding rounds, and live KPI metrics." },
  { name: "CampusHub", brief: "Build a University Management Platform with departments, courses, faculty, student enrollments, and GPA analytics." },
  { name: "NovaStore", brief: "Build a full-stack E-Commerce Storefront with product catalog, inventory stock, cart, and order tracking." },
  { name: "MedFlow", brief: "Build a Hospital Operations Platform with doctors, patients, appointments, wards, and discharge metrics." },
];

async function encodeBase64(file: File): Promise<ChatAttachment> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => {
      const s = String(r.result ?? "");
      resolve({ name: file.name, content_base64: s.includes(",") ? s.slice(s.indexOf(",") + 1) : s });
    };
    r.onerror = () => reject(new Error(`Unable to read ${file.name}`));
    r.readAsDataURL(file);
  });
}

export function WorkflowStudioPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const refresh = useAppStore((s) => s.refresh);
  const setActiveProject = useAppStore((s) => s.setActiveProject);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const triggerKeystrokePulse = useCoreStore((s) => s.triggerKeystrokePulse);
  const telemetry = useCoreStore((s) => s.telemetry);

  const [projectName, setProjectName] = useState("");
  const [brief, setBrief] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [workflows, setWorkflows] = useState<Json[]>([]);
  const [launching, setLaunching] = useState(false);
  const [actionBusyId, setActionBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [activeSkill, setActiveSkill] = useState<"builder" | "data">("builder");
  const [upgradeTargetId, setUpgradeTargetId] = useState<string | null>(null);
  const [upgradePrompt, setUpgradePrompt] = useState("");
  const [upgradeStatusMap, setUpgradeStatusMap] = useState<Record<string, string>>({});
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const n = params.get("name");
    const b = params.get("brief");
    const sk = params.get("skill");
    const st = location.state as { googleContext?: string } | null;
    if (sk === "data" || sk === "analysis") setActiveSkill("data");
    else if (sk === "builder") setActiveSkill("builder");
    if (n) setProjectName(n);
    if (b) setBrief(b);
    else if (st?.googleContext) {
      setBrief((prev) => (prev ? `${prev}\n\n${st.googleContext}` : st.googleContext ?? ""));
    }
  }, [location.search, location.state]);

  const loadWorkflows = async () => {
    try {
      const list = await api.autonomousWorkflows?.(40);
      if (Array.isArray(list)) setWorkflows(list);
    } catch {
      // Keep current list on transient offline state
    }
  };

  const handleUpgradeWorkflow = async (wfId: string, name: string) => {
    const clean = upgradePrompt.trim();
    if (clean.length < 3 || !api.upgradeAutonomousWorkflow) return;
    setActionBusyId(`${wfId}:upgrade`);
    setError("");
    setCoreState("AI_THINKING", `Upgrading ${name} with live AI synthesis…`);
    try {
      const res = await api.upgradeAutonomousWorkflow(wfId, clean);
      const files = Array.isArray(res?.files_updated) ? (res.files_updated as string[]).join(", ") : "project files";
      const mdl = String(res?.model_used ?? "AI");
      setUpgradeStatusMap((prev) => ({
        ...prev,
        [wfId]: `✓ Upgraded (${files}) via ${mdl} — click Launch App to preview`,
      }));
      setUpgradePrompt("");
      setUpgradeTargetId(null);
      setCoreState("SUCCESS", `Upgraded ${name} successfully.`);
      await loadWorkflows();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to upgrade ${name}.`);
      setCoreState("ERROR", `Upgrade failed for ${name}.`);
    } finally {
      setActionBusyId(null);
    }
  };

  const hasRunningWorkflow = workflows.some((w) => String(w.state ?? "") === "RUNNING");

  useEffect(() => {
    void loadWorkflows();
    const timer = window.setInterval(() => void loadWorkflows(), hasRunningWorkflow ? 2200 : 5000);
    return () => window.clearInterval(timer);
  }, [hasRunningWorkflow]);

  useEffect(() => {
    if (!hasRunningWorkflow) return;
    const t = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [hasRunningWorkflow]);

  // Sync active workflow progress directly into the Living Core's outer progress arc!
  const activeWf = workflows.find((w) => ["RUNNING", "PAUSED", "AWAITING_APPROVAL"].includes(String(w.state ?? ""))) ?? workflows[0];
  const activePct = Number(activeWf?.progress_percent ?? 0);
  const activeWfState = String(activeWf?.state ?? "");

  useEffect(() => {
    if (activeWfState === "RUNNING") {
      setCoreState(
        "WORKFLOW_EXECUTION",
        `${String(activeWf?.project_name ?? "Build")} · ${String(activeWf?.current_stage ?? "Synthesizing")} (${activePct}%)`,
        activePct,
      );
    } else if (activeWfState === "AWAITING_APPROVAL") {
      setCoreState("AWAITING_APPROVAL", "Workflow paused at verification / approval gate.");
    }
  }, [activeWfState, activePct, activeWf?.project_name, activeWf?.current_stage, setCoreState]);

  const handleLaunch = async (e: FormEvent) => {
    e.preventDefault();
    const trimmedBrief = brief.trim();
    const trimmedName = projectName.trim();
    if ((!trimmedBrief && files.length === 0) || launching) return;
    setLaunching(true);
    setError("");
    setCoreState("WORKFLOW_EXECUTION", `Starting ${trimmedName || "autonomous build"}...`, 8);
    try {
      const attachments = files.length ? await Promise.all(files.map(encodeBase64)) : undefined;
      const created = await api.startAutonomousWorkflow(
        trimmedBrief || `Build ${trimmedName || "attached specification"}`,
        {
          run_async: true,
          project_name: trimmedName || undefined,
          project_brief: trimmedBrief || undefined,
          attachments,
        },
      );
      setProjectName("");
      setBrief("");
      setFiles([]);
      if (created && typeof created === "object") {
        setWorkflows((prev) => [created, ...prev.filter((w) => w.id !== created.id)]);
      }
      await refresh();
      await loadWorkflows();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch workflow.");
      setCoreState("ERROR", "Workflow launch failed.");
    } finally {
      setLaunching(false);
    }
  };

  const handleWorkflowControl = async (wfId: string, action: "pause" | "resume" | "cancel") => {
    if (actionBusyId) return;
    setActionBusyId(`${wfId}:${action}`);
    setError("");
    try {
      const updated =
        action === "pause"
          ? await api.pauseAutonomousWorkflow(wfId)
          : action === "resume"
            ? await api.resumeAutonomousWorkflow(wfId)
            : await api.cancelAutonomousWorkflow(wfId);
      if (updated && typeof updated === "object") {
        setWorkflows((prev) => prev.map((w) => (String(w.id ?? "") === wfId ? updated : w)));
      }
      if (action === "pause") {
        setCoreState("IDLE", "Workflow paused cleanly — click Resume anytime to continue.");
      } else if (action === "resume") {
        setCoreState("WORKFLOW_EXECUTION", "Resuming autonomous build pipeline…");
      } else {
        setCoreState("IDLE", "Workflow cancelled cleanly.");
      }
      await loadWorkflows();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Could not ${action} workflow.`);
    } finally {
      setActionBusyId(null);
    }
  };

  const handleDeleteWorkflow = async (wfId: string, label: string) => {
    if (actionBusyId) return;
    if (!window.confirm(`Delete workflow "${label}" from Workflow Studio?`)) return;
    setActionBusyId(`${wfId}:delete`);
    setError("");
    try {
      await api.deleteAutonomousWorkflow?.(wfId);
      setWorkflows((prev) => prev.filter((w) => String(w.id ?? "") !== wfId));
      setCoreState("IDLE", `Removed workflow "${label}".`);
      await Promise.allSettled([refresh(), loadWorkflows()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete workflow.");
    } finally {
      setActionBusyId(null);
    }
  };

  const launchLiveApp = async (wf: Json) => {
    const projectId = String(wf.project_id ?? "");
    if (!projectId) return;
    const baseUrl = getApiBaseUrl().replace(/\/+$/, "");
    const previewPath = String(wf.live_preview_url ?? `/system/projects/${projectId}/preview/index.html`);
    const previewUrl = previewPath.startsWith("http") ? previewPath : `${baseUrl}${previewPath.startsWith("/") ? "" : "/"}${previewPath}`;

    // Static / HTML5 canvas / frontend-only apps (e.g. 2048 game) launch directly via static preview
    if (wf.is_fullstack === false && wf.live_preview_url) {
      window.open(previewUrl, "_blank", "noopener,noreferrer");
      return;
    }

    setError("");
    try {
      const res = await api.startLiveApp?.(projectId);
      const url = String((res as Record<string, unknown> | undefined)?.url ?? "");
      if (url) window.open(url, "_blank", "noopener,noreferrer");
      await loadWorkflows();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      if (msg.includes("backend/server.py")) {
        window.open(previewUrl, "_blank", "noopener,noreferrer");
        return;
      }
      setError(msg || "Unable to start live application.");
    }
  };

  const stageStatusFor = (index: number): string => {
    if (!activeWf) return "pending";
    if (activeWfState === "COMPLETED") return "completed";
    const threshold = Math.round(((index + 1) / NINE_STAGES.length) * 100);
    const prevThreshold = Math.round((index / NINE_STAGES.length) * 100);
    if (activePct >= threshold) return "completed";
    if (activePct >= prevThreshold && activeWfState === "RUNNING") return "running";
    if (activeWfState === "FAILED" && activePct >= prevThreshold) return "failed";
    return "pending";
  };

  const beamFillWidthPct = (() => {
    if (!activeWf) return 0;
    if (activeWfState === "COMPLETED") return 89;
    return Math.min(89, Math.max(4, Math.round(activePct * 0.89)));
  })();

  return (
    <div className="omnis-page-container">
      <header className="omnis-page-header">
        <div>
          <p className="eyebrow">AUTONOMOUS SYNTHESIS ENGINE</p>
          <h1>Workflow Studio</h1>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button
            type="button"
            className={`badge ${
              telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
                ? "badge-cyan"
                : telemetry.connectivityMode === "online"
                  ? "badge-gold"
                  : "badge-emerald"
            }`}
            style={{ cursor: "pointer" }}
            onClick={() => navigate("/models")}
            title="Inspect or configure OmniRoute / Local routing"
          >
            {telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
              ? `● Online · OmniRoute (${telemetry.omnirouteModelsCount})`
              : telemetry.connectivityMode === "online"
                ? "○ Online · Local Fallback (Setup ↗)"
                : telemetry.connectivityMode === "hybrid"
                  ? "● Hybrid BYOK"
                  : "● Local Ollama"}
          </button>
          <span className="badge badge-gold">{workflows.length} Workflows</span>
          <span className="badge badge-emerald">
            {workflows.filter((w) => w.state === "COMPLETED").length} Verified
          </span>
        </div>
      </header>

      {/* Top-Level Studio Skills Switcher */}
      <section
        className="glass-panel"
        aria-label="Workflow Studio Skills"
        data-testid="studio-skills-section"
        style={{
          padding: "12px 16px",
          marginBottom: 16,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 14,
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <span
            className="eyebrow"
            style={{
              margin: 0,
              letterSpacing: "0.14em",
              color: "var(--gold-bright)",
              paddingRight: 12,
              borderRight: "1px solid var(--border)",
            }}
          >
            SKILLS
          </span>
          <div role="tablist" aria-label="Studio Skills" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              role="tab"
              aria-selected={activeSkill === "builder"}
              data-testid="studio-skill-builder"
              className={activeSkill === "builder" ? "btn-gold" : "btn-glass"}
              style={{
                padding: "7px 14px",
                fontSize: 12.5,
                display: "inline-flex",
                alignItems: "center",
                gap: 7,
              }}
              onClick={() => setActiveSkill("builder")}
            >
              <span>✦</span>
              <span>Application Builder</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeSkill === "data"}
              data-testid="studio-skill-data"
              className={activeSkill === "data" ? "btn-gold" : "btn-glass"}
              style={{
                padding: "7px 14px",
                fontSize: 12.5,
                display: "inline-flex",
                alignItems: "center",
                gap: 7,
              }}
              onClick={() => setActiveSkill("data")}
            >
              <span>◫</span>
              <span>Data Analysis</span>
            </button>
          </div>
        </div>
        <span className="muted" style={{ fontSize: 11.5 }}>
          {activeSkill === "builder"
            ? "9-stage full-stack synthesis · Live verification · Local launch"
            : "Local schema profiling · Verified read-only SQL · Branded PDF export"}
        </span>
      </section>

      <AnimatePresence mode="wait">
        {activeSkill === "builder" ? (
          <motion.div
            key="skill-builder"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            style={{ display: "grid", gap: 16 }}
          >
      {/* Luminous Gold 9-Stage Timeline Beam ("From idea to application.") */}
      <section className="glass-panel glass-panel-gold omnis-gold-beam-card" aria-label="9-stage build journey">
        <div className="omnis-gold-beam-header">
          <div>
            <p className="eyebrow" style={{ marginBottom: 2 }}>FROM IDEA TO APPLICATION</p>
            <span className="muted" style={{ fontSize: 12 }}>
              {activeWf
                ? `${String(activeWf.project_name ?? "Active Build")} · ${String(activeWf.current_stage ?? activeWfState)} (${activePct}%)`
                : "9-stage deterministic & AI-synthesized full-stack pipeline"}
            </span>
          </div>
          <span className="mono" style={{ fontSize: 11, color: "var(--gold-bright)" }}>
            {activeWf ? `${activePct}%` : "READY"}
          </span>
        </div>

        <div className="omnis-gold-beam-track">
          <div className="omnis-gold-beam-rail" aria-hidden="true" />
          <div
            className="omnis-gold-beam-fill"
            aria-hidden="true"
            style={{ width: `${beamFillWidthPct}%` }}
          />
          {NINE_STAGES.map((st, idx) => {
            const stStatus = !activeWf && idx === 0 ? "running" : stageStatusFor(idx);
            return (
              <div key={st.key} className={`omnis-beam-stage ${stStatus}`} data-stage={st.key}>
                <span className="omnis-beam-label">{st.label}</span>
                <span className="omnis-beam-node" aria-hidden="true" />
              </div>
            );
          })}
        </div>
      </section>

      <div className="omnis-two-col">
        {/* Left: Launch New Synthesis Studio */}
        <section className="glass-panel glass-panel-gold" style={{ padding: 20 }}>
          <p className="eyebrow">NEW FULL-STACK SYNTHESIS</p>
          <h3 style={{ margin: "0 0 8px", fontSize: 16 }}>Idea → Verified Live App</h3>
          <p className="muted" style={{ margin: "0 0 14px", lineHeight: 1.5 }}>
            OMNIS extracts domain entities, generates SQLAlchemy + FastAPI + Web UI, verifies locked acceptance tests,
            and launches locally.
          </p>

          <form onSubmit={(e) => void handleLaunch(e)} style={{ display: "grid", gap: 10 }}>
            <input
              className="glass-input"
              placeholder="Project Name (e.g. FoundryOS, CampusHub)"
              aria-label="Project Name"
              value={projectName}
              onChange={(e) => {
                setProjectName(e.target.value);
                triggerKeystrokePulse();
              }}
            />
            <textarea
              className="glass-textarea"
              rows={5}
              placeholder="Describe what you're building, target users, core entities, KPIs, and workflows…"
              aria-label="Project Brief"
              value={brief}
              onChange={(e) => {
                setBrief(e.target.value);
                triggerKeystrokePulse();
              }}
            />

            <input
              ref={fileRef}
              type="file"
              multiple
              style={{ display: "none" }}
              onChange={(e) => {
                const picked = Array.from(e.currentTarget.files ?? []);
                e.currentTarget.value = "";
                if (picked.length > 0) {
                  setFiles((p) => [...p, ...picked]);
                }
              }}
            />

            {files.length > 0 && (
              <div className="omnis-chip-row">
                {files.map((f, idx) => (
                  <span key={`${f.name}-${idx}`} className="badge badge-gold" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                    {f.name}
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                      style={{ background: "none", border: 0, color: "inherit", cursor: "pointer", padding: 0, lineHeight: 1 }}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}

            {error && <p role="alert" style={{ margin: 0, fontSize: 12, color: "var(--crimson)" }}>{error}</p>}

            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className="btn-glass"
                onClick={() => fileRef.current?.click()}
              >
                + Attach PRD / PPT / Mockup
              </button>
              <button
                type="submit"
                className="btn-gold"
                style={{ flex: 1 }}
                disabled={launching || (!brief.trim() && files.length === 0)}
              >
                {launching ? "Synthesizing…" : "Execute Until Complete →"}
              </button>
            </div>
          </form>

          <div style={{ marginTop: 16, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <p className="eyebrow">QUICK BLUEPRINTS</p>
            <div className="omnis-chip-row">
              {BLUEPRINTS.map((bp) => (
                <button
                  key={bp.name}
                  type="button"
                  className="glass-pill"
                  style={{ padding: "5px 11px", fontSize: 11 }}
                  onClick={() => {
                    setProjectName(bp.name);
                    setBrief(bp.brief);
                  }}
                >
                  {bp.name}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Right: Scrollable Active & Historical Workflows Panel */}
        <section
          data-testid="workflow-studio-list"
          style={{
            display: "grid",
            gap: 14,
            alignContent: "start",
            maxHeight: "calc(100vh - 280px)",
            minHeight: 420,
            overflowY: "auto",
            paddingRight: 6,
          }}
        >
          {workflows.length === 0 ? (
            <div className="glass-panel" style={{ padding: 36, textAlign: "center" }}>
              <p className="eyebrow">READY FOR SYNTHESIS</p>
              <h3 style={{ margin: "4px 0 8px" }}>No workflows launched yet</h3>
              <p className="muted" style={{ margin: 0 }}>
                Pick a blueprint or describe your own product on the left to watch all 9 stages run live.
              </p>
            </div>
          ) : (
            workflows.map((wf) => {
              const id = String(wf.id ?? "");
              const state = String(wf.state ?? "PENDING");
              const pct = Number(wf.progress_percent ?? 0);
              const projId = String(wf.project_id ?? "");
              const modelUsed = String(wf.active_model ?? wf.model_used ?? "Local Engine");
              const badgeTone =
                state === "COMPLETED"
                  ? "badge-emerald"
                  : state === "RUNNING"
                    ? "badge-cyan"
                    : state === "AWAITING_APPROVAL"
                      ? "badge-amber"
                      : state === "FAILED"
                        ? "badge-crimson"
                        : "";
              return (
                <motion.article
                  key={id}
                  className="glass-panel"
                  style={{ padding: 18 }}
                  variants={glassCardVariants}
                  initial="initial"
                  animate="animate"
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong style={{ fontSize: 15 }}>
                          {String(wf.project_name ?? wf.objective ?? "Workflow")}
                        </strong>
                        <span className={`badge ${badgeTone}`}>{state}</span>
                        <span className="badge mono">{modelUsed}</span>
                      </div>
                      <p className="muted" style={{ margin: "6px 0 8px" }}>
                        {String(wf.current_stage ?? "Queued")} · {pct}% · Errors fixed:{" "}
                        {Number(wf.errors_fixed ?? 0)} / {Number(wf.errors_detected ?? 0)}
                      </p>
                      {state === "RUNNING" && (() => {
                        const createdRaw = String(wf.started_at ?? wf.created_at ?? wf.updated_at ?? "");
                        const startedTs = createdRaw ? Date.parse(createdRaw) : NaN;
                        const elapsedSec = Number.isFinite(startedTs)
                          ? Math.max(0, Math.floor((nowMs - startedTs) / 1000))
                          : null;
                        const fmtMinSec = (sec: number) =>
                          `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
                        const elapsedLabel = elapsedSec !== null ? fmtMinSec(elapsedSec) : "";
                        const estTotal = Math.max(
                          0,
                          Math.round(Number(wf.initial_eta_seconds ?? wf.remaining_seconds ?? 0)),
                        );
                        const estRemaining =
                          estTotal > 0 && elapsedSec !== null ? Math.max(0, estTotal - elapsedSec) : null;
                        const estLabel =
                          estTotal > 0
                            ? estRemaining !== null && estRemaining > 0
                              ? `Est. ~${Math.max(1, Math.round(estTotal / 60))}m (~${fmtMinSec(estRemaining)} left)`
                              : `Est. ~${Math.max(1, Math.round(estTotal / 60))}m (finishing up…)`
                            : "";
                        const liveStep = String(wf.current_subtask ?? "Synthesizing application modules…");
                        return (
                          <div
                            data-testid="workflow-live-activity"
                            style={{
                              display: "flex",
                              alignItems: "center",
                              gap: 8,
                              flexWrap: "wrap",
                              margin: "0 0 10px",
                              fontSize: 11.8,
                              color: "var(--cyan)",
                            }}
                          >
                            <span className="live-dot cyan" style={{ width: 7, height: 7 }} />
                            <span>{liveStep}</span>
                            {elapsedLabel && (
                              <span className="mono muted" style={{ fontSize: 11 }}>
                                · Live {elapsedLabel}
                              </span>
                            )}
                            {estLabel && (
                              <span className="mono" style={{ fontSize: 11, color: "var(--gold-bright)" }}>
                                · {estLabel}
                              </span>
                            )}
                          </div>
                        );
                      })()}
                      {Boolean(wf.blocker_reason) && (state === "PAUSED" || state === "AWAITING_APPROVAL" || state === "FAILED") && (
                        <p
                          className="muted"
                          style={{
                            margin: "-2px 0 8px",
                            fontSize: 11.5,
                            color: state === "FAILED" ? "var(--crimson)" : "var(--gold-bright)",
                          }}
                        >
                          {String(wf.blocker_reason)}
                        </p>
                      )}
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {state === "RUNNING" && (
                        <>
                          <button
                            type="button"
                            className="btn-glass"
                            style={{ padding: "5px 10px" }}
                            disabled={actionBusyId !== null}
                            onClick={() => void handleWorkflowControl(id, "pause")}
                          >
                            {actionBusyId === `${id}:pause` ? "Pausing…" : "Pause"}
                          </button>
                          <button
                            type="button"
                            className="btn-glass btn-danger"
                            style={{ padding: "5px 10px" }}
                            disabled={actionBusyId !== null}
                            onClick={() => void handleWorkflowControl(id, "cancel")}
                          >
                            {actionBusyId === `${id}:cancel` ? "Cancelling…" : "Cancel"}
                          </button>
                        </>
                      )}
                      {(state === "PAUSED" || state === "AWAITING_APPROVAL") && (
                        <>
                          <button
                            type="button"
                            className="btn-gold"
                            style={{ padding: "5px 10px" }}
                            disabled={actionBusyId !== null}
                            onClick={() => void handleWorkflowControl(id, "resume")}
                          >
                            {actionBusyId === `${id}:resume` ? "Resuming…" : "▶ Resume"}
                          </button>
                          <button
                            type="button"
                            className="btn-glass btn-danger"
                            style={{ padding: "5px 10px" }}
                            disabled={actionBusyId !== null}
                            onClick={() => void handleWorkflowControl(id, "cancel")}
                          >
                            Cancel
                          </button>
                        </>
                      )}
                      {projId && (
                        <>
                          <button
                            type="button"
                            className="btn-gold"
                            style={{ padding: "5px 11px" }}
                            onClick={() => void launchLiveApp(wf)}
                          >
                            ▶ Launch App
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            style={{
                              padding: "5px 11px",
                              borderColor: upgradeTargetId === id ? "rgba(56, 232, 255, 0.45)" : undefined,
                              color: upgradeTargetId === id ? "var(--cyan)" : undefined,
                            }}
                            disabled={actionBusyId !== null}
                            onClick={() => {
                              setUpgradeTargetId((prev) => (prev === id ? null : id));
                              setUpgradePrompt("");
                            }}
                          >
                            ✦ Upgrade / Edit
                          </button>
                          <button
                            type="button"
                            className="btn-glass"
                            style={{ padding: "5px 11px" }}
                            onClick={() => {
                              setActiveProject(projId);
                              navigate("/workspace");
                            }}
                          >
                            Iterate in Chat
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        className="btn-glass btn-danger"
                        style={{ padding: "5px 10px" }}
                        disabled={actionBusyId !== null}
                        onClick={() =>
                          void handleDeleteWorkflow(id, String(wf.project_name ?? wf.objective ?? "Workflow"))
                        }
                        title="Delete workflow record and sync across OMNIS"
                      >
                        {actionBusyId === `${id}:delete` ? "Deleting…" : "Delete"}
                      </button>
                    </div>
                  </div>
                  <div className="omnis-progress-track">
                    <div
                      className={`omnis-progress-fill ${state === "RUNNING" ? "running" : ""}`}
                      style={{ width: `${Math.max(4, pct)}%` }}
                    />
                  </div>
                  {upgradeStatusMap[id] && (
                    <div
                      style={{
                        marginTop: 8,
                        padding: "6px 10px",
                        borderRadius: 8,
                        fontSize: 11.5,
                        color: "var(--emerald)",
                        background: "rgba(16, 185, 129, 0.08)",
                        border: "1px solid rgba(16, 185, 129, 0.28)",
                      }}
                    >
                      {upgradeStatusMap[id]}
                    </div>
                  )}
                  {upgradeTargetId === id && (
                    <div
                      style={{
                        marginTop: 10,
                        padding: "10px 12px",
                        borderRadius: 10,
                        border: "1px solid rgba(56, 232, 255, 0.25)",
                        background: "rgba(7, 11, 18, 0.68)",
                        display: "grid",
                        gap: 8,
                      }}
                    >
                      <div style={{ fontSize: 11, color: "var(--cyan)", letterSpacing: "0.06em", textTransform: "uppercase" }}>
                        ✦ Live Project Upgrade — edits index.html, styles.css &amp; app.js in place
                      </div>
                      <textarea
                        rows={2}
                        className="omnis-input"
                        placeholder="Describe what to change or add (e.g., remove theme dropdown, add trainer showcase cards, add BMI calculator, polish mobile menu)…"
                        value={upgradePrompt}
                        onChange={(e) => setUpgradePrompt(e.target.value)}
                      />
                      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
                        <button
                          type="button"
                          className="btn-glass"
                          style={{ padding: "5px 11px", fontSize: 11.5 }}
                          onClick={() => {
                            setUpgradeTargetId(null);
                            setUpgradePrompt("");
                          }}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          className="btn-gold"
                          style={{ padding: "5px 12px", fontSize: 11.5 }}
                          disabled={actionBusyId !== null || upgradePrompt.trim().length < 3}
                          onClick={() =>
                            void handleUpgradeWorkflow(id, String(wf.project_name ?? wf.objective ?? "Project"))
                          }
                        >
                          {actionBusyId === `${id}:upgrade` ? "Upgrading App…" : "Apply Upgrade →"}
                        </button>
                      </div>
                    </div>
                  )}
                </motion.article>
              );
            })
          )}
        </section>
      </div>
          </motion.div>
        ) : (
          <motion.div
            key="skill-data"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
          >
            <DataAnalysisSkillPanel />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
