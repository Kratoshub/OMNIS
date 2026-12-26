import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { api, health } from "../api/client";
import { spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import {
  CORE_STATE_META,
  type ConnectivityMode,
  type OmniRouteConnectionPhase,
  type WorkspaceMode,
  useCoreStore,
} from "../state/core-store";
import { OmnisCore } from "./OmnisCore";
import { CorePresenceHud } from "./CorePresenceHud";
import { AmbientIntelligenceField } from "./AmbientIntelligenceField";
import { ProjectBrainDrawer } from "./ProjectBrainDrawer";
import { CommandPalette } from "./CommandPalette";
import { InteractiveTutorial } from "./InteractiveTutorial";
import { StabilizationRecoveryModal, StabilizePanicButton } from "./StabilizationController";

export function timeOfDayGreeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 5) return "Welcome back";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

function DockIcon({ kind }: { kind: string }) {
  switch (kind) {
    case "home":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6.5h-5V21H4a1 1 0 0 1-1-1v-9.5Z" />
        </svg>
      );
    case "workspace":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v9A2.5 2.5 0 0 1 17.5 17H9l-5 4v-4.5V5.5Z" />
        </svg>
      );
    case "workflows":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <circle cx="6" cy="6" r="2.5" />
          <circle cx="18" cy="6" r="2.5" />
          <circle cx="12" cy="18" r="2.5" />
          <path d="M8.5 6h7M7.2 8.2 10.8 15.8M16.8 8.2 13.2 15.8" />
        </svg>
      );
    case "projects":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <circle cx="12" cy="12" r="2.6" />
          <circle cx="5.5" cy="6.5" r="1.8" />
          <circle cx="18.5" cy="6.5" r="1.8" />
          <circle cx="5.5" cy="17.5" r="1.8" />
          <circle cx="18.5" cy="17.5" r="1.8" />
          <path d="M10.1 10.2 6.8 7.7M13.9 10.2l3.3-2.5M10.1 13.8l-3.3 2.5M13.9 13.8l3.3 2.5" />
        </svg>
      );
    case "memory":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path d="M12 4a4.5 4.5 0 0 0-4.5 4.5v.5A3.5 3.5 0 0 0 5 12.3a3.5 3.5 0 0 0 2.5 3.3V16a4 4 0 0 0 4 4h1a4 4 0 0 0 4-4v-.4a3.5 3.5 0 0 0 2.5-3.3A3.5 3.5 0 0 0 16.5 9v-.5A4.5 4.5 0 0 0 12 4Z" />
          <path d="M12 4v16" />
        </svg>
      );
    case "models":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" />
          <path d="m12 12 8-4.5M12 12v9M12 12 4 7.5" />
        </svg>
      );
    case "google":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 12h7.2" />
          <path d="M15.8 7.5A5.8 5.8 0 1 0 17.5 14" />
        </svg>
      );
    case "world":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <circle cx="12" cy="12" r="9" />
          <path d="M3.6 9h16.8M3.6 15h16.8" />
          <path d="M12 3a13.5 13.5 0 0 1 0 18M12 3a13.5 13.5 0 0 0 0 18" />
        </svg>
      );
    case "activity":
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <path d="M4 12h4l2.5-6 3 12 2.5-6H20" />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor">
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
        </svg>
      );
  }
}

const DOCK_ITEMS = [
  { to: "/", icon: "home", label: "Home", title: "Home — Living Core Hub", end: true },
  { to: "/workspace", icon: "workspace", label: "Chat", title: "Universal AI Workspace" },
  { to: "/workflows", icon: "workflows", label: "Studio", title: "Workflow Studio — 9-Stage Build" },
  { to: "/projects", icon: "projects", label: "Brain", title: "Project Brain — Architecture & Workspaces" },
  { to: "/memory", icon: "memory", label: "Memory", title: "Second Brain — Long-Term Memory" },
  { to: "/models", icon: "models", label: "Models", title: "Model Manager — Local & Hybrid AI" },
  { to: "/google", icon: "google", label: "Google", title: "Google Workspace Intelligence" },
  { to: "/world", icon: "world", label: "World", title: "World Awareness — Live Online News & Briefings" },
  { to: "/activity", icon: "activity", label: "Activity", title: "Activity, Approvals & Analytic Intelligence" },
  { to: "/settings", icon: "settings", label: "Settings", title: "Environment Settings" },
] as const;

