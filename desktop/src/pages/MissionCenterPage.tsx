import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type MissionSnapshot } from "../api/client";
import { EmptyState, PageHeader, StatCard, useAppStore } from "../components/Shell";

export function MissionCenterPage() {
  const missions = useAppStore((state) => state.missions);
  const eventCursor = useAppStore((state) => state.eventCursor);
  const refresh = useAppStore((state) => state.refresh);
  const [selectedId, setSelectedId] = useState("");
  const [snapshot, setSnapshot] = useState<MissionSnapshot>();
  const [title, setTitle] = useState("");
  const [purpose, setPurpose] = useState("");
  const [goalTitle, setGoalTitle] = useState("");
  const [milestoneTitles, setMilestoneTitles] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const firstMissionId = missions[0]?.id ?? "";
  useEffect(() => {
    if (firstMissionId && (!selectedId || !missions.some((mission) => mission.id === selectedId))) {
      setSelectedId(firstMissionId);
    }
  }, [firstMissionId, missions, selectedId]);

  useEffect(() => {
    if (firstMissionId) setSelectedId(firstMissionId);
  }, [firstMissionId]);

  useEffect(() => {
    let active = true;
    if (!selectedId) {
      setSnapshot(undefined);
      return () => { active = false; };
    }
    void api.mission(selectedId).then((result) => {
      if (active) {
        setSnapshot(result);
        setError("");
      }
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : "Mission details could not be loaded.");
    });
    return () => { active = false; };
  }, [selectedId, missions, eventCursor]);

  const createMission = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const mission = await api.createMission(title, purpose);
      await refresh();
      setSelectedId(mission.id);
      setTitle("");
      setPurpose("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Mission could not be created.");
    } finally {
      setBusy(false);
    }
  };

  const createGoal = async (event: FormEvent) => {
    event.preventDefault();
    if (!snapshot) return;
    setBusy(true);
    setError("");
    try {
      await api.createGoal(snapshot.mission.id, goalTitle);
      setGoalTitle("");
      setSnapshot(await api.mission(snapshot.mission.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Goal could not be created.");
    } finally {
      setBusy(false);
    }
  };

  const addMilestone = async (goalId: string) => {
    if (!snapshot) return;
    setBusy(true);
    setError("");
    try {
      await api.createMilestone(snapshot.mission.id, goalId, milestoneTitles[goalId] ?? "");
      setMilestoneTitles((current) => ({ ...current, [goalId]: "" }));
      setSnapshot(await api.mission(snapshot.mission.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Milestone could not be created.");
    } finally {
      setBusy(false);
    }
  };

  const updateMilestone = async (id: string, status: string) => {
    if (!snapshot) return;
    setBusy(true);
    setError("");
    try {
      await api.updateMilestone(snapshot.mission.id, id, status);
      setSnapshot(await api.mission(snapshot.mission.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Milestone status could not be updated.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="page">
    <PageHeader eyebrow="MISSION ENGINE" title="Mission Center" />
    {error && <p className="error-banner" role="alert">{error}</p>}
    {missions.length === 0 ? <EmptyState
      title="No mission is active yet"
      purpose="Create a mission to give OMNIS a durable purpose and a place to track meaningful progress."
      whyItMatters="Goals and milestones connect day-to-day work to outcomes you care about."
      nextStep="Name a mission and describe the outcome you want to achieve."
    /> : <section className="panel">
      <label htmlFor="mission-select">Mission</label>
      <select id="mission-select" value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
        {missions.map((mission) => <option key={mission.id} value={mission.id}>{mission.title}</option>)}
      </select>
    </section>}
    <form className="panel" onSubmit={(event) => void createMission(event)}>
      <div className="panel-heading"><h2>Create a mission</h2></div>
      <label htmlFor="mission-title">Mission name</label>
      <input id="mission-title" value={title} onChange={(event) => setTitle(event.target.value)} required />
      <label htmlFor="mission-purpose">Desired outcome</label>
      <input id="mission-purpose" value={purpose} onChange={(event) => setPurpose(event.target.value)} required />
      <button className="primary-button" disabled={busy}>Create mission</button>
    </form>
    {snapshot && <div>
      <div className="stats-grid compact">
        <StatCard label="Mission progress" value={`${snapshot.progress.percent}%`} detail={snapshot.mission.status} />
        <StatCard label="Milestones" value={`${snapshot.progress.completed_milestones}/${snapshot.progress.total_milestones}`} detail={snapshot.progress.milestone_percent === null ? "Create milestones to track checkpoints" : `${snapshot.progress.milestone_percent}% complete`} />
        <StatCard label="Next action" value={snapshot.next_action?.title ?? "No pending action"} detail="Recommended from tracked work" />
      </div>
      {snapshot.bottleneck && <section className="panel"><h2>Current bottleneck</h2><p>{snapshot.bottleneck.title}</p></section>}
      <form className="panel" onSubmit={(event) => void createGoal(event)}>
        <div className="panel-heading"><h2>Goals</h2></div>
        <label htmlFor="goal-title">Add a goal</label>
        <input id="goal-title" value={goalTitle} onChange={(event) => setGoalTitle(event.target.value)} required />
        <button className="primary-button" disabled={busy}>Add goal</button>
        {snapshot.goals.length === 0 && <p>No goals yet. Add a goal to break this mission into measurable outcomes.</p>}
        <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 14 }}>
          {snapshot.goals.map((goal) => (
            <article
              key={goal.id}
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 12,
                padding: "14px 16px",
                borderRadius: 12,
                border: "1px solid rgba(255,255,255,0.08)",
                background: "rgba(255,255,255,0.02)",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <strong>{goal.title}</strong>
                <span className="tag">{goal.status}</span>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                <label htmlFor={`milestone-${goal.id}`} style={{ fontSize: 13 }}>Milestone</label>
                <input
                  id={`milestone-${goal.id}`}
                  value={milestoneTitles[goal.id] ?? ""}
                  onChange={(event) => setMilestoneTitles((current) => ({ ...current, [goal.id]: event.target.value }))}
                  placeholder="Add a milestone for this goal..."
                  style={{ flex: "1 1 220px", minWidth: 180 }}
                />
                <button
                  type="button"
                  className="secondary-button"
                  disabled={busy || !(milestoneTitles[goal.id] ?? "").trim()}
                  onClick={() => void addMilestone(goal.id)}
                >
                  Add milestone
                </button>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {snapshot.milestones.filter((item) => item.goal_id === goal.id).map((milestone) => (
                  <div
                    key={milestone.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 12,
                      padding: "8px 12px",
                      borderRadius: 8,
                      background: "rgba(255,255,255,0.025)",
                      flexWrap: "wrap",
                    }}
                  >
                    <span style={{ flex: "1 1 240px", lineHeight: 1.4 }}>{milestone.title}</span>
                    <select
                      aria-label={`Status for ${milestone.title}`}
                      value={milestone.status}
                      disabled={busy}
                      onChange={(event) => void updateMilestone(milestone.id, event.target.value)}
                    >
                      <option value="pending">Pending</option>
                      <option value="in_progress">In progress</option>
                      <option value="completed">Completed</option>
                      <option value="cancelled">Cancelled</option>
                    </select>
                  </div>
                ))}
              </div>
            </article>
          ))}
        </div>
      </form>
      <Link className="text-link" to="/chat">Discuss mission priorities with OMNIS →</Link>
    </div>}
  </div>;
}
