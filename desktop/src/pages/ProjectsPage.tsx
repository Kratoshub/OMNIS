import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import { PageHeader, EmptyState } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { useAppStore } from "../state/app-store";
import { api, type Json } from "../api/client";
import { cardVariants, motionTransition } from "../motion";

export function ProjectsPage() {
  const {
    projects, activeProjectId, setActiveProject, addProjectToState,
    removeProjectFromState, refresh,
  } = useAppStore();
  const [details, setDetails] = useState<Record<string, unknown> | null>(null);
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const analyze = async (id: string) => {
    try { setDetails(await api.analyzeProject(id)); await refresh(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Analysis failed"); }
  };
  const create = async () => {
    try {
      const project = await api.createProject(name.trim());
      addProjectToState(project);
      setName("");
      setMessage("Project created.");
      await refresh();
    }
    catch (error) { setMessage(error instanceof Error ? error.message : "Project creation failed"); }
  };
  const activate = async (id: string) => {
    try { await api.setActiveProject(id); setActiveProject(id); await refresh(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Could not activate project"); }
  };
  const remove = async (id: string) => {
    if (!window.confirm("Delete this project?")) return;
    try { await api.deleteProject(id); removeProjectFromState(id); await refresh(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Project deletion failed"); }
  };
  const analysisSummary = details as Json | null;

  return <div className="page">
    <PageHeader eyebrow="PROJECT AWARENESS" title="Projects" action={
      <div className="search-box">
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="New project name" />
        <button onClick={() => void create()} disabled={!name.trim()}>Create</button>
      </div>
    } />
    {message && <div className="notice">{message}</div>}
    {projects.length === 0
      ? <EmptyState title="A workspace gives OMNIS something to understand"
        purpose="Projects connect repository structure, technologies, tasks, and execution evidence."
        whyItMatters="Project context helps OMNIS answer engineering questions with repository-specific evidence instead of guesses."
        nextStep="Enter a project name above and select Create to register a workspace." />
      : <div className="card-grid"><AnimatePresence initial={false}>{projects.map((project, index) => {
        const path = project.path ?? project.root_path ?? "";
        return <motion.article layout className={`project-card ${activeProjectId === project.id ? "active" : ""}`} key={project.id} initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={{ ...motionTransition, delay: Math.min(index * 0.04, 0.16) }} whileHover={{ y: -3, borderColor: "rgba(91,227,211,.35)" }}>
          <div className="card-top">
            <span className="project-icon large">⌘</span>
            <button className="icon-button" onClick={() => void activate(project.id)} title="Set active project">
              {activeProjectId === project.id ? "●" : "○"}
            </button>
          </div>
          <h3>{project.name ?? path.split(/[\\/]/).pop()}</h3>
          <p>{path}</p>
          <div className="card-actions">
            <button onClick={() => void analyze(project.id)}>Analyze</button>
            <button onClick={() => void activate(project.id)}>Set active</button>
            <button onClick={() => void remove(project.id)}>Delete</button>
          </div>
          <details className="project-context">
            <summary>Strategic context</summary>
            <StrategicContextPanel assessment={project.strategic_context as Json | undefined} />
          </details>
        </motion.article>;
      })}</AnimatePresence></div>}
    <AnimatePresence>{analysisSummary && <motion.div className="panel detail-panel" initial="initial" animate="animate" exit="exit" variants={cardVariants} transition={motionTransition}>
      <div className="panel-heading">
        <div><p className="eyebrow">REPOSITORY UNDERSTANDING</p><h3>{String(analysisSummary.name ?? "Analysis complete")}</h3></div>
        <button className="icon-button" onClick={() => setDetails(null)}>×</button>
      </div>
      <div className="analysis-summary">
        <div><span>Languages</span><strong>{Array.isArray(analysisSummary.languages) ? analysisSummary.languages.join(", ") || "Awaiting analysis" : "Awaiting analysis"}</strong></div>
        <div><span>Frameworks</span><strong>{Array.isArray(analysisSummary.frameworks) ? analysisSummary.frameworks.join(", ") || "Awaiting analysis" : "Awaiting analysis"}</strong></div>
        <div><span>Files</span><strong>{Array.isArray(analysisSummary.files) && analysisSummary.files.length ? analysisSummary.files.length : "Awaiting index"}</strong></div>
        <div><span>Symbols</span><strong>{Array.isArray(analysisSummary.symbols) && analysisSummary.symbols.length ? analysisSummary.symbols.length : "Awaiting index"}</strong></div>
        <div><span>Dependencies</span><strong>{Array.isArray(analysisSummary.dependencies) && analysisSummary.dependencies.length ? analysisSummary.dependencies.length : "Awaiting index"}</strong></div>
        <div><span>Entry points</span><strong>{Array.isArray(analysisSummary.entry_points) ? analysisSummary.entry_points.length : "Awaiting index"}</strong></div>
      </div>
      <StrategicContextPanel assessment={analysisSummary.strategic_context as Json | undefined} />
    </motion.div>}</AnimatePresence>
  </div>;
}
