import { useEffect, useState } from "react";
import { PageHeader, StatCard, EmptyState } from "../components/Shell";
import { useAppStore } from "../state/app-store";
import { Link } from "react-router-dom";
import { api, apiBaseUrl, type Json } from "../api/client";

export function MonitorPage() {
  const runs = useAppStore((state) => state.terminalRuns);
  const eventCursor = useAppStore((state) => state.eventCursor);
  const [runtimeSessions, setRuntimeSessions] = useState<Json[]>([]);
  const [autonomousRuns, setAutonomousRuns] = useState<Json[]>([]);
  const [pluginRuns, setPluginRuns] = useState<Json[]>([]);
  const [runtimeEvents, setRuntimeEvents] = useState<Json[]>([]);
  const [codingActions, setCodingActions] = useState<Json[]>([]);
  const [selectedRuntimeId, setSelectedRuntimeId] = useState<string>();
  const [loadError, setLoadError] = useState<string>();
  const [executingTerminalId, setExecutingTerminalId] = useState<string>();

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const sessions = await api.runtimeHistory();
        if (active) {
          setRuntimeSessions(sessions);
          setLoadError(undefined);
        }
      } catch (error) {
        if (active) {
          setLoadError(error instanceof Error ? error.message : "Execution history is unavailable.");
        }
      }
      try {
        const awf = await api.autonomousWorkflows?.(15);
        if (active && Array.isArray(awf)) setAutonomousRuns(awf);
      } catch {
        /* optional in standalone unit tests */
      }
      try {
        const pexec = await api.pluginExecutions?.({ limit: 25 });
        if (active && Array.isArray(pexec)) setPluginRuns(pexec);
      } catch {
        /* optional in standalone unit tests */
      }
    };
    void load();
    const timer = window.setInterval(() => void load(), 3000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [eventCursor]);

  const inspectRuntime = async (runtime: Json) => {
    const runtimeId = String(runtime.id);
    setSelectedRuntimeId(runtimeId);
    try {
      const actionsPromise = runtime.coding_session_id
        ? api.codingActions(String(runtime.coding_session_id))
        : Promise.resolve([]);
      const [events, actions] = await Promise.all([
        api.runtimeEvents(runtimeId),
        actionsPromise,
      ]);
      setRuntimeEvents(events);
      setCodingActions(actions);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Execution evidence is unavailable.");
      setRuntimeEvents([]);
      setCodingActions([]);
    }
  };

  const executeApprovedTerminal = async (id: string) => {
    setExecutingTerminalId(id);
    setLoadError(undefined);
    try {
      await api.executeTerminal(id);
      await useAppStore.getState().refresh();
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Unable to execute the approved command.");
    } finally {
      setExecutingTerminalId(undefined);
    }
  };

  const activeRuns = runs.filter((run) =>
    ["RUNNING", "PENDING", "APPROVED"].includes(String(run.state ?? run.status)),
  ).length
    + runtimeSessions.filter((run) => ["RUNNING", "ANALYZING", "VERIFYING"].includes(String(run.state))).length
    + autonomousRuns.filter((run) => String(run.state) === "RUNNING").length;
  const totalRuns = runs.length + runtimeSessions.length + autonomousRuns.length;
  const totalCommandAndPluginRuns = runs.length + pluginRuns.length;
  return <div className="page">
    <PageHeader eyebrow="OBSERVABILITY" title="Execution monitor" action={<span className="live-chip"><i /> Live</span>} />
    <div className="stats-grid compact">
      <StatCard label="Tracked workflows" value={totalRuns || "Awaiting"} detail="autonomous, runtime, and terminal runs" />
      <StatCard label="Terminal history" value={totalCommandAndPluginRuns || "None"} detail="commands & OS plugin executions" tone="green" />
      <StatCard label="Active" value={activeRuns || "Idle"} detail={activeRuns ? "currently running or verifying" : "No execution is currently active"} tone="blue" />
    </div>
    {loadError && <p className="error-banner" role="alert">{loadError}</p>}
    {totalRuns === 0 && pluginRuns.length === 0 ? <EmptyState title="OMNIS has not executed a workflow yet" purpose="The execution monitor makes commands, approvals, and outcomes observable." whyItMatters="A visible execution history supports accountability, recovery, and learning from outcomes." nextStep="Ask OMNIS to prepare a plan or terminal action; approved work will be recorded here." action={<Link className="text-link" to="/chat">Prepare a task with OMNIS →</Link>} /> : <>
      {autonomousRuns.length > 0 && <section className="panel execution-panel">
        <div className="panel-heading"><h3>Autonomous software builds</h3><span>{autonomousRuns.length} tracked</span></div>
        <div className="execution-list">{autonomousRuns.map((wf) => {
          const state = String(wf.state ?? "COMPLETED");
          const files = Array.isArray(wf.artifacts) ? (wf.artifacts as unknown[]).map(String) : [];
          const previewPath = typeof wf.live_preview_url === "string" && wf.live_preview_url ? `${apiBaseUrl}${wf.live_preview_url}` : "";
          return <article className="execution-card" key={String(wf.id)}>
            <div className="execution-card-heading">
              <span className={`task-status ${state.toLowerCase()}`} />
              <div>
                <h4>{String(wf.objective ?? wf.subject ?? "Autonomous build")}</h4>
                <p>{state.replaceAll("_", " ")} · {Number(wf.progress_percent ?? 0)}% · Model {String(wf.active_model ?? wf.recommended_model ?? "")} · Updated {String(wf.updated_at ?? "")}</p>
              </div>
            </div>
            {files.length > 0 && <p className="execution-files">Generated artifacts ({files.length}): {files.slice(0, 8).join(", ")}</p>}
            <div className="execution-actions">
              <Link className="text-link" to="/workflows">Inspect in Workflows →</Link>
              {previewPath && state === "COMPLETED" && (
                <a className="text-link" href={previewPath} target="_blank" rel="noreferrer">Open Live App ↗</a>
              )}
            </div>
          </article>;
        })}</div>
      </section>}
      {pluginRuns.length > 0 && <section className="panel execution-panel">
        <div className="panel-heading"><h3>OS plugin execution ledger</h3><span>{pluginRuns.length} verified runs</span></div>
        <div className="execution-list">{pluginRuns.slice(0, 12).map((pr) => (
          <article className="execution-card" key={String(pr.id)}>
            <div className="execution-card-heading">
              <span className={`task-status ${String(pr.status) === "SUCCESS" ? "completed" : "failed"}`} />
              <div>
                <h4>{String(pr.plugin_id)}.{String(pr.action_name)}</h4>
                <p>{String(pr.status)} · {Math.round(Number(pr.latency_ms ?? 0))} ms · {String(pr.created_at ?? "")}</p>
              </div>
            </div>
          </article>
        ))}</div>
      </section>}
      {runtimeSessions.length > 0 && <section className="panel execution-panel">
        <div className="panel-heading"><h3>Agent workflows</h3><span>{runtimeSessions.length} tracked</span></div>
        <div className="execution-list">{runtimeSessions.map((runtime) => {
          const state = String(runtime.state ?? "UNKNOWN");
          const artifacts = runtime.context && typeof runtime.context === "object"
            ? (runtime.context as Json).generated_artifacts
            : undefined;
          const files = artifacts && typeof artifacts === "object"
            ? (artifacts as Json).files
            : undefined;
          return <article className="execution-card" key={String(runtime.id)}>
            <div className="execution-card-heading">
              <span className={`task-status ${state.toLowerCase()}`} />
              <div><h4>{String(runtime.goal ?? "Agent workflow")}</h4>
                <p>{state.replaceAll("_", " ")} · Updated {String(runtime.updated_at ?? "time unavailable")}</p></div>
            </div>
            {Boolean(runtime.summary) && <p className="execution-summary">{String(runtime.summary)}</p>}
            {Boolean(runtime.failure_reason) && <p className="execution-failure">{String(runtime.failure_reason)}</p>}
            {Array.isArray(files) && files.length > 0 && <p className="execution-files">Proposed files: {files.map(String).join(", ")}</p>}
            <div className="execution-actions">
              {state === "AWAITING_APPROVAL" && <Link className="text-link" to="/approvals">Review required approvals →</Link>}
              <button type="button" onClick={() => void inspectRuntime(runtime)}>View progress and evidence</button>
            </div>
            {selectedRuntimeId === String(runtime.id) && <pre className="execution-evidence">
              {JSON.stringify({ events: runtimeEvents, proposed_actions: codingActions }, null, 2)}
            </pre>}
          </article>;
        })}</div>
      </section>}
      {runs.length > 0 && <section className="panel">
        <div className="panel-heading"><h3>Terminal activity</h3></div>
        {runs.map((run) => {
          const state = String(run.state ?? run.status ?? "UNKNOWN");
          const id = String(run.id);
          const output = [run.stdout, run.stderr].filter(
            (value): value is string => typeof value === "string" && value.length > 0,
          ).join("\n");
          return <div className="list-row" key={id}>
            <span className={`task-status ${state.toLowerCase()}`} />
            <span><strong>{Array.isArray(run.command) ? run.command.join(" ") : String(run.command ?? id)}</strong><small>{state} · {String(run.created_at ?? "Time will be available after sync")}</small></span>
            <b>{run.exit_code == null
              ? state === "APPROVED" ? "Ready to run" : state === "PENDING" ? "Awaiting approval" : "In progress"
              : Number(run.exit_code) === 0 ? "Succeeded" : `Failed · exit code ${String(run.exit_code)}`}</b>
            {state === "APPROVED" && <button
              type="button"
              onClick={() => void executeApprovedTerminal(id)}
              disabled={executingTerminalId === id}
            >{executingTerminalId === id ? "Running..." : "Run approved command"}</button>}
            {output && <details><summary>View command output</summary><pre>{output}</pre></details>}
          </div>;
        })}
      </section>}
    </>}
  </div>;
}
