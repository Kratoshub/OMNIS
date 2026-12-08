import { useState } from "react";

interface GuideEntry {
  key: string;
  title: string;
  whatItDoes: string;
  whyItExists: string;
  steps: string[];
}

const PAGE_GUIDES: Record<string, GuideEntry> = {
  "/chat": {
    key: "chat",
    title: "Converse · Local AI Assistant",
    whatItDoes: "Chat with your local Ollama models with full awareness of your active workspace, semantic memory, and uploaded attachments.",
    whyItExists: "Gives you private, offline technical Q&A, codebase inspection, and instant handoff into Workflow Center when you want to build an app.",
    steps: [
      "Ask any technical, architectural, or workspace question directly in the composer.",
      "Attach PDFs, Markdown, CSVs, code files, or screenshots for grounded analysis.",
      "Type a build request (e.g. 'Build a CRM') to launch Workflow Center Studio with your brief pre-filled.",
    ],
  },
  "/workflows": {
    key: "workflows",
    title: "Workflow Center Studio",
    whatItDoes: "Autonomous 6-stage full-stack application builder that generates relational SQLAlchemy + FastAPI backends, multi-page SaaS UIs with Chart.js, and verified TestClient suites.",
    whyItExists: "Turns a Project Name, Project Brief, and optional PRD/mockup attachments into a runnable local web application with zero cloud lock-in.",
    steps: [
      "Enter a clean Project Name (used for branding) and a detailed Project Brief (modules, users, workflows).",
      "Optionally attach a PRD, PDF, CSV, or wireframe mockup using the Attach Files button.",
      "Click 'Execute Until Complete', watch live progress, then click 'Open Live App' to launch on localhost.",
    ],
  },
  "/projects": {
    key: "projects",
    title: "Projects · Workspace Registry",
    whatItDoes: "Central registry of every generated and imported local workspace, showing stack tags, live runner status, and architecture summaries.",
    whyItExists: "Keeps your active workspace synchronized across Chat, Workflow Center, Memory, and the Managed Live App Runner.",
    steps: [
      "Click 'Open Live App' on any full-stack project to start its local FastAPI + SQLite server.",
      "Click 'Iterate in Chat' to switch active context and request upgrades conversationally.",
      "Use 'Set active' or 'Analyze' to re-index repository symbols and architecture.",
    ],
  },
  "/memory": {
    key: "memory",
    title: "Memory · Local Semantic Knowledge",
    whatItDoes: "Stores persistent facts, preferences, and project insights indexed locally with SQLite and local embeddings.",
    whyItExists: "Ensures OMNIS remembers your decisions and architecture preferences across sessions without uploading anything to the cloud.",
    steps: [
      "Search stored memories by keyword or semantic meaning.",
      "Add durable facts manually or accept suggestions surfaced from Chat.",
      "Delete outdated entries anytime to keep retrieval sharp.",
    ],
  },
  "/google": {
    key: "google",
    title: "Google Suite Integration",
    whatItDoes: "Optional local connector for Gmail, Calendar, Drive, Docs, and Maps with explicit approval controls.",
    whyItExists: "Lets you query or act on workspace tools only when you explicitly connect OAuth credentials.",
    steps: [
      "Connect your Google OAuth credentials in Settings if you want online workspace access.",
      "Use natural commands to summarize threads or schedule events with approval gates.",
      "Leave disconnected for 100% offline local-only operation.",
    ],
  },
  "/setup": {
    key: "setup",
    title: "System Setup & Model Manager",
    whatItDoes: "Detects your CPU/RAM/GPU hardware, manages Ollama connectivity, and downloads recommended local coding & reasoning models.",
    whyItExists: "Eliminates manual CLI setup so OMNIS automatically pairs your hardware with the strongest local models it can run smoothly.",
    steps: [
      "Review your detected hardware tier (Lite, Standard, Plus, Workstation, or Custom).",
      "Install or update recommended models with live byte progress and pause/resume.",
      "Verify 'AI Synthesis Mode' is active before launching builds in Workflow Center.",
    ],
  },
  "/notifications": {
    key: "notifications",
    title: "Notification Center",
    whatItDoes: "Real-time feed of workflow completions, self-healing events, approvals, and system health alerts in your local timezone.",
    whyItExists: "Keeps long-running autonomous builds and approval requests visible without interrupting your flow.",
    steps: [
      "Filter alerts across Execution, Projects, Approvals, Tasks, Memory, and System Health.",
      "Click any action button to jump directly to the related workflow or project.",
      "Snooze, dismiss, or mark all read to keep your inbox clear.",
    ],
  },
};

export function PageGuide({ path }: { path: string }) {
  const cleanPath = path.split("?")[0] || "/";
  const guide = Object.entries(PAGE_GUIDES).find(([prefix]) =>
    cleanPath === prefix || cleanPath.startsWith(`${prefix}/`),
  )?.[1];
  const [open, setOpen] = useState(false);

  if (!guide) return null;

  return (
    <>
      <button
        type="button"
        className="secondary-button"
        style={{ padding: "5px 10px", fontSize: 12 }}
        aria-expanded={open}
        data-testid={`page-guide-toggle-${guide.key}`}
        onClick={() => setOpen((v) => !v)}
      >
        {open ? "Hide Guide" : "? Guide"}
      </button>
      {open && (
        <section
          className="notice"
          role="region"
          aria-label={`${guide.title} guide`}
          data-testid={`page-guide-panel-${guide.key}`}
          style={{
            gridColumn: "1 / -1",
            marginTop: 12,
            display: "grid",
            gap: 8,
            textAlign: "left",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
            <strong>{guide.title}</strong>
            <button
              type="button"
              className="secondary-button"
              style={{ padding: "3px 8px", fontSize: 11 }}
              onClick={() => {
                setOpen(false);
                try {
                  localStorage.setItem(`omnis-guide-dismissed-${guide.key}`, "1");
                } catch {
                  /* ignore storage errors */
                }
              }}
            >
              Dismiss
            </button>
          </div>
          <p style={{ margin: 0 }}><strong>What it does:</strong> {guide.whatItDoes}</p>
          <p style={{ margin: 0 }}><strong>Why it exists:</strong> {guide.whyItExists}</p>
          <ol style={{ margin: "4px 0 0", paddingLeft: 20, display: "grid", gap: 4 }}>
            {guide.steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        </section>
      )}
    </>
  );
}
