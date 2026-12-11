import { Component, type ErrorInfo, type ReactNode, useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AnimatePresence, motion, MotionConfig } from "framer-motion";
import { useAppStore } from "./state/app-store";
import { api, apiBaseUrl, type OnboardingStatusResponse } from "./api/client";
import { Shell } from "./components/Shell";
import { FirstRunOnboarding } from "./components/FirstRunOnboarding";
import { CinematicIntro } from "./components/CinematicIntro";
import { ChatPage } from "./pages/ChatPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { MemoryPage } from "./pages/MemoryPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { TasksPage } from "./pages/TasksPage";
import { MonitorPage } from "./pages/MonitorPage";
import { ConsciousnessPage } from "./pages/ConsciousnessPage";
import { IntelligencePage } from "./pages/IntelligencePage";
import { ArchitecturePage } from "./pages/ArchitecturePage";
import { WorldAwarenessPage } from "./pages/WorldAwarenessPage";
import { GrowthPage } from "./pages/GrowthPage";
import { MissionCenterPage } from "./pages/MissionCenterPage";
import { RepairsPage } from "./pages/RepairsPage";
import { ToolsPage } from "./pages/ToolsPage";
import { SetupPage } from "./pages/SetupPage";
import { GoogleSuitePage } from "./pages/GoogleSuitePage";
import { WorkflowCenterPage } from "./pages/WorkflowCenterPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { motionTransition, pageVariants } from "./motion";

