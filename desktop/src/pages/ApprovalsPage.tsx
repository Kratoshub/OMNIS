import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";
import { PageHeader, EmptyState } from "../components/Shell";
import { api, type Json } from "../api/client";
import { useAppStore } from "../state/app-store";
import { cardVariants, motionTransition } from "../motion";
import { Link } from "react-router-dom";

export function ApprovalsPage() {
  const approvals = useAppStore((state) => state.approvals);
  const eventCursor = useAppStore((state) => state.eventCursor);
  const [pluginPending, setPluginPending] = useState<Json[]>([]);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    void api.pluginApprovals?.()
      ?.then((list) => {
        if (active && Array.isArray(list)) setPluginPending(list);
      })
      ?.catch(() => {});
    return () => { active = false; };
  }, [approvals.length, eventCursor]);

  const pending: Json[] = [
    ...approvals,
    ...pluginPending.map((p): Json => ({
      id: p.id,
      kind: "plugin_action",
      title: p.title ?? `${String(p.plugin_id)}.${String(p.action_name)}`,
      reason: `High-risk plugin capability '${String(p.action_name)}' awaits your explicit approval.`,
      risk_classification: "high_risk",
      status: p.state ?? "AWAITING_APPROVAL",
      created_at: p.created_at,
      arguments: p.arguments,
    })),
  ];
  const [details, setDetails] = useState<Record<string, unknown> | null>(null);
  const approve = async (item: Record<string, unknown>) => {
    const id = String(item.id);
    const kind = String(item.kind);
    try {
      if (kind === "plugin_action") {
        await api.approvePluginProposal?.(id);
        setPluginPending((prev) => prev.filter((p) => String(p.id) !== id));
      }
      else if (kind === "runtime_execution") await api.executeRuntime(String(item.runtime_id ?? id));
      else if (kind === "plan" && item.runtime_id) await api.approveRuntime(String(item.runtime_id));
      else if (item.coding_action_id) await api.approveCodingAction(String(item.coding_action_id));
      else if (kind === "terminal") await api.approveTerminal(id);
      else if (kind === "changeset") await api.approveChangeSet(id);
      else await api.approvePlan(id);
      setMessage(kind === "runtime_execution" ? "Approved changes and tests are running." : "Approval submitted.");
      await useAppStore.getState().refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Approval failed");
    }
  };
  const reject = async (item: Record<string, unknown>) => {
    try {
      if (item.kind === "plugin_action") {
        await api.rejectPluginProposal?.(String(item.id));
        setPluginPending((prev) => prev.filter((p) => String(p.id) !== String(item.id)));
      }
      else if (item.coding_action_id) await api.rejectCodingAction(String(item.coding_action_id));
      else await api.rejectApproval(String(item.id));
      setMessage("Proposal rejected.");
      await useAppStore.getState().refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Rejection failed");
    }
  };
  const review = async (item: Record<string, unknown>) => {
    try {
      if (item.kind === "plan") setDetails(await api.plan(String(item.id)));
      else if (item.kind === "changeset") setDetails(await api.changeSet(String(item.id)));
      else if (item.kind === "terminal") setDetails(await api.terminalExecution(String(item.id)));
      else if (item.kind === "runtime_execution") setDetails(await api.runtimes(String(item.runtime_id ?? item.id)));
      else setDetails(item);
    } catch {
      setMessage("Unable to load the full approval details. Refresh and try again.");
    }
  };
  return <div className="page"><PageHeader eyebrow="HUMAN IN THE LOOP" title="Approval center" action={<span className="connection-chip amber">{pending.length ? `${pending.length} pending` : "Clear"}</span>} />{message && <motion.div key={message} className="notice" role="status" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={motionTransition}>{message}</motion.div>}{pending.length === 0 ? <EmptyState title="The approval queue is clear" purpose="This center gives you control over plans and actions that need human review before OMNIS proceeds." whyItMatters="Explicit approval keeps consequential execution transparent and under your control." nextStep="Create a plan or request an action that requires review; OMNIS will bring it here before proceeding." /> : <div className="approval-list"><AnimatePresence initial={false}>{pending.map((item, index) => {
    const kind = String(item.kind ?? "ACTION");
    const executing = kind === "runtime_execution";
    const title = String(item.title ?? item.command ?? "Action details are being prepared");
    const description = executing
      ? "Every proposed file and test command has been approved. Review the runtime, then explicitly start the changes and tests."
      : item.coding_action_id
        ? `Review this proposed ${kind === "terminal" ? "test command" : "file change"} before OMNIS proceeds.`
        : String(item.reason ?? "Review this action before OMNIS can continue.");
    const canReject = !executing && (kind === "changeset" || kind === "terminal" || kind === "plugin_action" || Boolean(item.coding_action_id));
    return <motion.article layout className="approval-card" key={`${kind}:${String(item.id)}`} initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={{ ...motionTransition, delay: Math.min(index * 0.04, 0.16) }}>
      <div className="approval-icon" aria-hidden="true">!</div>
      <div className="approval-body"><div className="memory-meta"><span className="tag amber">{kind.replace(/_/g, " ").toUpperCase()}</span><span>{String(item.status ?? item.state ?? "PENDING")}</span></div><h3>{title}</h3><p>{description}</p>
        <div className="approval-context">
          <span>Risk: {String(item.risk_classification ?? item.risk ?? "Not assessed")}</span>
          {Boolean(item.created_at) && <time dateTime={String(item.created_at)}>Requested {String(item.created_at)}</time>}
          {Boolean(item.project_id) && <span>Project {String(item.project_id)}</span>}
        </div>
        {Boolean(item.runtime_id) && <Link className="text-link" to="/monitor">View linked execution →</Link>}
      </div>
      <div className="approval-actions">
        <button type="button" onClick={() => void approve(item)} className="primary-button">{executing ? "Run approved changes" : "Approve"}</button>
        <button type="button" onClick={() => void review(item)}>Review details</button>
        {canReject && <button type="button" onClick={() => void reject(item)}>Reject</button>}
      </div>
    </motion.article>;
  })}</AnimatePresence></div>}{details && <motion.div className="panel detail-panel" initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={motionTransition}><div className="panel-heading"><h3>Approval details</h3><button className="icon-button" aria-label="Close approval details" onClick={() => setDetails(null)}>×</button></div><pre>{JSON.stringify(details, null, 2)}</pre></motion.div>}</div>;
}
