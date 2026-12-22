import { type FormEvent, type MouseEvent, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { api } from "../api/client";
import { glassCardVariants, spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "../components/OmnisCore";
import { timeOfDayGreeting } from "../components/WorkspaceShell";
import { startOmnisListening, stopOmnisListening } from "../utils/omnisVoice";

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
  const [voiceListening, setVoiceListening] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("");
  const [pulseIndex, setPulseIndex] = useState(0);
  const [miniCardTab, setMiniCardTab] = useState<"brain" | "google">("brain");
  const [googleSnap, setGoogleSnap] = useState<Record<string, unknown> | null>(null);
  const [gwsSyncingHome, setGwsSyncingHome] = useState(false);
  const [nowClock, setNowClock] = useState<Date>(() => new Date());
  const [worldStories, setWorldStories] = useState<Array<{ title: string; topic: string; source: string }>>([]);
  const [worldStoryIdx, setWorldStoryIdx] = useState(0);

  useEffect(() => {
    const tick = window.setInterval(() => setNowClock(new Date()), 10_000);
    return () => window.clearInterval(tick);
  }, []);

  // Rotate verified World Awareness headline on Home every 10 seconds
  useEffect(() => {
    if (worldStories.length <= 1) return;
    const timer = window.setInterval(() => {
      setWorldStoryIdx((i) => (i + 1) % worldStories.length);
    }, 10_000);
    return () => window.clearInterval(timer);
  }, [worldStories.length]);

  const refreshGoogleSnap = async (activeRef?: { current: boolean }) => {
    try {
      const d = await api.googleDashboard?.();
      if ((!activeRef || activeRef.current) && d && typeof d === "object") {
        setGoogleSnap(d);
      }
    } catch {
      // ignore when offline
    }
  };

  useEffect(() => {
    const activeRef = { current: true };
    void refreshGoogleSnap(activeRef);
    const loadWorld = () => {
      void api.worldAwareness?.()
        .then((res) => {
          if (!activeRef.current || !res || typeof res !== "object") return;
          const items = Array.isArray((res as Record<string, unknown>).items)
            ? ((res as Record<string, unknown>).items as Record<string, unknown>[])
            : [];
          const clean = items
            .filter((item) => Boolean(item?.title))
            .slice(0, 20)
            .map((item) => ({
              title: String(item.title),
              topic: String(item.topic ?? "Live"),
              source: String(item.source ?? ""),
            }));
          if (clean.length > 0) setWorldStories(clean);
        })
        .catch(() => {});
    };
    loadWorld();
    const onCalUpdate = () => void refreshGoogleSnap(activeRef);
    window.addEventListener("omnis:google-calendar-updated", onCalUpdate);
    const calPoll = window.setInterval(() => void refreshGoogleSnap(activeRef), 30_000);
    return () => {
      activeRef.current = false;
      window.removeEventListener("omnis:google-calendar-updated", onCalUpdate);
      window.clearInterval(calPoll);
    };
  }, []);

  const handleQuickHomeSync = async () => {
    if (gwsSyncingHome) return;
    setGwsSyncingHome(true);
    try {
      await api.syncGoogleSuite?.();
      await refreshGoogleSnap();
    } catch {
      // keep existing snap
    } finally {
      setGwsSyncingHome(false);
    }
  };

  const projects = useAppStore((s) => s.projects);
  const activeProjectId = useAppStore((s) => s.activeProjectId);
  const memories = useAppStore((s) => s.memories);
  const tasks = useAppStore((s) => s.tasks);
  const approvals = useAppStore((s) => s.approvals);
  const connected = useAppStore((s) => s.connected);

  const gwsStatus = (googleSnap?.status ?? {}) as Record<string, unknown>;
  const gwsBriefing = (googleSnap?.briefing ?? {}) as Record<string, unknown>;
  const gwsHealth = (googleSnap?.workspace_health ?? {}) as Record<string, unknown>;
  const gwsSignedIn = Boolean(gwsStatus.signed_in);
  const gwsEmail = String(gwsStatus.account_email ?? "");

  // Exact 1-to-1 live counts directly from synced Workspace arrays (matches /google identically)
  const gwsEmailList = (Array.isArray(googleSnap?.email_intelligence)
    ? googleSnap.email_intelligence
    : Array.isArray(googleSnap?.gmail)
      ? googleSnap.gmail
      : []) as Record<string, unknown>[];
  const gwsDocList = (Array.isArray(googleSnap?.document_intelligence)
    ? googleSnap.document_intelligence
    : []) as Record<string, unknown>[];
  const gwsCalList = (Array.isArray(googleSnap?.calendar) ? googleSnap.calendar : []) as Record<string, unknown>[];

  const gwsTotalEmails = gwsEmailList.length;
  const gwsUnread = gwsEmailList.length > 0
    ? gwsEmailList.filter((e) => Boolean(e.unread || e.status === "unread" || e.status === "action_required")).length
    : Number(gwsBriefing.unread_emails_count ?? 0);
  const gwsPriority = Number(gwsBriefing.high_priority_emails_count ?? 0);
  const gwsMeetings = gwsCalList.length || Number(gwsBriefing.upcoming_meetings_count ?? 0);

  const gwsRealDocs = gwsDocList.length > 0
    ? gwsDocList.filter((d) => String(d.kind ?? "") === "Google Doc").length
    : Number(gwsBriefing.google_docs_count ?? 0);
  const gwsSheets = gwsDocList.length > 0
    ? gwsDocList.filter((d) => String(d.kind ?? "") === "Google Sheet").length
    : Array.isArray(googleSnap?.sheets) ? googleSnap.sheets.length : 0;
  const gwsForms = gwsDocList.length > 0
    ? gwsDocList.filter((d) => String(d.kind ?? "") === "Google Form").length
    : Array.isArray(googleSnap?.forms) ? googleSnap.forms.length : Number(gwsBriefing.active_forms_count ?? 0);
  const gwsTotalFiles = gwsDocList.length || Number(gwsBriefing.recent_documents_count ?? 0);
  const gwsDocs = gwsRealDocs || gwsTotalFiles;

  const gwsHealthScore = Number(gwsHealth.overall_score ?? gwsBriefing.workspace_health_score ?? 0);
  const gwsWaiting = Number(gwsBriefing.workflows_waiting_approval ?? approvals.length);

  // Frameless Top-Left live clock, date & next Calendar event
  const clockHours24 = nowClock.getHours();
  const clockAmPm = clockHours24 >= 12 ? "PM" : "AM";
  const clockHours12 = clockHours24 % 12 || 12;
  const clockMinutes = String(nowClock.getMinutes()).padStart(2, "0");
  const clockTimeText = `${clockHours12}:${clockMinutes}`;
  const clockDateText = nowClock
    .toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" })
    .replace(",", " ·")
    .toUpperCase();

  const nextCalendarEvent = (() => {
    const nowMs = Date.now() - 5 * 60_000;
    const parsed = gwsCalList
      .map((ev) => {
        const title = String(ev.title ?? ev.summary ?? "").trim();
        const rawStart = String(ev.scheduled_at ?? ev.start ?? ev.start_time ?? ev.when ?? "").trim();
        const dt = rawStart ? new Date(rawStart) : null;
        const ms = dt && !Number.isNaN(dt.getTime()) ? dt.getTime() : Number.POSITIVE_INFINITY;
        return { title, dt, ms };
      })
      .filter((item) => Boolean(item.title))
      .sort((a, b) => a.ms - b.ms);
    const upcoming = parsed.find((item) => item.ms >= nowMs) ?? parsed[0];
    if (!upcoming) return null;
    let timeHint = "";
    if (upcoming.dt && Number.isFinite(upcoming.ms)) {
      const sameDay = upcoming.dt.toDateString() === nowClock.toDateString();
      timeHint = sameDay
        ? upcoming.dt.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
        : upcoming.dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    }
    return { title: upcoming.title, timeHint };
  })();

  const worldTopStory = worldStories.length > 0 ? worldStories[worldStoryIdx % worldStories.length] : null;
  const gwsLastSync = (() => {
    const raw = gwsStatus.last_synced_at ? String(gwsStatus.last_synced_at) : "";
    if (!raw) return "Not synced";
    const dt = new Date(raw);
    if (!Number.isNaN(dt.getTime())) {
      return dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    }
    return raw.replace("T", " ").slice(0, 16);
  })();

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
  const hasVerifiedLocalModel = telemetry.ollamaReachable && telemetry.installedModels.length > 0;
  const isOnlineConnected =
    telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected";
  const modelLabel = isOnlineConnected
    ? (telemetry.omnirouteActiveModel.split("/").pop() || "Online Frontier")
    : hasVerifiedLocalModel && telemetry.activeModel
      ? telemetry.activeModel.split(":")[0].replace(/^llama/i, "Llama ").replace(/^qwen/i, "Qwen ")
      : telemetry.connectivityMode === "online"
        ? "Online Mode"
        : "No Local Model";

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
    if (projectBrainOpen || miniCardTab !== "brain" || import.meta.env.MODE === "test") return;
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
  }, [projectBrainOpen, miniCardTab]);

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
      {/* Frameless Top-Left Ambient HUD: Live Time, Date & Calendar Signal */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.div
            key="home-ambient-left"
            className="omnis-home-ambient-left"
            data-testid="home-ambient-clock-calendar"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.38, ease: spatialEase }}
          >
            <motion.div
              layoutId="omnis-ambient-clock"
              layout="position"
              className="omnis-ambient-time-row"
              aria-label="Current local time"
              transition={{ duration: 0.44, ease: spatialEase }}
            >
              <span className="omnis-ambient-time">{clockTimeText}</span>
              <span className="omnis-ambient-ampm">{clockAmPm}</span>
            </motion.div>
            <div className="omnis-ambient-date">{clockDateText}</div>
            <button
              type="button"
              className="omnis-ambient-cal-link"
              onClick={() => navigate("/google")}
              title="Open Google Calendar & Schedule"
            >
              <span className={`live-dot ${nextCalendarEvent ? "cyan" : gwsSignedIn ? "emerald" : "gold"}`} />
              <span className="omnis-ambient-cal-copy">
                <span className="omnis-ambient-kicker">
                  {nextCalendarEvent
                    ? `CALENDAR${nextCalendarEvent.timeHint ? ` · ${nextCalendarEvent.timeHint}` : ""}`
                    : gwsSignedIn
                      ? "CALENDAR · CLEAR TODAY"
                      : "CALENDAR"}
                </span>
                <span className="omnis-ambient-headline">
                  {nextCalendarEvent
                    ? nextCalendarEvent.title
                    : gwsSignedIn
                      ? "No upcoming meetings scheduled"
                      : "Connect Google Calendar ↗"}
                </span>
              </span>
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Frameless Top-Right Ambient HUD: Live System Vitals + Latest World Signal */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.div
            key="home-ambient-right"
            className="omnis-home-ambient-right"
            data-testid="home-ambient-vitals-world"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.38, ease: spatialEase }}
          >
            <button
              type="button"
              className="omnis-ambient-vitals-btn"
              onClick={() => toggleCoreInspector()}
              title="Inspect live runtime & hardware vitals"
            >
              <span className="omnis-ambient-kicker">SYSTEM VITALS</span>
              <span className="omnis-ambient-vitals-line mono">
                {[
                  telemetry.ramGb !== null ? `${telemetry.ramGb.toFixed(1)} GB RAM` : null,
                  telemetry.vramGb !== null ? `${telemetry.vramGb.toFixed(0)} GB VRAM` : null,
                  telemetry.cpuCount !== null ? `${telemetry.cpuCount}T` : null,
                ]
                  .filter(Boolean)
                  .join(" · ") || (connected ? "Local Engine Ready" : "Checking Runtime")}
              </span>
              <span className="omnis-ambient-vitals-sub">
                <span className={`live-dot ${modeMeta.tone}`} />
                <span>
                  {connectivityMode === "online" && telemetry.omniroutePhase === "connected"
                    ? `OmniRoute (${telemetry.omnirouteModelsCount})`
                    : modelLabel}
                  {telemetry.latencyMs !== null ? ` · ${telemetry.latencyMs}ms` : ""}
                </span>
              </span>
            </button>

            <div className="omnis-ambient-divider" aria-hidden="true" />

            <button
              type="button"
              className="omnis-ambient-world-btn"
              onClick={() => navigate("/world")}
              title="Open World Awareness Live Briefings (rotates every 10s)"
            >
              <span className="omnis-ambient-kicker">
                {worldTopStory
                  ? `WORLD · ${worldTopStory.topic.replace(/_/g, " ").toUpperCase()}${worldStories.length > 1 ? ` · ${(worldStoryIdx % worldStories.length) + 1}/${worldStories.length}` : ""}`
                  : "WORLD AWARENESS"}
              </span>
              <AnimatePresence mode="wait">
                <motion.span
                  key={worldTopStory ? `${worldStoryIdx}-${worldTopStory.title}` : "world-empty"}
                  className="omnis-ambient-headline omnis-ambient-headline-right"
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.28, ease: spatialEase }}
                >
                  {worldTopStory
                    ? worldTopStory.title
                    : "Sync live verified world briefings ↗"}
                </motion.span>
              </AnimatePresence>
            </button>
          </motion.div>
        )}
      </AnimatePresence>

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
            <path
              d="M 445 210 C 340 210, 290 296, 185 296"
              fill="none"
              stroke="url(#omnisSynapseGrad)"
              strokeWidth="1.15"
              strokeDasharray="3 6"
              opacity={gwsSignedIn ? 0.85 : 0.4}
            />
            <circle ref={outerDotRef} cx="555" cy="210" r="2.8" fill="#ecd289" opacity="0" />
          </motion.svg>
        )}
      </AnimatePresence>

      {/* Symmetric Left-Flank Google Workspace Intelligence Card (visible alongside Project Brain on widescreen) */}
      <AnimatePresence>
        {!projectBrainOpen && (
          <motion.aside
            key="home-gws-left"
            className="glass-panel glass-panel-gold omnis-home-gws-mini omnis-specular-surface"
            aria-label="Google Workspace Intelligence summary"
            data-testid="home-google-left-card"
            onMouseMove={handleSpecularMove}
            variants={glassCardVariants}
            initial="initial"
            animate="animate"
            exit={{ opacity: 0, x: -24, scale: 0.96, transition: { duration: 0.2, ease: spatialEase } }}
          >
            <div className="omnis-home-brain-mini-head">
              <span style={{ color: "var(--gold-bright)", whiteSpace: "nowrap" }}>✦ WORKSPACE</span>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                {gwsSignedIn && (
                  <button
                    type="button"
                    className="omnis-topbar-action-btn"
                    style={{ padding: "2px 6px", whiteSpace: "nowrap" }}
                    disabled={gwsSyncingHome}
                    onClick={() => void handleQuickHomeSync()}
                    title="Sync Google Workspace now"
                  >
                    {gwsSyncingHome ? "…" : "↻"}
                  </button>
                )}
                <button
                  type="button"
                  className="omnis-topbar-action-btn"
                  style={{ padding: "2px 6px", whiteSpace: "nowrap" }}
                  onClick={() => navigate("/google")}
                  title="Open Google Workspace Intelligence Center"
                >
                  Open ↗
                </button>
              </div>
            </div>
            <div className="omnis-brain-mini-kv">
              <div>
                Status:{" "}
                <strong style={{ color: gwsSignedIn ? "var(--emerald)" : "var(--gold-bright)" }}>
                  {gwsSignedIn ? "Connected" : "Ready to Connect"}
                </strong>
              </div>
              {gwsSignedIn ? (
                <>
                  <div>
                    Inbox: <strong style={{ color: "var(--cyan)" }}>{gwsTotalEmails} synced · {gwsUnread} unread</strong>
                  </div>
                  <div>
                    Meetings: <strong>{gwsMeetings} upcoming</strong>
                  </div>
                  <div>
                    Files: <strong>{gwsTotalFiles} ({gwsRealDocs} docs · {gwsSheets} sheets · {gwsForms} forms)</strong>
                  </div>
                  <div>
                    Health: <strong style={{ color: "var(--gold-bright)" }}>{gwsHealthScore}%</strong>
                  </div>
                  <div>
                    Last Sync: <span className="muted">{gwsLastSync}</span>
                  </div>
                </>
              ) : (
                <>
                  <p className="muted" style={{ margin: "4px 0 8px", fontSize: 11.5, lineHeight: 1.45 }}>
                    Gmail, Calendar, Drive, Docs, Sheets &amp; Forms unified with Project Brain &amp; Second Brain.
                  </p>
                  <button
                    type="button"
                    className="btn-gold"
                    style={{ width: "100%", padding: "6px 10px", fontSize: 11.5 }}
                    onClick={() => navigate("/google")}
                  >
                    ✦ Connect Google
                  </button>
                </>
              )}
            </div>
          </motion.aside>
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

        {/* Optional Morning Briefing Strip (appears automatically when Google Workspace is connected & enabled) */}
        {gwsSignedIn && gwsBriefing.enabled !== false && (
          <motion.button
            type="button"
            className="omnis-morning-briefing-bar"
            data-testid="home-morning-briefing"
            onClick={() => navigate("/google")}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.08, duration: 0.36, ease: spatialEase }}
          >
            <span className="eyebrow" style={{ color: "var(--gold-bright)", margin: 0 }}>BRIEFING</span>
            <span><strong>{gwsMeetings}</strong> upcoming {gwsMeetings === 1 ? "meeting" : "meetings"}</span>
            <span className="omnis-intel-sep">·</span>
            <span><strong>{gwsPriority || gwsUnread}</strong> {gwsPriority ? "priority" : "unread"} {gwsPriority === 1 || gwsUnread === 1 ? "email" : "emails"}</span>
            <span className="omnis-intel-sep">·</span>
            <span><strong>{gwsDocs}</strong> {gwsDocs === 1 ? "doc" : "docs"}{gwsForms > 0 ? ` · ${gwsForms} forms` : ""}</span>
            {gwsWaiting > 0 && (
              <>
                <span className="omnis-intel-sep">·</span>
                <span style={{ color: "var(--amber)" }}><strong>{gwsWaiting}</strong> awaiting approval</span>
              </>
            )}
          </motion.button>
        )}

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
              {isOnlineConnected
                ? (telemetry.omnirouteActiveModel.split("/").pop()?.slice(0, 14) || "Online")
                : hasVerifiedLocalModel && telemetry.activeModel
                  ? telemetry.activeModel.split(":")[0]
                  : telemetry.connectivityMode === "online"
                    ? "Online"
                    : "Setup AI"}{" "}
              ▾
            </button>
            <button
              type="button"
              className="omnis-composer-chip"
              data-testid="home-voice-mic-btn"
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                padding: "6px 9px",
                borderColor: voiceListening ? "var(--cyan)" : undefined,
                color: voiceListening ? "var(--cyan)" : undefined,
              }}
              title={voiceListening ? "Stop voice input" : "Speak to OMNIS (bundled STT synced with Living Core)"}
              aria-label="Voice input"
              onClick={() => {
                if (voiceListening) {
                  stopOmnisListening();
                  setVoiceListening(false);
                  setVoiceStatus("");
                  return;
                }
                setVoiceStatus("Listening… speak naturally");
                setVoiceListening(true);
                void startOmnisListening({
                  onTranscript: (text) => setPrompt(text),
                  onComplete: (finalText) => {
                    setPrompt(finalText);
                    setVoiceStatus("");
                    if (finalText.trim()) {
                      navigate(`/workspace?ask=${encodeURIComponent(finalText.trim())}&send=1`);
                    }
                  },
                  onError: (msg) => setVoiceStatus(msg),
                  onEnd: () => setVoiceListening(false),
                });
              }}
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

        {voiceStatus && (
          <p className="muted" style={{ marginTop: 8, fontSize: 11.5, color: voiceListening ? "var(--cyan)" : "var(--gold-bright)" }}>
            {voiceStatus}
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
            <svg
              viewBox="0 0 24 24"
              width={13}
              height={13}
              fill="none"
              stroke="var(--cyan)"
              strokeWidth={1.85}
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <circle cx="6" cy="6" r="2.5" />
              <circle cx="18" cy="6" r="2.5" />
              <circle cx="12" cy="18" r="2.5" />
              <path d="M8.5 6h7M7.2 8.2 10.8 15.8M16.8 8.2 13.2 15.8" />
            </svg>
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
              <div className="omnis-mini-card-tabs" role="tablist" aria-label="Home intelligence card switcher">
                <button
                  type="button"
                  role="tab"
                  aria-selected={miniCardTab === "brain"}
                  className={`omnis-mini-tab ${miniCardTab === "brain" ? "active" : ""}`}
                  onClick={() => setMiniCardTab("brain")}
                >
                  ◈ Brain
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={miniCardTab === "google"}
                  className={`omnis-mini-tab ${miniCardTab === "google" ? "active" : ""}`}
                  onClick={() => setMiniCardTab("google")}
                >
                  ✦ Workspace
                </button>
              </div>
              <button
                type="button"
                className="omnis-topbar-action-btn"
                style={{ padding: "2px 6px", whiteSpace: "nowrap" }}
                onClick={() => (miniCardTab === "brain" ? toggleProjectBrain(true) : navigate("/google"))}
                title={miniCardTab === "brain" ? "Expand full Project Brain" : "Open Google Workspace Intelligence Center"}
              >
                {miniCardTab === "brain" ? "Expand ↗" : "Open ↗"}
              </button>
            </div>

            {miniCardTab === "brain" ? (
              <>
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
              </>
            ) : (
              <div className="omnis-brain-mini-kv" data-testid="home-google-workspace-card">
                <div>
                  Account:{" "}
                  <strong>{gwsSignedIn ? gwsEmail || "Connected" : "Not Connected"}</strong>
                </div>
                {gwsSignedIn ? (
                  <>
                    <div>
                      Gmail: <strong style={{ color: gwsUnread > 0 ? "var(--cyan)" : "var(--emerald)" }}>{gwsUnread} unread</strong>
                    </div>
                    <div>
                      Calendar: <strong>{gwsMeetings} upcoming</strong>
                    </div>
                    <div>
                      Drive &amp; Forms: <strong>{gwsDocs} docs · {gwsForms} forms</strong>
                    </div>
                    <div>
                      Last Sync: <span className="muted">{gwsLastSync}</span>
                    </div>
                  </>
                ) : (
                  <>
                    <p className="muted" style={{ margin: "4px 0 8px", fontSize: 11.5, lineHeight: 1.45 }}>
                      Connect Gmail, Calendar, Drive, Docs, Sheets &amp; Forms with encrypted one-click OAuth.
                    </p>
                    <button
                      type="button"
                      className="btn-gold"
                      style={{ width: "100%", padding: "6px 10px", fontSize: 11.5 }}
                      onClick={() => navigate("/google")}
                    >
                      ✦ Connect Google Workspace
                    </button>
                  </>
                )}
              </div>
            )}
          </motion.aside>
        )}
      </AnimatePresence>
    </div>
  );
}