export default function App() {
  const refresh = useAppStore((state) => state.refresh);
  const refreshApprovals = useAppStore((state) => state.refreshApprovals);
  const location = useLocation();
  const [expiredApproval, setExpiredApproval] = useState<{ id: string; kind: string }>();
  const [renewingApproval, setRenewingApproval] = useState(false);
  const [renewalError, setRenewalError] = useState("");
  const [onboardingStatus, setOnboardingStatus] = useState<OnboardingStatusResponse | null>(null);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [autoModelBanner, setAutoModelBanner] = useState<{
    active: boolean;
    model: string;
    percent: number;
    detail: string;
  } | null>(null);
  const autoSyncStartedRef = useRef(false);
  const autoSyncAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let active = true;
    const isDismissed = () => {
      try {
        const val = localStorage.getItem("omnis.onboarding_dismissed");
        if (val === "1" || val === "true") return true;
        if (navigator.webdriver && localStorage.getItem("omnis.enable_onboarding_e2e") !== "1") {
          return true;
        }
        return false;
      } catch {
        return false;
      }
    };
    const checkOnboarding = async (forceOpen = false) => {
      if (!forceOpen && isDismissed()) return;
      try {
        const status = await api.onboardingStatus?.();
        if (!active || !status) return;
        setOnboardingStatus(status);
        if (forceOpen || status.is_first_run || status.has_pending_downloads) {
          setShowOnboarding(true);
        }
      } catch {
        // Keep app usable if backend is not yet reachable
      }
    };
    void checkOnboarding(false);
    const onOpenWizard = () => {
      void checkOnboarding(true);
    };
    window.addEventListener("omnis:open-onboarding", onOpenWizard);
    return () => {
      active = false;
      window.removeEventListener("omnis:open-onboarding", onOpenWizard);
    };
  }, []);

  // Background auto-download of remaining recommended models if 0 or partial models are installed
  useEffect(() => {
    if (showOnboarding || autoSyncStartedRef.current) return;
    if (import.meta.env.MODE === "test") return;
    if (typeof navigator !== "undefined" && navigator.webdriver) return;
    let cancelled = false;

    const ensureRecommendedModels = async () => {
      try {
        const profile = (await api.systemProfile?.()) as Record<string, unknown> | undefined;
        if (cancelled || !profile) return;
        const ollama = (profile.ollama ?? {}) as Record<string, unknown>;
        if (!ollama.reachable) return;
        const recommendedTier = String(profile.recommended_tier ?? "standard");
        const tiers = (profile.tiers ?? {}) as Record<string, Record<string, unknown>>;
        const tierInfo = tiers[recommendedTier];
        const missing = Array.isArray(tierInfo?.missing) ? tierInfo.missing.map(String) : [];
        if (missing.length === 0) return;

        autoSyncStartedRef.current = true;
        const controller = new AbortController();
        autoSyncAbortRef.current = controller;
        setAutoModelBanner({
          active: true,
          model: missing[0],
          percent: 0,
          detail: `Auto-downloading ${missing.length} missing recommended model(s)...`,
        });

        await api.streamOnboardingModelInstall(
          recommendedTier,
          undefined,
          (event) => {
            if (cancelled) return;
            const job = event.job as Record<string, unknown> | undefined;
            if (job && typeof job.model_name === "string") {
              setAutoModelBanner({
                active: true,
                model: job.model_name,
                percent: Number(job.percent ?? 0),
                detail: String(job.status_detail ?? `Downloading ${job.model_name}...`),
              });
            }
            if (event.event_type === "complete") {
              setAutoModelBanner(null);
              void refresh();
            }
          },
          controller.signal,
        );
      } catch {
        if (!cancelled) setAutoModelBanner(null);
      } finally {
        autoSyncAbortRef.current = null;
      }
    };

    const timer = window.setTimeout(() => {
      void ensureRecommendedModels();
    }, 2500);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [showOnboarding, refresh]);
  useEffect(() => {
    void refresh();
    const approvalsTimer = window.setInterval(() => {
      void useAppStore.getState().refreshApprovals();
    }, 3000);
    if (typeof EventSource === "undefined") {
      const timer = window.setInterval(() => void refresh(), 2500);
      return () => {
        window.clearInterval(timer);
        window.clearInterval(approvalsTimer);
      };
    }
    const eventSource = new EventSource(`${apiBaseUrl}/events/stream`);
    let pendingEvents: Record<string, unknown>[] = [];
    let flushTimer: number | undefined;
    const flushEvents = () => {
      flushTimer = undefined;
      if (pendingEvents.length === 0) return;
      const batch = pendingEvents;
      pendingEvents = [];
      useAppStore.getState().applyEvents(batch);
    };
    eventSource.onmessage = (event) => {
      try {
        const received: unknown = JSON.parse(event.data);
        if (received && typeof received === "object") {
          pendingEvents.push(received as Record<string, unknown>);
          if (flushTimer === undefined) {
            flushTimer = window.setTimeout(flushEvents, 80);
          }
        }
        if (
          received && typeof received === "object" && "type" in received
          && received.type === "approval.expired" && "data" in received
          && received.data && typeof received.data === "object"
          && "id" in received.data && typeof received.data.id === "string"
          && "kind" in received.data && typeof received.data.kind === "string"
          && "user_id" in received.data
          && received.data.user_id === (localStorage.getItem("omnis.user_id") ?? "desktop-user")
        ) {
          setExpiredApproval({ id: received.data.id, kind: received.data.kind });
          setRenewalError("");
        }
      } catch {
        void refresh();
      }
    };
    eventSource.onerror = () => {
      void useAppStore.getState().refreshApprovals();
    };
    const timer = window.setInterval(() => {
      if (eventSource.readyState !== EventSource.OPEN) void refresh();
    }, 10000);
    return () => {
      if (flushTimer !== undefined) window.clearTimeout(flushTimer);
      eventSource.close();
      window.clearInterval(timer);
      window.clearInterval(approvalsTimer);
    };
  }, [refresh, refreshApprovals]);
  const requestFreshApproval = async () => {
    if (!expiredApproval || expiredApproval.kind !== "plan") return;
    setRenewingApproval(true);
    try {
      await api.submitPlan(expiredApproval.id);
      setExpiredApproval(undefined);
      await useAppStore.getState().refreshApprovals();
    } catch (error) {
      setRenewalError(error instanceof Error ? error.message : "Unable to request a fresh approval.");
    } finally {
      setRenewingApproval(false);
    }
  };
  return <MotionConfig transition={motionTransition} reducedMotion="user"><RendererErrorBoundary><CinematicIntro />{showOnboarding && onboardingStatus && <FirstRunOnboarding initialStatus={onboardingStatus} onClose={() => setShowOnboarding(false)} />}<Shell>{expiredApproval && <div className="notice" role="status">
    Approval for {expiredApproval.kind.replace(/_/g, " ")} {expiredApproval.id} expired. Execution is blocked until a fresh approval is requested.
    {expiredApproval.kind === "plan" && <button type="button" disabled={renewingApproval} onClick={() => void requestFreshApproval()}>
      {renewingApproval ? "Requesting…" : "Request fresh approval"}
    </button>}
    <Link to="/approvals">Review approval center</Link>
    {renewalError && <span role="alert">{renewalError}</span>}
    <button type="button" aria-label="Dismiss expired approval notice" onClick={() => setExpiredApproval(undefined)}>Dismiss</button>
  </div>}{autoModelBanner?.active && (
    <div
      className="notice"
      role="status"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
        margin: "8px 16px 0",
      }}
    >
      <span>
        <strong>Auto-installing local AI model:</strong> <code>{autoModelBanner.model}</code> ·{" "}
        {autoModelBanner.percent}% ({autoModelBanner.detail})
      </span>
      <button
        type="button"
        className="secondary-button"
        onClick={() => {
          void api.cancelOnboardingModelInstall?.();
          autoSyncAbortRef.current?.abort();
          setAutoModelBanner(null);
        }}
      >
        Pause
      </button>
    </div>
  )}<AnimatePresence mode="wait" initial={false}><motion.div key={location.pathname} variants={pageVariants} initial="initial" animate="animate" exit="exit"><Routes location={location}>
    <Route path="/" element={<DashboardPage />} />
    <Route path="/chat" element={<ChatPage />} />
    <Route path="/workflows" element={<WorkflowCenterPage />} />
    <Route path="/notifications" element={<NotificationsPage />} />
    <Route path="/missions" element={<MissionCenterPage />} />
    <Route path="/projects" element={<ProjectsPage />} />
    <Route path="/memory" element={<MemoryPage />} />
    <Route path="/approvals" element={<ApprovalsPage />} />
    <Route path="/tasks" element={<TasksPage />} />
    <Route path="/monitor" element={<MonitorPage />} />
    <Route path="/consciousness" element={<ConsciousnessPage />} />
    <Route path="/intelligence" element={<IntelligencePage />} />
    <Route path="/architecture" element={<ArchitecturePage />} />
    <Route path="/world" element={<WorldAwarenessPage />} />
    <Route path="/google" element={<GoogleSuitePage />} />
    <Route path="/growth" element={<GrowthPage />} />
    <Route path="/repairs" element={<RepairsPage />} />
    <Route path="/tools" element={<ToolsPage />} />
    <Route path="/setup" element={<SetupPage />} />
    <Route path="/settings" element={<SettingsPage />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></motion.div></AnimatePresence></Shell></RendererErrorBoundary></MotionConfig>;
}

class RendererErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("OMNIS renderer error", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return <main className="main-content"><section className="panel">
        <h1>OMNIS interface error</h1>
        <p>{this.state.error.message}</p>
        <button className="primary-button" onClick={() => window.location.reload()}>Reload OMNIS</button>
      </section></main>;
    }
    return this.props.children;
  }
}
