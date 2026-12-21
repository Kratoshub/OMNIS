import { FormEvent, type KeyboardEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api, type ChatAttachment, type Json } from "../api/client";
import { glassCardVariants, spatialEase } from "../motion";
import { ProjectConstellation } from "../components/ProjectConstellation";
import { IntelligenceReport } from "../components/IntelligenceReport";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { extractLabelList } from "../utils/format";
import { speakWithOmnisVoice, startOmnisListening, stopOmnisListening, stopOmnisVoiceOutput } from "../utils/omnisVoice";

type IntelTab = "project" | "memory" | "google";

interface StagedContextChip {
  id: string;
  source: "memory" | "google" | "project";
  label: string;
  content: string;
}

function WorkflowStudioIcon({ size = 13 }: { size?: number }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.85}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      style={{ flexShrink: 0 }}
    >
      <circle cx="6" cy="6" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <circle cx="12" cy="18" r="2.5" />
      <path d="M8.5 6h7M7.2 8.2 10.8 15.8M16.8 8.2 13.2 15.8" />
    </svg>
  );
}

const COMMAND_MODES: { id: string; label: string; icon: string; prefix: string; hint: string }[] = [
  { id: "build", label: "Build", icon: "workflow", prefix: "Build ", hint: "Synthesize a full-stack application in Workflow Studio" },
  { id: "analyze", label: "Analyze", icon: "◈", prefix: "Analyze the architecture and risks of ", hint: "Inspect repository architecture & dependencies" },
  { id: "plan", label: "Plan", icon: "▤", prefix: "Create a step-by-step engineering plan for ", hint: "Draft an architecture & implementation plan" },
  { id: "research", label: "Research", icon: "◎", prefix: "Research and compare approaches for ", hint: "Deep grounded synthesis using Second Brain" },
  { id: "data", label: "Data", icon: "◫", prefix: "Analyze the attached dataset or Google Sheet for patterns and anomalies: ", hint: "Local verified Data Analysis (CSV, Excel, Parquet, Sheets)" },
  { id: "web", label: "Web", icon: "🌐", prefix: "web: ", hint: "Search live web sources (works even in Local Ollama mode when online)" },
  { id: "google", label: "Google", icon: "◉", prefix: "Check my Google Workspace for ", hint: "Query synced Gmail, Docs, Calendar & Tasks" },
];

const NOISE_WORDS = new Set([
  "this", "that", "with", "from", "have", "will", "your", "about", "please", "what", "when",
  "where", "which", "would", "could", "should", "there", "their", "hello", "thanks", "thank",
  "google", "project", "memory", "workflow", "omnis", "build", "analyze", "plan", "research",
  "check", "show", "give", "tell", "make", "create", "help", "need", "want",
]);

function extractDomainTokens(text: string): string[] {
  const words = (text || "").toLowerCase().match(/[a-z][a-z0-9_-]{3,}/g) ?? [];
  return Array.from(new Set(words.filter((w) => !NOISE_WORDS.has(w))));
}

