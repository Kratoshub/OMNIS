import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { OmnisCore } from "./OmnisCore";

type TutorialIconKind =
  | "home"
  | "workspace"
  | "workflows"
  | "projects"
  | "memory"
  | "models"
  | "google"
  | "world"
  | "activity"
  | "shield"
  | "settings";

function TutorialSectionIcon({ kind }: { kind: TutorialIconKind }) {
  const props = {
    width: 15,
    height: 15,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  switch (kind) {
    case "home":
      return (
        <svg {...props}>
          <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6.5h-5V21H4a1 1 0 0 1-1-1v-9.5Z" />
        </svg>
      );
    case "workspace":
      return (
        <svg {...props}>
          <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v9A2.5 2.5 0 0 1 17.5 17H9l-5 4v-4.5V5.5Z" />
        </svg>
      );
    case "workflows":
      return (
        <svg {...props}>
          <circle cx="6" cy="6" r="2.5" />
          <circle cx="18" cy="6" r="2.5" />
          <circle cx="12" cy="18" r="2.5" />
          <path d="M8.5 6h7M7.2 8.2 10.8 15.8M16.8 8.2 13.2 15.8" />
        </svg>
      );
    case "projects":
      return (
        <svg {...props}>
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
        <svg {...props}>
          <path d="M12 4a4.5 4.5 0 0 0-4.5 4.5v.5A3.5 3.5 0 0 0 5 12.3a3.5 3.5 0 0 0 2.5 3.3V16a4 4 0 0 0 4 4h1a4 4 0 0 0 4-4v-.4a3.5 3.5 0 0 0 2.5-3.3A3.5 3.5 0 0 0 16.5 9v-.5A4.5 4.5 0 0 0 12 4Z" />
          <path d="M12 4v16" />
        </svg>
      );
    case "models":
      return (
        <svg {...props}>
          <path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" />
          <path d="m12 12 8-4.5M12 12v9M12 12 4 7.5" />
        </svg>
      );
    case "google":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 12h7.2" />
          <path d="M15.8 7.5A5.8 5.8 0 1 0 17.5 14" />
        </svg>
      );
    case "world":
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="9" />
          <path d="M3.6 9h16.8M3.6 15h16.8" />
          <path d="M12 3a13.5 13.5 0 0 1 0 18M12 3a13.5 13.5 0 0 0 0 18" />
        </svg>
      );
    case "activity":
      return (
        <svg {...props}>
          <path d="M4 12h4l2.5-6 3 12 2.5-6H20" />
        </svg>
      );
    case "shield":
      return (
        <svg {...props}>
          <path d="M12 3 5 6v6c0 4.5 3 7.8 7 9 4-1.2 7-4.5 7-9V6l-7-3Z" />
          <path d="m9.5 12 1.8 1.8 3.4-3.6" />
        </svg>
      );
    default:
      return (
        <svg {...props}>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
        </svg>
      );
  }
}

interface TutorialStep {
  id: string;
  icon: TutorialIconKind;
  selector: string;
  title: string;
  eyebrow: string;
  description: string;
  checklist?: string[];
  tip: string;
  placement: "right" | "bottom";
}

