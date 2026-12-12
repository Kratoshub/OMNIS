import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { glassCardVariants, spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "../components/OmnisCore";
import { timeOfDayGreeting } from "../components/WorkspaceShell";

function formatOwnerName(raw: string): string {
  const clean = raw.trim();
  if (!clean) return "";
  // Soften ALL-CAPS saved profiles ("SIVA" -> "Siva") while keeping intentional mixed casing
  if (clean === clean.toUpperCase() && /[A-Z]/.test(clean)) {
    return clean
      .toLowerCase()
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }
  return clean;
}

export function HomePage() {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const [voiceHint, setVoiceHint] = useState(false);

  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const memories = useAppStore((s) => s.memories);
  const tasks = useAppStore((s) => s.tasks);
  const approvals = useAppStore((s) => s.approvals);
  const connected = useAppStore((s) => s.connected);

  const telemetry = useCoreStore((s) => s.telemetry);
  const triggerKeystrokePulse = useCoreStore((s) => s.triggerKeystrokePulse);
  const projectBrainOpen = useCoreStore((s) => s.projectBrainOpen);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const toggleCoreInspector = useCoreStore((s) => s.toggleCoreInspector);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;
  const openTasks = tasks.filter((t) => String(t.status ?? "") !== "completed");
  const ownerDisplay = formatOwnerName(telemetry.ownerName ?? "");
  const baseGreeting = timeOfDayGreeting();
  const modelLabel = telemetry.activeModel
    ? telemetry.activeModel.split(":")[0].replace(/^llama/i, "Llama ").replace(/^qwen/i, "Qwen ")
    : telemetry.ollamaReachable
      ? "Local AI"
      : "Offline";

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = prompt.trim();
    if (!q) {
      navigate("/workspace");
      return;
    }
    navigate(`/workspace?ask=${encodeURIComponent(q)}&send=1`);
  };

  return (
    <div className="omnis-home-canvas">
      <div className="omnis-home-center">
        {/* Centerpiece: True-to-Logo Living 3D OMNIS Core */}
        <OmnisCore
          size="hero"
          onClick={() => toggleCoreInspector()}
          ariaLabel="OMNIS Living Intelligence Core — click to inspect status"
        />

        {/* Personalized Time-of-Day Greeting */}
        <motion.h1
          className="omnis-home-greeting"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: spatialEase }}
        >
          <span>{baseGreeting}</span>
          {ownerDisplay ? `, ${ownerDisplay}.` : "."}
        </motion.h1>

        {/* Subtle Live Project Intelligence Summary (100% Real Runtime State) */}
        <motion.div
          className="omnis-home-intel-strip"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.06, duration: 0.36, ease: spatialEase }}
        >
          <span className={`live-dot ${telemetry.ollamaReachable ? "emerald" : connected ? "amber" : "crimson"}`} />
          <span>
            <strong>{projects.length}</strong> {projects.length === 1 ? "Active Project" : "Active Projects"}
          </span>
          <span className="omnis-intel-sep">·</span>
          <span>
            {telemetry.runningWorkflows > 0 ? (
              <>
                <strong style={{ color: "var(--cyan)" }}>{telemetry.runningWorkflows}</strong>{" "}
                {telemetry.runningWorkflows === 1 ? "Workflow Running" : "Workflows Running"}
              </>
            ) : (
              <span>Studio Ready</span>
            )}
          </span>
          <span className="omnis-intel-sep">·</span>
          <span>
            <strong>{memories.length}</strong> Memory {memories.length === 1 ? "Node" : "Nodes"}
          </span>
          <span className="omnis-intel-sep">·</span>
          <span>
            <strong>{modelLabel}</strong> {telemetry.ollamaReachable ? "Installed" : ""}
          </span>
        </motion.div>

        {/* Universal Smoked-Glass Command Composer */}
        <motion.form
          className="omnis-composer-pill"
          onSubmit={handleSubmit}
          initial={{ opacity: 0, y: 12, scale: 0.985 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ delay: 0.1, duration: 0.4, ease: spatialEase }}
        >
          <OmnisCore size="mini" decorative />
          <input
            type="text"
            value={prompt}
            placeholder="What would you like to build today?…"
            aria-label="Universal command to OMNIS"
            onChange={(e) => {
              setPrompt(e.target.value);
              triggerKeystrokePulse();
            }}
          />
          <div className="omnis-composer-controls">
            <button
              type="button"
              className="omnis-composer-chip"
              title="Attach files or context in AI Workspace"
              onClick={() => navigate("/workspace")}
            >
              [+] Context
            </button>
            <button
              type="button"
              className="omnis-composer-chip mono"
              title="Switch Local Ollama or Online Multi-API models"
              onClick={() => navigate("/models")}
            >
              {telemetry.activeModel
                ? telemetry.activeModel.split(":")[0]
                : telemetry.connectivityMode === "local"
                  ? "Local AI"
                  : "Hybrid AI"}{" "}
              ▾
            </button>
            <button
              type="button"
              className="omnis-composer-chip"
              style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", padding: "6px 9px" }}
              title="Voice Input (v2 native voice pipeline slot)"
              aria-label="Voice input"
              onClick={() => setVoiceHint((v) => !v)}
            >
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <rect x="9" y="2" width="6" height="11" rx="3" />
                <path d="M5 10a7 7 0 0 0 14 0" />
                <path d="M12 17v5M9 22h6" />
              </svg>
            </button>
            <button type="submit" className="omnis-composer-run">
              ↵ Run
            </button>
          </div>
        </motion.form>

        {voiceHint && (
          <p className="muted" style={{ marginTop: 8, fontSize: 11.5 }}>
            Native voice input pipeline slot ready — connect microphone &amp; speech model in{" "}
            <Link to="/settings" style={{ color: "var(--gold-bright)" }}>Settings → Workspace &amp; Voice</Link>.
          </p>
        )}

        {/* Exactly 3 Floating Glass Quick Actions (65%+ canvas stays visually open) */}
        <motion.div
          className="omnis-home-actions"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.16, duration: 0.38, ease: spatialEase }}
        >
          <Link to={activeProject ? "/workspace" : "/projects"} className="glass-pill">
            <span style={{ color: "var(--gold-bright)" }}>✦</span>
            <span>
              Continue Project{activeProject ? ` — ${activeProject.name}` : ""}
            </span>
          </Link>
          <Link to="/workflows" className="glass-pill">
            <span style={{ color: "var(--cyan)" }}>⚡</span>
            <span>Workflow Studio — 9-Stage Build</span>
          </Link>
          <button
            type="button"
            className="glass-pill"
            onClick={() => toggleProjectBrain(true)}
          >
            <span style={{ color: "var(--gold-bright)" }}>◈</span>
            <span>
              Project Brain — {memories.length} Memory {memories.length === 1 ? "Node" : "Nodes"}
            </span>
          </button>
        </motion.div>
      </div>

      {/* Floating Right Mini Project Brain Card — collapses smoothly when full Project Brain drawer is open */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.aside
            key="home-brain-mini"
            className="glass-panel glass-panel-gold omnis-home-brain-mini"
            aria-label="Project Brain summary"
            data-testid="home-project-brain-mini"
            variants={glassCardVariants}
            initial="initial"
            animate="animate"
            exit={{ opacity: 0, x: 24, scale: 0.96, transition: { duration: 0.2, ease: spatialEase } }}
          >
            <div className="omnis-home-brain-mini-head">
              <span>◈ PROJECT BRAIN</span>
              <button
                type="button"
                className="omnis-topbar-action-btn"
                style={{ padding: "2px 6px" }}
                onClick={() => toggleProjectBrain(true)}
                title="Expand full Project Brain"
              >
                Expand ↗
              </button>
            </div>

            {/* Minimalist Gold-Line Architecture Node Diagram */}
            <svg viewBox="0 0 220 62" className="omnis-brain-mini-graph" aria-hidden="true">
              <path d="M 38 31 H 74 M 116 31 C 134 31 134 14 152 14 M 116 31 H 152 M 116 31 C 134 31 134 48 152 48" stroke="rgba(216,184,99,0.55)" strokeWidth="1.2" fill="none" />
              <rect x="6" y="21" width="32" height="20" rx="5" fill="rgba(216,184,99,0.12)" stroke="rgba(216,184,99,0.45)" />
              <rect x="74" y="19" width="42" height="24" rx="6" fill="rgba(216,184,99,0.22)" stroke="#ecd289" />
              <rect x="152" y="6" width="56" height="15" rx="4" fill="rgba(56,232,255,0.1)" stroke="rgba(56,232,255,0.4)" />
              <rect x="152" y="23" width="56" height="15" rx="4" fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.14)" />
              <rect x="152" y="40" width="56" height="15" rx="4" fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.14)" />
            </svg>

            <div className="omnis-brain-mini-kv">
              <div>
                Project: <strong>{activeProject ? activeProject.name : "None selected"}</strong>
              </div>
              <div>
                Status:{" "}
                <strong style={{ color: connected ? "var(--emerald)" : "var(--amber)" }}>
                  {connected ? "Synced & Grounded" : "Offline"}
                </strong>
              </div>
              <div>
                Gates:{" "}
                <strong style={{ color: approvals.length > 0 ? "var(--amber)" : "var(--cyan)" }}>
                  {approvals.length > 0 ? `${approvals.length} Awaiting Approval` : "All Clear"}
                </strong>
              </div>
              <div>
                Active Tasks: <strong>{openTasks.length}</strong>
              </div>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>
    </div>
  );
}
