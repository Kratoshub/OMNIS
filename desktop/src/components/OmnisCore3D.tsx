import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { CORE_STATE_META, type CoreState, useCoreStore } from "../state/core-store";

interface OmnisCore3DProps {
  size?: "hero" | "dock";
  stateOverride?: CoreState;
  progressOverride?: number;
  onClick?: () => void;
  ariaLabel?: string;
}

let cachedWebGLSupport: boolean | null = null;

export function detectWebGLSupport(): boolean {
  if (cachedWebGLSupport !== null) return cachedWebGLSupport;
  if (typeof window === "undefined" || typeof document === "undefined") {
    cachedWebGLSupport = false;
    return false;
  }
  if (import.meta.env.MODE === "test") {
    cachedWebGLSupport = false;
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") || canvas.getContext("webgl");
    cachedWebGLSupport = Boolean(gl);
    return cachedWebGLSupport;
  } catch {
    cachedWebGLSupport = false;
    return false;
  }
}

function getCorePalette(state: CoreState, isLight: boolean) {
  switch (state) {
    case "SUCCESS":
      return { core: 0x2ce5a7, glow: 0x38e8ff, gold: isLight ? 0x9c751e : 0xd8b863 };
    case "AWAITING_APPROVAL":
      return { core: 0xf5b74f, glow: 0xecd289, gold: 0xf5b74f };
    case "ERROR":
      return { core: 0xf06478, glow: 0xff8fa0, gold: 0xb98d4c };
    case "MEMORY_RETRIEVAL":
      return { core: 0xecd289, glow: 0x38e8ff, gold: 0xf5d67b };
    case "AI_THINKING":
    case "STREAMING_RESPONSE":
    case "WORKFLOW_EXECUTION":
      return { core: 0x38e8ff, glow: 0x7ef2ff, gold: isLight ? 0xa47e27 : 0xecd289 };
    default:
      return { core: isLight ? 0x0889a3 : 0x38e8ff, glow: 0x38e8ff, gold: isLight ? 0x9c751e : 0xd8b863 };
  }
}

