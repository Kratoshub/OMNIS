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

// Exact official OMNIS Middle<->Inner U-turn labyrinth path centered at (110, 110) in viewBox 0 0 220 220
const EXACT_LABYRINTH_PATH =
  "M 93.5 52.3 A 60 60 0 0 0 87.5 165.6 A 9 9 0 0 0 94.3 148.9 A 42 42 0 1 1 125.7 148.9 A 9 9 0 0 0 132.5 165.6 A 60 60 0 0 0 126.5 52.3";

// 18 converging awakening energy motes spiraling into the central singularity
const CONVERGE_MOTES = Array.from({ length: 18 }, (_, i) => {
  const angle = (i / 18) * Math.PI * 2 + (i % 3) * 0.16;
  const dist = 122 + (i % 4) * 28;
  return {
    id: i,
    dx: Math.cos(angle) * dist,
    dy: Math.sin(angle) * dist,
    r: i % 3 === 0 ? 2.4 : 1.55,
    color: i % 2 === 0 ? "#38e8ff" : "#ecd289",
    delay: (i % 6) * 0.085,
  };
});

// 8 orbital champagne-gold luminance sparks drifting outward on Core lock-in
const ORBIT_SPARKS = Array.from({ length: 8 }, (_, i) => {
  const angle = (i / 8) * Math.PI * 2 + Math.PI / 8;
  return {
    id: i,
    dx: Math.cos(angle) * 116,
    dy: Math.sin(angle) * 116,
    r: i % 2 === 0 ? 2.1 : 1.4,
    color: i % 2 === 0 ? "#f7e4a4" : "#38e8ff",
    delay: 2.45 + (i % 4) * 0.07,
  };
});