function strictRelevantMatch(queryText: string, queryTokens: string[], title: string, body = ""): boolean {
  const cleanTitle = (title || "").replace(/\.[a-z0-9]{2,5}$/i, "").trim().toLowerCase();
  if (cleanTitle.length >= 6 && queryText.toLowerCase().includes(cleanTitle)) return true;
  if (queryTokens.length === 0) return false;
  const targetTokens = new Set(extractDomainTokens(`${cleanTitle} ${body.slice(0, 180)}`));
  let hits = 0;
  for (const tok of queryTokens) {
    if (targetTokens.has(tok)) hits += 1;
    if (hits >= 2) return true;
  }
  return false;
}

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
  const [stagedContext, setStagedContext] = useState<StagedContextChip[]>([]);
  const [attachError, setAttachError] = useState("");
  const [voiceListening, setVoiceListening] = useState(false);
  const [voiceSpeaking, setVoiceSpeaking] = useState(false);
  const [expandedContextMsgId, setExpandedContextMsgId] = useState<string | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const handleCopyMessage = (msgId: string, text: string) => {
    if (!text) return;
    const fallbackCopy = () => {
      try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      } catch {
        // Clipboard unavailable in restricted sandbox
      }
    };
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      void navigator.clipboard.writeText(text).catch(() => fallbackCopy());
    } else {
      fallbackCopy();
    }
    setCopiedMsgId(msgId);
    window.setTimeout(() => {
      setCopiedMsgId((cur) => (cur === msgId ? null : cur));
    }, 1600);
  };

  const [builderGraph, setBuilderGraph] = useState<Json | null>(null);
  const [builderArch, setBuilderArch] = useState<Json | null>(null);
  const [latestWorkflow, setLatestWorkflow] = useState<Json | null>(null);
  const [googleSnap, setGoogleSnap] = useState<Record<string, unknown> | null>(null);
  const [latencyHistory, setLatencyHistory] = useState<number[]>([]);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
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
    tasks,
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
  const projectBrainOpen = useCoreStore((s) => s.projectBrainOpen);
  const telemetry = useCoreStore((s) => s.telemetry);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);

  const [showThreads, setShowThreads] = useState(() => workspaceMode !== "focus" && !projectBrainOpen);
  const [showIntelRail, setShowIntelRail] = useState(
    () => workspaceMode === "builder" || (workspaceMode !== "focus" && !projectBrainOpen),
  );
  const [showCommandChips, setShowCommandChips] = useState(() => workspaceMode !== "focus");
  const [dismissedInsightKeys, setDismissedInsightKeys] = useState<string[]>([]);
  const [intelTab, setIntelTab] = useState<IntelTab>("project");
  const isFocusMode = workspaceMode === "focus";
  const isInvestigationMode = workspaceMode === "research";

  useEffect(() => {
    setShowThreads(workspaceMode !== "focus" && !projectBrainOpen);
    setShowIntelRail(workspaceMode === "builder" || (workspaceMode !== "focus" && !projectBrainOpen));
    setShowCommandChips(workspaceMode !== "focus");
  }, [workspaceMode, projectBrainOpen]);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;
  const openTasks = useMemo(
    () => tasks.filter((t) => String(t.status ?? "") !== "completed"),
    [tasks],
  );

  // Track real live latency samples for the telemetry sparkline
  useEffect(() => {
    if (telemetry.latencyMs === null) return;
    setLatencyHistory((prev) => [...prev.slice(-11), telemetry.latencyMs!]);
  }, [telemetry.latencyMs]);

  // Load real Project Brain, active Workflow, and Google Workspace snapshots for unified Chat Intelligence
  useEffect(() => {
    let active = true;
    const pid = activeProject?.id;
    void Promise.allSettled([
      pid ? api.projectGraph?.(pid) : Promise.resolve(null),
      pid ? api.projectArchitecture?.(pid) : Promise.resolve(null),
      api.autonomousWorkflows?.(5),
      api.googleDashboard?.(),
    ]).then(([gRes, aRes, wfRes, gwsRes]) => {
      if (!active) return;
      setBuilderGraph(gRes.status === "fulfilled" ? (gRes.value ?? null) : null);
      setBuilderArch(aRes.status === "fulfilled" ? (aRes.value ?? null) : null);
      if (wfRes.status === "fulfilled" && Array.isArray(wfRes.value) && wfRes.value[0]) {
        setLatestWorkflow(wfRes.value[0]);
      }
      if (gwsRes.status === "fulfilled" && gwsRes.value && typeof gwsRes.value === "object") {
        setGoogleSnap(gwsRes.value as Record<string, unknown>);
      }
    });
    return () => {
      active = false;
    };
  }, [activeProject?.id]);

  useEffect(() => {
    void initializeConversations();
  }, [initializeConversations]);

  useEffect(() => {
    const t = window.setTimeout(() => void refreshConversations(search.trim()), 180);
    return () => window.clearTimeout(t);
  }, [search, refreshConversations]);

  // Seamless Home -> Workspace continuity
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
      return;
    }
    try {
      const prefill = window.sessionStorage.getItem("omnis_prefill_prompt");
      if (prefill && prefill.trim()) {
        window.sessionStorage.removeItem("omnis_prefill_prompt");
        setInput(prefill.trim());
      }
    } catch {
      // ignore storage errors
    }
  }, [location.search, navigate, sendMessage]);

  // Sync streaming/cognition live to the Living Core
  const wasBusyRef = useRef(false);
  useEffect(() => {
    if (busy) {
      wasBusyRef.current = true;
      const last = messages.at(-1);
      if (last?.role === "assistant" && last.content) {
        setCoreState("STREAMING_RESPONSE", "Synthesizing intelligence tokens...");
      } else if (cognitiveProgress) {
        setCoreState("MEMORY_RETRIEVAL", "Correlating context and long-term memory...");
      } else {
        setCoreState("AI_THINKING", "Reasoning across active project context...");
      }
    } else if (wasBusyRef.current) {
      wasBusyRef.current = false;
      const last = messages.at(-1);
      if (last?.role === "assistant" && last.content) {
        const br = ((last.trace ?? {}) as Record<string, unknown>).brain_route as Record<string, unknown> | undefined;
        const brLabel = typeof br?.domain_label === "string" ? br.domain_label : "";
        const brMode = typeof br?.execution_mode === "string" ? br.execution_mode : "";
        const brMs = typeof br?.total_ms === "number" ? ` (${Math.round(br.total_ms)}ms)` : "";
        setCoreState(
          "SUCCESS",
          brLabel
            ? `${brLabel} · ${brMode || "Grounded"}${brMs}`
            : "Response synthesized and grounded.",
        );
      }
    }
  }, [busy, cognitiveProgress, messages, setCoreState]);

  useEffect(() => {
    if (typeof messagesEndRef.current?.scrollIntoView === "function") {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages.length, messages.at(-1)?.content]);

  // Live Google Workspace snapshot extraction
  const gwsStatus = (googleSnap?.status ?? {}) as Record<string, unknown>;
  const gwsSignedIn = Boolean(gwsStatus.signed_in);
  const gwsEmails = (Array.isArray(googleSnap?.email_intelligence)
    ? googleSnap.email_intelligence
    : Array.isArray(googleSnap?.gmail)
      ? googleSnap.gmail
      : []) as Record<string, unknown>[];
  const gwsDocs = (Array.isArray(googleSnap?.document_intelligence)
    ? googleSnap.document_intelligence
    : []) as Record<string, unknown>[];
  const gwsMeetings = (Array.isArray(googleSnap?.calendar_intelligence)
    ? googleSnap.calendar_intelligence
    : Array.isArray(googleSnap?.calendar)
      ? googleSnap.calendar
      : []) as Record<string, unknown>[];

  // Combine live composer input + last user message for strict high-precision contextual matching
  const activeContextQuery = useMemo(() => {
    const lastUser = [...messages].reverse().find((m) => m.role === "user")?.content ?? "";
    return `${input.trim()} ${lastUser}`.trim();
  }, [input, messages]);
  const queryTokens = useMemo(() => extractDomainTokens(activeContextQuery), [activeContextQuery]);

  // Strictly matched memories (zero noise!)
  const matchedMemories = useMemo(() => {
    const clean = memories.filter((m) => !String(m.content ?? "").startsWith("[Google Drive"));
    if (queryTokens.length === 0) return [];
    return clean
      .filter((m) => strictRelevantMatch(activeContextQuery, queryTokens, "", String(m.content ?? "")))
      .slice(0, 5);
  }, [memories, activeContextQuery, queryTokens]);

  const displayedMemories = useMemo(() => {
    if (matchedMemories.length > 0) return matchedMemories;
    return memories
      .filter((m) => !String(m.content ?? "").startsWith("[Google Drive"))
      .slice(0, 6);
  }, [matchedMemories, memories]);

  // Strictly matched Google Workspace items (zero garbage cross-links!)
  const matchedGoogleEmails = useMemo(() => {
    if (!gwsSignedIn || queryTokens.length === 0) return [];
    return gwsEmails
      .filter((e) => !e.is_automated && strictRelevantMatch(activeContextQuery, queryTokens, String(e.subject ?? e.title ?? ""), String(e.summary ?? "")))
      .slice(0, 4);
  }, [gwsSignedIn, gwsEmails, activeContextQuery, queryTokens]);

  const matchedGoogleDocs = useMemo(() => {
    if (!gwsSignedIn || queryTokens.length === 0) return [];
    return gwsDocs
      .filter((d) => strictRelevantMatch(activeContextQuery, queryTokens, String(d.title ?? ""), String(d.summary ?? "")))
      .slice(0, 4);
  }, [gwsSignedIn, gwsDocs, activeContextQuery, queryTokens]);

  const matchedGoogleMeetings = useMemo(() => {
    if (!gwsSignedIn || queryTokens.length === 0) return [];
    return gwsMeetings
      .filter((ev) => strictRelevantMatch(activeContextQuery, queryTokens, String(ev.title ?? ""), String(ev.location ?? "")))
      .slice(0, 3);
  }, [gwsSignedIn, gwsMeetings, activeContextQuery, queryTokens]);

  // Natural non-intrusive Live Insight (only surfaces when there is a verified high-precision match)
  const liveInsight = useMemo<{
    tone: "gold" | "cyan";
    label: string;
    detail: string;
    chip?: StagedContextChip;
    openUrl?: string;
    tab: IntelTab;
  } | null>(() => {
    if (matchedGoogleDocs.length > 0) {
      const doc = matchedGoogleDocs[0];
      const title = String(doc.title ?? "Document");
      return {
        tone: "gold",
        label: "Related Google Document",
        detail: `${title} (${String(doc.kind ?? "Drive")})`,
        chip: {
          id: `gdoc-${String(doc.id)}`,
          source: "google",
          label: `Doc: ${title}`,
          content: `[Google ${String(doc.kind ?? "Doc")}] ${title} — ${String(doc.summary ?? "")}`,
        },
        openUrl: String(doc.web_link ?? "") || undefined,
        tab: "google",
      };
    }
    if (matchedGoogleEmails.length > 0) {
      const em = matchedGoogleEmails[0];
      const subj = String(em.subject ?? em.title ?? "Email");
      return {
        tone: "cyan",
        label: "Related Email Found",
        detail: `${subj} — ${String(em.sender_name ?? "")}`,
        chip: {
          id: `gmail-${String(em.id)}`,
          source: "google",
          label: `Email: ${subj.slice(0, 34)}`,
          content: `[Gmail] Subject: ${subj} | From: ${String(em.sender_name ?? "")} | Summary: ${String(em.summary ?? "")}`,
        },
        tab: "google",
      };
    }
    if (matchedMemories.length > 0) {
      const mem = matchedMemories[0];
      return {
        tone: "gold",
        label: "Second Brain Memory Connected",
        detail: String(mem.content ?? "").slice(0, 88),
        tab: "memory",
      };
    }
    return null;
  }, [matchedGoogleDocs, matchedGoogleEmails, matchedMemories]);

  const stageContextItem = (chip: StagedContextChip) => {
    setStagedContext((prev) => (prev.some((c) => c.id === chip.id) ? prev : [...prev.slice(-4), chip]));
    setCoreState("MEMORY_RETRIEVAL", `Grounded "${chip.label}" into active prompt.`);
    composerRef.current?.focus();
  };

  const handleApplyCommandMode = (prefix: string, id: string) => {
    if (id === "google" && gwsSignedIn) {
      setShowIntelRail(true);
      setIntelTab("google");
      setCoreState("MEMORY_RETRIEVAL", "Opening Google Workspace context in Intelligence Rail.");
    } else if (id === "analyze") {
      setShowIntelRail(true);
      setIntelTab("project");
    }
    setInput((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return prefix;
      return `${prefix}${trimmed}`;
    });
    composerRef.current?.focus();
  };

  const textToBase64 = (text: string): string => {
    const bytes = new TextEncoder().encode(text);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) {
      binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
  };

  const handleSend = async (e?: FormEvent) => {
    e?.preventDefault();
    const rawText = input.trim();
    if ((!rawText && selectedFiles.length === 0 && stagedContext.length === 0) || busy) return;
    try {
      const fileAttachments: ChatAttachment[] = await Promise.all(
        selectedFiles.map(async (file) => ({
          name: file.name,
          content_base64: await fileToBase64(file),
        })),
      );
      const contextAttachments: ChatAttachment[] = stagedContext.map((chip) => ({
        name: `${chip.label.replace(/[\\/:*?"<>|]+/g, " ").trim()}.txt`,
        content_base64: textToBase64(chip.content),
      }));
      const attachments: ChatAttachment[] = [...fileAttachments, ...contextAttachments];
      const finalPrompt = rawText || "Please analyze and summarize the attached context.";
      setInput("");
      setSelectedFiles([]);
      setStagedContext([]);
      setAttachError("");
      await sendMessage(finalPrompt, attachments);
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

  const activeProjRec = (activeProject ?? null) as Record<string, unknown> | null;
  const archStack = extractLabelList(
    (builderArch as Record<string, unknown> | null)?.frameworks,
    (builderArch as Record<string, unknown> | null)?.languages,
    activeProjRec?.frameworks,
    activeProjRec?.languages,
  );
  const archDeps = extractLabelList(
    (builderArch as Record<string, unknown> | null)?.dependencies,
  );
  const graphNodesCount = Array.isArray((builderGraph as Record<string, unknown> | null)?.nodes)
    ? ((builderGraph as Record<string, unknown>).nodes as unknown[]).length
    : 0;

  return (
    <div className="omnis-workspace-layout">
      {/* Collapsible Smoked-Glass Conversation Rail */}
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

      {/* Center: Universal Intelligence Command Center */}
      <section className="omnis-chat-main" aria-label="AI Workspace">
        <header className="omnis-chat-header omnis-chat-intel-header" data-testid="chat-intelligence-header">
          <div className="omnis-chat-header-top">
            <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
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
              <div style={{ minWidth: 0 }}>
                <strong style={{ fontSize: 14.5 }}>Universal Intelligence Workspace</strong>
                {!isFocusMode && (
                  <div className="muted" style={{ fontSize: 11 }}>
                    Project Brain · Second Brain · Google Workspace · Workflow Studio
                  </div>
                )}
              </div>
            </div>

            <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
              {!isFocusMode && (
                <Link
                  to="/workflows"
                  className="btn-glass"
                  style={{ textDecoration: "none", fontSize: 12, display: "inline-flex", alignItems: "center", gap: 6 }}
                >
                  <WorkflowStudioIcon size={13} />
                  <span>Studio</span>
                </Link>
              )}
              <button
                type="button"
                className={`btn-glass ${showIntelRail ? "btn-gold" : ""}`}
                style={{ fontSize: 12 }}
                onClick={() => {
                  const next = !showIntelRail;
                  if (next && projectBrainOpen) toggleProjectBrain(false);
                  setShowIntelRail(next);
                }}
                aria-pressed={showIntelRail}
                data-testid="toggle-intelligence-rail"
              >
                {isFocusMode ? "✦ Today's Intelligence" : "◈ Intelligence Rail"}
              </button>
            </div>
          </div>

          {/* Calm Focus Mode Header Strip vs Full Builder/Investigation Telemetry */}
          <div className="omnis-chat-header-chips">
            <button
              type="button"
              className="omnis-ctx-chip"
              onClick={() => toggleProjectBrain(true)}
            >
              <span className="live-dot gold" />
              <span>Project: <strong>{activeProject ? activeProject.name : "General"}</strong></span>
            </button>
            <span className="omnis-ctx-chip">
              <span>Mode: <strong style={{ textTransform: "capitalize" }}>{isInvestigationMode ? "Investigation" : workspaceMode}</strong></span>
            </span>
            {!isFocusMode && (
              <>
                <button
                  type="button"
                  className="omnis-ctx-chip"
                  onClick={() => { setShowIntelRail(true); setIntelTab("memory"); }}
                >
                  <span className="live-dot cyan" />
                  <span>Memory: <strong>{memories.length} Nodes</strong></span>
                </button>
                <Link to="/workflows" className="omnis-ctx-chip" style={{ textDecoration: "none" }}>
                  <WorkflowStudioIcon size={12} />
                  <span>{telemetry.runningWorkflows > 0 ? `${telemetry.runningWorkflows} Running` : "Studio Ready"}</span>
                </Link>
                <Link to="/models" className="omnis-ctx-chip mono" style={{ textDecoration: "none" }}>
                  <span className={`live-dot ${telemetry.ollamaReachable ? "emerald" : "amber"}`} />
                  <span>{telemetry.activeModel || "Local Ollama"}</span>
                </Link>
                <button
                  type="button"
                  className="omnis-ctx-chip"
                  onClick={() => { setShowIntelRail(true); setIntelTab("google"); }}
                >
                  <span className={`live-dot ${gwsSignedIn ? "emerald" : "amber"}`} />
                  <span>Google: <strong>{gwsSignedIn ? "Active" : "Offline"}</strong></span>
                </button>
              </>
            )}
            {messages.length > 10 && (
              <span
                className="omnis-ctx-chip"
                style={{ borderColor: "rgba(56, 232, 255, 0.28)", color: "var(--cyan)" }}
                title="Earlier turns in this chat are automatically compacted into rolling session memory while the last 10 turns stay verbatim — so OMNIS never forgets."
              >
                <span>✦ Context Auto-Compacted · {messages.length} msgs</span>
              </span>
            )}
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
              <div style={{ textAlign: "center", padding: "54px 16px" }}>
                <p className="eyebrow">INTELLIGENCE COMMAND CENTER</p>
                <h2 style={{ margin: "6px 0 10px", fontWeight: 560 }}>
                  Speak to your entire intelligence environment.
                </h2>
                <p className="muted" style={{ maxWidth: 500, margin: "0 auto 20px" }}>
                  Query Project Brain architecture, recall Second Brain decisions, attach synced Google Docs or emails,
                  or launch the 9-stage Workflow Studio from one unified stream.
                </p>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8, justifyContent: "center" }}>
                  {[
                    "What projects have I created so far?",
                    "Analyze the architecture and open tasks of my active project",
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
              messages.map((msg, msgIndex) => {
                const msgId = String(msg.clientKey ?? msg.id);
                const trace = (msg.trace ?? {}) as Record<string, unknown>;
                const isAssistant = msg.role === "assistant";
                const prevUserMsg = isAssistant && msgIndex > 0 && messages[msgIndex - 1]?.role === "user"
                  ? messages[msgIndex - 1]
                  : undefined;
                const showExplain = expandedContextMsgId === msgId;
                const usedModel = String(trace.model ?? telemetry.activeModel ?? "Local Ollama");
                const conf = typeof trace.confidence === "number" ? `${Math.round(trace.confidence * 100)}%` : null;
                return (
                  <motion.article
                    key={msgId}
                    className={msg.role === "user" ? "omnis-msg-user" : "omnis-msg-assistant"}
                    variants={glassCardVariants}
                    initial="initial"
                    animate="animate"
                  >
                    <div className="omnis-msg-meta" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <strong style={{ color: msg.role === "user" ? "var(--gold-bright)" : "var(--cyan)" }}>
                          {msg.role === "user" ? "You" : "OMNIS"}
                        </strong>
                        <span>{msg.streaming ? "Streaming…" : ""}</span>
                      </div>
                      {!msg.streaming && msg.content.trim().length > 0 && (
                        <button
                          type="button"
                          className="btn-glass"
                          data-testid={`copy-msg-${msg.role}`}
                          onClick={() => handleCopyMessage(msgId, msg.content)}
                          title={`Copy ${msg.role === "user" ? "your message" : "OMNIS response"}`}
                          style={{
                            padding: "2px 8px",
                            fontSize: 10.5,
                            borderRadius: 999,
                            color: copiedMsgId === msgId ? "var(--emerald)" : "var(--text-muted)",
                            borderColor: copiedMsgId === msgId ? "rgba(52, 211, 153, 0.35)" : undefined,
                          }}
                        >
                          {copiedMsgId === msgId ? "✓ Copied" : "Copy"}
                        </button>
                      )}
                    </div>
                    {isAssistant ? (
                      <>
                        {/* Animated Live Web Search Radar (while searching or right after verifying sources) */}
                        {(() => {
                          const ws = (trace.webSearch ?? null) as {
                            phase?: string;
                            query?: string;
                            message?: string;
                            mode?: string;
                            sources?: Array<{ title?: string; url?: string; source?: string; published?: string }>;
                          } | null;
                          const finalWebSources = Array.isArray(trace.web_sources)
                            ? (trace.web_sources as Array<{ title?: string; url?: string; source?: string; published?: string }>)
                            : [];
                          const activeSources = finalWebSources.length > 0 ? finalWebSources : (ws?.sources ?? []);
                          const isSearchingWeb = Boolean(msg.streaming && ws?.phase === "searching");
                          const showWebStrip = isSearchingWeb || activeSources.length > 0;
                          if (!showWebStrip) return null;
                          const modeStr = String(trace.web_search_mode ?? ws?.mode ?? "local");
                          const isLocalSynthesis = modeStr.startsWith("local");
                          return (
                            <motion.div
                              initial={{ opacity: 0, y: 6 }}
                              animate={{ opacity: 1, y: 0 }}
                              transition={{ duration: 0.25, ease: spatialEase }}
                              data-testid="chat-web-search-radar"
                              style={{
                                marginBottom: 10,
                                padding: "10px 13px",
                                borderRadius: 12,
                                background: isSearchingWeb
                                  ? "linear-gradient(135deg, rgba(56,232,255,0.10), rgba(216,184,99,0.08))"
                                  : "rgba(14, 20, 30, 0.72)",
                                border: `1px solid ${isSearchingWeb ? "rgba(56,232,255,0.45)" : "rgba(56,232,255,0.22)"}`,
                                display: "grid",
                                gap: 8,
                              }}
                            >
                              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                  {isSearchingWeb ? (
                                    <motion.span
                                      animate={{ scale: [1, 1.45, 1], opacity: [0.55, 1, 0.55] }}
                                      transition={{ duration: 1.05, repeat: Infinity, ease: "easeInOut" }}
                                      style={{
                                        width: 8,
                                        height: 8,
                                        borderRadius: "50%",
                                        background: "var(--cyan)",
                                        boxShadow: "0 0 12px var(--cyan)",
                                        display: "inline-block",
                                      }}
                                    />
                                  ) : (
                                    <span style={{ color: "var(--cyan)", fontSize: 12 }}>🌐</span>
                                  )}
                                  <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-primary)" }}>
                                    {isSearchingWeb
                                      ? (ws?.message || "Searching live web sources…")
                                      : `Verified ${activeSources.length} live web source${activeSources.length === 1 ? "" : "s"}`}
                                  </span>
                                </div>
                                <span
                                  className="badge mono"
                                  style={{
                                    fontSize: 10,
                                    borderColor: isLocalSynthesis ? "rgba(52,211,153,0.35)" : "rgba(56,232,255,0.35)",
                                    color: isLocalSynthesis ? "var(--emerald)" : "var(--cyan)",
                                  }}
                                >
                                  {isLocalSynthesis ? "Local Ollama + Live Web" : "Frontier + Live Web"}
                                </span>
                              </div>

                              {isSearchingWeb && (
                                <div style={{ position: "relative", height: 3, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                                  <motion.div
                                    animate={{ x: ["-100%", "220%"] }}
                                    transition={{ duration: 1.35, repeat: Infinity, ease: "easeInOut" }}
                                    style={{
                                      width: "45%",
                                      height: "100%",
                                      borderRadius: 999,
                                      background: "linear-gradient(90deg, transparent, var(--cyan), var(--gold-bright), transparent)",
                                    }}
                                  />
                                </div>
                              )}

                              {activeSources.length > 0 && (
                                <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                                  {activeSources.slice(0, 5).map((src, sIdx) => {
                                    const href = String(src.url ?? "").trim();
                                    const label = String(src.source || src.title || `Source ${sIdx + 1}`).slice(0, 34);
                                    const titleTip = String(src.title || label);
                                    return href ? (
                                      <motion.a
                                        key={`${href}-${sIdx}`}
                                        href={href}
                                        target="_blank"
                                        rel="noreferrer"
                                        title={titleTip}
                                        initial={{ opacity: 0, scale: 0.94 }}
                                        animate={{ opacity: 1, scale: 1 }}
                                        transition={{ duration: 0.18, delay: sIdx * 0.04, ease: spatialEase }}
                                        className="omnis-ctx-chip"
                                        style={{
                                          fontSize: 11,
                                          padding: "3px 9px",
                                          textDecoration: "none",
                                          borderColor: "rgba(56,232,255,0.28)",
                                          color: "var(--text-primary)",
                                        }}
                                      >
                                        <span style={{ color: "var(--cyan)" }}>↗</span>
                                        <span>{label}</span>
                                      </motion.a>
                                    ) : (
                                      <span key={`src-${sIdx}`} className="omnis-ctx-chip" style={{ fontSize: 11, padding: "3px 9px" }}>
                                        {label}
                                      </span>
                                    );
                                  })}
                                </div>
                              )}
                            </motion.div>
                          );
                        })()}
                        <IntelligenceReport
                          content={msg.content}
                          streaming={Boolean(msg.streaming)}
                          userPrompt={prevUserMsg?.content ?? ""}
                          userAttachments={prevUserMsg?.attachments ?? []}
                          trace={trace}
                          activeProjectName={activeProject?.name}
                          activeWorkflowLabel={
                            latestWorkflow
                              ? `${String(latestWorkflow.project_name ?? "Build")} · ${String(latestWorkflow.current_stage ?? latestWorkflow.state ?? "")}`
                              : undefined
                          }
                          memoryCount={memories.length}
                          googleConnected={gwsSignedIn}
                          modelName={usedModel}
                          confidenceLabel={conf}
                          investigationMode={isInvestigationMode}
                          onRunFollowUp={(prompt) => {
                            if (!busy) void sendMessage(prompt);
                          }}
                        />
                      </>
                    ) : (
                      <>
                        {msg.attachments && msg.attachments.length > 0 && (
                          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 6 }}>
                            {msg.attachments.map((attName, aIdx) => (
                              <span key={`${attName}-${aIdx}`} className="omnis-ir-rel-chip is-project">
                                📎 {attName.replace(/\.txt$/i, "")}
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="omnis-msg-body">{renderFormattedText(msg.content)}</div>
                      </>
                    )}

                    {/* Diagnostic 'Context Used' drawer — progressively disclosed in Investigation (Research) Mode */}
                    {isAssistant && isInvestigationMode && !msg.streaming && msg.content.trim().length > 0 && (() => {
                      const br = (trace.brain_route ?? null) as Record<string, unknown> | null;
                      const brLabel = typeof br?.domain_label === "string" ? br.domain_label : null;
                      const brMode = typeof br?.execution_mode === "string" ? br.execution_mode : null;
                      const brConf = typeof br?.confidence === "number" ? `${Math.round(br.confidence * 100)}%` : null;
                      const brMs = typeof br?.total_ms === "number" ? `${Math.round(br.total_ms)}ms` : null;
                      const brSources = Array.isArray(br?.allowed_sources)
                        ? (br.allowed_sources as string[]).join(", ")
                        : null;
                      const brSecondary = Array.isArray(br?.secondary_labels) && br.secondary_labels.length > 0
                        ? (br.secondary_labels as string[]).join(" + ")
                        : null;
                      const evIns = (trace.evidence_insight ?? null) as Record<string, unknown> | null;
                      const evInsCount = typeof evIns?.evidence_count === "number" ? evIns.evidence_count : null;
                      const evInsFresh = typeof evIns?.freshness === "string" ? evIns.freshness : null;
                      const evInsMode = typeof evIns?.reasoning_mode === "string" ? evIns.reasoning_mode : null;
                      const evGuardrail = Boolean(evIns?.guardrail_triggered);
                      return (
                        <div className="omnis-msg-grounding">
                          <button
                            type="button"
                            className="omnis-msg-grounding-toggle"
                            onClick={() => setExpandedContextMsgId(showExplain ? null : msgId)}
                            data-testid="msg-context-used-toggle"
                          >
                            <span>◈ Context Used</span>
                            <span className="mono">
                              {brLabel ? `${brLabel}${brMode ? ` · ${brMode}` : ""}${brMs ? ` · ${brMs}` : ""}` : usedModel}
                              {evInsCount !== null ? ` · ${evInsCount} evidence` : ""}
                              {conf ? ` · ${conf}` : ""}
                            </span>
                            <span>{showExplain ? "▴" : "▾"}</span>
                          </button>

                          <AnimatePresence>
                            {showExplain && (
                              <motion.div
                                className="omnis-msg-grounding-box"
                                initial={{ opacity: 0, height: 0 }}
                                animate={{ opacity: 1, height: "auto" }}
                                exit={{ opacity: 0, height: 0 }}
                                transition={{ duration: 0.18, ease: spatialEase }}
                              >
                                {brLabel && (
                                  <div>
                                    <strong>Brain Partition:</strong>{" "}
                                    <span className="mono">
                                      {brLabel}{brSecondary ? ` + ${brSecondary}` : ""}{brMode ? ` (${brMode})` : ""}{brConf ? ` · ${brConf} route confidence` : ""}{brMs ? ` · ${brMs}` : ""}
                                    </span>
                                  </div>
                                )}
                                {evInsCount !== null && (
                                  <div>
                                    <strong>Evidence Verification:</strong>{" "}
                                    <span className="mono">
                                      {evInsCount} verified item(s){evInsFresh ? ` · ${evInsFresh}` : ""}{evInsMode ? ` · ${evInsMode}` : ""}{evGuardrail ? " · Anti-Refusal Guardrail Active" : ""}
                                    </span>
                                  </div>
                                )}
                                {brSources && (
                                  <div><strong>Isolated Sources Authorized:</strong> <span className="mono">{brSources}</span></div>
                                )}
                                <div><strong>Model Engine:</strong> <span className="mono">{usedModel}</span></div>
                                <div><strong>Project Brain:</strong> {activeProject ? `${activeProject.name} (${openTasks.length} open tasks)` : "General workspace"}</div>
                                <div><strong>Second Brain:</strong> {matchedMemories.length > 0 ? `${matchedMemories.length} relevant memory node(s) matched` : `${memories.length} indexed memory node(s) available`}</div>
                                <div><strong>Google Workspace:</strong> {gwsSignedIn ? `Connected (${gwsEmails.length} emails · ${gwsDocs.length} files)` : "Not connected"}</div>
                              </motion.div>
                            )}
                          </AnimatePresence>
                        </div>
                      );
                    })()}
                  </motion.article>
                );
              })
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Mission-Control Command Composer */}
        <form className="omnis-chat-composer-wrap" onSubmit={(e) => void handleSend(e)}>
          <div className="omnis-chat-composer-inner">
            {/* Natural High-Precision Live Intelligence Insight (dismissible with ×) */}
            {liveInsight && !buildIntentDetected && !dismissedInsightKeys.includes(`${liveInsight.label}:${liveInsight.detail}`) && (
              <div className={`omnis-chat-live-insight is-${liveInsight.tone}`} data-testid="chat-live-insight">
                <div style={{ minWidth: 0, flex: 1 }}>
                  <strong style={{ color: liveInsight.tone === "gold" ? "var(--gold-bright)" : "var(--cyan)" }}>
                    ✦ {liveInsight.label}:
                  </strong>{" "}
                  <span>{liveInsight.detail}</span>
                </div>
                <div style={{ display: "flex", gap: 6, flexShrink: 0, alignItems: "center" }}>
                  {liveInsight.chip && (
                    <button
                      type="button"
                      className="omnis-btn-subtle is-gold"
                      onClick={() => stageContextItem(liveInsight.chip!)}
                    >
                      + Attach
                    </button>
                  )}
                  {liveInsight.openUrl && (
                    <a className="omnis-btn-subtle" href={liveInsight.openUrl} target="_blank" rel="noreferrer">
                      Open ↗
                    </a>
                  )}
                  <button
                    type="button"
                    className="omnis-btn-subtle"
                    onClick={() => { setShowIntelRail(true); setIntelTab(liveInsight.tab); }}
                  >
                    Inspect
                  </button>
                  <button
                    type="button"
                    className="omnis-btn-subtle"
                    style={{ padding: "3px 7px" }}
                    aria-label="Dismiss suggestion"
                    title="Dismiss suggestion"
                    onClick={() =>
                      setDismissedInsightKeys((prev) => [...prev, `${liveInsight.label}:${liveInsight.detail}`])
                    }
                  >
                    ×
                  </button>
                </div>
              </div>
            )}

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

            {/* Contextual Command Surface (calm single trigger in Focus Mode, smoothly animated on toggle or '/') */}
            <div className="omnis-chat-context-ribbon" data-testid="chat-intelligence-ribbon" aria-label="Command modes" style={{ flexWrap: "nowrap", minHeight: 30 }}>
              {isFocusMode && (
                <motion.button
                  type="button"
                  whileTap={{ scale: 0.96 }}
                  className="omnis-ctx-chip omnis-cmd-chip"
                  style={{ flexShrink: 0 }}
                  onClick={() => setShowCommandChips((v) => !v)}
                >
                  <WorkflowStudioIcon size={12} />
                  <span>{showCommandChips ? "Hide Commands" : "Commands"}</span>
                </motion.button>
              )}
              <AnimatePresence initial={false}>
                {(showCommandChips || input.startsWith("/")) && (
                  <motion.div
                    key="command-modes-tray"
                    initial={{ opacity: 0, maxWidth: 0, x: -6 }}
                    animate={{ opacity: 1, maxWidth: 520, x: 0 }}
                    exit={{ opacity: 0, maxWidth: 0, x: -6 }}
                    transition={{ duration: 0.24, ease: spatialEase }}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                      flexWrap: "nowrap",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      flexShrink: 0,
                    }}
                  >
                    {COMMAND_MODES.map((cmd, idx) => (
                      <motion.button
                        key={cmd.id}
                        type="button"
                        initial={{ opacity: 0, scale: 0.92, x: -6 }}
                        animate={{ opacity: 1, scale: 1, x: 0 }}
                        exit={{ opacity: 0, scale: 0.92, x: -6 }}
                        transition={{ duration: 0.18, delay: idx * 0.025, ease: spatialEase }}
                        whileHover={{ y: -1 }}
                        whileTap={{ scale: 0.96 }}
                        className="omnis-ctx-chip omnis-cmd-chip"
                        style={{ flexShrink: 0, whiteSpace: "nowrap" }}
                        title={cmd.hint}
                        onClick={() => {
                          handleApplyCommandMode(cmd.prefix, cmd.id);
                          if (isFocusMode) setShowCommandChips(false);
                        }}
                      >
                        {cmd.icon === "workflow" ? <WorkflowStudioIcon size={12} /> : <span>{cmd.icon}</span>}
                        <span>{cmd.label}</span>
                      </motion.button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
              {selectedFiles.length > 0 && (
                <span className="omnis-ctx-chip" style={{ flexShrink: 0 }}>
                  📎 <strong>{selectedFiles.length}</strong> file(s)
                </span>
              )}
            </div>

            {/* Staged Context & File Chips */}
            {(selectedFiles.length > 0 || stagedContext.length > 0) && (
              <div className="omnis-chip-row">
                {stagedContext.map((chip) => (
                  <span key={chip.id} className="badge badge-cyan">
                    {chip.label}
                    <button
                      type="button"
                      style={{ border: 0, background: "transparent", color: "inherit", padding: 0 }}
                      onClick={() => setStagedContext((prev) => prev.filter((x) => x.id !== chip.id))}
                    >
                      ×
                    </button>
                  </span>
                ))}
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
                const picked = Array.from(e.currentTarget.files ?? []);
                e.currentTarget.value = "";
                if (picked.length > 0) {
                  setAttachError("");
                  setSelectedFiles((prev) => [...prev, ...picked].slice(0, 8));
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
              <button
                type="button"
                className="btn-glass"
                data-testid="chat-voice-mic-btn"
                style={{
                  padding: "7px 10px",
                  borderColor: voiceListening ? "var(--cyan)" : undefined,
                  color: voiceListening ? "var(--cyan)" : undefined,
                }}
                disabled={busy}
                aria-label={voiceListening ? "Stop voice listening" : "Start voice input"}
                title={voiceListening ? "Stop listening" : "Speak to OMNIS (auto-types & sends when finished)"}
                onClick={() => {
                  if (voiceListening) {
                    stopOmnisListening();
                    setVoiceListening(false);
                    return;
                  }
                  setAttachError("");
                  setVoiceListening(true);
                  void startOmnisListening({
                    onTranscript: (text) => setInput(text),
                    onComplete: (finalText) => {
                      const clean = finalText.trim();
                      if (clean) {
                        setInput("");
                        void sendMessage(clean, []);
                      }
                    },
                    onError: (msg) => setAttachError(msg),
                    onEnd: () => setVoiceListening(false),
                  });
                }}
              >
                {voiceListening ? "● Rec" : "🎙"}
              </button>
              <button
                type="button"
                className="btn-glass"
                data-testid="chat-voice-speak-btn"
                style={{
                  padding: "7px 9px",
                  borderColor: voiceSpeaking ? "var(--gold-bright)" : undefined,
                  color: voiceSpeaking ? "var(--gold-bright)" : undefined,
                }}
                aria-label={voiceSpeaking ? "Stop OMNIS voice" : "Speak latest reply with OMNIS voice"}
                title="Signature Built-In OMNIS Voice (Zero API keys · Identical across all modes)"
                onClick={() => {
                  if (voiceSpeaking) {
                    stopOmnisVoiceOutput();
                    setVoiceSpeaking(false);
                    return;
                  }
                  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant" && m.content.trim());
                  if (!lastAssistant) return;
                  setVoiceSpeaking(true);
                  void speakWithOmnisVoice(lastAssistant.content).finally(() => setVoiceSpeaking(false));
                }}
              >
                {voiceSpeaking ? "■ Voice" : "🔊"}
              </button>
              <textarea
                ref={composerRef}
                rows={2}
                value={input}
                disabled={busy}
                placeholder="Ask OMNIS anything, analyze code, query Google Workspace, or describe an app to build…"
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

      {/* Right Rail: Today's Intelligence (max 3 actionable cards in Focus Mode) or Full Builder/Investigation Deck */}
      {showIntelRail && (
        <aside
          className="omnis-builder-deck"
          aria-label={isFocusMode ? "Today's Intelligence" : "Intelligence Context Rail"}
          data-testid="builder-mode-deck"
        >
          {isFocusMode ? (
            <section className="glass-panel" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <p className="eyebrow" style={{ margin: 0, color: "var(--gold)" }}>TODAY&apos;S INTELLIGENCE</p>
                <button
                  type="button"
                  className="omnis-topbar-action-btn"
                  style={{ padding: "2px 6px" }}
                  onClick={() => setShowIntelRail(false)}
                  aria-label="Hide Today's Intelligence"
                >
                  ×
                </button>
              </div>

              {/* Card 1: Collapsed Smart Project Card */}
              <div className="omnis-ir-insight-chip is-action">
                <div className="omnis-ir-insight-top">
                  <span className="omnis-ir-kind-tag is-action">PROJECT</span>
                  <span className="omnis-ir-insight-label">{activeProject ? activeProject.name : "General Workspace"}</span>
                </div>
                <div className="omnis-ir-insight-detail">
                  {openTasks.length > 0
                    ? `${openTasks.length} open task(s) tracked in Project Brain.`
                    : "Workspace healthy and ready for next milestone."}
                </div>
                <div style={{ marginTop: 4 }}>
                  <button
                    type="button"
                    className="omnis-ir-raw-btn"
                    onClick={() => toggleProjectBrain(true)}
                  >
                    Expand Project Brain →
                  </button>
                </div>
              </div>

              {/* Card 2: Relevant Google Workspace Signal (only when genuinely matched) */}
              {gwsSignedIn && (matchedGoogleEmails.length > 0 || matchedGoogleDocs.length > 0) && (
                <div className="omnis-ir-insight-chip is-decision">
                  <div className="omnis-ir-insight-top">
                    <span className="omnis-ir-kind-tag is-decision">WORKSPACE</span>
                    <span className="omnis-ir-insight-label">Related Google Activity</span>
                  </div>
                  <div className="omnis-ir-insight-detail">
                    {matchedGoogleEmails.length > 0 ? `${matchedGoogleEmails.length} related email(s)` : ""}
                    {matchedGoogleEmails.length > 0 && matchedGoogleDocs.length > 0 ? " · " : ""}
                    {matchedGoogleDocs.length > 0 ? `${matchedGoogleDocs.length} related doc(s)` : ""} affecting this topic.
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <Link to="/google" className="omnis-ir-raw-btn" style={{ textDecoration: "none" }}>
                      Review in Google Hub →
                    </Link>
                  </div>
                </div>
              )}

              {/* Card 3: Memory Influence (only when memories match current topic) */}
              {matchedMemories.length > 0 && (
                <div className="omnis-ir-insight-chip is-verified">
                  <div className="omnis-ir-insight-top">
                    <span className="omnis-ir-kind-tag is-verified">MEMORY</span>
                    <span className="omnis-ir-insight-label">Memory Influenced Context</span>
                  </div>
                  <div className="omnis-ir-insight-detail">
                    {matchedMemories.length} relevant Second Brain decision(s) linked to this conversation.
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <Link to="/memory" className="omnis-ir-raw-btn" style={{ textDecoration: "none" }}>
                      View Memories →
                    </Link>
                  </div>
                </div>
              )}
            </section>
          ) : (
          <>
          <div className="omnis-intel-rail-tabs" role="tablist" aria-label="Intelligence context tabs">
            {(
              [
                ["project", "Project"],
                ["memory", `Memory (${memories.length})`],
                ["google", `Google${gwsSignedIn ? ` (${gwsEmails.length + gwsDocs.length})` : ""}`],
              ] as [IntelTab, string][]
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={intelTab === key}
                className={`omnis-intel-rail-tab ${intelTab === key ? "active" : ""}`}
                onClick={() => setIntelTab(key)}
              >
                {label}
              </button>
            ))}
          </div>

          {/* TAB 1: PROJECT BRAIN + ACTIVE WORKFLOW + LATENCY */}
          {intelTab === "project" && (
            <>
              <section className="glass-panel glass-panel-gold" style={{ padding: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <p className="eyebrow" style={{ margin: 0 }}>PROJECT BRAIN CONSTELLATION</p>
                  <button
                    type="button"
                    className="omnis-topbar-action-btn"
                    style={{ padding: "2px 7px", color: "var(--gold-bright)" }}
                    onClick={() => toggleProjectBrain(true)}
                  >
                    Expand →
                  </button>
                </div>
                <ProjectConstellation
                  projectName={activeProject?.name ?? "OMNIS Workspace"}
                  graph={builderGraph}
                  architecture={builderArch}
                  memoryCount={memories.length}
                  compact
                />
                <div className="omnis-intel-kv-grid">
                  <div>
                    <span>Knowledge Nodes</span>
                    <strong>{graphNodesCount || memories.length}</strong>
                  </div>
                  <div>
                    <span>Dependencies</span>
                    <strong>{archDeps.length}</strong>
                  </div>
                  <div>
                    <span>Open Tasks</span>
                    <strong>{openTasks.length}</strong>
                  </div>
                  <div>
                    <span>Stack</span>
                    <strong>{archStack.slice(0, 2).join(", ") || "Auto-detect"}</strong>
                  </div>
                </div>
              </section>

              <section className="glass-panel" style={{ padding: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <p className="eyebrow" style={{ margin: 0 }}>ACTIVE WORKFLOW</p>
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
            </>
          )}

          {/* TAB 2: SECOND BRAIN CONTEXTUAL MEMORY */}
          {intelTab === "memory" && (
            <section className="glass-panel" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <p className="eyebrow" style={{ margin: 0, color: "var(--cyan)" }}>
                  {matchedMemories.length > 0 ? "MATCHED MEMORIES" : "SECOND BRAIN CONTEXT"}
                </p>
                <Link to="/memory" className="muted" style={{ fontSize: 10.5, textDecoration: "none", color: "var(--gold-bright)" }}>
                  Open Bank →
                </Link>
              </div>
              {displayedMemories.length === 0 ? (
                <p className="muted" style={{ fontSize: 12, margin: 0 }}>
                  No stored memories yet. Important decisions and preferences appear here automatically.
                </p>
              ) : (
                <div className="omnis-intel-list">
                  {displayedMemories.map((m) => (
                    <div key={m.id} className="omnis-intel-item">
                      <p className="omnis-intel-item-text">{m.content}</p>
                      <div className="omnis-intel-item-foot">
                        <span className="muted" style={{ fontSize: 10.5 }}>{m.scope || "user"}</span>
                        <button
                          type="button"
                          className="omnis-btn-subtle is-gold"
                          onClick={() =>
                            stageContextItem({
                              id: `mem-${m.id}`,
                              source: "memory",
                              label: `Memory: ${String(m.content ?? "").slice(0, 26)}…`,
                              content: `[Second Brain Memory] ${String(m.content ?? "")}`,
                            })
                          }
                        >
                          + Ground
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* TAB 3: GOOGLE WORKSPACE CONTEXT */}
          {intelTab === "google" && (
            <section className="glass-panel" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <p className="eyebrow" style={{ margin: 0, color: "var(--gold)" }}>GOOGLE WORKSPACE</p>
                <Link to="/google" className="muted" style={{ fontSize: 10.5, textDecoration: "none", color: "var(--gold-bright)" }}>
                  Open Hub →
                </Link>
              </div>

              {!gwsSignedIn ? (
                <div>
                  <p className="muted" style={{ fontSize: 12, margin: "0 0 10px" }}>
                    Connect Google Workspace to ground Chat with your live emails, Docs, Sheets, Forms, and Calendar.
                  </p>
                  <Link to="/google" className="btn-gold" style={{ display: "inline-block", textDecoration: "none", fontSize: 12 }}>
                    ✦ Connect Google Workspace
                  </Link>
                </div>
              ) : (
                <>
                  <div className="omnis-gws-sublabel">
                    {matchedGoogleDocs.length > 0 ? "Relevant Files" : "Recent Files & Docs"}
                  </div>
                  <div className="omnis-intel-list">
                    {(matchedGoogleDocs.length > 0 ? matchedGoogleDocs : gwsDocs.slice(0, 4)).map((doc) => {
                      const title = String(doc.title ?? "Untitled");
                      const link = String(doc.web_link ?? "");
                      return (
                        <div key={String(doc.id)} className="omnis-intel-item">
                          <strong style={{ fontSize: 12 }}>{title}</strong>
                          <div className="omnis-intel-item-foot">
                            <span className="muted" style={{ fontSize: 10.5 }}>{String(doc.kind ?? "Drive")}</span>
                            <div style={{ display: "flex", gap: 5 }}>
                              <button
                                type="button"
                                className="omnis-btn-subtle is-gold"
                                onClick={() => {
                                  const rawKind = String(doc.kind ?? "Doc");
                                  const cleanKind = /^google\b/i.test(rawKind) ? rawKind : `Google ${rawKind}`;
                                  stageContextItem({
                                    id: `gdoc-${String(doc.id)}`,
                                    source: "google",
                                    label: `${cleanKind}: ${title.slice(0, 26)}`,
                                    content: `Document Type: ${cleanKind}\nTitle: ${title}\nSynced Details: ${String(doc.summary ?? "No additional content synced yet.")}`,
                                  });
                                }}
                              >
                                + Attach
                              </button>
                              {link && (
                                <a className="omnis-btn-subtle" href={link} target="_blank" rel="noreferrer">
                                  ↗
                                </a>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="omnis-gws-sublabel" style={{ marginTop: 4 }}>
                    {matchedGoogleEmails.length > 0 ? "Relevant Emails" : "Recent Emails"}
                  </div>
                  <div className="omnis-intel-list">
                    {(matchedGoogleEmails.length > 0 ? matchedGoogleEmails : gwsEmails.slice(0, 4)).map((em) => {
                      const subj = String(em.subject ?? em.title ?? "(No Subject)");
                      return (
                        <div key={String(em.id)} className="omnis-intel-item">
                          <strong style={{ fontSize: 12 }}>{subj}</strong>
                          <div className="omnis-intel-item-foot">
                            <span className="muted" style={{ fontSize: 10.5 }}>{String(em.sender_name ?? "")}</span>
                            <button
                              type="button"
                              className="omnis-btn-subtle is-gold"
                              onClick={() =>
                                stageContextItem({
                                  id: `gmail-${String(em.id)}`,
                                  source: "google",
                                  label: `Email: ${subj.slice(0, 24)}`,
                                  content: `[Gmail] Subject: ${subj} | From: ${String(em.sender_name ?? "")} | Summary: ${String(em.summary ?? "")}`,
                                })
                              }
                            >
                              + Attach
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {matchedGoogleMeetings.length > 0 && (
                    <>
                      <div className="omnis-gws-sublabel" style={{ marginTop: 4 }}>Related Meetings</div>
                      <div className="omnis-intel-list">
                        {matchedGoogleMeetings.map((ev) => (
                          <div key={String(ev.id)} className="omnis-intel-item">
                            <strong style={{ fontSize: 12 }}>{String(ev.title ?? "Meeting")}</strong>
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                </>
              )}
            </section>
          )}
          </>
          )}
        </aside>
      )}
    </div>
  );
}
