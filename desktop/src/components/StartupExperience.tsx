import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { useCoreStore } from "../state/core-store";
import { OmnisCore } from "./OmnisCore";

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

export function StartupExperience({ forceMode, onComplete }: StartupExperienceProps) {
  const alwaysPlayIntro = useCoreStore((s) => s.alwaysPlayIntro);
  const replayIntroNonce = useCoreStore((s) => s.replayIntroNonce);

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
    const timer = window.setTimeout(finish, 1400);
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

  return (
    <AnimatePresence>
      {mode !== "none" && (
        <motion.div
          className="omnis-startup-overlay"
          data-testid="omnis-startup-overlay"
          data-mode={mode}
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, scale: 1.03, filter: "blur(8px)" }}
          transition={{ duration: 0.52, ease: spatialEase }}
          onClick={mode === "video" ? finish : undefined}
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
            <motion.div
              className="omnis-micro-boot"
              initial={{ opacity: 0, scale: 0.88 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.55, ease: spatialEase }}
            >
              <OmnisCore size="boot" stateOverride="AI_THINKING" ariaLabel="OMNIS activating" />
              <motion.h2
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.18, duration: 0.45, ease: spatialEase }}
              >
                OMNIS
              </motion.h2>
              <motion.p
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ delay: 0.34, duration: 0.4 }}
              >
                Personal Intelligence Environment
              </motion.p>
            </motion.div>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
