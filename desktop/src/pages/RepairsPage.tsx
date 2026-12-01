import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type RepairHistory } from "../api/client";
import { EmptyState, PageHeader, StatCard, useAppStore } from "../components/Shell";

export function RepairsPage() {
  const projectId = useAppStore((state) => state.activeProjectId);
  const projects = useAppStore((state) => state.projects);
  const eventCursor = useAppStore((state) => state.eventCursor);
  const [history, setHistory] = useState<RepairHistory>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    if (!projectId) {
      setHistory(undefined);
      return () => { active = false; };
    }
    void api.repairHistory(projectId).then((result) => {
      if (active) {
        setHistory(result);
        setError("");
      }
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : "Repair history could not be loaded.");
    });
    return () => { active = false; };
  }, [projectId, eventCursor]);

  const projectName = projects.find((project) => project.id === projectId)?.name ?? "Active project";
  return <div className="page">
    <PageHeader eyebrow="RECOVERY" title="Repair history" />
    {error && <p className="error-banner" role="alert">{error}</p>}
    {!projectId ? <EmptyState
      title="No project is selected"
      purpose="Repair suggestions are scoped to a project so they can use relevant commands and prior outcomes."
      whyItMatters="Project-scoped history helps OMNIS avoid repeating ineffective repairs."
      nextStep="Create or select a project before reviewing its repair history."
      action={<Link className="text-link" to="/projects">Open projects →</Link>}
    /> : <>
      <p className="connection-chip">Showing repair records for {projectName}</p>
      <div className="stats-grid compact">
        <StatCard label="Recorded repairs" value={history?.records.length ?? "Loading"} detail="proposals and outcomes" />
        <StatCard label="Success rate" value={!history?.records.length || history.success_rate == null ? "Not available" : `${Math.round(history.success_rate * 100)}%`} detail="based on recorded outcomes" />
        <StatCard label="Needs review" value={history?.records.filter((record) => record.outcome === "PROPOSED").length ?? "Loading"} detail="proposals awaiting an outcome" />
      </div>
      {history && history.records.length === 0 ? <EmptyState
        title="No repair attempts recorded"
        purpose="When OMNIS analyzes a project issue, its suggestions and outcomes will be recorded here."
        whyItMatters="A visible repair trail makes recovery decisions reviewable."
        nextStep="Use OMNIS chat to analyze a project error."
        action={<Link className="text-link" to="/chat">Analyze an issue →</Link>}
      /> : history && <section className="panel">
        <div className="panel-heading"><h2>Recent repairs</h2></div>
        {history.records.map((record) => <article className="list-row" key={record.id}>
          <div>
            <strong>{record.repair}</strong>
            <small>{record.category.replaceAll("_", " ")} · {record.created_at}</small>
            <p>{record.error}</p>
          </div>
          <span>{record.outcome} · {Math.round(record.confidence * 100)}% confidence</span>
        </article>)}
      </section>}
    </>}
  </div>;
}
