import { Link, NavLink } from "react-router-dom";
import { type ReactNode, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { api } from "../api/client";
import { useAppStore } from "../state/app-store";
import { CORE_STATE_META, type WorkspaceMode, useCoreStore } from "../state/core-store";
import { cardVariants, motionTransition } from "../motion";
import { CommandBar } from "./CommandBar";
import { PageGuide } from "./PageGuide";
import { OmnisCore3D } from "./OmnisCore3D";
import { ProjectBrainPanel } from "./ProjectBrainPanel";
import { pillars } from "./nav";

export { useAppStore, pillars };

const PRIMARY_NAV = [
  { to: "/", icon: "◉", label: "Intelligence Hub", end: true },
  { to: "/chat", icon: "✦", label: "Workspace" },
  { to: "/workflows", icon: "⚡", label: "Workflows" },
  { to: "/projects", icon: "▦", label: "Projects" },
  { to: "/memory", icon: "◈", label: "Memory" },
  { to: "/setup", icon: "◎", label: "Models" },
  { to: "/notifications", icon: "◌", label: "Activity" },
  { to: "/settings", icon: "⚙", label: "Settings" },
] as const;

const SUBSYSTEM_NAV = [
  { to: "/missions", label: "Missions & Goals" },
  { to: "/tasks", label: "Plans & Tasks" },
  { to: "/approvals", label: "Approvals" },
  { to: "/monitor", label: "Executions" },
  { to: "/architecture", label: "Architecture Graph" },
  { to: "/intelligence", label: "Trust & Evidence" },
  { to: "/consciousness", label: "Consciousness" },
  { to: "/growth", label: "Growth Engine" },
  { to: "/world", label: "World Awareness" },
  { to: "/google", label: "Google Suite" },
  { to: "/repairs", label: "Repairs" },
  { to: "/tools", label: "Tools & Plugins" },
] as const;

const WORKSPACE_MODES: Array<{ id: WorkspaceMode; label: string; shortcut: string }> = [
  { id: "focus", label: "Focus", shortcut: "Ctrl+1" },
  { id: "builder", label: "Builder", shortcut: "Ctrl+2" },
  { id: "research", label: "Research", shortcut: "Ctrl+3" },
];

export function greeting(date = new Date()) {
  const hour = date.getHours();
  if (hour < 5) return "Good night";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function PillarStrip() {
  return (
    <section className="pillar-strip" aria-label="The five pillars of OMNIS">
      {pillars.map((pillar) => (
        <div className="pillar" key={pillar.sanskrit}>
          <b>{pillar.letter}</b>
          <span lang="te">{pillar.telugu}</span>
          <strong>{pillar.sanskrit}</strong>
          <small>{pillar.meaning}</small>
        </div>
      ))}
    </section>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const connected = useAppStore((state) => state.connected);
  const busy = useAppStore((state) => state.busy);
  const error = useAppStore((state) => state.error);
  const approvals = useAppStore((state) => state.approvals);

  const coreState = useCoreStore((s) => s.coreState);
  const coreDetail = useCoreStore((s) => s.coreDetail);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const theme = useCoreStore((s) => s.theme);
  const toggleTheme = useCoreStore((s) => s.toggleTheme);
  const workspaceMode = useCoreStore((s) => s.workspaceMode);
  const setWorkspaceMode = useCoreStore((s) => s.setWorkspaceMode);
  const projectBrainOpen = useCoreStore((s) => s.projectBrainOpen);
  const toggleProjectBrain = useCoreStore((s) => s.toggleProjectBrain);
  const replayIntro = useCoreStore((s) => s.replayIntro);

  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [showSubsystems, setShowSubsystems] = useState(false);
  const [showCorePopover, setShowCorePopover] = useState(false);

  // Sync live backend / app store status into the Living Core state
  useEffect(() => {
    if (error) {
      setCoreState("ERROR", error);
    } else if (busy) {
      setCoreState("AI_THINKING", "Local intelligence is synthesizing a response...");
    } else if (approvals.length > 0 && coreState === "IDLE") {
      setCoreState("AWAITING_APPROVAL", `${approvals.length} pending approval gate(s) awaiting review.`);
    } else if (!busy && !error && (coreState === "AI_THINKING" || coreState === "ERROR")) {
      setCoreState("IDLE");
    }
  }, [busy, error, approvals.length]);

  // Global keyboard shortcuts for Workspace Modes (Ctrl+1/2/3)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
      if (e.key === "1") {
        e.preventDefault();
        setWorkspaceMode("focus");
      } else if (e.key === "2") {
        e.preventDefault();
        setWorkspaceMode("builder");
      } else if (e.key === "3") {
        e.preventDefault();
        setWorkspaceMode("research");
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setWorkspaceMode]);

  useEffect(() => {
    let active = true;
    const syncUnread = () => {
      void api.notificationHub?.()
        ?.then((hub) => {
          if (active && hub && typeof hub === "object" && "unread_count" in hub) {
            setUnreadNotifications(Number((hub as Record<string, unknown>).unread_count ?? 0));
          }
        })
        ?.catch(() => {});
    };
    syncUnread();
    const timer = window.setInterval(syncUnread, 6000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const meta = CORE_STATE_META[coreState];

  return (
    <div className="v2-shell" data-workspace-mode={workspaceMode}>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <aside className="v2-rail">
        <div className="v2-rail-brand">
          <OmnisCore3D
            size="dock"
            onClick={() => setShowCorePopover((v) => !v)}
            ariaLabel={`OMNIS Living Core (${meta.label}) — click for system pulse`}
          />
          <div className="v2-rail-brand-text">
            <strong>OMNIS</strong>
            <small>v2.0 · Intelligence OS</small>
          </div>
        </div>

        <nav className="v2-rail-nav" aria-label="Primary">
          {PRIMARY_NAV.map((item) => (
            <NavLink key={item.to} to={item.to} end={"end" in item ? item.end : false}>
              <span className="v2-nav-icon" aria-hidden="true">
                {item.icon}
              </span>
              {item.label}
              {item.to === "/notifications" && unreadNotifications > 0 && (
                <b className="v2-rail-badge">{unreadNotifications}</b>
              )}
            </NavLink>
          ))}

          <p className="v2-rail-section-label">Subsystems</p>
          <button
            type="button"
            className="v2-rail-more-btn"
            aria-expanded={showSubsystems}
            onClick={() => setShowSubsystems((v) => !v)}
          >
            <span className="v2-nav-icon" aria-hidden="true">
              {showSubsystems ? "▾" : "▸"}
            </span>
            {showSubsystems ? "Hide subsystems" : "All subsystems"}
          </button>

          {showSubsystems && (
            <div className="v2-rail-subnav">
              {SUBSYSTEM_NAV.map((sub) => (
                <NavLink key={sub.to} to={sub.to}>
                  {sub.label}
                </NavLink>
              ))}
            </div>
          )}
        </nav>

        <div className="v2-rail-footer">
          <div className="v2-rail-status">
            <span className="v2-rail-status-left">
              <span className={`status-dot ${connected ? "online" : ""}`} />
              {connected ? "Local runtime online" : "Runtime offline"}
            </span>
          </div>
          <div className="v2-rail-shortcuts">
            <NavLink to="/setup" style={{ color: "inherit", textDecoration: "none" }}>
              ⚙ Models &amp; Setup
            </NavLink>
            <kbd title="Open the command bar">Ctrl K</kbd>
          </div>
        </div>
      </aside>

      {showCorePopover && (
        <div className="v2-core-popover" role="dialog" aria-label="OMNIS System Pulse">
          <h4>
            <span>Core · {meta.label}</span>
            <button
              type="button"
              className="v2-icon-pill"
              style={{ padding: "2px 7px" }}
              onClick={() => setShowCorePopover(false)}
              aria-label="Close system pulse"
            >
              ×
            </button>
          </h4>
          <p>{coreDetail}</p>
          <div className="v2-core-popover-meta">
            <div>
              <span>Runtime</span>
              <strong>{connected ? "Connected" : "Offline"}</strong>
            </div>
            <div>
              <span>Workspace Mode</span>
              <strong style={{ textTransform: "capitalize" }}>{workspaceMode}</strong>
            </div>
            <div>
              <span>Pending Approvals</span>
              <strong>{approvals.length}</strong>
            </div>
          </div>
          <div className="v2-core-popover-actions">
            <button
              type="button"
              className="v2-icon-pill"
              onClick={() => {
                setShowCorePopover(false);
                replayIntro();
              }}
            >
              ▶ Replay Intro
            </button>
            <Link
              to="/settings"
              className="v2-icon-pill"
              style={{ textDecoration: "none" }}
              onClick={() => setShowCorePopover(false)}
            >
              ⚙ Appearance
            </Link>
          </div>
        </div>
      )}

      <div className="v2-main-wrap">
        <header className="v2-topbar" aria-label="Workspace controls">
          <div className="v2-topbar-left">
            <div className="v2-mode-switcher" role="group" aria-label="Workspace mode">
              {WORKSPACE_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  className={`v2-mode-btn ${workspaceMode === m.id ? "active" : ""}`}
                  title={`${m.label} Mode (${m.shortcut})`}
                  aria-pressed={workspaceMode === m.id}
                  onClick={() => setWorkspaceMode(m.id)}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <span className="v2-core-pill" title={coreDetail}>
              <span className="v2-core-pill-dot" data-state={coreState} />
              {meta.label}
            </span>
          </div>

          <div className="v2-topbar-right">
            <button
              type="button"
              className={`v2-icon-pill ${projectBrainOpen ? "active" : ""}`}
              aria-pressed={projectBrainOpen}
              onClick={() => toggleProjectBrain()}
            >
              ◈ Project Brain
            </button>

            <button
              type="button"
              className="v2-icon-pill"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "obsidian" ? "Alabaster Light" : "Obsidian Dark"} theme`}
              title="Toggle Obsidian Dark / Alabaster Light"
            >
              {theme === "obsidian" ? "☀ Alabaster" : "☾ Obsidian"}
            </button>
          </div>
        </header>

        <div className="v2-workspace-body">
          <CommandBar />
          <main className="main-content" id="main-content" tabIndex={-1}>
            {error && (
              <button className="error-banner" onClick={() => useAppStore.getState().clearError()}>
                {error} <span>×</span>
              </button>
            )}
            <motion.div initial="initial" animate="animate" variants={cardVariants} transition={motionTransition}>
              {children}
            </motion.div>
          </main>
          <ProjectBrainPanel />
        </div>
      </div>
    </div>
  );
}

function pillarForPath(path: string) {
  return pillars.find((pillar) =>
    pillar.links.some(([to]) => (to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`))),
  );
}

export function PageHeader({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  const rawPath =
    typeof window === "undefined"
      ? "/"
      : window.location.protocol === "file:" && window.location.hash.startsWith("#/")
        ? window.location.hash.slice(1)
        : window.location.pathname || "/";
  const pillar = pillarForPath(rawPath);
  return (
    <header className="page-header" style={{ flexWrap: "wrap" }}>
      <div>
        {pillar && (
          <span className="pillar-badge" data-pillar={pillar.letter} title={pillar.meaning}>
            <b>{pillar.letter}</b>
            {pillar.sanskrit} · <span lang="te">{pillar.telugu}</span>
          </span>
        )}
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <PageGuide path={rawPath} />
        {action}
      </div>
    </header>
  );
}

export function StatCard({
  label,
  value,
  detail,
  tone = "",
}: {
  label: string;
  value: string | number;
  detail: string;
  tone?: string;
}) {
  return (
    <motion.div
      className={`stat-card ${tone}`}
      layout
      initial="initial"
      animate="animate"
      variants={cardVariants}
      transition={motionTransition}
      whileHover={{ y: -2, borderColor: "rgba(216,184,99,.36)" }}
    >
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </motion.div>
  );
}

export function EmptyState({
  title,
  purpose,
  whyItMatters,
  nextStep,
  action,
}: {
  title: string;
  purpose: string;
  whyItMatters: string;
  nextStep: string;
  action?: ReactNode;
}) {
  return (
    <section className="empty-state" aria-label={title}>
      <div className="empty-icon" aria-hidden="true">
        ◌
      </div>
      <h2>{title}</h2>
      <p>{purpose}</p>
      <p className="empty-why">{whyItMatters}</p>
      <p className="empty-next">
        <strong>Next:</strong> {nextStep}
      </p>
      {action && <div className="empty-action">{action}</div>}
    </section>
  );
}
