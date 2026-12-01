import { FormEvent, useEffect, useState } from "react";
import { api, apiBaseUrl, type Json } from "../api/client";
import { EmptyState, PageHeader, StatCard } from "../components/Shell";
import { AutonomousWorkflowCard } from "../components/AutonomousWorkflowCard";
import { useAppStore } from "../state/app-store";

type Rec = Record<string, unknown>;
const asRec = (v: unknown): Rec => (v && typeof v === "object" && !Array.isArray(v) ? (v as Rec) : {});

export function WorkflowCenterPage() {
  const [workflows, setWorkflows] = useState<Rec[]>([]);
  const [objective, setObjective] = useState("");
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const list = await api.autonomousWorkflows?.(20);
      if (Array.isArray(list)) setWorkflows(list.map(asRec));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load workflows");
    }
  };

  useEffect(() => {
    void load();
    const pollTimer = window.setInterval(() => {
      void load();
    }, 1800);
    if (typeof EventSource === "undefined") {
      return () => window.clearInterval(pollTimer);
    }
    const es = new EventSource(`${apiBaseUrl}/events/stream`);
    es.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as { type?: string };
        if (parsed.type?.startsWith("workflow.")) void load();
      } catch {
        /* ignore malformed event */
      }
    };
    return () => {
      es.close();
      window.clearInterval(pollTimer);
    };
  }, []);

  const launchObjective = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = objective.trim();
    if (!trimmed || launching) return;
    setLaunching(true);
    setError("");
    try {
      const created = await api.startAutonomousWorkflow(trimmed, { run_async: true });
      setObjective("");
      if (created && typeof created === "object") {
        setWorkflows((prev) => [asRec(created), ...prev.filter((w) => w.id !== asRec(created).id)]);
      }
      await useAppStore.getState().refresh?.();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start autonomous workflow");
    } finally {
      setLaunching(false);
    }
  };

  const completedCount = workflows.filter((w) => w.state === "COMPLETED").length;
  const totalFixed = workflows.reduce((acc, w) => acc + Number(w.errors_fixed ?? 0), 0);
  const activeCount = workflows.filter((w) => w.state === "RUNNING" || w.state === "AWAITING_APPROVAL").length;

  return (
    <div className="page workflow-center-page">
      <PageHeader
        eyebrow="NIYANTRAKA · AUTONOMOUS ENGINE"
        title="Workflow Progress Center"
      />

      <div className="stats-grid">
        <StatCard label="Total Workflows" value={workflows.length} detail="Autonomous multi-stage builds" />
        <StatCard label="Active / Gated" value={activeCount} detail="Running or awaiting approval" />
        <StatCard label="Completed (100%)" value={completedCount} detail="Verified across all 4 gates" />
        <StatCard label="Auto-Repaired Errors" value={totalFixed} detail="Healed without user prompts" />
      </div>

      <section className="panel" aria-label="Launch autonomous objective">
        <h2>Launch Autonomous Software Execution</h2>
        <p>Provide an objective once—OMNIS plans, selects specialized models, generates code, runs tests/lint/typecheck/build, self-heals defects, and verifies to 100%.</p>
        <form className="awf-launch-form" onSubmit={(e) => void launchObjective(e)}>
          <input
            aria-label="Autonomous objective"
            placeholder="e.g. Build a SaaS landing page, Build a CRM dashboard, Create a billing API..."
            value={objective}
            onChange={(e) => setObjective(e.target.value)}
          />
          <button type="submit" className="primary-button" disabled={launching || !objective.trim()}>
            {launching ? "Executing Autonomously…" : "Execute Until Complete"}
          </button>
        </form>
        <div className="suggestions" style={{ marginTop: 10 }}>
          <button type="button" onClick={() => setObjective("Build a SaaS landing page.")}>Build a SaaS landing page</button>
          <button type="button" onClick={() => setObjective("Build a CRM analytics web app")}>Build a CRM analytics app</button>
          <button type="button" onClick={() => setObjective("Create a developer docs portal")}>Create a docs portal</button>
        </div>
        {error && <p className="inline-action-error" role="alert">{error}</p>}
      </section>

      {workflows.length === 0 ? (
        <EmptyState
          title="No autonomous workflows launched yet"
          purpose="Workflow Progress Center tracks multi-stage autonomous builds from 0% to 100% with live ETA, model routing, and self-healing telemetry."
          whyItMatters="You never need to type 'continue' or 'fix the errors'—OMNIS drives every subtask to verified completion."
          nextStep="Enter an objective above or ask Converse to 'Build a SaaS landing page.'"
        />
      ) : (
        <div className="awf-list">
          {workflows.map((wf) => (
            <AutonomousWorkflowCard
              key={String(wf.id)}
              workflow={wf}
              onUpdated={(updated) =>
                setWorkflows((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
              }
            />
          ))}
        </div>
      )}
    </div>
  );
}
