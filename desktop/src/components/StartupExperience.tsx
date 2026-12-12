import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { type AwakeningPace, useCoreStore } from "../state/core-store";
import { timeOfDayGreeting } from "./WorkspaceShell";

export type StartupMode = "none" | "video" | "micro";

interface StartupExperienceProps {
  forceMode?: StartupMode;
  onComplete?: () => void;
}

export function resolveStartupMode(alwaysPlayIntro: boolean, pace: AwakeningPace = "cinematic"): StartupMode {
  if (import.meta.env.MODE === "test") return "none";
  if (typeof navigator !== "undefined" && navigator.webdriver) return "none";
  try {
    const seen = localStorage.getItem("omnis.v2.intro_seen") === "1";
    if (!seen || alwaysPlayIntro) return "video";
    if (pace === "instant") return "none";
    return "micro";
  } catch {
    return pace === "instant" ? "none" : "micro";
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
 * OMNIS v2 Awakening & Sleep Lifecycle Experience:
 * - First Launch: Full OMNIS_INTRO.mp4 cinematic video.
 * - Returning Launches: Choreographed 11-stage piece-by-piece Core Awakening
 *   (4.2s Cinematic default, 1.5s Crisp option, or Instant — always skippable via click/Esc).
 * - Graceful Sleep / Shutdown: 1.4s wind-down where rings part and plasma retracts into obsidian black.
 */
export function StartupExperience({ forceMode, onComplete }: StartupExperienceProps) {
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const awakeningPace = useCoreStore((s) => s.awakeningPace);
  const replayIntroNonce = useCoreStore((s) => s.replayIntroNonce);
  const replayAwakeningNonce = useCoreStore((s) => s.replayAwakeningNonce);
  const sleepShuttingDown = useCoreStore((s) => s.sleepShuttingDown);
  const cancelSleepShutdown = useCoreStore((s) => s.cancelSleepShutdown);
  const ownerName = useCoreStore((s) => s.telemetry.ownerName);

  const [mode, setMode] = useState<StartupMode>(() =>
    forceMode !== undefined ? forceMode : resolveStartupMode(alwaysPlayIntro, awakeningPace),
  );

  useEffect(() => {
    if (replayIntroNonce > 0) setMode("video");
  }, [replayIntroNonce]);

  useEffect(() => {
    if (replayAwakeningNonce > 0) setMode("micro");
  }, [replayAwakeningNonce]);

  const finish = () => {
    try {
      localStorage.setItem("omnis.v2.intro_seen", "1");
    } catch {
      // Ignore storage failures
    }
    setMode("none");
    onComplete?.();
  };

  // Scale animation timing cleanly between Cinematic (4.2s) and Crisp (1.5s)
  const scale = awakeningPace === "crisp" ? 0.36 : 1.0;
  const totalMs = awakeningPace === "crisp" ? 1500 : 4200;

  useEffect(() => {
    if (mode !== "micro") return;
    const timer = window.setTimeout(finish, totalMs);
    return () => window.clearTimeout(timer);
  }, [mode, totalMs]);

  useEffect(() => {
    if (mode === "none" && !sleepShuttingDown) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (sleepShuttingDown) cancelSleepShutdown();
        else finish();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mode, sleepShuttingDown]);

  const ownerDisplay = formatName(ownerName ?? "");
  const greeting = `${timeOfDayGreeting()}${ownerDisplay ? `, ${ownerDisplay}` : ""}.`;

  return (
    <>
      <AnimatePresence>
        {mode !== "none" && (
          <motion.div
            className="omnis-startup-overlay"
            data-testid="omnis-startup-overlay"
            data-mode={mode}
            initial={{ opacity: 1 }}
            exit={{ opacity: 0, scale: 1.03, filter: "blur(8px)" }}
            transition={{ duration: 0.55, ease: spatialEase }}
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
                {/* Ambient field activation glow spreading outward across obsidian void */}
                <motion.div
                  className="omnis-boot-flare"
                  initial={{ opacity: 0, scale: 0.08 }}
                  animate={{ opacity: [0, 0.25, 0.92, 0.48], scale: [0.08, 0.48, 1.42, 1.12] }}
                  transition={{ delay: 1.8 * scale, duration: 1.8 * scale, ease: spatialEase }}
                />

                {/* 11-Beat Piece-by-Piece Core Awakening SVG */}
                <svg viewBox="0 0 220 220" width="232" height="232" style={{ overflow: "visible" }} aria-hidden="true">
                  <defs>
                    <radialGradient id="bootPlasmaGrad" cx="50%" cy="50%" r="50%">
                      <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
                      <stop offset="30%" stopColor="#38e8ff" stopOpacity="0.95" />
                      <stop offset="68%" stopColor="#38e8ff" stopOpacity="0.28" />
                      <stop offset="100%" stopColor="#38e8ff" stopOpacity="0" />
                    </radialGradient>
                    <linearGradient id="bootGoldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor="#f8e8b0" />
                      <stop offset="50%" stopColor="#d8b863" />
                      <stop offset="100%" stopColor="#8d6819" />
                    </linearGradient>
                  </defs>

                  {/* Beat 7: Outward energy pulse spreading through locked rings */}
                  <motion.circle
                    cx="110"
                    cy="110"
                    r="62"
                    fill="none"
                    stroke="#38e8ff"
                    strokeWidth="1.6"
                    initial={{ opacity: 0, scale: 0.45 }}
                    animate={{ opacity: [0, 0.85, 0], scale: [0.45, 1.55, 1.82] }}
                    transition={{ delay: 2.35 * scale, duration: 1.05 * scale, ease: spatialEase }}
                    style={{ transformOrigin: "110px 110px" }}
                  />

                  {/* Beat 8-9: Outer celestial orbit + 4 cardinal stars lock into place */}
                  <motion.g
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 1.28, rotate: 34 }}
                    animate={{ opacity: 0.84, scale: 1, rotate: 0 }}
                    transition={{ delay: 2.45 * scale, duration: 0.75 * scale, ease: spatialEase }}
                  >
                    <circle cx="110" cy="110" r="96" fill="none" stroke="url(#bootGoldGrad)" strokeWidth="1.2" strokeOpacity="0.65" />
                    <polygon points="110,8 112,12 116,14 112,16 110,20 108,16 104,14 108,12" fill="#f5df9c" />
                    <polygon points="212,110 208,112 206,116 204,112 200,110 204,108 206,104 208,108" fill="#f5df9c" />
                    <polygon points="110,212 112,208 116,206 112,204 110,200 108,204 104,206 108,208" fill="#f5df9c" />
                    <polygon points="8,110 12,112 14,116 16,112 20,110 16,108 14,104 12,108" fill="#f5df9c" />
                  </motion.g>

                  {/* Beat 5a: Inner Gold Cradle Assembles */}
                  <motion.path
                    d="M 95 149 A 42 42 0 1 1 125 149"
                    fill="none"
                    stroke="url(#bootGoldGrad)"
                    strokeWidth="6.4"
                    strokeLinecap="round"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 1.24, rotate: -30 }}
                    animate={{ opacity: 1, scale: 1, rotate: 0 }}
                    transition={{ delay: 1.05 * scale, duration: 0.65 * scale, ease: spatialEase }}
                  />

                  {/* Beat 5b: Outer + Middle Labyrinth Rings Assemble & Lock Into Place */}
                  <motion.path
                    d="M 94 181 A 73 73 0 1 1 126 181 C 120 172 120 166 126 163 A 57 57 0 0 0 118 54 M 102 54 A 57 57 0 0 0 94 163 C 100 166 100 172 94 181"
                    fill="none"
                    stroke="url(#bootGoldGrad)"
                    strokeWidth="6.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 1.28, rotate: 28 }}
                    animate={{ opacity: 1, scale: 1, rotate: 0 }}
                    transition={{ delay: 1.55 * scale, duration: 0.8 * scale, ease: spatialEase }}
                  />

                  {/* Beat 2-4-6: Tiny Cyan Spark -> Plasma Sphere Growth -> Internal Ignition Surge */}
                  <motion.g
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 0.05 }}
                    animate={{ opacity: [0, 1, 1, 1], scale: [0.05, 0.28, 0.85, 1.14, 1] }}
                    transition={{ duration: 2.3 * scale, times: [0, 0.16, 0.5, 0.82, 1], ease: spatialEase }}
                  >
                    <circle cx="110" cy="110" r="38" fill="url(#bootPlasmaGrad)" />
                    <circle cx="110" cy="110" r="23" fill="#38e8ff" fillOpacity="0.46" stroke="#ccfaff" strokeWidth="1.2" />
                    <circle cx="110" cy="110" r="10" fill="#ffffff" fillOpacity="0.94" />
                  </motion.g>
                </svg>

                {/* Beat 10: OMNIS Wordmark + Personalized Greeting */}
                <motion.h2
                  initial={{ opacity: 0, y: 10, letterSpacing: "0.48em" }}
                  animate={{ opacity: 1, y: 0, letterSpacing: "0.34em" }}
                  transition={{ delay: 2.65 * scale, duration: 0.55 * scale, ease: spatialEase }}
                >
                  OMNIS
                </motion.h2>
                <motion.p
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 0.88, y: 0 }}
                  transition={{ delay: 2.95 * scale, duration: 0.5 * scale, ease: spatialEase }}
                >
                  {greeting}
                </motion.p>

                <button
                  type="button"
                  className="omnis-startup-skip"
                  onClick={(e) => {
                    e.stopPropagation();
                    finish();
                  }}
                >
                  Skip · Esc
                </button>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Graceful 1.4s Sleep / Shutdown Wind-Down Overlay */}
      <AnimatePresence>
        {sleepShuttingDown && (
          <motion.div
            className="omnis-startup-overlay omnis-sleep-overlay"
            data-testid="omnis-sleep-overlay"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.35, ease: spatialEase }}
            onClick={() => useCoreStore.getState().startSleepShutdown()}
          >
            <div className="omnis-micro-boot" aria-label="OMNIS entering sleep">
              <svg viewBox="0 0 220 220" width="210" height="210" style={{ overflow: "visible" }} aria-hidden="true">
                <defs>
                  <linearGradient id="sleepGoldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#f5df9c" />
                    <stop offset="100%" stopColor="#8d6819" />
                  </linearGradient>
                </defs>
                {/* Rings gently separate outward & dim */}
                <motion.path
                  d="M 94 181 A 73 73 0 1 1 126 181 C 120 172 120 166 126 163 A 57 57 0 0 0 118 54 M 102 54 A 57 57 0 0 0 94 163 C 100 166 100 172 94 181"
                  fill="none"
                  stroke="url(#sleepGoldGrad)"
                  strokeWidth="6.4"
                  strokeLinecap="round"
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.9, scale: 1, rotate: 0 }}
                  animate={{ opacity: 0, scale: 1.22, rotate: -18 }}
                  transition={{ duration: 1.05, ease: spatialEase }}
                />
                <motion.path
                  d="M 95 149 A 42 42 0 1 1 125 149"
                  fill="none"
                  stroke="url(#sleepGoldGrad)"
                  strokeWidth="6"
                  strokeLinecap="round"
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.9, scale: 1, rotate: 0 }}
                  animate={{ opacity: 0, scale: 1.15, rotate: 16 }}
                  transition={{ duration: 0.95, ease: spatialEase }}
                />
                {/* Cyan plasma orb retracts smoothly into a vanishing point */}
                <motion.circle
                  cx="110"
                  cy="110"
                  r="24"
                  fill="#38e8ff"
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.9, scale: 1 }}
                  animate={{ opacity: 0, scale: 0.04 }}
                  transition={{ delay: 0.25, duration: 0.95, ease: spatialEase }}
                />
              </svg>
              <motion.p
                initial={{ opacity: 0.8 }}
                animate={{ opacity: 0 }}
                transition={{ delay: 0.35, duration: 0.85, ease: spatialEase }}
              >
                OMNIS entering quiet sleep…
              </motion.p>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
