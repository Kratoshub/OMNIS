import { AnimatePresence, motion } from "framer-motion";
import { PageHeader, EmptyState } from "../components/Shell";
import { useAppStore } from "../state/app-store";
import { api } from "../api/client";
import { Link } from "react-router-dom";
import { cardVariants, motionTransition } from "../motion";

export function TasksPage() {
  const tasks = useAppStore((state) => state.tasks);
  const refresh = useAppStore((state) => state.refresh);
  const update = async (id: string, status: string) => { await api.updateTask(id, status); await refresh(); };
  return <div className="page"><PageHeader eyebrow="ORCHESTRATION" title="Task queue" action={<span className="connection-chip">Live from tasks</span>} />{tasks.length === 0 ? <EmptyState title="OMNIS is ready to turn intent into tracked work" purpose="The task queue makes plans and next actions visible as manageable, persistent steps." whyItMatters="Tracking work lets OMNIS reason about progress, dependencies, and what should happen next." nextStep="Describe a goal or ask OMNIS to create a plan in chat; resulting tasks will appear here." action={<Link className="text-link" to="/chat">Plan work with OMNIS →</Link>} /> : <div className="task-list"><AnimatePresence initial={false}>{tasks.map((task, index) => <motion.div layout className="task-row" key={String(task.id)} initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={{ ...motionTransition, delay: Math.min(index * 0.035, 0.14) }}><span className={`task-status ${String(task.status).toLowerCase()}`} /><div><strong>{String(task.title ?? "Task details are being prepared")}</strong><small>{String(task.status)} · {String(task.id).slice(0, 8)}</small></div><select value={String(task.status)} onChange={(event) => void update(String(task.id), event.target.value)}><option value="pending">Pending</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="failed">Failed</option><option value="cancelled">Cancelled</option></select></motion.div>)}</AnimatePresence></div>}</div>;
}
