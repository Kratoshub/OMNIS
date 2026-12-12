import { useEffect, useMemo, useRef } from "react";
import { useCoreStore } from "../state/core-store";

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  isGold: boolean;
  phase: number;
  baseAlpha: number;
}

/**
 * Ultra-subtle, GPU-budgeted Ambient Intelligence Field & Cursor Gravity Layer.
 *
 * - Renders ~36 slow drifting cyan & brushed-gold micro-particles + soft volumetric cursor atmosphere.
 * - Automatically throttles to 16fps during Ollama inference, pauses on document.hidden,
 *   dims to 24% opacity on text-heavy screens, and disables completely in Lite 2D / reduced-motion.
 */
export function AmbientIntelligenceField({ dimmed = false }: { dimmed?: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const graphicsTier = useCoreStore((s) => s.graphicsTier);
  const theme = useCoreStore((s) => s.theme);
  const coreState = useCoreStore((s) => s.coreState);

  const themeRef = useRef(theme);
  const stateRef = useRef(coreState);
  themeRef.current = theme;
  stateRef.current = coreState;

  const prefersReducedMotion = useMemo(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  const enabled =
    import.meta.env.MODE !== "test"
    && graphicsTier !== "lite"
    && !prefersReducedMotion;

  useEffect(() => {
    if (!enabled) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    let width = window.innerWidth;
    let height = window.innerHeight;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);

    const resize = () => {
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const COUNT = 38;
    const particles: Particle[] = Array.from({ length: COUNT }, (_, i) => {
      const angle = (i / COUNT) * Math.PI * 2 + (i % 5) * 0.4;
      const speed = 0.08 + (i % 4) * 0.045;
      return {
        x: ((i * 197.3) % 100) * 0.01 * width,
        y: ((i * 311.7) % 100) * 0.01 * height,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        r: i % 5 === 0 ? 1.85 : 1.25,
        isGold: i % 2 === 0,
        phase: i * 0.73,
        baseAlpha: i % 5 === 0 ? 0.34 : 0.2,
      };
    });

    const pointer = { x: width * 0.5, y: height * 0.45, tx: width * 0.5, ty: height * 0.45, active: false };
    const onPointerMove = (e: PointerEvent) => {
      pointer.tx = e.clientX;
      pointer.ty = e.clientY;
      pointer.active = true;
    };
    const onPointerLeave = () => {
      pointer.active = false;
    };

    window.addEventListener("resize", resize, { passive: true });
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerleave", onPointerLeave, { passive: true });

    let rafId = 0;
    let lastTime = 0;
    let elapsed = 0;

    const frame = (now: number) => {
      rafId = window.requestAnimationFrame(frame);
      if (document.hidden) return;

      const cur = stateRef.current;
      const isThinking =
        cur === "AI_THINKING" || cur === "STREAMING_RESPONSE" || cur === "WORKFLOW_EXECUTION";
      // Strict GPU budget: 30fps idle, 16fps while local Ollama is inferring
      const minInterval = isThinking ? 62 : 33;
      if (now - lastTime < minInterval) return;

      const dt = Math.min((now - lastTime) / 1000, 0.1) || 0.033;
      lastTime = now;
      elapsed += dt;

      pointer.x += (pointer.tx - pointer.x) * 0.08;
      pointer.y += (pointer.ty - pointer.y) * 0.08;

      ctx.clearRect(0, 0, width, height);

      const isLight = themeRef.current === "alabaster";
      const cx = width * 0.5;
      const cy = height * 0.43;

      // 1. Barely-visible breathing volumetric light current around cursor
      if (pointer.active) {
        const grad = ctx.createRadialGradient(pointer.x, pointer.y, 0, pointer.x, pointer.y, 175);
        if (isLight) {
          grad.addColorStop(0, "rgba(8, 137, 163, 0.055)");
          grad.addColorStop(0.55, "rgba(184, 140, 43, 0.032)");
          grad.addColorStop(1, "rgba(184, 140, 43, 0)");
        } else {
          grad.addColorStop(0, "rgba(56, 232, 255, 0.068)");
          grad.addColorStop(0.5, "rgba(216, 184, 99, 0.032)");
          grad.addColorStop(1, "rgba(56, 232, 255, 0)");
        }
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(pointer.x, pointer.y, 175, 0, Math.PI * 2);
        ctx.fill();
      }

      // 2. Update & draw calm drifting intelligence particles + subtle cursor gravity bend
      const speedMult = isThinking ? 1.7 : cur === "MEMORY_RETRIEVAL" ? 1.45 : 1.0;

      for (let i = 0; i < COUNT; i += 1) {
        const p = particles[i];
        // Gentle ambient flow wave
        p.x += (p.vx + Math.sin(elapsed * 0.35 + p.phase) * 0.08) * speedMult;
        p.y += (p.vy + Math.cos(elapsed * 0.28 + p.phase) * 0.08) * speedMult;

        // Subtle cognitive pull toward Core during thinking/streaming
        if (isThinking) {
          const dcx = cx - p.x;
          const dcy = cy - p.y;
          const distCore = Math.hypot(dcx, dcy) || 1;
          if (distCore > 120 && distCore < 520) {
            p.x += (dcx / distCore) * 0.22;
            p.y += (dcy / distCore) * 0.22;
          }
        }

        // Subtle cursor intelligence field reaction (bends smoothly, never erratic)
        let cursorBoost = 0;
        if (pointer.active) {
          const dx = pointer.x - p.x;
          const dy = pointer.y - p.y;
          const dist = Math.hypot(dx, dy);
          if (dist > 14 && dist < 160) {
            const pull = (1 - dist / 160) * 0.34;
            p.x += (dx / dist) * pull;
            p.y += (dy / dist) * pull;
            cursorBoost = (1 - dist / 160) * 0.38;
          }
        }

        // Soft wrap around viewport edges
        if (p.x < -20) p.x = width + 20;
        if (p.x > width + 20) p.x = -20;
        if (p.y < -20) p.y = height + 20;
        if (p.y > height + 20) p.y = -20;

        const pulse = 0.65 + 0.35 * Math.sin(elapsed * 1.15 + p.phase);
        const alpha = Math.min(0.68, (p.baseAlpha * pulse + cursorBoost) * (isLight ? 0.85 : 1));
        const rgb = p.isGold
          ? (isLight ? "156, 117, 30" : "236, 210, 137")
          : (isLight ? "8, 137, 163" : "56, 232, 255");

        ctx.fillStyle = `rgba(${rgb}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r + cursorBoost * 0.9, 0, Math.PI * 2);
        ctx.fill();
      }

      // 3. Whisper-thin gold/cyan energy currents between close neighboring nodes
      ctx.lineWidth = 0.65;
      for (let i = 0; i < COUNT; i += 1) {
        const a = particles[i];
        for (let j = i + 1; j < COUNT; j += 1) {
          const b = particles[j];
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 118) {
            const lineAlpha = (1 - dist / 118) * (isThinking ? 0.095 : 0.055);
            const rgb = a.isGold && b.isGold
              ? (isLight ? "156, 117, 30" : "216, 184, 99")
              : (isLight ? "8, 137, 163" : "56, 232, 255");
            ctx.strokeStyle = `rgba(${rgb}, ${lineAlpha.toFixed(3)})`;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
      }
    };

    rafId = window.requestAnimationFrame(frame);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerleave", onPointerLeave);
    };
  }, [enabled]);

  if (!enabled) return null;

  return (
    <canvas
      ref={canvasRef}
      className={`omnis-ambient-field ${dimmed ? "dimmed" : ""}`}
      data-testid="omnis-ambient-field"
      aria-hidden="true"
    />
  );
}
