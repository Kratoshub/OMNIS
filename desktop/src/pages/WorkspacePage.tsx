import { FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { api, type ChatAttachment, type Json } from "../api/client";
import { glassCardVariants } from "../motion";
import { ProjectConstellation } from "../components/ProjectConstellation";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";

async function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result ?? "");
      const idx = result.indexOf(",");
      resolve(idx >= 0 ? result.slice(idx + 1) : result);
    };
    reader.onerror = () => reject(new Error(`Unable to read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function renderFormattedText(content: string) {
  const parts = content.split(/(```[\s\S]*?```)/g);
  return parts.map((segment, i) => {
    if (segment.startsWith("```") && segment.endsWith("```")) {
      const inner = segment.slice(3, -3).replace(/^[a-zA-Z0-9_-]+\n/, "");
      return (
        <pre key={i}>
          <code>{inner}</code>
        </pre>
      );
    }
    return (
      <div key={i} style={{ whiteSpace: "pre-wrap" }}>
        {segment}
      </div>
    );
  });
}

export function WorkspacePage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [search, setSearch] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [attachError, setAttachError] = useState("");
  const [builderGraph, setBuilderGraph] = useState<Json | null>(null);
  const [builderArch, setBuilderArch] = useState<Json | null>(null);
  const [latestWorkflow, setLatestWorkflow] = useState<Json | null>(null);
  const [latencyHistory, setLatencyHistory] = useState<number[]>([]);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const autoSubmittedAskRef = useRef<string>("");

  const {
    messages,
    conversations,
    activeConversationId,
    busy,
    cognitiveProgress,
    memorySuggestions = [],
    projects,
    memories,
    activeProjectId,
    initializeConversations,
    refreshConversations,
    createConversation,
    selectConversation,
    deleteConversation,
    reviewMemorySuggestion,
    sendMessage,
    cancelMessage,
  } = useAppStore();

  const triggerKeystrokePulse = useCoreStore((s) => s.triggerKeystrokePulse);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const telemetry = useCoreStore((s) => s.telemetry);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);
  const [showThreads, setShowThreads] = useState(() => workspaceMode !== "focus");

  useEffect(() => {
    setShowThreads(workspaceMode !== "focus");
  }, [workspaceMode]);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;

  // Track real live latency samples for the Builder telemetry sparkline
  useEffect(() => {
    if (telemetry.latencyMs === null) return;
    setLatencyHistory((prev) => [...prev.slice(-11), telemetry.latencyMs!]);
  }, [telemetry.latencyMs]);

  // Load real Project Constellation & active Workflow snapshot when in Builder Mode
  useEffect(() => {
    if (workspaceMode !== "builder") return;
    let active = true;
    const pid = activeProject?.id;
    void Promise.allSettled([
      pid ? api.projectGraph?.(pid) : Promise.resolve(null),
      pid ? api.projectArchitecture?.(pid) : Promise.resolve(null),
      api.autonomousWorkflows?.(5),
    ]).then(([gRes, aRes, wfRes]) => {
      if (!active) return;
      setBuilderGraph(gRes.status === "fulfilled" ? (gRes.value ?? null) : null);
      setBuilderArch(aRes.status === "fulfilled" ? (aRes.value ?? null) : null);
      if (wfRes.status === "fulfilled" && Array.isArray(wfRes.value) && wfRes.value[0]) {
        setLatestWorkflow(wfRes.value[0]);
      }
    });
    return () => {
      active = false;
    };
  }, [workspaceMode, activeProject?.id]);

  useEffect(() => {
    void initializeConversations();
  }, [initializeConversations]);

  useEffect(() => {
    const t = window.setTimeout(() => void refreshConversations(search.trim()), 180);
    return () => window.clearTimeout(t);
  }, [search, refreshConversations]);

  // Seamless Home -> Workspace continuity: auto-send immediately when handed off with &send=1
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const ask = params.get("ask")?.trim();
    const shouldSend = params.get("send") === "1";
    const key = `${ask ?? ""}|${shouldSend ? "1" : "0"}`;
    if (ask && key !== autoSubmittedAskRef.current) {
      autoSubmittedAskRef.current = key;
      if (shouldSend) {
        navigate("/workspace", { replace: true });
        void sendMessage(ask, []);
      } else {
        setInput(ask);
      }
    }
  }, [location.search, navigate, sendMessage]);

  // Sync streaming/cognition to the Living Core
  useEffect(() => {
    if (!busy) return;
    const last = messages.at(-1);
    if (last?.role === "assistant" && last.content) {
      setCoreState("STREAMING_RESPONSE", "Synthesizing intelligence tokens...");
    } else if (cognitiveProgress) {
      setCoreState("MEMORY_RETRIEVAL", "Correlating context and long-term memory...");
    } else {
      setCoreState("AI_THINKING", "Reasoning across active project context...");
    }
  }, [busy, cognitiveProgress, messages, setCoreState]);

  useEffect(() => {
    if (typeof messagesEndRef.current?.scrollIntoView === "function") {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages.length, messages.at(-1)?.content]);

  const handleSend = async (e?: FormEvent) => {
    e?.preventDefault();
    const text = input.trim();
    if ((!text && selectedFiles.length === 0) || busy) return;
    try {
      const attachments: ChatAttachment[] = await Promise.all(
        selectedFiles.map(async (file) => ({
          name: file.name,
          content_base64: await fileToBase64(file),
        })),
      );
      setInput("");
      setSelectedFiles([]);
      setAttachError("");
      await sendMessage(text || "Please review the attached file(s).", attachments);
    } catch (err) {
      setAttachError(err instanceof Error ? err.message : "Could not send message.");
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  const buildIntentDetected =
    input.trim().length > 12
    && /\b(build|create|generate|make|develop)\b/i.test(input)
    && /\b(app|application|platform|crm|dashboard|portal|store|website|saas|system|game)\b/i.test(input);

  return (
    <div className="omnis-workspace-layout">
      {/* Collapsible Smoked-Glass Conversation Rail (respects Focus default AND always toggles via ☰) */}
      {showThreads && (
        <aside className="glass-panel omnis-threads-pane" aria-label="Conversations">
          <div style={{ display: "flex", gap: 6 }}>
            <button
              type="button"
              className="btn-gold"
              style={{ flex: 1, padding: "8px 10px" }}
              onClick={() => void createConversation()}
            >
              + New Session
            </button>
          </div>

          <input
            className="glass-input"
            style={{ marginTop: 8, padding: "7px 10px", fontSize: 12 }}
            placeholder="Filter sessions…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />

          <div className="omnis-threads-list">
            {conversations.filter((c) => !c.archived).map((conv) => (
              <div
                key={conv.id}
                className={`omnis-thread-item ${conv.id === activeConversationId ? "active" : ""}`}
                onClick={() => void selectConversation(conv.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void selectConversation(conv.id);
                }}
              >
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {conv.title || "Untitled session"}
                </span>
                <button
                  type="button"
                  className="omnis-topbar-action-btn"
                  style={{ padding: "1px 5px", border: 0 }}
                  aria-label={`Delete ${conv.title}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    void deleteConversation(conv.id);
                  }}
                >
                  ×
                </button>
              </div>
            ))}
            {conversations.length === 0 && (
              <p className="muted" style={{ padding: 10, textAlign: "center" }}>
                Your sessions appear here.
              </p>
            )}
          </div>
        </aside>
      )}

      {/* Open Borderless Obsidian AI Workspace Canvas (Claude / Linear style) */}
      <section className="omnis-chat-main" aria-label="AI Workspace">
        <header className="omnis-chat-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button
              type="button"
              className="btn-glass"
              style={{ padding: "5px 9px" }}
              onClick={() => setShowThreads((v) => !v)}
              title="Toggle session rail"
              aria-label="Toggle session rail"
            >
              ☰
            </button>
            {!showThreads && (
              <button
                type="button"
                className="btn-glass"
                style={{ padding: "5px 10px", fontSize: 11.5 }}
                onClick={() => void createConversation()}
              >
                + New Session
              </button>
            )}
            <div>
              <strong style={{ fontSize: 14 }}>Universal AI Workspace</strong>
              <div className="muted" style={{ fontSize: 11 }}>
                {activeProject ? `Active Project: ${activeProject.name}` : "General Intelligence Session"} ·{" "}
                <span className="mono">{telemetry.activeModel || "Local Ollama"}</span>
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8 }}>
            <Link to="/workflows" className="btn-glass">
              ⚡ Workflow Studio
            </Link>
            <button type="button" className="btn-glass" onClick={() => toggleProjectBrain()}>
              ◈ Project Brain
            </button>
          </div>
        </header>

        {/* Optional Grounded Memory Suggestions Strip */}
        {memorySuggestions.length > 0 && (
          <div
            style={{
              padding: "8px 18px",
              borderBottom: "1px solid var(--border)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              background: "var(--gold-soft)",
            }}
          >
            <span style={{ fontSize: 12 }}>
              <strong style={{ color: "var(--gold-bright)" }}>Memory Proposal:</strong>{" "}
              {memorySuggestions[0].content}
            </span>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className="btn-gold"
                style={{ padding: "4px 10px", fontSize: 11 }}
                onClick={() => void reviewMemorySuggestion(memorySuggestions[0].id, true)}
              >
                Save to Brain
              </button>
              <button
                type="button"
                className="btn-glass"
                style={{ padding: "4px 10px", fontSize: 11 }}
                onClick={() => void reviewMemorySuggestion(memorySuggestions[0].id, false)}
              >
                Ignore
              </button>
            </div>
          </div>
        )}

        <div className="omnis-chat-stream">
          <div className="omnis-chat-column">
            {messages.length === 0 ? (
              <div style={{ textAlign: "center", padding: "64px 16px" }}>
                <p className="eyebrow">CONVERSE · ARCHITECT · SYNTHESIZE</p>
                <h2 style={{ margin: "6px 0 10px", fontWeight: 560 }}>
                  One unified intelligence stream.
                </h2>
                <p className="muted" style={{ maxWidth: 480, margin: "0 auto 20px" }}>
                  Ask technical questions, analyze attached PRDs or repositories, recall past decisions,
                  or hand off directly to the 9-stage Workflow Studio.
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "center" }}>
                  {[
                    "What projects have I created so far?",
                    "Explain FastAPI dependency injection with an example",
                    "Build a SaaS Startup OS with projects and KPIs",
                  ].map((sample) => (
                    <button
                      key={sample}
                      type="button"
                      className="glass-pill"
                      onClick={() => setInput(sample)}
                    >
                      {sample}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <motion.article
                  key={msg.clientKey ?? msg.id}
                  className={msg.role === "user" ? "omnis-msg-user" : "omnis-msg-assistant"}
                  variants={glassCardVariants}
                  initial="initial"
                  animate="animate"
                >
                  <div className="omnis-msg-meta">
                    <strong style={{ color: msg.role === "user" ? "var(--gold-bright)" : "var(--cyan)" }}>
                      {msg.role === "user" ? "You" : "OMNIS"}
                    </strong>
                    <span>{msg.streaming ? "Streaming…" : ""}</span>
                  </div>
                  <div className="omnis-msg-body">{renderFormattedText(msg.content)}</div>
                </motion.article>
              ))
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Live Intelligence Context Ribbon — connects Chat directly into Project Brain, Memory, Workflow & Model */}
        <form className="omnis-chat-composer-wrap" onSubmit={(e) => void handleSend(e)}>
          <div className="omnis-chat-composer-inner">
            <div className="omnis-chat-context-ribbon" data-testid="chat-intelligence-ribbon" aria-label="Active intelligence context">
              <button
                type="button"
                className="omnis-ctx-chip"
                onClick={() => toggleProjectBrain(true)}
                title="Inspect active workspace in Project Brain"
              >
                <span className="live-dot gold" />
                <span>Project: <strong>{activeProject ? activeProject.name : "General"}</strong></span>
              </button>
              <Link to="/memory" className="omnis-ctx-chip" title="Inspect Second Brain memories">
                <span className="live-dot cyan" />
                <span><strong>{memories.length}</strong> Memories</span>
              </Link>
              <Link to="/workflows" className="omnis-ctx-chip" title="Open Workflow Studio">
                <span>⚡ {telemetry.runningWorkflows > 0 ? `${telemetry.runningWorkflows} Running` : "Studio Ready"}</span>
              </Link>
              <Link to="/models" className="omnis-ctx-chip mono" title="Switch Local or Hybrid AI model">
                <span className={`live-dot ${telemetry.ollamaReachable ? "emerald" : "amber"}`} />
                <span>{telemetry.activeModel || "Local Ollama"}</span>
              </Link>
              {selectedFiles.length > 0 && (
                <span className="omnis-ctx-chip">
                  📎 <strong>{selectedFiles.length}</strong> file(s) staged
                </span>
              )}
            </div>

            {buildIntentDetected && (
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "7px 12px",
                  borderRadius: 10,
                  border: "1px solid var(--border-gold)",
                  background: "var(--gold-soft)",
                  fontSize: 12,
                }}
              >
                <span>Build intent detected — launch directly in the 9-stage Workflow Studio?</span>
                <button
                  type="button"
                  className="btn-gold"
                  style={{ padding: "5px 11px", fontSize: 11.5 }}
                  onClick={() => navigate(`/workflows?brief=${encodeURIComponent(input.trim())}`)}
                >
                  Launch Workflow Studio →
                </button>
              </div>
            )}

            {selectedFiles.length > 0 && (
              <div className="omnis-chip-row">
                {selectedFiles.map((f) => (
                  <span key={`${f.name}-${f.lastModified}`} className="badge badge-gold">
                    {f.name}
                    <button
                      type="button"
                      style={{ border: 0, background: "transparent", color: "inherit", padding: 0 }}
                      onClick={() => setSelectedFiles((prev) => prev.filter((x) => x !== f))}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}

            {attachError && (
              <p role="alert" style={{ margin: 0, fontSize: 12, color: "var(--crimson)" }}>
                {attachError}
              </p>
            )}

            <input
              ref={fileInputRef}
              type="file"
              multiple
              style={{ display: "none" }}
              onChange={(e) => {
                if (e.currentTarget.files) {
                  setSelectedFiles((prev) => [...prev, ...Array.from(e.currentTarget.files!)].slice(0, 8));
                  e.currentTarget.value = "";
                }
              }}
            />

            <div className="omnis-chat-composer-box">
              <button
                type="button"
                className="btn-glass"
                style={{ padding: "7px 10px" }}
                disabled={busy}
                onClick={() => fileInputRef.current?.click()}
                aria-label="Attach files"
              >
                + File
              </button>
              <textarea
                rows={2}
                value={input}
                disabled={busy}
                placeholder="Ask OMNIS anything, analyze code, or describe an app to build…"
                aria-label="Message OMNIS"
                onKeyDown={onKeyDown}
                onChange={(e) => {
                  setInput(e.target.value);
                  triggerKeystrokePulse();
                }}
              />
              {busy ? (
                <button type="button" className="btn-glass btn-danger" onClick={cancelMessage}>
                  Stop
                </button>
              ) : (
                <button
                  type="submit"
                  className="btn-gold"
                  disabled={!input.trim() && selectedFiles.length === 0}
                >
                  Send ↗
                </button>
              )}
            </div>
          </div>
        </form>
      </section>

      {/* Builder Mode (Ctrl+2): Multi-Pane VisionOS Glass Telemetry & Constellation Deck */}
      {workspaceMode === "builder" && (
        <aside className="omnis-builder-deck" aria-label="Builder Intelligence Deck" data-testid="builder-mode-deck">
          <section className="glass-panel glass-panel-gold" style={{ padding: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>PROJECT BRAIN CONSTELLATION</p>
              <Link to="/projects" className="muted" style={{ fontSize: 10.5, textDecoration: "none", color: "var(--gold-bright)" }}>
                Expand →
              </Link>
            </div>
            <ProjectConstellation
              projectName={activeProject?.name ?? "OMNIS Workspace"}
              graph={builderGraph}
              architecture={builderArch}
              memoryCount={memories.length}
              compact
            />
          </section>

          <section className="glass-panel" style={{ padding: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <p className="eyebrow" style={{ margin: 0 }}>ACTIVE BUILD PROGRESS</p>
              <span className="mono" style={{ fontSize: 10.5, color: "var(--cyan)" }}>
                {latestWorkflow ? `${Number(latestWorkflow.progress_percent ?? 0)}%` : "IDLE"}
              </span>
            </div>
            <p className="muted" style={{ margin: "0 0 8px", fontSize: 11.5 }}>
              {latestWorkflow
                ? `${String(latestWorkflow.project_name ?? "Build")} · ${String(latestWorkflow.current_stage ?? latestWorkflow.state ?? "")}`
                : "Describe an app in chat or open Workflow Studio to launch a 9-stage build."}
            </p>
            <div className="omnis-progress-track">
              <div
                className="omnis-progress-fill"
                style={{ width: `${latestWorkflow ? Math.max(6, Number(latestWorkflow.progress_percent ?? 0)) : 0}%` }}
              />
            </div>
          </section>

          <section className="glass-panel" style={{ padding: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <p className="eyebrow" style={{ margin: 0 }}>REAL-TIME ENGINE LATENCY</p>
              <span className="mono" style={{ fontSize: 11, color: "var(--emerald)" }}>
                {telemetry.latencyMs !== null ? `${telemetry.latencyMs}ms` : "—"}
              </span>
            </div>
            <svg viewBox="0 0 280 54" className="omnis-sparkline-svg" aria-hidden="true">
              <defs>
                <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#38e8ff" stopOpacity="0.35" />
                  <stop offset="100%" stopColor="#38e8ff" stopOpacity="0" />
                </linearGradient>
              </defs>
              {(() => {
                const pts = latencyHistory.length >= 2 ? latencyHistory : [telemetry.latencyMs ?? 40, telemetry.latencyMs ?? 40];
                const max = Math.max(...pts, 100);
                const coords = pts.map((v, i) => {
                  const x = (i / Math.max(pts.length - 1, 1)) * 280;
                  const y = 48 - (v / max) * 40;
                  return `${x.toFixed(1)},${y.toFixed(1)}`;
                });
                const polyline = coords.join(" ");
                const area = `0,54 ${polyline} 280,54`;
                return (
                  <>
                    <polygon points={area} fill="url(#sparkFill)" />
                    <polyline points={polyline} fill="none" stroke="#38e8ff" strokeWidth="1.8" strokeLinejoin="round" />
                  </>
                );
              })()}
            </svg>
            <div className="muted mono" style={{ fontSize: 10.5, display: "flex", justifyContent: "space-between", marginTop: 4 }}>
              <span>{telemetry.activeModel || "Local Ollama"}</span>
              <span>{telemetry.ramGb ? `${telemetry.ramGb} GB RAM` : ""}</span>
            </div>
          </section>
        </aside>
      )}
    </div>
  );
}