export function WorkspaceShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const navigate = useNavigate();
  const isHome = location.pathname === "/";
  const [liveAlertToast, setLiveAlertToast] = useState<{ title: string; body: string; route: string } | null>(null);

  const connected = useAppStore((s) => s.connected);
  const busy = useAppStore((s) => s.busy);
  const error = useAppStore((s) => s.error);
  const approvals = useAppStore((s) => s.approvals);
  const memories = useAppStore((s) => s.memories);
  const projects = useAppStore((s) => s.projects);
  const tasks = useAppStore((s) => s.tasks);
  const activeProjectId = useAppStore((s) => s.activeProjectId);

  const coreState = useCoreStore((s) => s.coreState);
  const coreDetail = useCoreStore((s) => s.coreDetail);
  const [brainPartitions, setBrainPartitions] = useState<Array<{
    id: string;
    label: string;
    route_count: number;
    cache?: { fresh?: boolean };
  }>>([]);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const transitionNonce = useCoreStore((s) => s.transitionNonce);
  const triggerPageTransition = useCoreStore((s) => s.triggerPageTransition);
  const theme = useCoreStore((s) => s.theme);
  const toggleTheme = useCoreStore((s) => s.toggleTheme);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);
  const setWorkspaceMode = useCoreStore((s) => s.setWorkspaceMode);
  const projectBrainOpen = useCoreStore((s) => s.projectBrainOpen);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const coreInspectorOpen = useCoreStore((s) => s.coreInspectorOpen);
  const toggleCoreInspector = useCoreStore((s) => s.toggleCoreInspector);
  const toggleCommandPalette = useCoreStore((s) => s.toggleCommandPalette);
  const replayAwakening = useCoreStore((s) => s.replayAwakening);
  const startSleepShutdown = useCoreStore((s) => s.startSleepShutdown);
  const telemetry = useCoreStore((s) => s.telemetry);
  const patchTelemetry = useCoreStore((s) => s.patchTelemetry);
  const latestActivity = useCoreStore((s) => s.latestActivity);
  const setLatestActivity = useCoreStore((s) => s.setLatestActivity);

  const [unreadCount, setUnreadCount] = useState(0);
  const [modeNotice, setModeNotice] = useState("");
  const modeSwitchEpochRef = useRef(0);

  const activeProject = projects.find((p) => p.id === activeProjectId) ?? projects[0] ?? null;
  const openTasksCount = tasks.filter((t) => String(t.status ?? "") !== "completed").length;

  const switchConnectivityMode = async (nextMode: ConnectivityMode) => {
    modeSwitchEpochRef.current += 1;
    setModeNotice("");
    patchTelemetry({ connectivityMode: nextMode });
    const enableOnline = nextMode !== "local";
    try {
      await Promise.allSettled([
        api.setOmnirouteMode?.(nextMode),
        api.configureHybrid?.({ online_enabled: enableOnline }),
      ]);
      setCoreState("SUCCESS", `Switched intelligence routing to ${nextMode.toUpperCase()} mode.`);
      setModeNotice(
        nextMode === "online"
          ? "ONLINE Free-Tier OmniRoute mode active (auto-falls back to Ollama if quota exhausts)."
          : nextMode === "hybrid"
            ? "HYBRID Paid BYOK mode active (configure encrypted API keys in Model Manager)."
            : "100% Local-First Ollama mode active.",
      );
    } catch {
      setModeNotice(
        enableOnline
          ? `Selected ${nextMode.toUpperCase()} — manage OmniRoute & keys in Model Manager.`
          : "Local-First mode selected.",
      );
    }
  };

  const [nowClock, setNowClock] = useState<Date>(() => new Date());

  useEffect(() => {
    const t = window.setInterval(() => setNowClock(new Date()), 10_000);
    return () => window.clearInterval(t);
  }, []);

  const topbarClockTime = useMemo(() => {
    const h = nowClock.getHours() % 12 || 12;
    const m = String(nowClock.getMinutes()).padStart(2, "0");
    return `${h}:${m}`;
  }, [nowClock]);
  const topbarClockAmPm = nowClock.getHours() >= 12 ? "PM" : "AM";
  const topbarClockDate = useMemo(
    () =>
      nowClock
        .toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" })
        .replace(",", " ·")
        .toUpperCase(),
    [nowClock],
  );

  // Live OS / Browser internet connectivity + 1-click Air-Gap Web Search toggle
  const [internetOnline, setInternetOnline] = useState<boolean>(() =>
    typeof navigator !== "undefined" ? navigator.onLine !== false : true,
  );
  const [onlineTokenBudget, setOnlineTokenBudget] = useState<{
    tokens_used: number;
    estimated_daily_budget: number;
    tokens_remaining: number;
    remaining_percent: number;
    ponytail_tokens_saved: number;
    reset_in_label: string;
  } | null>(null);
  const [webAccessEnabled, setWebAccessEnabled] = useState<boolean>(true);
  const [webToggleBusy, setWebToggleBusy] = useState<boolean>(false);

  useEffect(() => {
    const onOnline = () => setInternetOnline(true);
    const onOffline = () => setInternetOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    void api.webAccessStatus?.()
      .then((res) => {
        if (res && typeof res.web_access_enabled === "boolean") {
          setWebAccessEnabled(res.web_access_enabled);
        }
      })
      .catch(() => {
        // Keep default silently
      });
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const handleToggleWebAccess = async () => {
    if (!internetOnline || webToggleBusy) return;
    const next = !webAccessEnabled;
    setWebAccessEnabled(next);
    setWebToggleBusy(true);
    try {
      const res = await api.setWebAccess?.(next);
      if (res && typeof res.web_access_enabled === "boolean") {
        setWebAccessEnabled(res.web_access_enabled);
      }
      setCoreState(
        "IDLE",
        next
          ? "Live Web Search enabled (works in Local, Online & Hybrid modes)."
          : "Strict Air-Gapped Local mode enabled — zero outbound web searches.",
      );
    } catch {
      setWebAccessEnabled(!next);
    } finally {
      setWebToggleBusy(false);
    }
  };

  // Trigger signature Gold-Cyan horizon sweep on route change
  useEffect(() => {
    triggerPageTransition();
  }, [location.pathname, triggerPageTransition]);

  // Load live 8-Domain Cognitive Partition telemetry whenever the Core Control Center opens
  useEffect(() => {
    if (!coreInspectorOpen) return;
    let active = true;
    void api.brainPartitions?.()
      .then((res) => {
        if (!active) return;
        const rows = Array.isArray((res as Record<string, unknown>)?.partitions)
          ? ((res as Record<string, unknown>).partitions as Array<{
            id: string;
            label: string;
            route_count: number;
            cache?: { fresh?: boolean };
          }>)
          : [];
        setBrainPartitions(rows);
      })
      .catch(() => {
        // Keep last known snapshot silently if offline
      });
    return () => {
      active = false;
    };
  }, [coreInspectorOpen]);

  // Sync live AppStore status into the Living Core
  useEffect(() => {
    if (error) {
      setCoreState("ERROR", error);
    } else if (busy) {
      setCoreState("AI_THINKING", "Local intelligence is synthesizing...");
    } else if (approvals.length > 0 && coreState === "IDLE") {
      setCoreState("AWAITING_APPROVAL", `${approvals.length} pending approval gate(s) awaiting review.`);
    } else if (!busy && !error && (coreState === "AI_THINKING" || coreState === "ERROR")) {
      setCoreState("IDLE");
    } else if (
      approvals.length === 0
      && coreState === "AWAITING_APPROVAL"
      && !location.pathname.startsWith("/google")
    ) {
      setCoreState("IDLE");
    }
  }, [busy, error, approvals.length, location.pathname, coreState, setCoreState]);

  // Global shortcuts: Ctrl+1/2/3 workspace modes, Esc dismisses popovers/drawers, '/' focuses composer
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (useCoreStore.getState().coreInspectorOpen) {
          useCoreStore.getState().toggleCoreInspector(false);
        } else if (useCoreStore.getState().projectBrainOpen) {
          useCoreStore.getState().toggleProjectBrain(false);
        }
        return;
      }
      if (
        !e.ctrlKey
        && !e.metaKey
        && !e.altKey
        && e.key.length === 1
        && (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)
      ) {
        useCoreStore.getState().triggerKeystrokePulse();
      }
      if (
        e.key === "/"
        && !e.ctrlKey
        && !e.metaKey
        && !e.altKey
        && !(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || (e.target as HTMLElement | null)?.isContentEditable)
      ) {
        const composer = document.querySelector<HTMLInputElement | HTMLTextAreaElement>(
          'input[aria-label="Universal command to OMNIS"], textarea[aria-label="Message to OMNIS"]',
        );
        if (composer) {
          e.preventDefault();
          composer.focus();
        }
        return;
      }
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
      if (e.key === "1") { e.preventDefault(); setWorkspaceMode("focus"); }
      if (e.key === "2") { e.preventDefault(); setWorkspaceMode("builder"); }
      if (e.key === "3") { e.preventDefault(); setWorkspaceMode("research"); }
    };
    window.addEventListener("keydown", onKeyDown);
    const unsubscribeSleep = window.omnisDesktop?.onBeginSleep?.(() => {
      startSleepShutdown(() => {
        void window.omnisDesktop?.windowControl?.("close");
      });
    });
    const unsubscribeNav = window.omnisDesktop?.onNavigate?.((route) => {
      if (route) navigate(route);
    });
    const unsubscribeCommandBar = window.omnisDesktop?.onOpenCommandBar?.(() => {
      toggleCommandPalette(true);
    });
    const onLiveToast = (ev: Event) => {
      const detail = (ev as CustomEvent<{ title?: string; body?: string; route?: string }>).detail;
      if (!detail?.title) return;
      setLiveAlertToast({
        title: detail.title,
        body: detail.body ?? "",
        route: detail.route ?? "/activity",
      });
    };
    window.addEventListener("omnis:live-alert-toast", onLiveToast);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("omnis:live-alert-toast", onLiveToast);
      unsubscribeSleep?.();
      unsubscribeNav?.();
      unsubscribeCommandBar?.();
    };
  }, [navigate, setWorkspaceMode, startSleepShutdown]);

  useEffect(() => {
    if (!liveAlertToast) return;
    const t = window.setTimeout(() => setLiveAlertToast(null), 6500);
    return () => window.clearTimeout(t);
  }, [liveAlertToast]);

  // Hydrate real live telemetry from backend (zero hardcoded fake numbers; true /health ping latency!)
  useEffect(() => {
    let active = true;
    const syncTelemetry = async () => {
      const startEpoch = modeSwitchEpochRef.current;
      try {
        // Measure uncontested local /health round-trip before heavier Ollama/system endpoints
        const pingStart = performance.now();
        const healthOk = await health().catch(() => false);
        const measuredLatency = healthOk ? Math.max(1, Math.round(performance.now() - pingStart)) : null;

        const [profileRes, hybridRes, omnirouteRes, notifRes, onboardRes, wfRes] = await Promise.allSettled([
          api.systemProfile?.(),
          api.hybridStatus?.(),
          api.omnirouteStatus?.(),
          api.notificationHub?.(),
          api.onboardingStatus?.(),
          api.autonomousWorkflows?.(8),
        ]);
        if (!active) return;

        const patch: Partial<typeof telemetry> = {};
        if (measuredLatency !== null) {
          patch.latencyMs = measuredLatency;
        }
        if (profileRes.status === "fulfilled" && profileRes.value && typeof profileRes.value === "object") {
          const prof = profileRes.value as Record<string, unknown>;
          const ollama = (prof.ollama ?? {}) as Record<string, unknown>;
          const hw = (prof.hardware ?? {}) as Record<string, unknown>;
          const installed = Array.isArray(ollama.installed_models)
            ? ollama.installed_models.map(String)
            : [];
          const activeModels = Object.values((prof.active_models ?? {}) as Record<string, Record<string, unknown>>);
          const primaryModel =
            String(activeModels[0]?.model ?? activeModels[0]?.name ?? installed[0] ?? "");
          patch.ollamaReachable = ollama.reachable === true;
          patch.installedModels = installed;
          patch.activeModel = primaryModel;
          if (typeof hw.ram_gb === "number") patch.ramGb = hw.ram_gb;
          if (typeof hw.vram_gb === "number") patch.vramGb = hw.vram_gb;
          if (typeof hw.cpu_count === "number") patch.cpuCount = hw.cpu_count;
        }
        const modeUnchanged = startEpoch === modeSwitchEpochRef.current;
        if (hybridRes.status === "fulfilled" && hybridRes.value && typeof hybridRes.value === "object") {
          const hyb = hybridRes.value as Record<string, unknown>;
          const onlineEnabled = Boolean(hyb.online_enabled);
          const hasKey = Boolean(hyb.has_api_key);
          if (modeUnchanged) {
            patch.connectivityMode = onlineEnabled ? (patch.ollamaReachable ? "hybrid" : "online") : "local";
          }
          patch.onlineProviderName = onlineEnabled
            ? hasKey
              ? String(hyb.model ?? "Online API")
              : "Setup API Key in Models"
            : "";
        }
        if (omnirouteRes.status === "fulfilled" && omnirouteRes.value && typeof omnirouteRes.value === "object") {
          const om = omnirouteRes.value as Record<string, unknown>;
          const omMode = String(om.mode ?? "local") as ConnectivityMode;
          const omReachable = Boolean(om.omniroute_reachable);
          const omPhase = String(om.connection_phase ?? (omReachable ? "connected" : "disconnected")) as OmniRouteConnectionPhase;
          const omModels = Array.isArray(om.discovered_models) ? om.discovered_models.map(String) : [];
          const omActiveModel = String(om.active_gateway_model ?? omModels[0] ?? "");
          patch.omnirouteReachable = omReachable;
          patch.omniroutePhase = omPhase;
          patch.omnirouteModelsCount = omModels.length;
          patch.omnirouteActiveModel = omActiveModel;
          const tb = om.token_budget as Record<string, unknown> | undefined;
          if (tb && typeof tb === "object") {
            setOnlineTokenBudget({
              tokens_used: Number(tb.tokens_used ?? 0),
              estimated_daily_budget: Number(tb.estimated_daily_budget ?? 0),
              tokens_remaining: Number(tb.tokens_remaining ?? 0),
              remaining_percent: Number(tb.remaining_percent ?? 100),
              ponytail_tokens_saved: Number(tb.ponytail_tokens_saved ?? 0),
              reset_in_label: String(tb.reset_in_label ?? "Resets daily"),
            });
          }
          if (modeUnchanged && (omMode === "local" || omMode === "online" || omMode === "hybrid")) {
            patch.connectivityMode = omMode;
          }
          if (omMode === "online") {
            patch.onlineProviderName =
              omPhase === "connected"
                ? `OmniRoute · ${omActiveModel || `${omModels.length} model(s)`}`
                : omPhase === "starting"
                  ? "OmniRoute Booting…"
                  : omPhase === "auth_required"
                    ? "OmniRoute · Link Key"
                    : omPhase === "awaiting_provider"
                      ? "OmniRoute · Connect Provider"
                      : "OmniRoute · Local Fallback";
          } else if (omMode === "local" && modeUnchanged) {
            patch.onlineProviderName = "";
          }
        }
        if (onboardRes.status === "fulfilled" && onboardRes.value?.owner_profile?.display_name) {
          patch.ownerName = onboardRes.value.owner_profile.display_name;
        }
        if (wfRes.status === "fulfilled" && Array.isArray(wfRes.value)) {
          const activeStates = new Set(["RUNNING", "PLANNING", "GENERATING", "VERIFYING", "REPAIRING", "IN_PROGRESS"]);
          patch.runningWorkflows = wfRes.value.filter((w) =>
            activeStates.has(String((w as Record<string, unknown>).state ?? "").toUpperCase()),
          ).length;
        }
        patchTelemetry(patch);

        if (notifRes.status === "fulfilled" && notifRes.value && typeof notifRes.value === "object") {
          const hub = notifRes.value as Record<string, unknown>;
          setUnreadCount(Number(hub.unread_count ?? 0));
          const list = Array.isArray(hub.notifications) ? (hub.notifications as Record<string, unknown>[]) : [];
          if (list[0]) {
            setLatestActivity({
              title: String(list[0].title ?? "System activity"),
              timestamp: String(list[0].created_at ?? ""),
              category: String(list[0].category ?? "system"),
            });
          }
        }
      } catch {
        // Keep last valid state cleanly
      }
    };
    void syncTelemetry();
    const timer = window.setInterval(() => void syncTelemetry(), 12000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [patchTelemetry, setLatestActivity]);

  const meta = CORE_STATE_META[coreState];
  const badgeCount = unreadCount + approvals.length;
  const isMacDesktop = typeof window !== "undefined" && window.omnisDesktop?.platform === "darwin";
  const hasDesktopWindowControls =
    typeof window !== "undefined" && typeof window.omnisDesktop?.windowControl === "function" && !isMacDesktop;
  const shortModel = telemetry.activeModel ? telemetry.activeModel.split(":")[0] : "";

  return (
    <LayoutGroup>
      <div className="omnis-os-root" data-workspace-mode={workspaceMode} data-platform={isMacDesktop ? "darwin" : "default"}>
        <div className="omnis-ambient-aura" aria-hidden="true" />
        <div className="omnis-refraction-orb" aria-hidden="true" />
        <div className="omnis-ambient-backdrop" aria-hidden="true" />
        <AmbientIntelligenceField dimmed={!isHome} />
        <div className="omnis-grain-overlay" aria-hidden="true" />

        {/* Signature Gold-Cyan Horizon Light Sweep on Page Transitions */}
        <AnimatePresence mode="wait">
          <motion.div
            key={transitionNonce}
            className="omnis-transition-sweep"
            initial={{ scaleX: 0, opacity: 0.9 }}
            animate={{ scaleX: 1, opacity: 0 }}
            transition={{ duration: 0.52, ease: spatialEase }}
          />
        </AnimatePresence>

        {/* Quiet Draggable Frameless Hairline Top Bar */}
        <header className="omnis-topbar" aria-label="OMNIS System Status">
          <div className="omnis-topbar-left">
            <span className="omnis-brand-tag">OMNIS</span>
            <span className="omnis-topbar-sep">·</span>
            <button
              type="button"
              className="omnis-topbar-action-btn"
              onClick={() => toggleCommandPalette(true)}
            >
              <kbd>{isMacDesktop ? "⌘ K" : "Ctrl K"}</kbd> Command
            </button>
            <AnimatePresence>
              {!isHome && (
                <motion.div
                  key="topbar-ambient-clock"
                  layoutId="omnis-ambient-clock"
                  layout="position"
                  className="omnis-topbar-clock"
                  data-testid="topbar-ambient-clock"
                  aria-label="Current local time"
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 6 }}
                  transition={{ duration: 0.44, ease: spatialEase }}
                >
                  <span className="omnis-topbar-sep">·</span>
                  <span className="omnis-topbar-clock-time">{topbarClockTime}</span>
                  <span className="omnis-topbar-clock-ampm">{topbarClockAmPm}</span>
                  <span className="omnis-topbar-clock-date">{topbarClockDate}</span>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          <div className="omnis-topbar-center">
            <CorePresenceHud />
          </div>

          <div className="omnis-topbar-right">
            {/* Live Internet Connectivity & 1-Click Air-Gap Web Search Toggle */}
            <button
              type="button"
              className="omnis-topbar-status-pill"
              data-testid="topbar-internet-status"
              role="status"
              aria-live="polite"
              disabled={!internetOnline || webToggleBusy}
              onClick={() => void handleToggleWebAccess()}
              title={
                !internetOnline
                  ? "No internet connection · Running 100% locally via Ollama"
                  : webAccessEnabled
                    ? "Internet connected · Live Web Search ON (works even in Local mode). Click to lock Air-Gapped Local."
                    : "Internet connected · Strict Air-Gapped Local (Web Search OFF). Click to re-enable Live Web Search."
              }
              style={{
                cursor: internetOnline ? "pointer" : "default",
                gap: 6,
                padding: "3px 10px",
                borderColor: !internetOnline
                  ? "rgba(239, 68, 68, 0.36)"
                  : webAccessEnabled
                    ? "rgba(52, 211, 153, 0.3)"
                    : "rgba(216, 184, 99, 0.36)",
                background: !internetOnline
                  ? "rgba(239, 68, 68, 0.08)"
                  : webAccessEnabled
                    ? "rgba(52, 211, 153, 0.06)"
                    : "rgba(216, 184, 99, 0.08)",
              }}
            >
              <span
                className={`live-dot ${
                  !internetOnline ? "crimson" : webAccessEnabled ? "emerald" : "amber"
                }`}
              />
              <span
                className="mono"
                style={{
                  fontSize: 10.5,
                  letterSpacing: "0.02em",
                  color: !internetOnline
                    ? "#fca5a5"
                    : webAccessEnabled
                      ? "var(--emerald)"
                      : "var(--gold-bright)",
                }}
              >
                {!internetOnline
                  ? "No Internet"
                  : webAccessEnabled
                    ? "Internet · Web ON"
                    : "Air-Gapped"}
              </span>
            </button>

            <div className="omnis-mode-group" role="group" aria-label="Workspace mode">
              {(["focus", "builder", "research"] as WorkspaceMode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  className={`omnis-mode-btn ${workspaceMode === m ? "active" : ""}`}
                  aria-pressed={workspaceMode === m}
                  onClick={() => setWorkspaceMode(m)}
                >
                  {m.charAt(0).toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>

            {/* Active-Only Obsidian/Gold Core Panic & Stabilization Trigger */}
            <StabilizePanicButton />

            {/* Single Calm Unified Engine Status Pill (opens Core Inspector) */}
            <button
              type="button"
              className="omnis-topbar-status-pill"
              onClick={() => toggleCoreInspector()}
              title="Inspect local AI engine, memory & health"
            >
              <span
                className={`live-dot ${
                  telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
                    ? "cyan"
                    : telemetry.ollamaReachable
                      ? "emerald"
                      : connected
                        ? "amber"
                        : "crimson"
                }`}
              />
              <span className="mono">
                {telemetry.connectivityMode === "online" && telemetry.omniroutePhase === "connected"
                  ? `Online · ${telemetry.omnirouteActiveModel.split("/").pop()?.slice(0, 14) || "OmniRoute"}`
                  : telemetry.ollamaReachable
                    ? shortModel || "Ollama"
                    : connected
                      ? "Local"
                      : "Offline"}
              </span>
              {telemetry.connectivityMode === "online" && onlineTokenBudget && onlineTokenBudget.estimated_daily_budget > 0 && (
                <span
                  className="omnis-topbar-ping mono"
                  style={{ color: onlineTokenBudget.remaining_percent <= 15 ? "#f59e0b" : "var(--cyan)" }}
                  title={`Online Mode Token Allowance: ${onlineTokenBudget.tokens_remaining.toLocaleString()} / ${onlineTokenBudget.estimated_daily_budget.toLocaleString()} left (${onlineTokenBudget.reset_in_label})`}
                >
                  {onlineTokenBudget.remaining_percent}% left
                </span>
              )}
              {telemetry.latencyMs !== null && (
                <span className="omnis-topbar-ping mono">{telemetry.latencyMs}ms</span>
              )}
            </button>

            <button
              type="button"
              className={`omnis-topbar-action-btn ${projectBrainOpen ? "active" : ""}`}
              aria-pressed={projectBrainOpen}
              onClick={() => toggleProjectBrain()}
            >
              ◈ Project Brain
            </button>

            <button
              type="button"
              className="omnis-topbar-action-btn"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "obsidian" ? "Alabaster Light" : "Obsidian Dark"} mode`}
              title={`Switch to ${theme === "obsidian" ? "Alabaster Light" : "Obsidian Dark"} mode`}
            >
              {theme === "obsidian" ? "☀" : "☾"}
            </button>

            {hasDesktopWindowControls && (
              <div className="omnis-window-controls" role="group" aria-label="Window controls">
                <button
                  type="button"
                  className="omnis-win-btn"
                  aria-label="Minimize window"
                  onClick={() => void window.omnisDesktop?.windowControl?.("minimize")}
                >
                  ─
                </button>
                <button
                  type="button"
                  className="omnis-win-btn"
                  aria-label="Maximize window"
                  onClick={() => void window.omnisDesktop?.windowControl?.("maximize")}
                >
                  □
                </button>
                <button
                  type="button"
                  className="omnis-win-btn close"
                  aria-label="Close window"
                  onClick={() => startSleepShutdown(() => void window.omnisDesktop?.windowControl?.("close"))}
                >
                  ×
                </button>
              </div>
            )}
          </div>
        </header>

        {/* Stage: Detached Left Floating Obsidian Glass Dock + Active Viewport + Project Brain */}
        <div className="omnis-stage">
          <div className="omnis-dock-wrap">
            <aside className="omnis-dock" aria-label="Primary navigation">
              <div className={`omnis-dock-core-slot ${!isHome ? "is-observing" : ""}`}>
                <OmnisCore
                  size="dock"
                  onClick={() => toggleCoreInspector()}
                  ariaLabel={`OMNIS Living Core (${meta.label}) — open Intelligence Status`}
                />
              </div>

              <nav className="omnis-dock-nav">
                <motion.span
                  key={`spine-${transitionNonce}`}
                  className="omnis-dock-spine-pulse"
                  aria-hidden="true"
                  initial={{ scaleY: 0.15, opacity: 0.85 }}
                  animate={{ scaleY: 1, opacity: 0 }}
                  transition={{ duration: 0.55, ease: spatialEase }}
                />
                {DOCK_ITEMS.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={"end" in item ? item.end : false}
                    className={({ isActive }) => `omnis-dock-item ${isActive ? "active" : ""}`}
                    title={item.title}
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <>
                            <motion.span
                              layoutId="omnis-dock-active-pill"
                              className="omnis-dock-active-pill"
                              aria-hidden="true"
                              transition={{ type: "spring", stiffness: 390, damping: 32 }}
                            />
                            <motion.span
                              layoutId="omnis-dock-gold-beam"
                              className="omnis-dock-gold-beam"
                              aria-hidden="true"
                              transition={{ type: "spring", stiffness: 360, damping: 28 }}
                            />
                          </>
                        )}
                        <span className="omnis-dock-item-content">
                          <DockIcon kind={item.icon} />
                          <span>{item.label}</span>
                        </span>
                        {item.to === "/activity" && badgeCount > 0 && (
                          <b className="omnis-dock-badge">{badgeCount > 9 ? "9+" : badgeCount}</b>
                        )}
                      </>
                    )}
                  </NavLink>
                ))}
              </nav>
            </aside>
          </div>

          <main className="omnis-content-viewport" id="main-content" tabIndex={-1}>
            {error && (
              <div
                className="glass-panel"
                role="alert"
                style={{
                  margin: "12px 24px 0 8px",
                  padding: "10px 16px",
                  borderColor: "rgba(239,68,68,0.45)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <span style={{ fontSize: 12.5, color: "var(--crimson)" }}>{error}</span>
                <button
                  type="button"
                  className="btn-glass"
                  style={{ padding: "4px 10px" }}
                  onClick={() => useAppStore.getState().clearError()}
                >
                  Dismiss ×
                </button>
              </div>
            )}
            {children}
          </main>

          <ProjectBrainDrawer />
        </div>

        {/* Interactive Intelligence Control Center Popover (gateway into V2 capabilities) */}
        <AnimatePresence>
          {coreInspectorOpen && (
            <motion.div
              className="glass-panel glass-panel-gold omnis-core-inspector"
              role="dialog"
              aria-label="OMNIS Intelligence Status"
              data-testid="omnis-intelligence-control-center"
              initial={{ opacity: 0, x: -12, scale: 0.96 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: -8, scale: 0.97 }}
              transition={{ duration: 0.22, ease: spatialEase }}
            >
              <h4>
                <span>Intelligence Control Center</span>
                <button
                  type="button"
                  className="btn-glass"
                  style={{ padding: "2px 8px" }}
                  onClick={() => toggleCoreInspector(false)}
                  aria-label="Close Intelligence Status"
                >
                  ×
                </button>
              </h4>
              <p className="muted" style={{ margin: "0 0 10px", lineHeight: 1.45, fontSize: 12 }}>
                <strong style={{ color: "var(--cyan)" }}>{meta.label}</strong> · {coreDetail}
              </p>

              {/* Live Local / Hybrid / Online Execution Mode Switcher */}
              <div className="omnis-icc-mode-wrap">
                <span className="eyebrow" style={{ marginBottom: 6, display: "block" }}>EXECUTION MODE</span>
                <div className="omnis-mode-group" style={{ width: "100%", display: "grid", gridTemplateColumns: "repeat(3, 1fr)" }} role="group" aria-label="Execution mode">
                  {(["local", "hybrid", "online"] as ConnectivityMode[]).map((m) => (
                    <button
                      key={m}
                      type="button"
                      className={`omnis-mode-btn ${telemetry.connectivityMode === m ? "active" : ""}`}
                      aria-pressed={telemetry.connectivityMode === m}
                      onClick={() => void switchConnectivityMode(m)}
                    >
                      {m.charAt(0).toUpperCase() + m.slice(1)}
                    </button>
                  ))}
                </div>
                {modeNotice && (
                  <p className="muted" style={{ margin: "6px 0 0", fontSize: 11, color: "var(--gold-bright)" }}>
                    {modeNotice}
                  </p>
                )}
                {telemetry.connectivityMode === "online" && telemetry.omniroutePhase !== "connected" && (
                  <Link
                    to="/models"
                    onClick={() => toggleCoreInspector(false)}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                      marginTop: 7,
                      fontSize: 11,
                      color: "var(--cyan)",
                      textDecoration: "none",
                      fontWeight: 600,
                    }}
                  >
                    ✦ Open Guided OmniRoute Setup →
                  </Link>
                )}
                {telemetry.connectivityMode === "online" && onlineTokenBudget && (
                  <div
                    style={{
                      marginTop: 8,
                      padding: "7px 9px",
                      borderRadius: 8,
                      border: "1px solid rgba(56, 232, 255, 0.2)",
                      background: "rgba(7, 11, 18, 0.55)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, marginBottom: 4 }}>
                      <span style={{ color: "rgba(225,235,248,0.8)" }}>Online Tokens Left</span>
                      <strong className="mono" style={{ color: onlineTokenBudget.remaining_percent <= 15 ? "#f59e0b" : "var(--cyan)" }}>
                        {onlineTokenBudget.estimated_daily_budget > 0
                          ? `${Math.round(onlineTokenBudget.tokens_remaining / 1000)}K / ${Math.round(onlineTokenBudget.estimated_daily_budget / 1000)}K (${onlineTokenBudget.remaining_percent}%)`
                          : "No provider yet"}
                      </strong>
                    </div>
                    <div style={{ height: 4, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                      <div
                        style={{
                          width: `${Math.max(0, Math.min(100, onlineTokenBudget.remaining_percent))}%`,
                          height: "100%",
                          background: "linear-gradient(90deg, #38e8ff, #d8b863)",
                        }}
                      />
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 9.5, color: "rgba(205,218,236,0.62)", marginTop: 3 }}>
                      <span>Used: {onlineTokenBudget.tokens_used.toLocaleString()}</span>
                      <span>{onlineTokenBudget.reset_in_label}</span>
                    </div>
                  </div>
                )}
              </div>

              <div className="omnis-inspector-rows">
                <Link to="/brain" className="omnis-icc-row-link" onClick={() => toggleCoreInspector(false)}>
                  <span>Project Intelligence</span>
                  <strong>{activeProject ? activeProject.name : `${projects.length} workspace(s)`} ↗</strong>
                </Link>
                <Link to="/memory" className="omnis-icc-row-link" onClick={() => toggleCoreInspector(false)}>
                  <span>Second Brain Memory</span>
                  <strong>{memories.length} nodes ↗</strong>
                </Link>
                <Link to="/workflows" className="omnis-icc-row-link" onClick={() => toggleCoreInspector(false)}>
                  <span>Workflow Studio</span>
                  <strong>{telemetry.runningWorkflows > 0 ? `${telemetry.runningWorkflows} running` : "Ready"} ↗</strong>
                </Link>
                <Link to="/models" className="omnis-icc-row-link" onClick={() => toggleCoreInspector(false)}>
                  <span>Active Model</span>
                  <strong className="mono">{telemetry.activeModel || (telemetry.ollamaReachable ? "Ready" : "Offline")} ↗</strong>
                </Link>
                <Link to="/activity" className="omnis-icc-row-link" onClick={() => toggleCoreInspector(false)}>
                  <span>Tasks &amp; Approval Gates</span>
                  <strong>{openTasksCount} tasks · {approvals.length} gates ↗</strong>
                </Link>
                <div>
                  <span>Runtime Health</span>
                  <strong style={{ color: connected ? "var(--emerald)" : "var(--crimson)" }}>
                    {connected ? `Verified${telemetry.latencyMs !== null ? ` · ${telemetry.latencyMs}ms` : ""}` : "Offline"}
                  </strong>
                </div>
              </div>

              {brainPartitions.length > 0 && (
                <div
                  style={{
                    marginBottom: 10,
                    padding: "9px 10px",
                    borderRadius: 10,
                    border: "1px solid rgba(216, 184, 99, 0.16)",
                    background: "rgba(8, 11, 17, 0.45)",
                  }}
                  data-testid="core-brain-partitions"
                >
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: 6,
                    }}
                  >
                    <span className="eyebrow" style={{ margin: 0, fontSize: 9.5 }}>
                      COGNITIVE PARTITIONS ({brainPartitions.length})
                    </span>
                    <span className="muted mono" style={{ fontSize: 9.5 }}>
                      BrainIntentRouter
                    </span>
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                    {brainPartitions.map((p) => (
                      <div
                        key={p.id}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 6,
                          padding: "3px 6px",
                          borderRadius: 7,
                          background: "rgba(255, 255, 255, 0.025)",
                          fontSize: 10.5,
                        }}
                      >
                        <span
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 5,
                            minWidth: 0,
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                            color: "var(--text-secondary)",
                          }}
                        >
                          <span className={`live-dot ${p.route_count > 0 ? "emerald" : p.cache?.fresh ? "gold" : "cyan"}`} />
                          {p.label}
                        </span>
                        <span className="mono muted" style={{ fontSize: 9.5, flexShrink: 0 }}>
                          {p.route_count}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className="btn-glass"
                  style={{ flex: 1, padding: "6px 8px", fontSize: 11 }}
                  onClick={() => {
                    toggleCoreInspector(false);
                    replayAwakening();
                  }}
                >
                  ✦ Awakening
                </button>
                <button
                  type="button"
                  className="btn-glass"
                  style={{ flex: 1, padding: "6px 8px", fontSize: 11 }}
                  onClick={() => {
                    toggleCoreInspector(false);
                    startSleepShutdown(() => {
                      if (window.omnisDesktop?.windowControl) {
                        void window.omnisDesktop.windowControl("close");
                      }
                    });
                  }}
                >
                  ☾ Sleep
                </button>
                <Link
                  to="/settings"
                  className="btn-gold"
                  style={{ flex: 1, padding: "6px 8px", fontSize: 11 }}
                  onClick={() => toggleCoreInspector(false)}
                >
                  Settings
                </Link>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Bottom-Left Subtle Live Activity Pill (Matching Reference) */}
        {isHome && (
          <Link to="/activity" className="omnis-activity-toast">
            <span className={`live-dot ${connected ? "emerald" : "crimson"}`} />
            <span>
              <strong>Activity System</strong> ·{" "}
              {latestActivity ? latestActivity.title : connected ? "Local runtime verified & ready" : "Waiting for local runtime"}
            </span>
          </Link>
        )}

        <CommandPalette />
        <InteractiveTutorial />
        <StabilizationRecoveryModal />

        <AnimatePresence>
          {liveAlertToast && (
            <motion.div
              key="omnis-live-alert-toast"
              data-testid="omnis-live-alert-toast"
              role="status"
              initial={{ opacity: 0, y: -12, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -10, scale: 0.96 }}
              transition={{ duration: 0.24, ease: spatialEase }}
              className="glass-panel glass-panel-gold"
              style={{
                position: "fixed",
                top: 62,
                right: 22,
                zIndex: 88,
                width: "min(360px, 90vw)",
                padding: "12px 14px",
                display: "grid",
                gap: 6,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 600 }}>
                  <span className="live-dot gold" />
                  {liveAlertToast.title}
                </span>
                <button
                  type="button"
                  className="omnis-btn-subtle"
                  style={{ padding: "2px 6px" }}
                  aria-label="Dismiss alert"
                  onClick={() => setLiveAlertToast(null)}
                >
                  ×
                </button>
              </div>
              {liveAlertToast.body && (
                <p className="muted" style={{ margin: 0, fontSize: 11.8, lineHeight: 1.45 }}>
                  {liveAlertToast.body}
                </p>
              )}
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="btn-gold"
                  style={{ padding: "4px 10px", fontSize: 11 }}
                  onClick={() => {
                    const target = liveAlertToast.route;
                    setLiveAlertToast(null);
                    navigate(target);
                  }}
                >
                  Open →
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </LayoutGroup>
  );
}