const TUTORIAL_STEPS: TutorialStep[] = [
  {
    id: "home",
    icon: "home",
    selector: 'aside.omnis-dock a[href="/"]',
    eyebrow: "HOME · LIVING CORE HUB",
    title: "Your Calm Command Center",
    description:
      "Start here every day. The Living Core pulses with your system's real-time state, showing today's intelligence briefing, active projects, and quick launches.",
    tip: "Click the top OMNIS Core orb anytime to inspect local models, memory, and 8-domain routing telemetry.",
    placement: "right",
  },
  {
    id: "workspace",
    icon: "workspace",
    selector: 'aside.omnis-dock a[href="/workspace"]',
    eyebrow: "CHAT · UNIVERSAL AI WORKSPACE",
    title: "Evidence-First Conversations",
    description:
      "Talk naturally in your own words. OMNIS routes your question to the exact domain it needs — coding, web search, documents, Project Brain, or Google Workspace.",
    tip: "Attach PDFs, PPTs, CSVs, or images, press '/' to focus the composer, or tap the mic for local Voice.",
    placement: "right",
  },
  {
    id: "workflows",
    icon: "workflows",
    selector: 'aside.omnis-dock a[href="/workflows"]',
    eyebrow: "STUDIO · SKILLS & AUTOMATION",
    title: "Application Builder & Data Analysis",
    description:
      "Switch between built-in Skills: build and launch full-stack apps autonomously across 9 stages, or upload CSV/Excel/Parquet datasets for verified SQL & branded PDF reports.",
    tip: "Attach PRD docs, PPT/PPTX decks, or mockups as references and pause/resume builds anytime.",
    placement: "right",
  },
  {
    id: "projects",
    icon: "projects",
    selector: 'aside.omnis-dock a[href="/projects"]',
    eyebrow: "PROJECT BRAIN · REPO INTELLIGENCE",
    title: "Deep Codebase Understanding",
    description:
      "Import any local repository to map AST symbols, dependencies, blast radius, and technical debt. Every project stays isolated with its own memory and surgical diff gates.",
    tip: "Use Live App Runner to auto-detect and launch FastAPI, Vite, React, Next.js, or Streamlit repos in 1 click.",
    placement: "right",
  },
  {
    id: "memory",
    icon: "memory",
    selector: 'aside.omnis-dock a[href="/memory"]',
    eyebrow: "SECOND BRAIN · LONG-TERM MEMORY",
    title: "Permanent, Self-Maintaining Memory",
    description:
      "OMNIS remembers your decisions, preferences, and project history locally in SQLite — automatically compacting and deduplicating so it stays fast forever.",
    tip: "Inspect, pin, or delete any memory entry whenever you want. Your system, your rules.",
    placement: "right",
  },
  {
    id: "models",
    icon: "models",
    selector: 'aside.omnis-dock a[href="/models"]',
    eyebrow: "MODELS · 3-MODE AI ROUTING",
    title: "Local, Free Online & Hybrid BYOK",
    description:
      "Never locked into one AI provider. Run 100% Local on Ollama, switch to Free Online Frontier models via OmniRoute, or bring your own encrypted API keys.",
    tip: "Track your live Online token allowance right here or in the Topbar.",
    placement: "right",
  },
  {
    id: "omniroute-setup",
    icon: "models",
    selector: 'aside.omnis-dock a[href="/models"]',
    eyebrow: "OMNIROUTE · 3-STEP QUICK SETUP",
    title: "How to Set Up OmniRoute (Free Frontier AI)",
    description:
      "Unlock frontier models (GPT, Claude, Gemini, GLM) in under 60 seconds — even with 0 GB of local models installed:",
    checklist: [
      "1. Open Models in the left dock and select Online (OmniRoute) or Hybrid.",
      "2. Click Start / Connect OmniRoute — OMNIS remembers this and auto-connects on every future launch.",
      "3. Sign in once to any free frontier provider; OMNIS automatically rotates & tracks your daily token allowance.",
    ],
    tip: "If a provider rate-limits or internet drops, Hybrid mode falls back seamlessly to local Ollama.",
    placement: "right",
  },
  {
    id: "google",
    icon: "google",
    selector: 'aside.omnis-dock a[href="/google"]',
    eyebrow: "GOOGLE WORKSPACE INTELLIGENCE",
    title: "9 Connected Services, Zero Auto-Send",
    description:
      "Read-first intelligence across Gmail, Calendar, Drive, Docs, Sheets, Tasks, Contacts, Meet, and Forms — with Mail-to-To-Do proposals and contextual draft replies.",
    tip: "OMNIS never sends an email or modifies your Google data without your explicit approval.",
    placement: "right",
  },
  {
    id: "world",
    icon: "world",
    selector: 'aside.omnis-dock a[href="/world"]',
    eyebrow: "WORLD AWARENESS · LIVE WEB",
    title: "Verified Real-Time Web Intelligence",
    description:
      "Get cited live web answers and daily briefings whenever you're connected — even while running Local Ollama models.",
    tip: "Silences automatically when you switch on Air-Gapped mode.",
    placement: "right",
  },
  {
    id: "activity",
    icon: "activity",
    selector: 'aside.omnis-dock a[href="/activity"]',
    eyebrow: "ACTIVITY · APPROVALS & ANALYTICS",
    title: "Full Audit Trail & 7-Day Reports",
    description:
      "Review pending approval gates, inspect the tamper-evident SHA-256 audit chain, and export OMNIS-branded Personal Intelligence PDF summaries.",
    tip: "Every sensitive action pauses here until you explicitly approve or deny it.",
    placement: "right",
  },
  {
    id: "topbar",
    icon: "shield",
    selector: '[data-testid="topbar-internet-status"]',
    eyebrow: "TOPBAR · AIR-GAP & MODES",
    title: "1-Click Air-Gap & Workspace Modes",
    description:
      "Click 'Internet · Web ON' anytime to lock OMNIS into strict Air-Gapped Local mode. Switch between Focus, Builder, and Research modes or press Ctrl+K for commands.",
    tip: "Press Ctrl+Shift+R for a fast environment reload, or Ctrl+Shift+Esc for the emergency Core Stabilize stop.",
    placement: "bottom",
  },
  {
    id: "settings",
    icon: "settings",
    selector: 'aside.omnis-dock a[href="/settings"]',
    eyebrow: "SETTINGS · PROFILE, FIREWALL & GUIDE",
    title: "Customize & Replay Anytime",
    description:
      "Switch between Obsidian Dark and Alabaster Light themes, edit your Owner Name in Profile, inspect the Security Firewall, or open the Guide tab anytime.",
    tip: "You can replay this interactive walkthrough anytime from Settings → Guide.",
    placement: "right",
  },
];

