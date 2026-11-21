import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";
import { motion } from "framer-motion";
import { useAppStore } from "../state/app-store";
import { cardVariants, motionTransition } from "../motion";
export { useAppStore };

/** O.M.N.I.S. — the five pillars the interface is organised around. */
export const pillars = [
  { letter: "O", sanskrit: "Om", telugu: "ఓం", meaning: "Omnipresent consciousness", links: [["/", "◉", "Presence"], ["/chat", "✦", "Converse"]] },
  { letter: "M", sanskrit: "Medhā", telugu: "మేధస్సు", meaning: "Intelligence", links: [["/intelligence", "✧", "Intelligence"], ["/growth", "↗", "Growth engine"], ["/architecture", "◇", "Architecture"]] },
  { letter: "N", sanskrit: "Niyantraka", telugu: "నియంత్రణ", meaning: "Control", links: [["/tasks", "☷", "Plans"], ["/monitor", "◎", "Executions"], ["/approvals", "✓", "Approvals"], ["/repairs", "↻", "Repairs"], ["/tools", "⌘", "Tools"]] },
  { letter: "I", sanskrit: "Icchāśakti", telugu: "సంకల్ప శక్తి", meaning: "Will", links: [["/missions", "⚑", "Missions & goals"], ["/projects", "▦", "Projects"]] },
  { letter: "S", sanskrit: "Sarvajña", telugu: "సర్వజ్ఞుడు", meaning: "All-knowing", links: [["/consciousness", "◌", "Consciousness"], ["/memory", "◈", "Memories"], ["/world", "⌖", "World awareness"]] },
] as const;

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
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark" aria-hidden="true" lang="te">ఓం</span><div><strong>OMNIS</strong><small>personal intelligence OS</small></div></div>
        <nav aria-label="Primary">{pillars.map((group) => <div className="nav-group" key={group.sanskrit}>
          <p title={group.meaning}><b className="pillar-letter">{group.letter}</b>{group.sanskrit} <span lang="te">{group.telugu}</span></p>
          {group.links.map(([to, icon, label]) => <motion.div key={to} whileHover={{ x: 2 }} transition={motionTransition}>
            <NavLink to={to} end={to === "/"}><span aria-hidden="true">{icon}</span>{label}</NavLink>
          </motion.div>)}
        </div>)}</nav>
        <div className="sidebar-footer" role="status"><span className={`status-dot ${connected ? "online" : ""}`} />{connected ? "Backend connected" : "Backend offline"}</div>
      </aside>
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
  // Pages remount on navigation, so reading the location once per mount is sufficient.
  const pillar = pillarForPath(typeof window === "undefined" ? "/" : window.location.pathname);
  return <header className="page-header"><div>
    {pillar && <span className="pillar-badge" data-pillar={pillar.letter} title={pillar.meaning}><b>{pillar.letter}</b>{pillar.sanskrit} · <span lang="te">{pillar.telugu}</span></span>}
    <p className="eyebrow">{eyebrow}</p><h1>{title}</h1></div>{action}</header>;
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
