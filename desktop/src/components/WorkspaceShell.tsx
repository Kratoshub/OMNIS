import { type ReactNode, useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { AnimatePresence, LayoutGroup, motion } from "framer-motion";
import { api } from "../api/client";
import { spatialEase } from "../motion";
import { useAppStore } from "../state/app-store";
import { CORE_STATE_META, type WorkspaceMode, useCoreStore } from "../state/core-store";
import { OmnisCore } from "./OmnisCore";
import { ProjectBrainDrawer } from "./ProjectBrainDrawer";
import { CommandPalette } from "./CommandPalette";

export function timeOfDayGreeting(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 5) return "Good night";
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
          <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />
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
  { to: "/", icon: "home", label: "Home", end: true },
  { to: "/workspace", icon: "workspace", label: "Chat" },
  { to: "/workflows", icon: "workflows", label: "Workflows" },
  { to: "/projects", icon: "projects", label: "Projects" },
  { to: "/memory", icon: "memory", label: "Memory" },
  { to: "/models", icon: "models", label: "Models" },
  { to: "/activity", icon: "activity", label: "Activity" },
  { to: "/settings", icon: "settings", label: "Settings" },
] as const;

export function WorkspaceShell({ children }: { children: ReactNode }) {
  const location = useLocation();
  const isHome = location.pathname === "/";

  const connected = useAppStore((s) => s.connected);
  const busy = useAppStore((s) => s.busy);
  const error = useAppStore((s) => s.error);
  const approvals = useAppStore((s) => s.approvals);
  const memories = useAppStore((s) => s.memories);
  const projects = useAppStore((s) => s.projects);

  const coreState = useCoreStore((s) => s.coreState);
  const coreDetail = useCoreStore((s) => s.coreDetail);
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
  const replayIntro = useCoreStore((s) => s.replayIntro);
  const telemetry = useCoreStore((s) => s.telemetry);
  const patchTelemetry = useCoreStore((s) => s.patchTelemetry);
  const latestActivity = useCoreStore((s) => s.latestActivity);
  const setLatestActivity = useCoreStore((s) => s.setLatestActivity);

  const [unreadCount, setUnreadCount] = useState(0);

  // Trigger signature Gold-Cyan horizon sweep on route change
  useEffect(() => {
    triggerPageTransition();
  }, [location.pathname, triggerPageTransition]);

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
    }
  }, [busy, error, approvals.length]);

  // Global Workspace Mode shortcuts (Ctrl+1/2/3)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
      if (e.key === "1") { e.preventDefault(); setWorkspaceMode("focus"); }
      if (e.key === "2") { e.preventDefault(); setWorkspaceMode("builder"); }
      if (e.key === "3") { e.preventDefault(); setWorkspaceMode("research"); }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setWorkspaceMode]);

  // Hydrate real live telemetry from backend (zero hardcoded fake numbers!)
  useEffect(() => {
    let active = true;
    const syncTelemetry = async () => {
      const t0 = performance.now();
      try {
        const [profileRes, hybridRes, notifRes, onboardRes] = await Promise.allSettled([
          api.systemProfile?.(),
          api.hybridStatus?.(),
          api.notificationHub?.(),
          api.onboardingStatus?.(),
        ]);
        if (!active) return;
        const latencyMs = Math.max(1, Math.round(performance.now() - t0));

        const patch: Partial<typeof telemetry> = { latencyMs };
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
        if (hybridRes.status === "fulfilled" && hybridRes.value && typeof hybridRes.value === "object") {
          const hyb = hybridRes.value as Record<string, unknown>;
          const onlineEnabled = Boolean(hyb.online_enabled);
          patch.connectivityMode = onlineEnabled ? (patch.ollamaReachable ? "hybrid" : "online") : "local";
          patch.onlineProviderName = onlineEnabled ? String(hyb.model ?? "Online API") : "";
        }
        if (onboardRes.status === "fulfilled" && onboardRes.value?.owner_profile?.display_name) {
          patch.ownerName = onboardRes.value.owner_profile.display_name;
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

  return (
    <LayoutGroup>
      <div className="omnis-os-root" data-workspace-mode={workspaceMode}>
        <div className="omnis-ambient-aura" aria-hidden="true" />
        <div className="omnis-refraction-orb" aria-hidden="true" />
        <div className="omnis-ambient-backdrop" aria-hidden="true" />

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

        {/* Top Hairline Telemetry Bar */}
        <header className="omnis-topbar" aria-label="OMNIS System Status">
          <div className="omnis-topbar-left">
            <span className="omnis-brand-tag">OMNIS v2.0</span>
            <span className="omnis-topbar-sep">·</span>
            <span>Personal Intelligence Environment</span>
            <span className="omnis-topbar-sep">·</span>
            <button
              type="button"
              className="omnis-topbar-action-btn"
              onClick={() => toggleCommandPalette(true)}
            >
              <kbd>Ctrl K</kbd> Actions
            </button>
          </div>

          <div className="omnis-topbar-right">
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

            <span className="omnis-telemetry-item" title="Local / Online execution mode">
              MODE:
              <strong className="cyan">{telemetry.connectivityMode.toUpperCase()}</strong>
            </span>

            <span className="omnis-telemetry-item">
              OLLAMA:
              <strong className={telemetry.ollamaReachable ? "ok" : "warn"}>
                {telemetry.ollamaReachable ? "ACTIVE" : "OFFLINE"}
              </strong>
            </span>

            {telemetry.latencyMs !== null && (
              <span className="omnis-telemetry-item">
                LATENCY: <strong>{telemetry.latencyMs}ms</strong>
              </span>
            )}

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
            >
              {theme === "obsidian" ? "☀ Alabaster" : "☾ Obsidian"}
            </button>
          </div>
        </header>

        {/* Stage: Detached Left Floating Obsidian Glass Dock + Active Viewport + Project Brain */}
        <div className="omnis-stage">
          <div className="omnis-dock-wrap">
            <aside className="omnis-dock" aria-label="Primary navigation">
              <div className="omnis-dock-core-slot">
                {isHome ? (
                  <button
                    type="button"
                    className="omnis-core-btn dock"
                    onClick={() => toggleCoreInspector()}
                    aria-label="Inspect OMNIS Intelligence Status"
                    title={`OMNIS Core · ${meta.label}`}
                  >
                    <img
                      src="./omnis-icon.png"
                      alt="OMNIS"
                      style={{
                        width: 36,
                        height: 36,
                        borderRadius: "50%",
                        objectFit: "cover",
                        border: "1px solid var(--border-gold)",
                        boxShadow: "0 0 14px var(--cyan-glow)",
                      }}
                    />
                  </button>
                ) : (
                  <OmnisCore
                    size="dock"
                    enableSharedLayout
                    onClick={() => toggleCoreInspector()}
                    ariaLabel={`OMNIS Living Core (${meta.label}) — open Intelligence Status`}
                  />
                )}
              </div>

              <nav className="omnis-dock-nav">
                {DOCK_ITEMS.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={"end" in item ? item.end : false}
                    className={({ isActive }) => `omnis-dock-item ${isActive ? "active" : ""}`}
                    title={item.label}
                  >
                    <DockIcon kind={item.icon} />
                    <span>{item.label}</span>
                    {item.to === "/activity" && badgeCount > 0 && (
                      <b className="omnis-dock-badge">{badgeCount > 9 ? "9+" : badgeCount}</b>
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

        {/* Click-to-Inspect Intelligence Status Popover */}
        <AnimatePresence>
          {coreInspectorOpen && (
            <motion.div
              className="glass-panel glass-panel-gold omnis-core-inspector"
              role="dialog"
              aria-label="OMNIS Intelligence Status"
              initial={{ opacity: 0, x: -12, scale: 0.96 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: -8, scale: 0.97 }}
              transition={{ duration: 0.22, ease: spatialEase }}
            >
              <h4>
                <span>Core · {meta.label}</span>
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
              <p className="muted" style={{ margin: 0, lineHeight: 1.5 }}>{coreDetail}</p>
              <div className="omnis-inspector-rows">
                <div>
                  <span>Engine Mode</span>
                  <strong className="mono" style={{ textTransform: "uppercase" }}>{telemetry.connectivityMode}</strong>
                </div>
                <div>
                  <span>Running Model</span>
                  <strong className="mono">{telemetry.activeModel || (telemetry.ollamaReachable ? "Ready" : "Offline")}</strong>
                </div>
                <div>
                  <span>Memory Bank</span>
                  <strong>{memories.length} records</strong>
                </div>
                <div>
                  <span>Project Intelligence</span>
                  <strong>{projects.length} workspace(s)</strong>
                </div>
                <div>
                  <span>Approval Gates</span>
                  <strong>{approvals.length} pending</strong>
                </div>
                <div>
                  <span>System Health</span>
                  <strong style={{ color: connected ? "var(--emerald)" : "var(--crimson)" }}>
                    {connected ? "Online & Verified" : "Backend Offline"}
                  </strong>
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn-glass"
                  style={{ flex: 1 }}
                  onClick={() => {
                    toggleCoreInspector(false);
                    replayIntro();
                  }}
                >
                  ▶ Replay Intro
                </button>
                <Link
                  to="/settings"
                  className="btn-gold"
                  style={{ flex: 1 }}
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
      </div>
    </LayoutGroup>
  );
}