type TutorialPhase = "closed" | "prompt" | "tour" | "welcome";

interface TargetRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

function resolveOwnerName(fallback?: string): string {
  if (fallback && fallback.trim()) return fallback.trim();
  try {
    const stored = localStorage.getItem("omnis.owner_name");
    if (stored && stored.trim()) return stored.trim();
  } catch {
    // ignore storage errors
  }
  return "Owner";
}

export function InteractiveTutorial() {
  const [phase, setPhase] = useState<TutorialPhase>("closed");
  const [stepIndex, setStepIndex] = useState(0);
  const [ownerName, setOwnerName] = useState<string>(() => resolveOwnerName());
  const [targetRect, setTargetRect] = useState<TargetRect | null>(null);

  const currentStep = TUTORIAL_STEPS[stepIndex] ?? TUTORIAL_STEPS[0];

  const measureTarget = useCallback(() => {
    if (phase !== "tour") {
      setTargetRect(null);
      return;
    }
    const el = document.querySelector<HTMLElement>(currentStep.selector);
    if (!el) {
      setTargetRect(null);
      return;
    }
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0) {
      setTargetRect(null);
      return;
    }
    setTargetRect({
      top: rect.top,
      left: rect.left,
      width: rect.width,
      height: rect.height,
    });
  }, [phase, currentStep.selector]);

  useEffect(() => {
    const onPrompt = (ev: Event) => {
      const detail = (ev as CustomEvent<{ ownerName?: string }>).detail;
      setOwnerName(resolveOwnerName(detail?.ownerName));
      setStepIndex(0);
      setPhase("prompt");
    };
    const onStart = (ev: Event) => {
      const detail = (ev as CustomEvent<{ ownerName?: string }>).detail;
      setOwnerName(resolveOwnerName(detail?.ownerName));
      setStepIndex(0);
      setPhase("tour");
    };
    const onOwnerUpdated = (ev: Event) => {
      const detail = (ev as CustomEvent<{ displayName?: string }>).detail;
      if (detail?.displayName) setOwnerName(detail.displayName);
    };

    window.addEventListener("omnis:prompt-tutorial", onPrompt);
    window.addEventListener("omnis:start-tutorial", onStart);
    window.addEventListener("omnis:owner-updated", onOwnerUpdated);
    return () => {
      window.removeEventListener("omnis:prompt-tutorial", onPrompt);
      window.removeEventListener("omnis:start-tutorial", onStart);
      window.removeEventListener("omnis:owner-updated", onOwnerUpdated);
    };
  }, []);

  useEffect(() => {
    measureTarget();
    if (phase !== "tour") return;
    const targetEl = document.querySelector<HTMLElement>(currentStep.selector);
    targetEl?.classList.add("omnis-tutorial-target-active");
    const onRelayout = () => measureTarget();
    window.addEventListener("resize", onRelayout);
    window.addEventListener("scroll", onRelayout, true);
    const raf = window.requestAnimationFrame(measureTarget);
    return () => {
      targetEl?.classList.remove("omnis-tutorial-target-active");
      window.cancelAnimationFrame(raf);
      window.removeEventListener("resize", onRelayout);
      window.removeEventListener("scroll", onRelayout, true);
    };
  }, [phase, stepIndex, currentStep.selector, measureTarget]);

  const finishAndClose = useCallback(() => {
    try {
      localStorage.setItem("omnis.tutorial_completed", "1");
    } catch {
      // ignore storage errors
    }
    setPhase("closed");
  }, []);

  const handleNext = useCallback(() => {
    if (stepIndex < TUTORIAL_STEPS.length - 1) {
      setStepIndex((i) => i + 1);
    } else {
      setPhase("welcome");
    }
  }, [stepIndex]);

  const handleBack = useCallback(() => {
    setStepIndex((i) => Math.max(0, i - 1));
  }, []);

  useEffect(() => {
    if (phase === "closed") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        finishAndClose();
      } else if (phase === "tour" && (e.key === "ArrowRight" || e.key === "Enter")) {
        e.preventDefault();
        handleNext();
      } else if (phase === "tour" && e.key === "ArrowLeft") {
        e.preventDefault();
        handleBack();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [phase, finishAndClose, handleNext, handleBack]);

  // Compute safe floating card position + arrow anchor
  const viewportW = typeof window !== "undefined" ? window.innerWidth : 1280;
  const viewportH = typeof window !== "undefined" ? window.innerHeight : 800;
  const cardWidth = Math.min(390, viewportW - 40);
  const cardHeightEst = 250;

  let cardLeft = Math.round((viewportW - cardWidth) / 2);
  let cardTop = Math.round((viewportH - cardHeightEst) / 2);
  let arrowMode: "left" | "up" | "none" = "none";
  let arrowOffsetPx = 36;

  if (targetRect) {
    if (currentStep.placement === "right") {
      cardLeft = Math.min(viewportW - cardWidth - 20, Math.round(targetRect.left + targetRect.width + 58));
      const idealTop = Math.round(targetRect.top + targetRect.height / 2 - 72);
      cardTop = Math.max(66, Math.min(viewportH - cardHeightEst - 24, idealTop));
      arrowMode = "left";
      arrowOffsetPx = Math.max(
        26,
        Math.min(cardHeightEst - 38, Math.round(targetRect.top + targetRect.height / 2 - cardTop)),
      );
    } else {
      const targetCenterX = targetRect.left + targetRect.width / 2;
      cardLeft = Math.max(20, Math.min(viewportW - cardWidth - 20, Math.round(targetCenterX - cardWidth / 2)));
      cardTop = Math.min(viewportH - cardHeightEst - 24, Math.round(targetRect.top + targetRect.height + 54));
      arrowMode = "up";
      arrowOffsetPx = Math.max(32, Math.min(cardWidth - 32, Math.round(targetCenterX - cardLeft)));
    }
  }

  return (
    <AnimatePresence>
      {phase !== "closed" && (
        <motion.div
          key="omnis-tutorial-overlay"
          className={`omnis-tutorial-backdrop ${phase === "tour" && targetRect ? "is-spotlight-tour" : ""}`}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.22 }}
          role="dialog"
          aria-modal="true"
          aria-label="OMNIS Interactive Tutorial"
        >
          {/* PHASE 1: COMPACT "START TUTORIAL" PROMPT */}
          {phase === "prompt" && (
            <motion.div
              key="tutorial-prompt-card"
              data-testid="omnis-tutorial-prompt"
              className="glass-panel glass-panel-gold omnis-tutorial-modal"
              initial={{ opacity: 0, y: 18, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 12, scale: 0.96 }}
              transition={{ duration: 0.28, ease: spatialEase }}
            >
              <div style={{ display: "grid", placeItems: "center", marginBottom: 4 }}>
                <OmnisCore size="dock" stateOverride="IDLE" decorative />
              </div>
              <p className="eyebrow" style={{ margin: 0, textAlign: "center" }}>
                QUICK INTERACTIVE WALKTHROUGH · 60 SECONDS
              </p>
              <h2 style={{ margin: "2px 0 4px", fontSize: 21, textAlign: "center" }}>
                Start OMNIS Tutorial?
              </h2>
              <p className="muted" style={{ margin: 0, fontSize: 13, lineHeight: 1.55, textAlign: "center" }}>
                Let OMNIS point out every section of your Personal Intelligence OS with guided arrows so you know
                exactly where everything lives — or skip and replay anytime from{" "}
                <strong>Settings → Guide</strong>.
              </p>
              <div style={{ display: "flex", justifyContent: "center", gap: 10, marginTop: 10, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn-gold"
                  data-testid="tutorial-prompt-start-btn"
                  onClick={() => {
                    setStepIndex(0);
                    setPhase("tour");
                  }}
                >
                  ✦ Start Tutorial →
                </button>
                <button
                  type="button"
                  className="btn-glass"
                  data-testid="tutorial-prompt-skip-btn"
                  onClick={finishAndClose}
                >
                  Skip for now
                </button>
              </div>
            </motion.div>
          )}

          {/* PHASE 2: ACTIVE SPOTLIGHT + POINTING ARROW TOUR */}
          {phase === "tour" && (
            <>
              {targetRect && (
                <motion.div
                  key="tutorial-spotlight-ring"
                  className="omnis-tutorial-spotlight"
                  animate={{
                    top: targetRect.top - 6,
                    left: targetRect.left - 6,
                    width: targetRect.width + 12,
                    height: targetRect.height + 12,
                  }}
                  transition={{ duration: 0.32, ease: spatialEase }}
                  aria-hidden="true"
                />
              )}

              <motion.div
                key={`tutorial-step-${currentStep.id}`}
                data-testid="omnis-tutorial-card"
                className="glass-panel glass-panel-gold omnis-tutorial-card"
                style={{ width: cardWidth }}
                initial={{ opacity: 0, top: cardTop, left: cardLeft, scale: 0.97 }}
                animate={{ opacity: 1, top: cardTop, left: cardLeft, scale: 1 }}
                exit={{ opacity: 0, scale: 0.97 }}
                transition={{ duration: 0.28, ease: spatialEase }}
              >
                {/* Animated SVG Pointing Arrow */}
                {arrowMode === "left" && (
                  <svg
                    className="omnis-tutorial-arrow omnis-tutorial-arrow-left"
                    style={{ top: arrowOffsetPx - 14 }}
                    width="48"
                    height="28"
                    viewBox="0 0 48 28"
                    fill="none"
                    aria-hidden="true"
                  >
                    <defs>
                      <linearGradient id="omnisTutArrowGradL" x1="48" y1="14" x2="2" y2="14" gradientUnits="userSpaceOnUse">
                        <stop offset="0%" stopColor="#ecd289" />
                        <stop offset="100%" stopColor="#38e8ff" />
                      </linearGradient>
                    </defs>
                    <path
                      d="M46 14H8M8 14L17 5M8 14L17 23"
                      stroke="url(#omnisTutArrowGradL)"
                      strokeWidth="2.6"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                )}

                {arrowMode === "up" && (
                  <svg
                    className="omnis-tutorial-arrow omnis-tutorial-arrow-up"
                    style={{ left: arrowOffsetPx - 14 }}
                    width="28"
                    height="46"
                    viewBox="0 0 28 46"
                    fill="none"
                    aria-hidden="true"
                  >
                    <defs>
                      <linearGradient id="omnisTutArrowGradU" x1="14" y1="44" x2="14" y2="2" gradientUnits="userSpaceOnUse">
                        <stop offset="0%" stopColor="#ecd289" />
                        <stop offset="100%" stopColor="#38e8ff" />
                      </linearGradient>
                    </defs>
                    <path
                      d="M14 44V8M14 8L5 17M14 8L23 17"
                      stroke="url(#omnisTutArrowGradU)"
                      strokeWidth="2.6"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                )}

                {/* Smooth Animated Gold-Cyan Top Progress Bar */}
                <div
                  style={{
                    height: 3,
                    borderRadius: 999,
                    background: "rgba(255, 255, 255, 0.08)",
                    overflow: "hidden",
                    marginBottom: 2,
                  }}
                  aria-hidden="true"
                >
                  <motion.div
                    animate={{ width: `${Math.round(((stepIndex + 1) / TUTORIAL_STEPS.length) * 100)}%` }}
                    transition={{ duration: 0.3, ease: spatialEase }}
                    style={{
                      height: "100%",
                      background: "linear-gradient(90deg, #ecd289, #38e8ff)",
                    }}
                  />
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
                    <span
                      aria-hidden="true"
                      style={{
                        width: 28,
                        height: 28,
                        borderRadius: "50%",
                        display: "grid",
                        placeItems: "center",
                        fontSize: 13,
                        color: "var(--gold-bright)",
                        background: "rgba(236, 210, 137, 0.12)",
                        border: "1px solid rgba(236, 210, 137, 0.34)",
                        flexShrink: 0,
                      }}
                    >
                      <TutorialSectionIcon kind={currentStep.icon} />
                    </span>
                    <p className="eyebrow" style={{ margin: 0, color: "var(--gold-bright)" }}>
                      {currentStep.eyebrow}
                    </p>
                  </div>
                  <span className="badge badge-cyan mono" style={{ fontSize: 10.5 }}>
                    {stepIndex + 1} / {TUTORIAL_STEPS.length}
                  </span>
                </div>

                <h3 style={{ margin: "2px 0 0", fontSize: 17.5 }}>{currentStep.title}</h3>
                <p className="muted" style={{ margin: 0, fontSize: 12.8, lineHeight: 1.55 }}>
                  {currentStep.description}
                </p>

                {currentStep.checklist && currentStep.checklist.length > 0 && (
                  <div
                    className="omnis-brain-section"
                    style={{ padding: "9px 12px", display: "grid", gap: 5, fontSize: 12, lineHeight: 1.5 }}
                  >
                    {currentStep.checklist.map((item) => (
                      <div key={item} style={{ color: "var(--text-primary)" }}>
                        {item}
                      </div>
                    ))}
                  </div>
                )}

                <div
                  className="omnis-brain-section"
                  style={{ padding: "8px 11px", fontSize: 11.8, lineHeight: 1.45, color: "var(--text)" }}
                >
                  <strong style={{ color: "var(--gold-bright)" }}>Pro Tip:</strong> {currentStep.tip}
                </div>

                {/* Progress Dots */}
                <div className="omnis-tutorial-dots" aria-hidden="true">
                  {TUTORIAL_STEPS.map((st, idx) => (
                    <span
                      key={st.id}
                      className={`omnis-tutorial-dot ${idx === stepIndex ? "active" : idx < stepIndex ? "done" : ""}`}
                    />
                  ))}
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <button
                    type="button"
                    className="omnis-btn-subtle"
                    data-testid="tutorial-skip-btn"
                    onClick={finishAndClose}
                    style={{ fontSize: 11.5, padding: "5px 9px" }}
                  >
                    Skip Tour
                  </button>
                  <div style={{ display: "flex", gap: 8 }}>
                    {stepIndex > 0 && (
                      <button
                        type="button"
                        className="btn-glass"
                        data-testid="tutorial-back-btn"
                        onClick={handleBack}
                        style={{ padding: "6px 12px", fontSize: 12 }}
                      >
                        ← Back
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-gold"
                      data-testid="tutorial-next-btn"
                      onClick={handleNext}
                      style={{ padding: "6px 14px", fontSize: 12 }}
                    >
                      {stepIndex === TUTORIAL_STEPS.length - 1 ? "Finish →" : "Next →"}
                    </button>
                  </div>
                </div>
              </motion.div>
            </>
          )}

          {/* PHASE 3: GRAND FINALE WELCOME CARD */}
          {phase === "welcome" && (
            <motion.div
              key="tutorial-welcome-card"
              data-testid="omnis-tutorial-welcome"
              className="glass-panel glass-panel-gold omnis-tutorial-modal"
              initial={{ opacity: 0, y: 18, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.96 }}
              transition={{ duration: 0.3, ease: spatialEase }}
            >
              <div style={{ display: "grid", placeItems: "center", marginBottom: 4 }}>
                <OmnisCore size="dock" stateOverride="SUCCESS" decorative />
              </div>
              <p className="eyebrow" style={{ margin: 0, textAlign: "center", color: "var(--emerald)" }}>
                ✦ TOUR COMPLETE · SYSTEM READY
              </p>
              <h2 style={{ margin: "4px 0 6px", fontSize: 23, textAlign: "center" }}>
                Welcome to OMNIS, {ownerName}!
              </h2>
              <p className="muted" style={{ margin: 0, fontSize: 13.2, lineHeight: 1.6, textAlign: "center" }}>
                Your permanent, local-first Personal Intelligence OS is ready. Your projects, memory, workspace, and
                AI models now live under one roof — <strong>your system, your rules, zero outside eyes</strong>.
              </p>
              <div style={{ display: "flex", justifyContent: "center", gap: 10, marginTop: 12 }}>
                <button
                  type="button"
                  className="btn-gold"
                  data-testid="tutorial-enter-omnis-btn"
                  onClick={finishAndClose}
                >
                  ✦ Enter OMNIS →
                </button>
              </div>
            </motion.div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