export function OmnisCore3D({
  size = "hero",
  stateOverride,
  progressOverride,
  onClick,
  ariaLabel,
}: OmnisCore3DProps) {
  const storeState = useCoreStore((s) => s.coreState);
  const storeProgress = useCoreStore((s) => s.workflowProgress);
  const graphicsTier = useCoreStore((s) => s.graphicsTier);
  const theme = useCoreStore((s) => s.theme);
  const pulseNonce = useCoreStore((s) => s.pulseNonce);

  const activeState = stateOverride ?? storeState;
  const activeProgress = progressOverride ?? storeProgress;
  const meta = CORE_STATE_META[activeState];

  const [webglFailed, setWebglFailed] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const stateRef = useRef(activeState);
  const pulseRef = useRef(pulseNonce);
  const themeRef = useRef(theme);

  stateRef.current = activeState;
  pulseRef.current = pulseNonce;
  themeRef.current = theme;

  const prefersReducedMotion = useMemo(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  const useWebGL =
    !webglFailed &&
    !prefersReducedMotion &&
    graphicsTier !== "lite" &&
    detectWebGLSupport();

  useEffect(() => {
    if (!useWebGL || !containerRef.current) return;
    const container = containerRef.current;
    const pixelDim = size === "hero" ? 196 : 42;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: size === "hero",
        alpha: true,
        powerPreference: "low-power",
      });
    } catch {
      setWebglFailed(true);
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, size === "hero" ? 2 : 1.5));
    renderer.setSize(pixelDim, pixelDim, false);
    renderer.domElement.className = "v2-core-canvas";
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100);
    camera.position.z = 5.4;

    const root = new THREE.Group();
    scene.add(root);

    // Lighting
    const ambient = new THREE.AmbientLight(0xffffff, 0.75);
    scene.add(ambient);
    const keyLight = new THREE.PointLight(0x38e8ff, 2.2, 16);
    keyLight.position.set(2.5, 2.2, 4);
    scene.add(keyLight);
    const rimLight = new THREE.PointLight(0xecd289, 1.8, 16);
    rimLight.position.set(-2.8, -2.0, 3.2);
    scene.add(rimLight);

    // Glowing Cyan Intelligence Core Sphere
    const coreGeo = new THREE.SphereGeometry(0.68, 28, 28);
    const coreMat = new THREE.MeshStandardMaterial({
      color: 0x38e8ff,
      emissive: 0x16a8c7,
      emissiveIntensity: 1.15,
      roughness: 0.2,
      metalness: 0.15,
    });
    const coreMesh = new THREE.Mesh(coreGeo, coreMat);
    root.add(coreMesh);

    // Inner plasma lattice
    const latticeGeo = new THREE.IcosahedronGeometry(0.76, 1);
    const latticeMat = new THREE.MeshBasicMaterial({
      color: 0x9cf5ff,
      wireframe: true,
      transparent: true,
      opacity: 0.34,
    });
    const latticeMesh = new THREE.Mesh(latticeGeo, latticeMat);
    root.add(latticeMesh);

    // 3 Concentric Brushed-Gold Labyrinth Arc Rings
    const goldMat = new THREE.MeshStandardMaterial({
      color: 0xd8b863,
      emissive: 0x453411,
      emissiveIntensity: 0.38,
      metalness: 0.85,
      roughness: 0.26,
    });

    const ring1Geo = new THREE.TorusGeometry(1.12, 0.055, 14, 64, Math.PI * 1.62);
    const ring2Geo = new THREE.TorusGeometry(1.42, 0.052, 14, 64, Math.PI * 1.72);
    const ring3Geo = new THREE.TorusGeometry(1.72, 0.05, 14, 72, Math.PI * 1.82);

    const ring1 = new THREE.Mesh(ring1Geo, goldMat);
    const ring2 = new THREE.Mesh(ring2Geo, goldMat);
    const ring3 = new THREE.Mesh(ring3Geo, goldMat);

    ring1.rotation.z = 0.4;
    ring2.rotation.z = 2.1;
    ring3.rotation.z = -0.8;

    root.add(ring1, ring2, ring3);

    // Subtle orbital particles (hero only for minimal GPU cost)
    let particles: THREE.Points | null = null;
    let particleGeo: THREE.BufferGeometry | null = null;
    let particleMat: THREE.PointsMaterial | null = null;
    if (size === "hero") {
      const count = 36;
      const positions = new Float32Array(count * 3);
      for (let i = 0; i < count; i += 1) {
        const angle = (i / count) * Math.PI * 2;
        const radius = 1.92 + (i % 3) * 0.14;
        positions[i * 3] = Math.cos(angle) * radius;
        positions[i * 3 + 1] = Math.sin(angle) * radius;
        positions[i * 3 + 2] = ((i % 5) - 2) * 0.12;
      }
      particleGeo = new THREE.BufferGeometry();
      particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
      particleMat = new THREE.PointsMaterial({
        color: 0xecd289,
        size: 0.045,
        transparent: true,
        opacity: 0.65,
      });
      particles = new THREE.Points(particleGeo, particleMat);
      root.add(particles);
    }

    // Subtle mouse parallax for hero
    let targetTiltX = 0;
    let targetTiltY = 0;
    const onPointerMove = (e: PointerEvent) => {
      if (size !== "hero") return;
      const nx = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 0.35;
      const ny = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 0.35;
      targetTiltY = nx;
      targetTiltX = ny;
    };
    if (size === "hero") {
      window.addEventListener("pointermove", onPointerMove, { passive: true });
    }

    let rafId = 0;
    let lastFrameTime = 0;
    let elapsed = 0;
    let lastPulseSeen = pulseRef.current;
    let pulseBoost = 0;

    const animate = (now: number) => {
      rafId = window.requestAnimationFrame(animate);
      if (document.hidden) return;

      const currentState = stateRef.current;
      const heavyInference =
        currentState === "AI_THINKING" ||
        currentState === "STREAMING_RESPONSE" ||
        currentState === "WORKFLOW_EXECUTION";
      const minInterval = heavyInference ? 50 : 16; // Throttle to ~20fps during local Ollama load
      if (now - lastFrameTime < minInterval) return;

      const dt = Math.min((now - lastFrameTime) / 1000, 0.1) || 0.016;
      lastFrameTime = now;
      elapsed += dt;

      if (pulseRef.current !== lastPulseSeen) {
        lastPulseSeen = pulseRef.current;
        pulseBoost = 0.22;
      }
      pulseBoost = Math.max(0, pulseBoost - dt * 0.8);

      const speed = CORE_STATE_META[currentState].ringSpeed;
      const palette = getCorePalette(currentState, themeRef.current === "alabaster");

      coreMat.color.lerp(new THREE.Color(palette.core), 0.08);
      coreMat.emissive.lerp(new THREE.Color(palette.core), 0.08);
      goldMat.color.lerp(new THREE.Color(palette.gold), 0.08);
      keyLight.color.lerp(new THREE.Color(palette.glow), 0.08);

      const pulseScale = 1 + Math.sin(elapsed * (2.2 * speed)) * 0.05 + pulseBoost * 0.28;
      coreMesh.scale.setScalar(pulseScale);
      latticeMesh.scale.setScalar(1 + Math.sin(elapsed * 2.8) * 0.04 + pulseBoost * 0.22);
      latticeMesh.rotation.y += dt * 0.55 * speed;
      latticeMesh.rotation.x += dt * 0.28 * speed;

      ring1.rotation.z += dt * 0.34 * speed;
      ring1.rotation.x = Math.sin(elapsed * 0.6) * 0.22;

      ring2.rotation.z -= dt * 0.24 * speed;
      ring2.rotation.y = Math.cos(elapsed * 0.5) * 0.24;

      ring3.rotation.z += dt * 0.16 * speed;
      ring3.rotation.x = Math.cos(elapsed * 0.4) * 0.16;

      if (particles) {
        particles.rotation.z -= dt * 0.12 * speed;
      }

      root.rotation.x += (targetTiltX - root.rotation.x) * 0.06;
      root.rotation.y += (targetTiltY - root.rotation.y) * 0.06;

      renderer.render(scene, camera);
    };

    rafId = window.requestAnimationFrame(animate);

    return () => {
      window.cancelAnimationFrame(rafId);
      if (size === "hero") {
        window.removeEventListener("pointermove", onPointerMove);
      }
      coreGeo.dispose();
      coreMat.dispose();
      latticeGeo.dispose();
      latticeMat.dispose();
      ring1Geo.dispose();
      ring2Geo.dispose();
      ring3Geo.dispose();
      goldMat.dispose();
      particleGeo?.dispose();
      particleMat?.dispose();
      renderer.dispose();
    };
  }, [useWebGL, size]);

  const progressArcLength = 2 * Math.PI * 88;
  const progressOffset =
    activeState === "WORKFLOW_EXECUTION"
      ? progressArcLength * (1 - Math.max(0.06, Math.min(100, activeProgress) / 100))
      : progressArcLength;

  return (
    <button
      type="button"
      className={`v2-core-wrap ${size}`}
      data-state={activeState}
      data-testid={size === "hero" ? "omnis-core-hero" : "omnis-core-dock"}
      onClick={onClick}
      aria-label={ariaLabel ?? `OMNIS Living Core — ${meta.label}: ${meta.description}`}
      title={`OMNIS Core · ${meta.label}`}
    >
      {useWebGL ? (
        <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      ) : (
        <svg viewBox="0 0 200 200" className="v2-core-svg" aria-hidden="true">
          <defs>
            <radialGradient id={`v2CoreGlow-${size}`} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.92" />
              <stop offset="38%" stopColor={meta.accent} stopOpacity="0.88" />
              <stop offset="74%" stopColor={meta.accent} stopOpacity="0.22" />
              <stop offset="100%" stopColor={meta.accent} stopOpacity="0" />
            </radialGradient>
            <linearGradient id={`v2GoldRing-${size}`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#ecd289" />
              <stop offset="50%" stopColor="#d8b863" />
              <stop offset="100%" stopColor="#9c751e" />
            </linearGradient>
          </defs>

          {/* Outer subtle workflow progress arc */}
          {activeState === "WORKFLOW_EXECUTION" && (
            <circle
              cx="100"
              cy="100"
              r="88"
              fill="none"
              stroke={meta.accent}
              strokeWidth="4"
              strokeLinecap="round"
              strokeDasharray={progressArcLength}
              strokeDashoffset={progressOffset}
              transform="rotate(-90 100 100)"
            />
          )}

          {/* 3 Concentric Brushed-Gold Labyrinth Arcs */}
          <g className="v2-core-ring-outer">
            <circle
              cx="100"
              cy="100"
              r="76"
              fill="none"
              stroke={`url(#v2GoldRing-${size})`}
              strokeWidth="7"
              strokeLinecap="round"
              strokeDasharray="390 95"
            />
          </g>
          <g className="v2-core-ring-mid">
            <circle
              cx="100"
              cy="100"
              r="60"
              fill="none"
              stroke={`url(#v2GoldRing-${size})`}
              strokeWidth="6.5"
              strokeLinecap="round"
              strokeDasharray="295 85"
            />
          </g>
          <g className="v2-core-ring-inner">
            <circle
              cx="100"
              cy="100"
              r="44"
              fill="none"
              stroke={`url(#v2GoldRing-${size})`}
              strokeWidth="6"
              strokeLinecap="round"
              strokeDasharray="210 70"
            />
          </g>

          {/* Glowing Intelligence Core Sphere */}
          <g className="v2-core-sphere">
            <circle cx="100" cy="100" r="34" fill={`url(#v2CoreGlow-${size})`} />
            <circle cx="100" cy="100" r="22" fill={meta.accent} fillOpacity="0.32" />
            <circle cx="100" cy="100" r="14" fill="#ffffff" fillOpacity="0.65" />
          </g>
        </svg>
      )}
    </button>
  );
}
