import { type CSSProperties, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { spatialEase } from "../motion";
import { CORE_COLOR_LEGEND, CORE_STATE_META, useCoreStore } from "../state/core-store";

function routePresenceLabel(pathname: string): { label: string; detail: string } {
  if (pathname === "/" || pathname === "") {
    return { label: "Ambient", detail: "OMNIS is awake, calm, and ready." };
  }
  if (pathname.startsWith("/workspace") || pathname.startsWith("/chat")) {
    return { label: "Observing Chat", detail: "Tracking conversation, project context, and live replies." };
  }
  if (pathname.startsWith("/workflows")) {
    return { label: "Monitoring Pipeline", detail: "Watching build stages, verification gates, and live previews." };
  }
  if (pathname.startsWith("/brain") || pathname.startsWith("/projects")) {
    return { label: "Mapping Architecture", detail: "Understanding repository architecture, dependencies, and health." };
  }
  if (pathname.startsWith("/memory")) {
    return { label: "Observing Recall", detail: "Indexing grounded memories, decisions, and knowledge links." };
  }
  if (pathname.startsWith("/models")) {
    return { label: "Monitoring Engines", detail: "Tracking local Ollama models, hardware headroom, and routing." };
  }
  if (pathname.startsWith("/google")) {
    return { label: "Observing Google", detail: "Keeping emails, docs, schedule, and approvals private & synced." };
  }
  if (pathname.startsWith("/activity")) {
    return { label: "Tracking Events", detail: "Monitoring background tasks, approvals, and system events." };
  }
  if (pathname.startsWith("/settings")) {
    return { label: "Standing By", detail: "Ready to apply appearance, privacy, or engine changes." };
  }
  return { label: "Observing", detail: "OMNIS is awake and attuned to your active view." };
}

export function CorePresenceHud() {
  const location = useLocation();
  const navigate = useNavigate();

  const coreState = useCoreStore((s) => s.coreState);
  const coreDetail = useCoreStore((s) => s.coreDetail);
  const setCoreState = useCoreStore((s) => s.setCoreState);
  const telemetry = useCoreStore((s) => s.telemetry);

  const [guideOpen, setGuideOpen] = useState(false);
  const [dismissedAlertKey, setDismissedAlertKey] = useState("");
  const anchorRef = useRef<HTMLDivElement>(null);

  const coreMeta = CORE_STATE_META[coreState] ?? CORE_STATE_META.IDLE;
  const routeCtx = routePresenceLabel(location.pathname);

  const isHome = location.pathname === "/" || location.pathname === "";
  const isErrorState = coreState === "ERROR";
  const isApprovalState = coreState === "AWAITING_APPROVAL";
  const alertKey = `${coreState}:${coreDetail}`;

  // Automatically clear dismissal whenever a new error arrives
  useEffect(() => {
    if (!isErrorState) {
      setDismissedAlertKey("");
    }
  }, [isErrorState]);

  // Close popover cleanly on route navigation so it never obscures the next screen
  useEffect(() => {
    setGuideOpen(false);
  }, [location.pathname]);

  // Only auto-open the recovery card on Home during Crimson Red ERROR (never cover tabs/buttons on subpages)
  const autoOpenAlert = isHome && isErrorState && dismissedAlertKey !== alertKey;
  const isExpanded = guideOpen || autoOpenAlert;

  // Click-outside or Escape dismisses the popover cleanly
  useEffect(() => {
    if (!isExpanded) return;
    const onPointerDown = (e: PointerEvent) => {
      if (anchorRef.current && !anchorRef.current.contains(e.target as Node)) {
        setGuideOpen(false);
        if (isErrorState) setDismissedAlertKey(alertKey);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setGuideOpen(false);
        if (isErrorState) setDismissedAlertKey(alertKey);
      }
    };
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isExpanded, isErrorState, alertKey]);

  const displayLabel = coreState === "IDLE" ? routeCtx.label : coreMeta.label;
  const liveReason =
    coreState === "IDLE"
      ? routeCtx.detail
      : (coreDetail || "").trim() || coreMeta.description;

  const liveRecoveryStep = isErrorState
    ? !telemetry.ollamaReachable
      ? "Local Ollama engine appears offline. Start Ollama on your device, switch to Hybrid/Online mode, or click Stabilize Core."
      : coreMeta.guidance
    : coreMeta.guidance;

  const handleToggle = () => {
    if (isExpanded) {
      setGuideOpen(false);
      if (isErrorState) setDismissedAlertKey(alertKey);
    } else {
      setGuideOpen(true);
    }
  };

  return (
    <div ref={anchorRef} className="omnis-presence-anchor" data-testid="global-core-presence-hud">
      <button
        type="button"
        className={`omnis-presence-pill is-${coreState.toLowerCase()}`}
        style={{ "--core-accent": coreMeta.accent } as CSSProperties}
        onClick={handleToggle}
        title="Click to see why the OMNIS Core is this colour and how to stabilize it"
      >
        <span
          className="omnis-core-status-dot"
          style={{ background: coreMeta.accent, boxShadow: `0 0 8px ${coreMeta.accent}` }}
        />
        <span className="omnis-core-status-color">{coreMeta.colorName}</span>
        <span className="omnis-intel-sep">·</span>
        <span className="omnis-core-status-label">{displayLabel}</span>
        <span className="omnis-core-status-caret">{isExpanded ? "▴" : "▾"}</span>
      </button>

      <AnimatePresence>
        {isExpanded && (
          <motion.div
            className={`glass-panel omnis-core-status-card omnis-presence-popover ${
              isErrorState ? "is-error" : isApprovalState ? "is-approval" : ""
            }`}
            data-testid="home-core-colour-guide"
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.98 }}
            transition={{ duration: 0.18, ease: spatialEase }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5, fontWeight: 600 }}>
                <span
                  className="omnis-core-status-dot"
                  style={{ background: coreMeta.accent, boxShadow: `0 0 8px ${coreMeta.accent}` }}
                />
                <span>
                  {coreMeta.colorName} · {displayLabel}
                </span>
              </div>
              <button
                type="button"
                className="omnis-topbar-action-btn"
                style={{ padding: "2px 7px" }}
                onClick={handleToggle}
                aria-label="Close Core colour guide"
              >
                ×
              </button>
            </div>

            <div className="omnis-core-guide-rows">
              <div>
                <span className="omnis-core-guide-key">Why {coreMeta.colorName}:</span>{" "}
                <span>{isErrorState && coreDetail ? `${coreDetail} — ${coreMeta.why}` : coreMeta.why}</span>
              </div>
              <div>
                <span className="omnis-core-guide-key">What OMNIS is doing:</span>{" "}
                <span>{liveReason}</span>
              </div>
              <div>
                <span className="omnis-core-guide-key">
                  {isErrorState ? "How to stabilize OMNIS:" : "Recommended step:"}
                </span>{" "}
                <span>{liveRecoveryStep}</span>
              </div>
            </div>

            {(isErrorState || isApprovalState) && (
              <div className="omnis-core-guide-actions">
                {isErrorState && (
                  <>
                    <button
                      type="button"
                      className="btn-gold"
                      style={{ padding: "5px 12px", fontSize: 11.5 }}
                      onClick={() => {
                        setCoreState("IDLE", "OMNIS Core stabilized and ready.");
                        setGuideOpen(false);
                        setDismissedAlertKey("");
                      }}
                    >
                      ✦ Stabilize Core
                    </button>
                    {!telemetry.ollamaReachable && (
                      <button
                        type="button"
                        className="btn-glass"
                        style={{ padding: "5px 12px", fontSize: 11.5 }}
                        onClick={() => {
                          setGuideOpen(false);
                          setDismissedAlertKey(alertKey);
                          navigate("/models");
                        }}
                      >
                        Check Local Engine
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-glass"
                      style={{ padding: "5px 12px", fontSize: 11.5 }}
                      onClick={() => {
                        setGuideOpen(false);
                        setDismissedAlertKey(alertKey);
                        navigate("/activity");
                      }}
                    >
                      Inspect Activity
                    </button>
                  </>
                )}
                {isApprovalState && (
                  <>
                    <button
                      type="button"
                      className="btn-gold"
                      style={{ padding: "5px 12px", fontSize: 11.5 }}
                      onClick={() => {
                        setGuideOpen(false);
                        setDismissedAlertKey(alertKey);
                        navigate(liveReason.toLowerCase().includes("google") || liveReason.toLowerCase().includes("reply") ? "/google" : "/activity");
                      }}
                    >
                      Review Pending Approval →
                    </button>
                    <button
                      type="button"
                      className="btn-glass"
                      style={{ padding: "5px 12px", fontSize: 11.5 }}
                      onClick={() => {
                        setCoreState("IDLE");
                        setGuideOpen(false);
                      }}
                    >
                      Clear Status
                    </button>
                  </>
                )}
              </div>
            )}

            <div className="omnis-core-legend">
              {CORE_COLOR_LEGEND.map((item) => (
                <span key={item.colorName} className="omnis-core-legend-item" title={item.meaning}>
                  <span className="omnis-core-legend-dot" style={{ background: item.hex }} />
                  <strong>{item.colorName}:</strong> {item.meaning}
                </span>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
