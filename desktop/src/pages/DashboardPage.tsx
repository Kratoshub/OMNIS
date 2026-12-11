import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { PageHeader, PillarStrip, StatCard, greeting, useAppStore } from "../components/Shell";
import { api, type Json } from "../api/client";
import { motion } from "framer-motion";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { OnboardingTour } from "../components/OnboardingTour";
import { ProactivePartnerHub } from "../components/ProactivePartnerHub";
import { OmnisCore3D } from "../components/OmnisCore3D";
import { useCoreStore } from "../state/core-store";

export function DashboardPage() {
  const navigate = useNavigate();
  const { projects, memories, plans = [], tasks = [], missions, approvals = [], connected, eventCursor } = useAppStore();
  const triggerKeystrokePulse = useCoreStore((s) => s.triggerKeystrokePulse);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);

  const [quickPrompt, setQuickPrompt] = useState("");
  const [missionDetail, setMissionDetail] = useState<Record<string, unknown> | null>(null);
  const [nudges, setNudges] = useState<Json[]>([]);
  const currentMission = missions?.find((mission) => mission.status === "active") ?? missions?.[0];
  const completedTasks = tasks.filter((task) => String(task.status) === "completed").length;

  useEffect(() => {
    if (!currentMission) {
      setMissionDetail(null);
      return;
    }
    void api.mission?.(currentMission.id)?.then(setMissionDetail).catch(() => setMissionDetail(null));
  }, [currentMission?.id, tasks.length, completedTasks, eventCursor]);

  useEffect(() => {
    void api.nudges?.()?.then((list) => setNudges(Array.isArray(list) ? list : [])).catch(() => setNudges([]));
  }, [approvals.length, missions?.length, plans.length, projects.length, tasks.length]);

  const dismissNudge = async (
    id: string,
    mode: "dismiss_until_change" | "snooze" = "dismiss_until_change",
    stateFingerprint?: string,
  ) => {
    setNudges((current) => current.filter((item) => String(item.id) !== id));
    try {
      await api.dismissNudge?.(id, { mode, snoozeDays: 3, stateFingerprint });
      const refreshed = await api.nudges?.();
      if (Array.isArray(refreshed)) setNudges(refreshed);
    } catch { /* ignore */ }
  };

  const handleQuickPrompt = (e: FormEvent) => {
    e.preventDefault();
    const q = quickPrompt.trim();
    if (!q) {
      navigate("/chat");
      return;
    }
    navigate(`/chat?ask=${encodeURIComponent(q)}`);
  };

  const pending = plans.filter((plan) => ["AWAITING_APPROVAL", "DRAFT"].includes(String(plan.status))).length;

  return (
    <motion.div
      className="page"
      initial="hidden"
      animate="show"
      variants={{ hidden: {}, show: { transition: { staggerChildren: 0.06 } } }}
    >
      <PageHeader
        eyebrow="INTELLIGENCE HUB"
        title={greeting()}
        action={
          <Link className="primary-button" to="/chat">
            Talk to OMNIS <span>→</span>
          </Link>
        }
      />

      {/* OMNIS v2 Living Core Hub Hero */}
      <motion.section
        className="v2-hub-hero"
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.34, ease: [0.22, 1, 0.36, 1] }}
      >
        <div>
          <p className="eyebrow">PERSONAL INTELLIGENCE OPERATING SYSTEM</p>
          <h2 className="v2-hub-greeting">Your intelligence environment is ready.</h2>
          <p className="v2-hub-subtitle">
            {projects.length} active project{projects.length === 1 ? "" : "s"} · {memories.length} stored memor
            {memories.length === 1 ? "y" : "ies"} · {approvals.length} pending approval
            {approvals.length === 1 ? "" : "s"}. Ask anything, import a repository, or launch a full-stack build.
          </p>

          <form className="v2-hub-prompt-form" onSubmit={handleQuickPrompt}>
            <input
              type="text"
              placeholder="Ask OMNIS, analyze a repository, or build an application…"
              aria-label="Quick command to OMNIS"
              value={quickPrompt}
              onChange={(e) => {
                setQuickPrompt(e.target.value);
                triggerKeystrokePulse();
              }}
            />
            <button type="submit" className="primary-button">
              Engage →
            </button>
          </form>

          <div className="v2-hub-quick-pills">
            <button type="button" onClick={() => toggleProjectBrain(true)}>
              ◈ Open Project Brain
            </button>
            <Link to="/workflows">⚡ Launch Workflow Center</Link>
            <Link to="/setup">◎ Local Model Manager</Link>
            <Link to="/memory">◌ Second Brain Memory</Link>
          </div>
        </div>

        <OmnisCore3D
          size="hero"
          onClick={() => navigate("/chat")}
          ariaLabel="OMNIS Living Intelligence Core — click to open Workspace"
        />
      </motion.section>

      <OnboardingTour />
      <ProactivePartnerHub />

      {nudges.length > 0 && (
        <section className="nudge-strip" aria-label="Proactive nudges">
          {nudges.map((nudge) => {
            const id = String(nudge.id);
            const fp = nudge.state_fingerprint ? String(nudge.state_fingerprint) : undefined;
            return (
              <article className="nudge-card" key={id}>
                <div>
                  <strong>{String(nudge.title)}</strong>
                  <small>{String(nudge.detail ?? "")}</small>
                </div>
                <div className="nudge-actions">
                  {Boolean(nudge.action_to) && (
                    <Link className="primary-button" to={String(nudge.action_to)}>
                      {String(nudge.action_label ?? "Open")}
                    </Link>
                  )}
                  <button
                    type="button"
                    onClick={() => void dismissNudge(id, "snooze", fp)}
                    aria-label={`Snooze ${String(nudge.title)} for 3 days`}
                  >
                    Snooze 3d
                  </button>
                  <button
                    type="button"
                    onClick={() => void dismissNudge(id, "dismiss_until_change", fp)}
                    aria-label={`Dismiss ${String(nudge.title)}`}
                  >
                    Dismiss
                  </button>
                </div>
              </article>
            );
          })}
        </section>
      )}

      <motion.section className="mission-hero" layout transition={{ duration: 0.3, ease: "easeOut" }}>
        <div>
          <p className="eyebrow">CURRENT MISSION</p>
          <h2>{currentMission?.title ?? "OMNIS is ready to find its focus"}</h2>
          <p>
            {currentMission?.purpose ??
              "OMNIS currently has no active mission. A mission gives its planning, recommendations and long-term intelligence a shared purpose."}
          </p>
          {currentMission ? (
            <>
              <div
                className="mission-progress"
                role="progressbar"
                aria-label="Mission progress"
                aria-valuenow={Number((missionDetail?.progress as Record<string, unknown> | undefined)?.percent ?? 0)}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <motion.span
                  initial={{ width: 0 }}
                  animate={{
                    width: `${Number((missionDetail?.progress as Record<string, unknown> | undefined)?.percent ?? 0)}%`,
                  }}
                  transition={{ duration: 0.32, ease: "easeOut" }}
                />
              </div>
              <small>
                {Number((missionDetail?.progress as Record<string, unknown> | undefined)?.percent ?? 0) > 0
                  ? `${String((missionDetail?.progress as Record<string, unknown> | undefined)?.percent)}% mission progress`
                  : "Mission progress will appear as goals are completed."}
              </small>
              <StrategicContextPanel assessment={currentMission.strategic_context as Json | undefined} />
            </>
          ) : (
            <Link className="mission-create-link" to="/chat">
              Describe a mission to OMNIS →
            </Link>
          )}
        </div>
      </motion.section>

      <PillarStrip />

      <div className="stats-grid">
        <StatCard
          label="Active projects"
          value={projects.length ? projects.length : "Explore"}
          detail={projects.length ? "registered workspaces" : "Register a workspace for repository awareness"}
        />
        <StatCard
          label="Stored memories"
          value={memories.length ? memories.length : "Learning"}
          detail={memories.length ? "held in consciousness" : "Save context for continuity"}
          tone="blue"
        />
        <StatCard
          label="Pending decisions"
          value={pending ? pending : "Clear"}
          detail={pending ? "persisted approvals" : "The approval queue is clear"}
          tone="amber"
        />
        <StatCard
          label="OMNIS status"
          value={connected ? "Healthy" : "Offline"}
          detail="local runtime connection"
          tone="green"
        />
      </div>

      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">MISSION INTELLIGENCE</p>
              <h3>
                {currentMission
                  ? String((missionDetail?.bottleneck as Record<string, unknown> | undefined)?.title ?? "OMNIS is watching for blockers")
                  : "Mission intelligence begins with purpose"}
              </h3>
            </div>
            <Link to="/tasks">Open tasks →</Link>
          </div>
          <div className="focus-card">
            <span className="focus-icon">◎</span>
            <div>
              <strong>
                {String(
                  (missionDetail?.next_action as Record<string, unknown> | undefined)?.title ??
                    (currentMission ? "OMNIS is evaluating the next action" : "A mission is needed to prioritize work"),
                )}
              </strong>
              <p>
                {currentMission
                  ? "Next action is derived from linked mission tasks."
                  : "Create a mission and link work to receive grounded recommendations."}
              </p>
            </div>
          </div>
          <div className="mission-links">
            <Link to="/tasks">
              {tasks.length > 0 && completedTasks > 0
                ? `${completedTasks} of ${tasks.length} available tasks complete`
                : tasks.length
                  ? "Tasks are ready for progress"
                  : "Establish goals and tasks"}{" "}
              <b>→</b>
            </Link>
            <Link to="/approvals">
              {pending ? `${pending} decisions need review` : "Approval queue is clear; proposed actions appear here"}{" "}
              <b>→</b>
            </Link>
          </div>
        </section>

        <section className="panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">OMNIS PRESENCE</p>
              <h3>Transform intent into evidence</h3>
            </div>
          </div>
          <div className="quick-actions">
            <Link to="/consciousness">
              ◌ <span>Explore what OMNIS knows</span> <b>→</b>
            </Link>
            <Link to="/intelligence">
              ✦ <span>See how conclusions are formed</span> <b>→</b>
            </Link>
            <Link to="/chat">
              ↗ <span>Begin a focused conversation</span> <b>→</b>
            </Link>
          </div>
        </section>
      </div>
    </motion.div>
  );
}
