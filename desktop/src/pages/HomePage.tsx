import { type FormEvent, type MouseEvent, useEffect, useMemo, useRef, useState } from "react";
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
  if (clean === clean.toUpperCase() && /[A-Z]/.test(clean)) {
    return clean
      .toLowerCase()
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }
  return clean;
}

function formatRealRelativeTime(iso: string): string {
  if (!iso) return "";
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - ms) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.floor(diffHr / 24)}d ago`;
}

function handleSpecularMove(e: MouseEvent<HTMLElement>) {
  const rect = e.currentTarget.getBoundingClientRect();
  e.currentTarget.style.setProperty("--mx", `${e.clientX - rect.left}px`);
  e.currentTarget.style.setProperty("--my", `${e.clientY - rect.top}px`);
}

interface AmbientPulseItem {
  id: string;
  eyebrow: string;
  detail: string;
  to: string;
  tone: "cyan" | "gold" | "emerald" | "amber";
}

export function HomePage() {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const [voiceHint, setVoiceHint] = useState(false);
  const [pulseIndex, setPulseIndex] = useState(0);

  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const memories = useAppStore((s) => s.memories);
  const tasks = useAppStore((s) => s.tasks);
  const approvals = useAppStore((s) => s.approvals);
  const connected = useAppStore((s) => s.connected);

  const telemetry = useCoreStore((s) => s.telemetry);
  const latestActivity = useCoreStore((s) => s.latestActivity);
  const coreState = useCoreStore((s) => s.coreState);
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

  // 100%-Real Ambient Intelligence Pulse stream — zero fabricated insights or fake timestamps
  const ambientPulses = useMemo<AmbientPulseItem[]>(() => {
    const items: AmbientPulseItem[] = [];
    if (activeProject) {
      items.push({
        id: `proj-${activeProject.id}`,
        eyebrow: "Currently Understanding",
        detail: `${activeProject.name} · Architecture synced in Project Brain`,
        to: "/brain",
        tone: "gold",
      });
    }
    if (approvals.length > 0) {
      items.push({
        id: `approvals-${approvals.length}`,
        eyebrow: "Approval Gate",
        detail: `${approvals.length} privileged action(s) awaiting your review`,
        to: "/activity",
        tone: "amber",
      });
    }
    if (telemetry.runningWorkflows > 0) {
      items.push({
        id: `wf-${telemetry.runningWorkflows}`,
        eyebrow: "Workflow Active",
        detail: `${telemetry.runningWorkflows} autonomous build pipeline(s) running`,
        to: "/workflows",
        tone: "cyan",
      });
    }
    if (memories.length > 0) {
      items.push({
        id: `mem-${memories.length}`,
        eyebrow: "Memory Connected",
        detail: `${memories.length} persistent ${memories.length === 1 ? "node" : "nodes"} linked across your Second Brain`,
        to: "/memory",
        tone: "gold",
      });
    }
    if (latestActivity?.title) {
      const rel = formatRealRelativeTime(latestActivity.timestamp);
      items.push({
        id: `act-${latestActivity.timestamp || latestActivity.title}`,
        eyebrow: "Recent Event",
        detail: rel ? `${latestActivity.title} · ${rel}` : latestActivity.title,
        to: "/activity",
        tone: "emerald",
      });
    }
    if (telemetry.ollamaReachable) {
      items.push({
        id: `model-${modelLabel}`,
        eyebrow: "Engine Normal",
        detail: `${modelLabel} running locally · 100% private & offline-first`,
        to: "/models",
        tone: "emerald",
      });
    }
    if (items.length === 0) {
      items.push({
        id: "ready-init",
        eyebrow: "Environment Ready",
        detail: "Import a repository into Project Brain or describe an application to synthesize",
        to: "/brain",
        tone: "cyan",
      });
    }
    return items;
  }, [
    activeProject,
    approvals.length,
    telemetry.runningWorkflows,
    memories.length,
    latestActivity,
    telemetry.ollamaReachable,
    modelLabel,
  ]);

  // Quietly rotate Ambient Intelligence Pulse every 24 seconds (never disruptive popups)
  useEffect(() => {
    if (ambientPulses.length <= 1) return;
    const timer = window.setInterval(() => {
      setPulseIndex((i) => (i + 1) % ambientPulses.length);
    }, 24_000);
    return () => window.clearInterval(timer);
  }, [ambientPulses.length]);

  const currentPulse = ambientPulses[pulseIndex % ambientPulses.length] ?? ambientPulses[0];
  const synapseActive =
    coreState === "USER_TYPING"
    || coreState === "AI_THINKING"
    || coreState === "STREAMING_RESPONSE"
    || coreState === "MEMORY_RETRIEVAL"
    || coreState === "WORKFLOW_EXECUTION";

  // Live OMNIS Execution Mode (Local / Hybrid / Online) shown right below the greeting
  const connectivityMode = telemetry.connectivityMode ?? "local";
  const modeMeta =
    connectivityMode === "online"
      ? {
          label: "Online Mode",
          detail: telemetry.onlineProviderName || "Cloud Multi-API Active",
          tone: "cyan",
        }
      : connectivityMode === "hybrid"
        ? {
            label: "Hybrid Mode",
            detail: `Local Ollama + ${telemetry.onlineProviderName || "Cloud Routing"}`,
            tone: "gold",
          }
        : {
            label: "Local Mode",
            detail: telemetry.ollamaReachable ? "Offline-First Private Engine" : "Private Local Runtime",
            tone: telemetry.ollamaReachable ? "emerald" : "amber",
          };

  // Single unified clock syncing the Gold Core->Brain synapse packet with the Cyan Project Brain relay across ALL 3 destination nodes
  const outerPathRef = useRef<SVGPathElement | null>(null);
  const outerDotRef = useRef<SVGCircleElement | null>(null);
  const innerBranchRefs = useRef<(SVGPathElement | null)[]>([null, null, null]);
  const innerDotRef = useRef<SVGCircleElement | null>(null);
  const targetBoxRefs = useRef<(SVGRectElement | null)[]>([null, null, null]);
  const synapseActiveRef = useRef(synapseActive);
  synapseActiveRef.current = synapseActive;

  useEffect(() => {
    if (projectBrainOpen || import.meta.env.MODE === "test") return;
    let rafId = 0;
    let elapsed = 0;
    let lastTs = performance.now();

    const easeInOut = (t: number) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);

    const tick = (now: number) => {
      rafId = window.requestAnimationFrame(tick);
      if (document.hidden) {
        lastTs = now;
        return;
      }
      const dt = Math.min(0.08, (now - lastTs) / 1000);
      lastTs = now;
      const beatSec = synapseActiveRef.current ? 2.2 : 3.6;
      elapsed += dt / beatSec;

      const beatIdx = Math.floor(elapsed);
      const branch = beatIdx % 3; // Cycles cleanly: 0 (Top) -> 1 (Middle) -> 2 (Bottom)
      const u = elapsed - beatIdx;

      // Phase 1 (u: 0.00 -> 0.48): Gold packet travels from Living Core -> Project Brain card edge
      const outerPath = outerPathRef.current;
      const outerDot = outerDotRef.current;
      if (outerPath && outerDot && typeof outerPath.getTotalLength === "function") {
        if (u <= 0.5) {
          const p = Math.min(1, u / 0.48);
          const pt = outerPath.getPointAtLength(easeInOut(p) * outerPath.getTotalLength());
          const op = u < 0.07 ? u / 0.07 : u > 0.43 ? Math.max(0, (0.5 - u) / 0.07) : 1;
          outerDot.setAttribute("cx", pt.x.toFixed(2));
          outerDot.setAttribute("cy", pt.y.toFixed(2));
          outerDot.setAttribute("opacity", (op * 0.94).toFixed(3));
        } else {
          outerDot.setAttribute("opacity", "0");
        }
      }

      // Phase 2 (u: 0.45 -> 0.90): Cyan packet receives handoff at left node -> central hub -> active branch (0/1/2)
      const branchPath = innerBranchRefs.current[branch];
      const innerDot = innerDotRef.current;
      if (branchPath && innerDot && typeof branchPath.getTotalLength === "function") {
        if (u >= 0.45 && u <= 0.92) {
          const p = Math.min(1, (u - 0.45) / 0.45);
          const pt = branchPath.getPointAtLength(easeInOut(p) * branchPath.getTotalLength());
          const op = u < 0.5 ? (u - 0.45) / 0.05 : u > 0.85 ? Math.max(0, (0.92 - u) / 0.07) : 1;
          innerDot.setAttribute("cx", pt.x.toFixed(2));
          innerDot.setAttribute("cy", pt.y.toFixed(2));
          innerDot.setAttribute("opacity", (op * 0.96).toFixed(3));
        } else {
          innerDot.setAttribute("opacity", "0");
        }
      }

      // Illuminate ONLY the exact destination node (Top / Middle / Bottom) as the cyan packet arrives
      const isLight = document.documentElement.getAttribute("data-theme") === "alabaster";
      for (let i = 0; i < 3; i += 1) {
        const box = targetBoxRefs.current[i];
        if (!box) continue;
        const isHit = i === branch && u >= 0.76 && u <= 0.99;
        const glow = isHit
          ? u < 0.85
            ? (u - 0.76) / 0.09
            : Math.max(0, (0.99 - u) / 0.14)
          : 0;
        const strokeAlpha = 0.18 + glow * 0.76;
        const fillAlpha = 0.04 + glow * 0.18;
        const activeRgb = isLight ? "8,137,163" : "56,232,255";
        const restStroke = isLight ? "rgba(156,117,30,0.24)" : "rgba(255,255,255,0.14)";
        const restFill = isLight ? "rgba(156,117,30,0.05)" : "rgba(255,255,255,0.035)";
        box.setAttribute("stroke", glow > 0.05 ? `rgba(${activeRgb},${strokeAlpha.toFixed(2)})` : restStroke);
        box.setAttribute("fill", glow > 0.05 ? `rgba(${activeRgb},${fillAlpha.toFixed(2)})` : restFill);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [projectBrainOpen]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = prompt.trim();
    if (!q) {
      navigate("/workspace");
      return;
    }
    setPrompt("");
    // Send directly through the unified conversation pipeline so the reply streams immediately without double-Enter or race resets
    void (async () => {
      const store = useAppStore.getState();
      if (!store.activeConversationId && !store.busy) {
        await store.initializeConversations();
      }
      await useAppStore.getState().sendMessage(q, []);
    })();
    navigate("/workspace");
  };

  return (
    <div className="omnis-home-canvas">
      {/* Subtle Core <-> Project Brain Optical Neural Synapse Line (visible only when mini card floats right) */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.svg
            key="core-brain-synapse"
            className={`omnis-core-brain-synapse ${synapseActive ? "active" : ""}`}
            viewBox="0 0 1000 600"
            preserveAspectRatio="none"
            aria-hidden="true"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.35, ease: spatialEase }}
          >
            <defs>
              <linearGradient id="omnisSynapseGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#38e8ff" stopOpacity="0.45" />
                <stop offset="55%" stopColor="#ecd289" stopOpacity="0.32" />
                <stop offset="100%" stopColor="#d8b863" stopOpacity="0.52" />
              </linearGradient>
            </defs>
            <path
              ref={outerPathRef}
              id="omnisSynapsePath"
              d="M 555 210 C 660 210, 710 296, 815 296"
              fill="none"
              stroke="url(#omnisSynapseGrad)"
              strokeWidth="1.2"
              strokeDasharray="3 6"
            />
            <circle ref={outerDotRef} cx="555" cy="210" r="2.8" fill="#ecd289" opacity="0" />
          </motion.svg>
        )}
      </AnimatePresence>

      <div className="omnis-home-center">
        {/* Centerpiece: True-to-Logo Living 3D OMNIS Core */}
        <OmnisCore
          size="hero"
          onClick={() => toggleCoreInspector()}
          ariaLabel="OMNIS Living Intelligence Core — click to inspect status"
        />

        {/* Refined Editorial Greeting */}
        <motion.h1
          className="omnis-home-greeting"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.42, ease: spatialEase }}
        >
          <span>{baseGreeting}</span>
          {ownerDisplay ? `, ${ownerDisplay}.` : "."}
        </motion.h1>

        {/* Present OMNIS Runtime State (Local / Hybrid / Online) — clickable to switch in Core Control Center */}
        <motion.button
          type="button"
          className="omnis-home-mode-line"
          data-testid="omnis-home-mode-badge"
          onClick={() => toggleCoreInspector()}
          title="Click to switch OMNIS between Local, Hybrid, and Online modes"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.04, duration: 0.36, ease: spatialEase }}
        >
          <span className={`live-dot ${modeMeta.tone}`} />
          <span className="omnis-home-mode-label">{modeMeta.label}</span>
          <span className="omnis-intel-sep">·</span>
          <span className="omnis-home-mode-sub">{modeMeta.detail}</span>
        </motion.button>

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

        {/* Ambient Intelligence Pulse — Quiet, 100%-Real Clickable Insight Rotating Every 24s */}
        <div className="omnis-ambient-pulse-bar" data-testid="omnis-ambient-pulse">
          <AnimatePresence mode="wait">
            <motion.button
              key={currentPulse.id}
              type="button"
              className="omnis-ambient-pulse-btn"
              onClick={() => navigate(currentPulse.to)}
              initial={{ opacity: 0, y: 5 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -5 }}
              transition={{ duration: 0.36, ease: spatialEase }}
              title="Click to open source in OMNIS"
            >
              <span className={`live-dot ${currentPulse.tone}`} />
              <span className="omnis-ambient-pulse-eyebrow">{currentPulse.eyebrow}:</span>
              <span className="omnis-ambient-pulse-detail">{currentPulse.detail}</span>
              <span className="omnis-ambient-pulse-arrow">↗</span>
            </motion.button>
          </AnimatePresence>
        </div>

        {/* Universal Smoked-Glass Command Composer with Tactile Specular Rim Follow */}
        <motion.form
          className="omnis-composer-pill omnis-specular-surface"
          onSubmit={handleSubmit}
          onMouseMove={handleSpecularMove}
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
          <Link to={activeProject ? "/workspace" : "/brain"} className="glass-pill">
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

      {/* Floating Right Mini Project Brain Card — connected to Core via Optical Synapse, collapses into full drawer */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.aside
            key="home-brain-mini"
            className="glass-panel glass-panel-gold omnis-home-brain-mini omnis-specular-surface"
            aria-label="Project Brain summary"
            data-testid="home-project-brain-mini"
            onMouseMove={handleSpecularMove}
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

            {/* Synchronized Gold->Cyan Architecture Node Diagram cycling cleanly across all 3 destination nodes */}
            <svg viewBox="0 0 220 62" className="omnis-brain-mini-graph" aria-hidden="true">
              <path
                d="M 38 31 H 74 M 116 31 C 134 31 134 14 152 14 M 116 31 H 152 M 116 31 C 134 31 134 48 152 48"
                stroke="rgba(216,184,99,0.52)"
                strokeWidth="1.2"
                fill="none"
              />
              {/* Hidden exact branch curves for 100%-synced Core->Brain->Node relay */}
              <path ref={(el) => { innerBranchRefs.current[0] = el; }} d="M 6 31 H 116 C 134 31 134 14 152 14" fill="none" stroke="none" />
              <path ref={(el) => { innerBranchRefs.current[1] = el; }} d="M 6 31 H 152" fill="none" stroke="none" />
              <path ref={(el) => { innerBranchRefs.current[2] = el; }} d="M 6 31 H 116 C 134 31 134 48 152 48" fill="none" stroke="none" />
              <rect x="6" y="21" width="32" height="20" rx="5" fill="rgba(216,184,99,0.12)" stroke="rgba(216,184,99,0.45)" />
              <rect x="74" y="19" width="42" height="24" rx="6" fill="rgba(216,184,99,0.22)" stroke="#ecd289" />
              <rect ref={(el) => { targetBoxRefs.current[0] = el; }} x="152" y="6" width="56" height="15" rx="4" fill="rgba(255,255,255,0.035)" stroke="rgba(255,255,255,0.14)" />
              <rect ref={(el) => { targetBoxRefs.current[1] = el; }} x="152" y="23" width="56" height="15" rx="4" fill="rgba(255,255,255,0.035)" stroke="rgba(255,255,255,0.14)" />
              <rect ref={(el) => { targetBoxRefs.current[2] = el; }} x="152" y="40" width="56" height="15" rx="4" fill="rgba(255,255,255,0.035)" stroke="rgba(255,255,255,0.14)" />
              <circle ref={innerDotRef} cx="6" cy="31" r="2.4" fill="#38e8ff" opacity="0" />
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
