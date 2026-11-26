import { useState } from "react";
import { useNavigate } from "react-router-dom";

const STORAGE_KEY = "omnis.onboarding_dismissed";

export const PERSONA_LAUNCHPADS = [
  {
    role: "Founder",
    prompt: "Help me build my startup",
    outcome: "Creates active workspace, startup mission, milestones, strategic memory, and task queue.",
  },
  {
    role: "Engineer",
    prompt: "Build a SaaS product",
    outcome: "Plans architecture, breaks down tasks, requests approval, executes, and verifies.",
  },
  {
    role: "Student",
    prompt: "Help me master distributed systems",
    outcome: "Creates study mission, concept milestones, active-recall tasks, and learning memory.",
  },
  {
    role: "Researcher",
    prompt: "Help me research local LLM reasoning",
    outcome: "Establishes research workspace, evidence synthesis tasks, and grounded memory.",
  },
] as const;

export function OnboardingTour({
  forceOpen = false,
  onClose,
}: {
  forceOpen?: boolean;
  onClose?: () => void;
}) {
  const [dismissed, setDismissed] = useState(
    () => !forceOpen && localStorage.getItem(STORAGE_KEY) === "true",
  );
  const navigate = useNavigate();

  if (dismissed && !forceOpen) {
    return (
      <div className="onboarding-reopen">
        <button
          type="button"
          className="secondary-button"
          onClick={() => {
            localStorage.removeItem(STORAGE_KEY);
            setDismissed(false);
          }}
        >
          ✦ What is OMNIS? · First-time guide
        </button>
      </div>
    );
  }

  const dismiss = () => {
    localStorage.setItem(STORAGE_KEY, "true");
    setDismissed(true);
    onClose?.();
  };

  return (
    <section className="panel onboarding-tour" aria-label="First-time user onboarding">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">WELCOME TO O.M.N.I.S.</p>
          <h2>Your Personal Intelligence Operating System</h2>
        </div>
        <button type="button" className="secondary-button" onClick={dismiss}>
          Dismiss guide
        </button>
      </div>

      <div className="onboarding-pillars-grid">
        <article className="onboarding-q-card">
          <span className="eyebrow">1 · WHAT IS OMNIS?</span>
          <h3>A local-first intelligence layer for your entire computer</h3>
          <p>
            OMNIS unites five pillars—<strong>Om</strong> (Presence), <strong>Medhā</strong> (Intelligence),{" "}
            <strong>Niyantraka</strong> (Control), <strong>Icchāśakti</strong> (Will), and{" "}
            <strong>Sarvajña</strong> (All-knowing memory)—into one continuous operating loop.
          </p>
        </article>

        <article className="onboarding-q-card">
          <span className="eyebrow">2 · WHAT MAKES IT DIFFERENT?</span>
          <h3>Unified execution, not isolated chat threads</h3>
          <p>
            One high-level goal automatically creates your <strong>Project</strong>,{" "}
            <strong>Mission</strong>, <strong>Long-Term Memory</strong>, <strong>Tasks</strong>, and{" "}
            <strong>Execution Plan</strong> in one view without switching pages.
          </p>
        </article>

        <article className="onboarding-q-card">
          <span className="eyebrow">3 · WHY SHOULD I TRUST IT?</span>
          <h3>Private SQLite + Ollama, approval-gated actions & evidence</h3>
          <p>
            Nothing runs or leaves your laptop silently. Every consequential plan, file mutation, or
            sandbox execution requires explicit human approval, supports rollback, and cites its evidence.
          </p>
        </article>
      </div>

      <div className="onboarding-launchpad">
        <p className="eyebrow">4 · WHAT SHOULD I DO FIRST? — CHOOSE A PERSONA LAUNCHPAD</p>
        <div className="onboarding-persona-grid">
          {PERSONA_LAUNCHPADS.map((item) => (
            <button
              key={item.role}
              type="button"
              className="persona-launch-button"
              onClick={() => navigate(`/chat?ask=${encodeURIComponent(item.prompt)}`)}
            >
              <strong>{item.role}: “{item.prompt}”</strong>
              <small>{item.outcome}</small>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
