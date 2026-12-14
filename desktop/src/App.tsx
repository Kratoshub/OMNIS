import { Component, type ErrorInfo, type ReactNode, useEffect, useState } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { api, apiBaseUrl, type OnboardingStatusResponse } from "./api/client";
import { motionTransition, spatialPageVariants } from "./motion";
import { useAppStore } from "./state/app-store";
import { StartupExperience } from "./components/StartupExperience";
import { FirstRunOnboarding } from "./components/FirstRunOnboarding";
import { WorkspaceShell } from "./components/WorkspaceShell";
import { HomePage } from "./pages/HomePage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { WorkflowStudioPage } from "./pages/WorkflowStudioPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { MemoryPage } from "./pages/MemoryPage";
import { ModelManagerPage } from "./pages/ModelManagerPage";
import { GoogleWorkspacePage } from "./pages/GoogleWorkspacePage";
import { WorldAwarenessPage } from "./pages/WorldAwarenessPage";
import { ActivityPage } from "./pages/ActivityPage";
import { SettingsPage } from "./pages/SettingsPage";

export default function App() {
  const refresh = useAppStore((s) => s.refresh);
  const location = useLocation();
  const [onboardingStatus, setOnboardingStatus] = useState<OnboardingStatusResponse | null>(null);
  const [showOnboarding, setShowOnboarding] = useState(false);

  // First-run onboarding check (preserved cleanly from v1.3)
  useEffect(() => {
    let active = true;
    const isDismissed = () => {
      try {
        if (localStorage.getItem("omnis.onboarding_dismissed") === "1") return true;
        if (import.meta.env.MODE === "test") return true;
        if (navigator.webdriver && localStorage.getItem("omnis.enable_onboarding_e2e") !== "1") return true;
        return false;
      } catch {
        return false;
      }
    };
    const check = async (forceOpen = false) => {
      if (!forceOpen && isDismissed()) return;
      try {
        const status = await api.onboardingStatus?.();
        if (!active || !status) return;
        setOnboardingStatus(status);
        if (forceOpen || status.is_first_run || status.has_pending_downloads) {
          setShowOnboarding(true);
        }
      } catch {
        // Keep app immediately usable if backend is warming up
      }
    };
    void check(false);
    const onOpen = () => void check(true);
    window.addEventListener("omnis:open-onboarding", onOpen);
    return () => {
      active = false;
      window.removeEventListener("omnis:open-onboarding", onOpen);
    };
  }, []);

  // Real-time backend refresh + SSE event streaming
  useEffect(() => {
    void refresh();
    const approvalsTimer = window.setInterval(() => {
      void useAppStore.getState().refreshApprovals();
    }, 3500);

    if (typeof EventSource === "undefined") {
      const poll = window.setInterval(() => void refresh(), 3000);
      return () => {
        window.clearInterval(poll);
        window.clearInterval(approvalsTimer);
      };
    }

    const eventSource = new EventSource(`${apiBaseUrl}/events/stream`);
    let pending: Record<string, unknown>[] = [];
    let flushTimer: number | undefined;
    const flush = () => {
      flushTimer = undefined;
      if (pending.length === 0) return;
      const batch = pending;
      pending = [];
      useAppStore.getState().applyEvents(batch);
    };

    eventSource.onmessage = (ev) => {
      try {
        const parsed: unknown = JSON.parse(ev.data);
        if (parsed && typeof parsed === "object") {
          const rec = parsed as Record<string, unknown>;
          const evType = String(rec.event_type ?? "").toLowerCase();
          const payload = (rec.payload ?? {}) as Record<string, unknown>;
          if (
            evType === "system.notification.os_alert"
            || evType === "google.meeting_soon"
            || evType === "workflow.awaiting_approval"
            || (evType === "approval.changed" && Boolean(payload.added))
          ) {
            const title = String(
              payload.title
              ?? (evType === "workflow.awaiting_approval"
                ? `Workflow Approval Needed: ${String(payload.project_name ?? "Workflow Studio")}`
                : evType === "approval.changed"
                  ? "Approval Queued in OMNIS"
                  : "OMNIS Alert"),
            );
            const body = String(
              payload.body
              ?? payload.blocker_reason
              ?? (evType === "workflow.awaiting_approval"
                ? "Workflow paused at an approval gate. Click to review or resume."
                : evType === "approval.changed"
                  ? "Review and approve in Activity → Approvals."
                  : ""),
            );
            const route = String(
              payload.route
              ?? (evType === "workflow.awaiting_approval"
                ? "/workflows"
                : evType === "approval.changed"
                  ? "/activity"
                  : evType === "google.meeting_soon"
                    ? "/google"
                    : "/activity"),
            );
            window.dispatchEvent(new CustomEvent("omnis:live-alert-toast", { detail: { title, body, route } }));
            // Fallback native browser Notification when running outside Electron
            if (
              typeof window !== "undefined"
              && !window.omnisDesktop
              && "Notification" in window
              && window.Notification.permission === "granted"
            ) {
              try {
                new window.Notification(title, { body });
              } catch {
                // ignore blocked browser notification
              }
            }
          }
          if (
            evType === "google.calendar.updated"
            || evType === "google.meeting_soon"
            || evType === "approval.changed"
            || evType === "approval.approved"
          ) {
            window.dispatchEvent(new CustomEvent("omnis:google-calendar-updated"));
          }
          pending.push(rec);
          if (flushTimer === undefined) flushTimer = window.setTimeout(flush, 80);
        }
      } catch {
        void refresh();
      }
    };

    eventSource.onerror = () => {
      void useAppStore.getState().refreshApprovals();
    };

    const reconnectPoll = window.setInterval(() => {
      if (eventSource.readyState !== EventSource.OPEN) void refresh();
    }, 10000);

    return () => {
      if (flushTimer !== undefined) window.clearTimeout(flushTimer);
      eventSource.close();
      window.clearInterval(reconnectPoll);
      window.clearInterval(approvalsTimer);
    };
  }, [refresh]);

  return (
    <MotionConfig transition={motionTransition} reducedMotion="user">
      <RendererErrorBoundary>
        <StartupExperience />
        {showOnboarding && onboardingStatus && (
          <FirstRunOnboarding
            initialStatus={onboardingStatus}
            onClose={() => setShowOnboarding(false)}
          />
        )}
        <WorkspaceShell>
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={location.pathname}
              className="omnis-page-frame"
              variants={spatialPageVariants}
              initial="initial"
              animate="animate"
              exit="exit"
            >
              <Routes location={location}>
                <Route path="/" element={<HomePage />} />
                <Route path="/workspace" element={<WorkspacePage />} />
                <Route path="/chat" element={<WorkspacePage />} />
                <Route path="/workflows" element={<WorkflowStudioPage />} />
                <Route path="/projects" element={<ProjectsPage />} />
                <Route path="/brain" element={<ProjectsPage />} />
                <Route path="/architecture" element={<ProjectsPage />} />
                <Route path="/memory" element={<MemoryPage />} />
                <Route path="/models" element={<ModelManagerPage />} />
                <Route path="/setup" element={<ModelManagerPage />} />
                <Route path="/activity" element={<ActivityPage />} />
                <Route path="/notifications" element={<ActivityPage />} />
                <Route path="/approvals" element={<ActivityPage />} />
                <Route path="/tasks" element={<ActivityPage />} />
                <Route path="/monitor" element={<ActivityPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/google" element={<GoogleWorkspacePage />} />
                <Route path="/google-workspace" element={<GoogleWorkspacePage />} />
                <Route path="/tools" element={<SettingsPage />} />
                <Route path="/world" element={<WorldAwarenessPage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </motion.div>
          </AnimatePresence>
        </WorkspaceShell>
      </RendererErrorBoundary>
    </MotionConfig>
  );
}

class RendererErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("OMNIS v2 renderer error", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="omnis-startup-overlay">
          <div className="glass-panel glass-panel-gold" style={{ padding: 32, maxWidth: 480, textAlign: "center" }}>
            <p className="eyebrow">OMNIS RECOVERY</p>
            <h2 style={{ margin: "0 0 10px" }}>Interface recovered from an error</h2>
            <p className="muted" style={{ margin: "0 0 18px" }}>{this.state.error.message}</p>
            <button type="button" className="btn-gold" onClick={() => window.location.reload()}>
              Reload OMNIS
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