/**
 * OMNIS v2 Awakening & Sleep Lifecycle Experience:
 * - First Launch: Full OMNIS_INTRO.mp4 cinematic video.
 * - Returning Launches: Transistive 4.8s piece-by-piece Core Awakening
 *   (converging particles -> cyan singularity -> plasma filaments -> liquid-gold labyrinth draw ->
 *    360° outer frame lock -> dual cyan/gold shockwaves -> celestial stars -> greeting -> seamless veil dissolve).
 * - Graceful Sleep / Shutdown: 2.8s multi-stage deceleration wind-down into pure obsidian black.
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

  // Scale choreographed timeline cleanly between Cinematic (4.8s) and Crisp (1.8s)
  const scale = awakeningPace === "crisp" ? 0.375 : 1.0;
  const totalMs = awakeningPace === "crisp" ? 1800 : 4800;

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
            exit={{ opacity: 0, scale: 1.04, filter: "blur(10px)" }}
            transition={{ duration: 0.85, ease: spatialEase }}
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
                {/* Whispered obsidian precision grid emerging behind the awakening Core */}
                <motion.div
                  className="omnis-boot-grid-veil"
                  initial={{ opacity: 0, scale: 0.96 }}
                  animate={{ opacity: [0, 0.72, 1, 0.85], scale: [0.96, 1, 1.02, 1] }}
                  transition={{ delay: 0.6 * scale, duration: 3.4 * scale, times: [0, 0.35, 0.72, 1], ease: spatialEase }}
                />

                {/* Volumetric atmospheric cyan-gold nebula bloom */}
                <motion.div
                  className="omnis-boot-flare"
                  initial={{ opacity: 0, scale: 0.14 }}
                  animate={{ opacity: [0, 0.42, 0.98, 0.62], scale: [0.14, 0.72, 1.48, 1.15] }}
                  transition={{ delay: 0.35 * scale, duration: 3.2 * scale, times: [0, 0.25, 0.68, 1], ease: spatialEase }}
                />

                {/* Optical horizontal anamorphic cyan-gold ignition streak */}
                <motion.div
                  className="omnis-boot-anamorphic"
                  initial={{ opacity: 0, scaleX: 0.04 }}
                  animate={{ opacity: [0, 0.9, 0.45, 0], scaleX: [0.04, 1.05, 1.28, 0.7] }}
                  transition={{ delay: 1.05 * scale, duration: 1.85 * scale, times: [0, 0.28, 0.65, 1], ease: spatialEase }}
                />

                {/* Transistive Multi-Layered Exact Official OMNIS Awakening Emblem */}
                <svg viewBox="0 0 220 220" width="268" height="268" style={{ overflow: "visible", position: "relative", zIndex: 2 }} aria-hidden="true">
                  <defs>
                    <radialGradient id="bootPlasmaGrad" cx="50%" cy="50%" r="50%">
                      <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
                      <stop offset="28%" stopColor="#38e8ff" stopOpacity="0.96" />
                      <stop offset="68%" stopColor="#38e8ff" stopOpacity="0.32" />
                      <stop offset="100%" stopColor="#38e8ff" stopOpacity="0" />
                    </radialGradient>
                    <radialGradient id="bootOrbCore" cx="38%" cy="34%" r="64%">
                      <stop offset="0%" stopColor="#f0feff" stopOpacity="1" />
                      <stop offset="34%" stopColor="#38e8ff" stopOpacity="0.92" />
                      <stop offset="84%" stopColor="#043347" stopOpacity="0.96" />
                      <stop offset="100%" stopColor="#38e8ff" stopOpacity="0.82" />
                    </radialGradient>
                    <linearGradient id="bootGoldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor="#fcf0ca" />
                      <stop offset="48%" stopColor="#d8b863" />
                      <stop offset="100%" stopColor="#8d6819" />
                    </linearGradient>
                    <filter id="bootGlow" x="-35%" y="-35%" width="170%" height="170%">
                      <feGaussianBlur stdDeviation="3.2" result="blur" />
                      <feMerge>
                        <feMergeNode in="blur" />
                        <feMergeNode in="SourceGraphic" />
                      </feMerge>
                    </filter>
                  </defs>

                  {/* Subtle dashed orbital calibration ring materializing behind emblem */}
                  <motion.circle
                    cx="110"
                    cy="110"
                    r="112"
                    fill="none"
                    stroke="rgba(56, 232, 255, 0.26)"
                    strokeWidth="0.85"
                    strokeDasharray="3 7"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, rotate: -40, scale: 0.84 }}
                    animate={{ opacity: [0, 0.65, 0.35], rotate: 24, scale: [0.84, 1.02, 1] }}
                    transition={{ delay: 0.7 * scale, duration: 2.8 * scale, times: [0, 0.55, 1], ease: spatialEase }}
                  />

                  {/* Stage 1: 18 dormant energy motes spiraling inward into the singularity */}
                  {CONVERGE_MOTES.map((m) => (
                    <motion.circle
                      key={m.id}
                      cx="110"
                      cy="110"
                      r={m.r}
                      fill={m.color}
                      initial={{ x: m.dx, y: m.dy, opacity: 0, scale: 0.6 }}
                      animate={{
                        x: [m.dx, m.dx * 0.42, 0],
                        y: [m.dy, m.dy * 0.42, 0],
                        opacity: [0, 0.92, 0],
                        scale: [0.6, 1.15, 0.25],
                      }}
                      transition={{
                        delay: m.delay * scale,
                        duration: 1.45 * scale,
                        times: [0, 0.48, 1],
                        ease: spatialEase,
                      }}
                    />
                  ))}

                  {/* Stage 6: Dual staggered cyan & champagne-gold shockwave ignition rings + orbital sparks */}
                  <motion.circle
                    cx="110"
                    cy="110"
                    r="56"
                    fill="none"
                    stroke="#38e8ff"
                    strokeWidth="1.7"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 0.35 }}
                    animate={{ opacity: [0, 0.92, 0], scale: [0.35, 1.68, 2.15] }}
                    transition={{ delay: 2.35 * scale, duration: 1.35 * scale, times: [0, 0.3, 1], ease: spatialEase }}
                  />
                  <motion.circle
                    cx="110"
                    cy="110"
                    r="66"
                    fill="none"
                    stroke="#ecd289"
                    strokeWidth="1.25"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 0.5 }}
                    animate={{ opacity: [0, 0.78, 0], scale: [0.5, 1.55, 1.98] }}
                    transition={{ delay: 2.62 * scale, duration: 1.25 * scale, times: [0, 0.32, 1], ease: spatialEase }}
                  />
                  {ORBIT_SPARKS.map((s) => (
                    <motion.circle
                      key={`spark-${s.id}`}
                      cx="110"
                      cy="110"
                      r={s.r}
                      fill={s.color}
                      initial={{ x: s.dx * 0.55, y: s.dy * 0.55, opacity: 0 }}
                      animate={{
                        x: [s.dx * 0.55, s.dx, s.dx * 1.18],
                        y: [s.dy * 0.55, s.dy, s.dy * 1.18],
                        opacity: [0, 0.92, 0.35],
                      }}
                      transition={{
                        delay: s.delay * scale,
                        duration: 1.35 * scale,
                        times: [0, 0.55, 1],
                        ease: spatialEase,
                      }}
                    />
                  ))}

                  {/* Stage 7: Outer Celestial Orbit & 4 Cardinal Diamond Stars locking into place */}
                  <motion.g
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 1.24, rotate: 30 }}
                    animate={{ opacity: 0.9, scale: 1, rotate: 0 }}
                    transition={{ delay: 2.45 * scale, duration: 0.9 * scale, ease: spatialEase }}
                  >
                    <circle cx="110" cy="110" r="95" fill="none" stroke="url(#bootGoldGrad)" strokeWidth="1.25" strokeOpacity="0.72" />
                    <polygon points="110,9 112,13 116,15 112,17 110,21 108,17 104,15 108,13" fill="#f7e4a4" />
                    <polygon points="211,110 207,112 205,116 203,112 199,110 203,108 205,104 207,108" fill="#f7e4a4" />
                    <polygon points="110,211 112,207 116,205 112,203 110,199 108,203 104,205 108,207" fill="#f7e4a4" />
                    <polygon points="9,110 13,112 15,116 17,112 21,110 17,108 15,104 13,108" fill="#f7e4a4" />
                  </motion.g>

                  {/* Stage 4: Exact Continuous Middle<->Inner U-Turn Labyrinth drawing in liquid gold */}
                  <motion.g
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ scale: 1.15, rotate: -16, opacity: 0 }}
                    animate={{ scale: 1, rotate: 0, opacity: 1 }}
                    transition={{ delay: 1.0 * scale, duration: 1.2 * scale, ease: spatialEase }}
                  >
                    <motion.path
                      d={EXACT_LABYRINTH_PATH}
                      fill="none"
                      stroke="url(#bootGoldGrad)"
                      strokeWidth="6.8"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      initial={{ pathLength: 0 }}
                      animate={{ pathLength: 1 }}
                      transition={{ delay: 1.0 * scale, duration: 1.3 * scale, ease: spatialEase }}
                    />
                  </motion.g>

                  {/* Stage 5: Exact Unbroken 360-Degree Closed Outer Gold Frame locking around emblem */}
                  <motion.g
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ scale: 1.2, rotate: 20, opacity: 0 }}
                    animate={{ scale: 1, rotate: 0, opacity: 1 }}
                    transition={{ delay: 1.65 * scale, duration: 0.95 * scale, ease: spatialEase }}
                  >
                    <motion.circle
                      cx="110"
                      cy="110"
                      r="76"
                      fill="none"
                      stroke="url(#bootGoldGrad)"
                      strokeWidth="7.0"
                      strokeLinecap="round"
                      initial={{ pathLength: 0 }}
                      animate={{ pathLength: 1 }}
                      transition={{ delay: 1.65 * scale, duration: 1.05 * scale, ease: spatialEase }}
                    />
                  </motion.g>

                  {/* Stage 2-3: Cyan Singularity Spark -> Radiant Plasma Sphere -> Dual Rotating Filaments */}
                  <motion.g
                    filter="url(#bootGlow)"
                    style={{ transformOrigin: "110px 110px" }}
                    initial={{ opacity: 0, scale: 0.08 }}
                    animate={{
                      opacity: [0, 0.95, 1, 1, 1],
                      scale: [0.08, 0.34, 0.92, 1.12, 1],
                    }}
                    transition={{
                      delay: 0.18 * scale,
                      duration: 2.25 * scale,
                      times: [0, 0.16, 0.52, 0.82, 1],
                      ease: spatialEase,
                    }}
                  >
                    <circle cx="110" cy="110" r="38" fill="url(#bootPlasmaGrad)" />
                    <circle cx="110" cy="110" r="24" fill="url(#bootOrbCore)" stroke="#92f4ff" strokeWidth="1.4" />
                    <motion.g
                      style={{ transformOrigin: "110px 110px" }}
                      animate={{ rotate: 360 }}
                      transition={{ duration: 4.2, repeat: Infinity, ease: "linear" }}
                    >
                      <path d="M 92 106 C 100 93, 118 92, 128 105" fill="none" stroke="#ebfeff" strokeWidth="1.8" strokeLinecap="round" strokeOpacity="0.9" />
                      <path d="M 94 118 C 104 128, 120 124, 127 112" fill="none" stroke="#38e8ff" strokeWidth="1.6" strokeLinecap="round" strokeOpacity="0.92" />
                    </motion.g>
                    <motion.g
                      style={{ transformOrigin: "110px 110px" }}
                      animate={{ rotate: -360 }}
                      transition={{ duration: 6.4, repeat: Infinity, ease: "linear" }}
                    >
                      <path d="M 100 99 C 108 110, 114 109, 122 121" fill="none" stroke="#ffffff" strokeWidth="1.25" strokeLinecap="round" strokeOpacity="0.64" />
                    </motion.g>
                    <circle cx="110" cy="110" r="8" fill="#ffffff" fillOpacity="0.35" />
                    <ellipse cx="102" cy="100" rx="6.5" ry="3.5" transform="rotate(-26 102 100)" fill="#ffffff" fillOpacity="0.64" />
                  </motion.g>
                </svg>

                {/* Stage 8: Wordmark, Greeting & Quiet Ready Whisper */}
                <motion.h2
                  style={{ position: "relative", zIndex: 2 }}
                  initial={{ opacity: 0, y: 12, letterSpacing: "0.52em" }}
                  animate={{ opacity: 1, y: 0, letterSpacing: "0.34em" }}
                  transition={{ delay: 2.9 * scale, duration: 0.7 * scale, ease: spatialEase }}
                >
                  OMNIS
                </motion.h2>
                <motion.p
                  style={{
                    position: "relative",
                    zIndex: 2,
                    fontSize: 15.5,
                    letterSpacing: "0.02em",
                    textTransform: "none",
                    color: "#E8EDF4",
                    marginBottom: 2,
                  }}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 0.94, y: 0 }}
                  transition={{ delay: 3.2 * scale, duration: 0.6 * scale, ease: spatialEase }}
                >
                  {greeting}
                </motion.p>
                <motion.span
                  className="eyebrow"
                  style={{ position: "relative", zIndex: 2, opacity: 0.7, fontSize: 9.5 }}
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 0.72 }}
                  transition={{ delay: 3.5 * scale, duration: 0.55 * scale }}
                >
                  INTELLIGENCE CORE ONLINE
                </motion.span>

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

      {/* Graceful 3.2s Multi-Stage Sleep / Shutdown Wind-Down Overlay */}
      <AnimatePresence>
        {sleepShuttingDown && (
          <motion.div
            className="omnis-startup-overlay omnis-sleep-overlay"
            data-testid="omnis-sleep-overlay"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.65, ease: spatialEase }}
            onClick={() => useCoreStore.getState().startSleepShutdown()}
          >
            <div className="omnis-micro-boot" aria-label="OMNIS entering sleep">
              {/* Ambient aura softly dimming into obsidian darkness */}
              <motion.div
                className="omnis-boot-flare"
                initial={{ opacity: 0.62, scale: 1.08 }}
                animate={{ opacity: 0, scale: 0.2 }}
                transition={{ duration: 2.75, ease: spatialEase }}
              />

              <svg viewBox="0 0 220 220" width="248" height="248" style={{ overflow: "visible", position: "relative", zIndex: 2 }} aria-hidden="true">
                <defs>
                  <radialGradient id="sleepPlasmaGrad" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stopColor="#ffffff" stopOpacity="0.98" />
                    <stop offset="35%" stopColor="#38e8ff" stopOpacity="0.9" />
                    <stop offset="100%" stopColor="#38e8ff" stopOpacity="0" />
                  </radialGradient>
                  <linearGradient id="sleepGoldGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#f7e4a4" />
                    <stop offset="100%" stopColor="#8d6819" />
                  </linearGradient>
                </defs>

                {/* Calm cyan farewell horizon ripple */}
                <motion.circle
                  cx="110"
                  cy="110"
                  r="48"
                  fill="none"
                  stroke="#38e8ff"
                  strokeWidth="1.2"
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.52, scale: 0.85 }}
                  animate={{ opacity: 0, scale: 1.78 }}
                  transition={{ delay: 0.25, duration: 1.85, ease: spatialEase }}
                />

                {/* Outer celestial orbit & 4 cardinal stars gently drifting outward & dissolving */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.72, scale: 1, rotate: 0 }}
                  animate={{ opacity: 0, scale: 1.18, rotate: -18 }}
                  transition={{ delay: 0.2, duration: 1.65, ease: spatialEase }}
                >
                  <circle cx="110" cy="110" r="95" fill="none" stroke="url(#sleepGoldGrad)" strokeWidth="1.15" />
                  <polygon points="110,9 112,13 116,15 112,17 110,21 108,17 104,15 108,13" fill="#f7e4a4" />
                  <polygon points="211,110 207,112 205,116 203,112 199,110 203,108 205,104 207,108" fill="#f7e4a4" />
                  <polygon points="110,211 112,207 116,205 112,203 110,199 108,203 104,205 108,207" fill="#f7e4a4" />
                  <polygon points="9,110 13,112 15,116 17,112 21,110 17,108 15,104 13,108" fill="#f7e4a4" />
                </motion.g>

                {/* Exact 360-degree closed outer ring softly parting outward */}
                <motion.circle
                  cx="110"
                  cy="110"
                  r="76"
                  fill="none"
                  stroke="url(#sleepGoldGrad)"
                  strokeWidth="6.8"
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.94, scale: 1, rotate: 0 }}
                  animate={{ opacity: 0, scale: 1.2, rotate: 16 }}
                  transition={{ delay: 0.45, duration: 1.75, ease: spatialEase }}
                />

                {/* Exact Middle<->Inner U-turn labyrinth slowly unwinding into liquid gold */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.94, scale: 1, rotate: 0 }}
                  animate={{ opacity: 0, scale: 1.18, rotate: -16 }}
                  transition={{ delay: 0.75, duration: 1.75, ease: spatialEase }}
                >
                  <motion.path
                    d={EXACT_LABYRINTH_PATH}
                    fill="none"
                    stroke="url(#sleepGoldGrad)"
                    strokeWidth="6.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    initial={{ pathLength: 1 }}
                    animate={{ pathLength: 0 }}
                    transition={{ delay: 0.7, duration: 1.65, ease: spatialEase }}
                  />
                </motion.g>

                {/* Cyan plasma orb gently compressing into a serene fading spark */}
                <motion.g
                  style={{ transformOrigin: "110px 110px" }}
                  initial={{ opacity: 0.98, scale: 1 }}
                  animate={{ opacity: [0.98, 0.88, 0.52, 0], scale: [1, 0.72, 0.16, 0.02] }}
                  transition={{ delay: 1.05, duration: 1.95, times: [0, 0.42, 0.82, 1], ease: spatialEase }}
                >
                  <circle cx="110" cy="110" r="36" fill="url(#sleepPlasmaGrad)" />
                  <circle cx="110" cy="110" r="20" fill="#38e8ff" fillOpacity="0.72" />
                  <circle cx="110" cy="110" r="7.5" fill="#ffffff" />
                </motion.g>
              </svg>

              <motion.p
                style={{
                  position: "relative",
                  zIndex: 2,
                  fontSize: 14,
                  letterSpacing: "0.06em",
                  textTransform: "none",
                  color: "#A8B4C7",
                }}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: [0, 0.92, 0.84, 0], y: [6, 0, 0, -4] }}
                transition={{ duration: 2.95, times: [0, 0.2, 0.76, 1], ease: spatialEase }}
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
