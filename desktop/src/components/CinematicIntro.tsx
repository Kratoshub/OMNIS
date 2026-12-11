import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useCoreStore } from "../state/core-store";
import { OmnisCore3D } from "./OmnisCore3D";

export type IntroMode = "none" | "video" | "micro";

interface CinematicIntroProps {
  forceMode?: IntroMode;
  onFinish?: () => void;
}

export function resolveIntroMode(alwaysPlayIntro: boolean): IntroMode {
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

export function CinematicIntro({ forceMode, onFinish }: CinematicIntroProps) {
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const replayIntroNonce = useCoreStore((s) => s.replayIntroNonce);

  const [mode, setMode] = useState<IntroMode>(() =>
    forceMode !== undefined ? forceMode : resolveIntroMode(alwaysPlayIntro),
  );

  // Trigger full MP4 replay when requested from Settings / Core Popover
  useEffect(() => {
    if (replayIntroNonce > 0) {
      setMode("video");
    }
  }, [replayIntroNonce]);

  const finish = () => {
    try {
      localStorage.setItem("omnis.v2.intro_seen", "1");
    } catch {
      // Ignore storage errors
    }
    setMode("none");
    onFinish?.();
  };

  // Micro-boot auto-completes in 1.35s
  useEffect(() => {
    if (mode !== "micro") return;
    const timer = window.setTimeout(finish, 1350);
    return () => window.clearTimeout(timer);
  }, [mode]);

  // Esc key skips intro immediately
  useEffect(() => {
    if (mode === "none") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mode]);

  return (
    <AnimatePresence>
      {mode !== "none" && (
        <motion.div
          className="v2-intro-overlay"
          data-testid="omnis-cinematic-intro"
          data-mode={mode}
          initial={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
          onClick={mode === "video" ? finish : undefined}
        >
          {mode === "video" ? (
            <>
              <video
                className="v2-intro-video"
                src="./omnis-intro.mp4"
                autoPlay
                playsInline
                muted
                onEnded={finish}
                onError={finish}
              />
              <button
                type="button"
                className="v2-intro-skip"
                onClick={(e) => {
                  e.stopPropagation();
                  finish();
                }}
              >
                Skip Intro · Esc
              </button>
            </>
          ) : (
            <motion.div
              className="v2-micro-boot"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
            >
              <OmnisCore3D size="hero" stateOverride="AI_THINKING" ariaLabel="OMNIS waking up" />
              <p className="v2-micro-boot-title">OMNIS</p>
              <p className="v2-micro-boot-sub">Personal Intelligence Operating System</p>
            </motion.div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
