import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { useCoreStore } from "../state/core-store";
import { timeOfDayGreeting } from "./WorkspaceShell";

export type StartupMode = "none" | "video" | "micro";

interface StartupExperienceProps {
  forceMode?: StartupMode;
  onComplete?: () => void;
}

export function resolveStartupMode(alwaysPlayIntro: boolean): StartupMode {
  if (import.meta.env.MODE === "test") return "none";
  if (typeof navigator !== "undefined" && navigator.webdriver) return "none";
  try {
    const seen = localStorage.getItem("omnis.v2.intro_seen") === "1";
    if (!seen || alwaysPlayIntro) return "video";
    return "micro";
  } catch {
    return "micro";
  }
}

function formatName(raw: string): string {
  const clean = raw.trim();
  if (!clean) return "";
  if (clean === clean.toUpperCase() && /[A-Z]/.test(clean)) {
    return clean.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
  }
  return clean;
}

/**
 * Two-Tier OMNIS v2 Awakening Startup Experience:
 * - First Launch: Full OMNIS_INTRO.mp4 cinematic video.
 * - Returning Launches: Iconic 1.45s Core Awakening sequence
 *   (cyan spark -> plasma orb -> gold labyrinth locks in -> ignition wave -> workspace reveal).
 */
export function StartupExperience({ forceMode, onComplete }: StartupExperienceProps) {
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const replayIntroNonce = useCoreStore((s) => s.replayIntroNonce);
  const ownerName = useCoreStore((s) => s.telemetry.ownerName);

  const [mode, setMode] = useState<StartupMode>(() =>
    forceMode !== undefined ? forceMode : resolveStartupMode(alwaysPlayIntro),
  );

  useEffect(() => {
    if (replayIntroNonce > 0) setMode("video");
  }, [replayIntroNonce]);

  const finish = () => {
    try {
      localStorage.setItem("omnis.v2.intro_seen", "1");
    } catch {
      // Ignore storage failures
    }
    setMode("none");
    onComplete?.();
  };

  useEffect(() => {
    if (mode !== "micro") return;
    const timer = window.setTimeout(finish, 1450);
    return () => window.clearTimeout(timer);
  }, [mode]);

  useEffect(() => {
    if (mode === "none") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mode]);

  const ownerDisplay = formatName(ownerName ?? "");
  const greeting = `${timeOfDayGreeting()}${ownerDisplay ? `, ${ownerDisplay}` : ""}.`;

  return (
    <AnimatePresence>
      {mode !== "none" && (
        <motion.div
          className="omnis-startup-overlay"
          data-testid="omnis-startup-overlay"
          data-mode={mode}
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, scale: 1.03, filter: "blur(8px)" }}
          transition={{ duration: 0.48, ease: spatialEase }}
          onClick={finish}
        >
          {mode === "video" ? (
            <>
              <video
                className="omnis-startup-video"
                src="./omnis-intro.mp4"
                autoPlay
                playsInline
                muted
                onEnded={finish}
                onError={finish}
              />
              <button
                type="button"
                className="omnis-startup-skip"
                onClick={(e) => {
                  e.stopPropagation();
                  finish();
                }}
              >
                Skip Intro · Esc
              </button>
            </>
          ) : (
            <div className="omnis-micro-boot" aria-label="OMNIS awakening">
              {/* Stage 4: Ambient ignition glow wave spreading outward */}
              <motion.div
                className="omnis-boot-flare"
                initial={{ opacity: 0, scale: 0.12 }}
                animate={{ opacity: [0, 0.9, 0.35], scale: [0.12, 1.32, 1.08] }}
                transition={{ delay: 0.56, duration: 0.82, ease: spatialEase }}
              />

              {/* Choreographed SVG Awakening Sequence: Spark -> Plasma -> Gold Labyrinth Lock */}
              <svg viewBox="0 0 220 220" width="216" height="216" style={{ overflow: "visible" }} aria-hidden="true">
                <defs>
                  <radialGradient id="bootPlasmaGrad" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
                    <stop offset="32%" stopColor="#38e8ff" stopOpacity="0.94" />
                    <stop offset="70%" stopColor="#38e8ff" stopOpacity="0.28" />
                    <stop offset="100%" stopColor="#38e8ff" stopOpacity="0" />
                  </radialGradient>
                  <linearGradient id="bootGoldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#f7e5ab" />
                    <stop offset="50%" stopColor="#d8b863" />
                    <stop offset="100%" stopColor="#8d6819" />
                  </linearGradient>
                </defs>

                {/* Outer Celestial Orbit forming */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0, scale: 1.24, rotate: 28 }}
                  animate={{ opacity: 0.8, scale: 1, rotate: 0 }}
                  transition={{ delay: 0.42, duration: 0.58, ease: spatialEase }}
                >
                  <circle cx="110" cy="110" r="96" fill="none" stroke="url(#bootGoldGrad)" strokeWidth="1.2" strokeOpacity="0.65" />
                  <polygon points="110,8 112,12 116,14 112,16 110,20 108,16 104,14 108,12" fill="#f5df9c" />
                  <polygon points="212,110 208,112 206,116 204,112 200,110 204,108 206,104 208,108" fill="#f5df9c" />
                  <polygon points="110,212 112,208 116,206 112,204 110,200 108,204 104,206 108,208" fill="#f5df9c" />
                  <polygon points="8,110 12,112 14,116 16,112 20,110 16,108 14,104 12,108" fill="#f5df9c" />
                </motion.g>

                {/* Stage 2: Gold Labyrinth Rings rotating & locking into place */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  fill="none"
                  stroke="url(#bootGoldGrad)"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  initial={{ opacity: 0, scale: 1.2, rotate: -26 }}
                  animate={{ opacity: 1, scale: 1, rotate: 0 }}
                  transition={{ delay: 0.24, duration: 0.58, ease: spatialEase }}
                >
                  <path
                    d="M 94 181 A 73 73 0 1 1 126 181 C 120 172 120 166 126 163 A 57 57 0 0 0 118 54 M 102 54 A 57 57 0 0 0 94 163 C 100 166 100 172 94 181"
                    strokeWidth="6.8"
                  />
                  <path d="M 95 149 A 42 42 0 1 1 125 149" strokeWidth="6.4" />
                </motion.g>

                {/* Stage 1 -> 3: Tiny cyan spark expanding into living plasma orb -> ignition flash */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0, scale: 0.08 }}
                  animate={{ opacity: 1, scale: [0.08, 0.72, 1.12, 1] }}
                  transition={{ duration: 0.85, times: [0, 0.35, 0.78, 1], ease: spatialEase }}
                >
                  <circle cx="110" cy="110" r="38" fill="url(#bootPlasmaGrad)" />
                  <circle cx="110" cy="110" r="22" fill="#38e8ff" fillOpacity="0.48" stroke="#c8fbff" strokeWidth="1.2" />
                  <circle cx="110" cy="110" r="10" fill="#ffffff" fillOpacity="0.92" />
                </motion.g>
              </svg>

              <motion.h2
                initial={{ opacity: 0, y: 10, letterSpacing: "0.46em" }}
                animate={{ opacity: 1, y: 0, letterSpacing: "0.34em" }}
                transition={{ delay: 0.58, duration: 0.45, ease: spatialEase }}
              >
                OMNIS
              </motion.h2>
              <motion.p
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 0.85, y: 0 }}
                transition={{ delay: 0.72, duration: 0.42, ease: spatialEase }}
              >
                {greeting}
              </motion.p>
            </div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
