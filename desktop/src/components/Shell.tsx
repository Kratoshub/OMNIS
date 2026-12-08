import { NavLink } from "react-router-dom";
import { type ReactNode, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { api } from "../api/client";
import { useAppStore } from "../state/app-store";
import { cardVariants, motionTransition } from "../motion";
import { CommandBar } from "./CommandBar";
import { PageGuide } from "./PageGuide";
import { pillars } from "./nav";
export { useAppStore };

export { pillars };

export function greeting(date = new Date()) {
  const hour = date.getHours();
  if (hour < 5) return "Good night";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function PillarStrip() {
  return <section className="pillar-strip" aria-label="The five pillars of OMNIS">
    {pillars.map((pillar) => <div className="pillar" key={pillar.sanskrit}>
      <b>{pillar.letter}</b>
      <span lang="te">{pillar.telugu}</span>
      <strong>{pillar.sanskrit}</strong>
      <small>{pillar.meaning}</small>
    </div>)}
  </section>;
}

export function Shell({ children }: { children: ReactNode }) {
  const connected = useAppStore((state) => state.connected);
  const error = useAppStore((state) => state.error);
  const [unreadNotifications, setUnreadNotifications] = useState(0);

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

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="sidebar">
        <div className="brand">
          <img
            src="./omnis-icon.png"
            alt=""
            aria-hidden="true"
            className="brand-mark"
            style={{ width: 34, height: 34, borderRadius: 10, objectFit: "cover", padding: 0 }}
          />
          <div><strong>OMNIS</strong><small>personal intelligence OS</small></div>
        </div>
        <nav aria-label="Primary">{pillars.map((group) => <div className="nav-group" key={group.sanskrit}>
          <p title={group.meaning}><b className="pillar-letter">{group.letter}</b>{group.sanskrit} <span lang="te">{group.telugu}</span></p>
          {group.links.map(([to, icon, label]) => <motion.div key={to} whileHover={{ x: 2 }} transition={motionTransition}>
            <NavLink to={to} end={to === "/"}>
              <span aria-hidden="true">{icon}</span>
              {label}
              {to === "/notifications" && unreadNotifications > 0 && <b className="shell-notif-badge">{unreadNotifications}</b>}
            </NavLink>
          </motion.div>)}
        </div>)}</nav>
        <div className="sidebar-footer"><span className={`status-dot ${connected ? "online" : ""}`} />{connected ? "Backend connected" : "Backend offline"}
          <div className="sidebar-tools">
            <NavLink to="/notifications" aria-label={`Alerts ${unreadNotifications > 0 ? `${unreadNotifications} ` : ""}— Open Notification Center`}>
              🔔 Alerts {unreadNotifications > 0 && <b className="shell-notif-badge">{unreadNotifications}</b>}
            </NavLink>
            <NavLink to="/setup">⚙ System setup</NavLink>
            <kbd title="Open the command bar">Ctrl K</kbd>
          </div></div>
      </aside>
      <CommandBar />
      <main className="main-content" id="main-content" tabIndex={-1}>
        {error && <button className="error-banner" onClick={() => useAppStore.getState().clearError()}>{error} <span>×</span></button>}
        <motion.div initial="initial" animate="animate" variants={cardVariants} transition={motionTransition}>
          {children}
        </motion.div>
      </main>
    </div>
  );
}

function pillarForPath(path: string) {
  return pillars.find((pillar) => pillar.links.some(([to]) => (to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`))));
}

export function PageHeader({ eyebrow, title, action }: { eyebrow: string; title: string; action?: ReactNode }) {
  const rawPath = typeof window === "undefined"
    ? "/"
    : (window.location.protocol === "file:" && window.location.hash.startsWith("#/"))
      ? window.location.hash.slice(1)
      : (window.location.pathname || "/");
  const pillar = pillarForPath(rawPath);
  return <header className="page-header" style={{ flexWrap: "wrap" }}><div>
    {pillar && <span className="pillar-badge" data-pillar={pillar.letter} title={pillar.meaning}><b>{pillar.letter}</b>{pillar.sanskrit} · <span lang="te">{pillar.telugu}</span></span>}
    <p className="eyebrow">{eyebrow}</p><h1>{title}</h1></div>
    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
      <PageGuide path={rawPath} />
      {action}
    </div>
  </header>;
}

export function StatCard({ label, value, detail, tone = "" }: { label: string; value: string | number; detail: string; tone?: string }) {
  return <motion.div className={`stat-card ${tone}`} layout initial="initial" animate="animate" variants={cardVariants} transition={motionTransition} whileHover={{ y: -2, borderColor: "rgba(91,227,211,.32)" }}><span>{label}</span><strong>{value}</strong><small>{detail}</small></motion.div>;
}

export function EmptyState({
  title, purpose, whyItMatters, nextStep, action,
}: {
  title: string;
  purpose: string;
  whyItMatters: string;
  nextStep: string;
  action?: ReactNode;
}) {
  return <section className="empty-state" aria-label={title}>
    <div className="empty-icon" aria-hidden="true">◌</div>
    <h2>{title}</h2>
    <p>{purpose}</p>
    <p className="empty-why">{whyItMatters}</p>
    <p className="empty-next"><strong>Next:</strong> {nextStep}</p>
    {action && <div className="empty-action">{action}</div>}
  </section>;
}
