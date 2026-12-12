import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import * as THREE from "three";
import { spatialSpring } from "../motion";
import { CORE_STATE_META, type CoreState, useCoreStore } from "../state/core-store";

interface OmnisCoreProps {
  size?: "hero" | "dock" | "boot";
  stateOverride?: CoreState;
  progressOverride?: number;
  onClick?: () => void;
  ariaLabel?: string;
  enableSharedLayout?: boolean;
}

let cachedWebGL: boolean | null = null;

export function detectWebGLSupport(): boolean {
  if (cachedWebGL !== null) return cachedWebGL;
  if (typeof window === "undefined" || typeof document === "undefined") {
    cachedWebGL = false;
    return false;
  }
  if (import.meta.env.MODE === "test") {
    cachedWebGL = false;
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2") || canvas.getContext("webgl");
    cachedWebGL = Boolean(gl);
    return cachedWebGL;
  } catch {
    cachedWebGL = false;
    return false;
  }
}

function getCorePalette(state: CoreState, isLight: boolean) {
  switch (state) {
    case "SUCCESS":
      return { core: 0x22c55e, glow: 0x38e8ff, gold: isLight ? 0x9c751e : 0xecd289 };
    case "AWAITING_APPROVAL":
      return { core: 0xf59e0b, glow: 0xecd289, gold: 0xf5b74f };
    case "ERROR":
      return { core: 0xef4444, glow: 0xff8a96, gold: 0xb08b49 };
    case "MEMORY_RETRIEVAL":
      return { core: 0xecd289, glow: 0x38e8ff, gold: 0xf7de93 };
    case "AI_THINKING":
    case "STREAMING_RESPONSE":
    case "WORKFLOW_EXECUTION":
      return { core: 0x38e8ff, glow: 0x92f4ff, gold: isLight ? 0xa47e27 : 0xecd289 };
    default:
      return { core: isLight ? 0x0889a3 : 0x38e8ff, glow: 0x38e8ff, gold: isLight ? 0x9c751e : 0xd8b863 };
  }
}

/**
 * Constructs a smooth 3D brushed-gold concentric labyrinth ribbon arc
 * matching the official OMNIS 3-track emblem (bottom U-turn curves + top inner gaps).
 */
function buildArcRibbonGeometry(
  innerR: number,
  outerR: number,
  startAngle: number,
  endAngle: number,
  depth: number,
  segments = 56,
): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  for (let i = 0; i <= segments; i += 1) {
    const t = startAngle + (endAngle - startAngle) * (i / segments);
    const x = Math.cos(t) * outerR;
    const y = Math.sin(t) * outerR;
    if (i === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  }
  for (let i = segments; i >= 0; i -= 1) {
    const t = startAngle + (endAngle - startAngle) * (i / segments);
    shape.lineTo(Math.cos(t) * innerR, Math.sin(t) * innerR);
  }
  shape.closePath();

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelThickness: 0.025,
    bevelSize: 0.02,
    bevelSegments: 3,
    curveSegments: 24,
  });
  geo.translate(0, 0, -depth / 2);
  return geo;
}

/** Smooth 180-degree U-turn bridge connecting two adjacent concentric tracks */
function buildUTurnBridge(
  rA: number,
  rB: number,
  angle: number,
  halfThickness: number,
  depth: number,
  flipOutward: number,
): THREE.ExtrudeGeometry {
  const midR = (rA + rB) / 2;
  const bendR = Math.abs(rB - rA) / 2;
  const cx = Math.cos(angle) * midR;
  const cy = Math.sin(angle) * midR;
  const shape = new THREE.Shape();
  const segs = 18;
  const baseAngle = angle;
  for (let i = 0; i <= segs; i += 1) {
    const phi = baseAngle + (i / segs) * Math.PI * flipOutward;
    const px = cx + Math.cos(phi) * (bendR + halfThickness);
    const py = cy + Math.sin(phi) * (bendR + halfThickness);
    if (i === 0) shape.moveTo(px, py);
    else shape.lineTo(px, py);
  }
  for (let i = segs; i >= 0; i -= 1) {
    const phi = baseAngle + (i / segs) * Math.PI * flipOutward;
    const px = cx + Math.cos(phi) * Math.max(0.01, bendR - halfThickness);
    const py = cy + Math.sin(phi) * Math.max(0.01, bendR - halfThickness);
    shape.lineTo(px, py);
  }
  shape.closePath();
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelThickness: 0.022,
    bevelSize: 0.018,
    bevelSegments: 2,
  });
  geo.translate(0, 0, -depth / 2);
  return geo;
}

/** 4-point celestial diamond star node matching the OMNIS emblem artwork */
function buildDiamondStar(size: number): THREE.ShapeGeometry {
  const s = new THREE.Shape();
  const inner = size * 0.24;
  s.moveTo(0, size);
  s.lineTo(inner, inner);
  s.lineTo(size, 0);
  s.lineTo(inner, -inner);
  s.lineTo(0, -size);
  s.lineTo(-inner, -inner);
  s.lineTo(-size, 0);
  s.lineTo(-inner, inner);
  s.closePath();
  return new THREE.ShapeGeometry(s);
}

const PLASMA_VERTEX_SHADER = `
  varying vec3 vNormal;
  varying vec3 vPosition;
  varying vec3 vViewDir;
  void main() {
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    vNormal = normalize(normalMatrix * normal);
    vPosition = position;
    vViewDir = normalize(-mvPos.xyz);
    gl_Position = projectionMatrix * mvPos;
  }
`;

const PLASMA_FRAGMENT_SHADER = `
  uniform float uTime;
  uniform float uEnergy;
  uniform vec3 uCoreColor;
  uniform vec3 uGlowColor;
  varying vec3 vNormal;
  varying vec3 vPosition;
  varying vec3 vViewDir;

  float hash(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }

  float noise(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(hash(i + vec3(0,0,0)), hash(i + vec3(1,0,0)), f.x),
          mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
      mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x),
          mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y),
      f.z
    );
  }

  // Ridged multi-octave turbulence -> razor-sharp electric lightning filaments!
  float ridgedPlasma(vec3 p) {
    float sum = 0.0;
    float amp = 0.56;
    for (int i = 0; i < 4; i++) {
      float n = noise(p);
      float ridge = 1.0 - abs(n * 2.0 - 1.0);
      sum += pow(ridge, 3.2) * amp;
      p = p * 2.08 + vec3(1.7, -1.3, 0.9);
      amp *= 0.52;
    }
    return sum;
  }

  void main() {
    vec3 n = normalize(vNormal);
    vec3 v = normalize(vViewDir);
    float ndotv = max(dot(n, v), 0.0);
    float fresnel = pow(1.0 - ndotv, 2.35);

    float t = uTime * (0.42 + 0.38 * uEnergy);
    vec3 p = normalize(vPosition) * 3.1;

    // Domain-warped electric arcs swirling inside translucent glass orb
    vec3 warp = vec3(
      noise(p + vec3(t, -t * 0.6, t * 0.4)),
      noise(p + vec3(-t * 0.5, t * 0.9, -t * 0.3)),
      noise(p + vec3(t * 0.3, t * 0.4, -t * 0.8))
    );
    float arcsA = ridgedPlasma(p + warp * 1.45 + vec3(0.0, t * 0.5, 0.0));
    float arcsB = ridgedPlasma(p * 1.65 - warp * 1.15 - vec3(t * 0.4, 0.0, t * 0.5));

    float bolt = smoothstep(0.42, 0.92, arcsA) + smoothstep(0.54, 0.96, arcsB) * 0.85;
    float coreCenter = pow(ndotv, 1.8) * 0.38;

    // Deep translucent abyssal core -> vibrant cyan plasma -> blazing white-cyan lightning veins
    vec3 abyss = vec3(0.015, 0.09, 0.16) + uCoreColor * coreCenter;
    vec3 col = mix(abyss, uCoreColor * 1.15, clamp(bolt * 0.78, 0.0, 1.0));
    col += vec3(0.88, 0.98, 1.0) * pow(clamp(bolt, 0.0, 1.35), 2.8) * 0.95;

    // Crisp luminous cyan Fresnel glass rim + subtle top-left glass specular highlight
    col += uGlowColor * fresnel * 1.35;
    float spec = pow(max(dot(reflect(-normalize(vec3(-0.45, 0.65, 0.9)), n), v), 0.0), 32.0);
    col += vec3(0.95, 1.0, 1.0) * spec * 0.42;

    float alpha = clamp(0.76 + fresnel * 0.24 + bolt * 0.18, 0.76, 1.0);
    gl_FragColor = vec4(col, alpha);
  }
`;

const HALO_VERTEX_SHADER = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const HALO_FRAGMENT_SHADER = `
  uniform vec3 uGlowColor;
  uniform float uPulse;
  varying vec2 vUv;
  void main() {
    float d = length(vUv - vec2(0.5)) * 2.0;
    float glow = exp(-d * d * 3.8) * (0.62 + uPulse * 0.28);
    gl_FragColor = vec4(uGlowColor, glow);
  }
`;

export function OmnisCore({
  size = "hero",
  stateOverride,
  progressOverride,
  onClick,
  ariaLabel,
  enableSharedLayout = false,
}: OmnisCoreProps) {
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
  const progressRef = useRef(activeProgress);

  stateRef.current = activeState;
  pulseRef.current = pulseNonce;
  themeRef.current = theme;
  progressRef.current = activeProgress;

  const prefersReducedMotion = useMemo(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }, []);

  const useWebGL =
    size !== "dock"
    && !webglFailed
    && !prefersReducedMotion
    && graphicsTier !== "lite"
    && detectWebGLSupport();

  useEffect(() => {
    if (!useWebGL || !containerRef.current) return;
    const container = containerRef.current;
    const pixelDim = size === "hero" ? 268 : 210;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "low-power",
      });
    } catch {
      setWebglFailed(true);
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(pixelDim, pixelDim, false);
    renderer.domElement.className = "omnis-core-canvas";
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
    camera.position.z = 6.2;

    const root = new THREE.Group();
    scene.add(root);

    // Studio Luxury Lighting (18k Brushed Gold Specular + Warm Front Fill + Cyan Core Glow)
    scene.add(new THREE.AmbientLight(0xfff4d6, 1.15));
    const coreLight = new THREE.PointLight(0x38e8ff, 3.6, 14);
    coreLight.position.set(0, 0, 1.5);
    scene.add(coreLight);

    const frontGoldFill = new THREE.DirectionalLight(0xfff1c9, 1.85);
    frontGoldFill.position.set(1.5, 2.2, 5.2);
    scene.add(frontGoldFill);

    const sweepLight = new THREE.PointLight(0xfff2c6, 4.2, 20);
    sweepLight.position.set(2.8, 2.4, 3.8);
    scene.add(sweepLight);

    const rimLight = new THREE.DirectionalLight(0xecd289, 1.6);
    rimLight.position.set(-3, -2.5, 3.5);
    scene.add(rimLight);

    // 1. Custom GLSL Electric-Cyan Plasma Core Sphere
    const plasmaUniforms = {
      uTime: { value: 0 },
      uEnergy: { value: 1.0 },
      uCoreColor: { value: new THREE.Color(0x38e8ff) },
      uGlowColor: { value: new THREE.Color(0x9cf5ff) },
    };
    const coreGeo = new THREE.SphereGeometry(0.62, 36, 36);
    const coreMat = new THREE.ShaderMaterial({
      vertexShader: PLASMA_VERTEX_SHADER,
      fragmentShader: PLASMA_FRAGMENT_SHADER,
      uniforms: plasmaUniforms,
      transparent: true,
    });
    const coreMesh = new THREE.Mesh(coreGeo, coreMat);
    root.add(coreMesh);

    // Soft additive volumetric cyan aura behind plasma orb
    const haloUniforms = {
      uGlowColor: { value: new THREE.Color(0x38e8ff) },
      uPulse: { value: 0.0 },
    };
    const haloGeo = new THREE.PlaneGeometry(2.45, 2.45);
    const haloMat = new THREE.ShaderMaterial({
      vertexShader: HALO_VERTEX_SHADER,
      fragmentShader: HALO_FRAGMENT_SHADER,
      uniforms: haloUniforms,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    const haloMesh = new THREE.Mesh(haloGeo, haloMat);
    haloMesh.position.z = -0.18;
    root.add(haloMesh);

    // 2. Exact Brushed-Gold 3-Track OMNIS Labyrinth Emblem (Extruded 3D — 18k Champagne Gold)
    const labyrinthGroup = new THREE.Group();
    const goldMat = new THREE.MeshStandardMaterial({
      color: 0xead084,
      emissive: 0x735619,
      emissiveIntensity: 0.56,
      metalness: 0.62,
      roughness: 0.28,
    });

    const disposables: THREE.BufferGeometry[] = [coreGeo, haloGeo];
    const halfW = 0.068;
    const depth = 0.14;

    // Outer continuous ring with bottom entry gap around -PI/2
    const gapBottom = 0.24;
    const gapTop = 0.18;
    const rOuter = 1.46;
    const rMid = 1.18;
    const rInner = 0.90;

    const outerArc = buildArcRibbonGeometry(
      rOuter - halfW, rOuter + halfW, -Math.PI / 2 + gapBottom, Math.PI * 1.5 - gapBottom, depth,
    );
    // Middle ring: split cleanly at top & connected to outer at bottom U-turns
    const midRight = buildArcRibbonGeometry(
      rMid - halfW, rMid + halfW, -Math.PI / 2 + gapBottom, Math.PI / 2 - gapTop, depth,
    );
    const midLeft = buildArcRibbonGeometry(
      rMid - halfW, rMid + halfW, Math.PI / 2 + gapTop, Math.PI * 1.5 - gapBottom, depth,
    );
    // Inner ring: continuous upper cradle surrounding the plasma orb with bottom entry opening
    const innerArc = buildArcRibbonGeometry(
      rInner - halfW, rInner + halfW, -Math.PI / 2 + gapBottom + 0.12, Math.PI * 1.5 - gapBottom - 0.12, depth,
    );
    // Iconic OMNIS bottom U-turn connectors (left & right) joining outer ↔ middle
    const uTurnRight = buildUTurnBridge(rMid, rOuter, -Math.PI / 2 + gapBottom, halfW, depth, -1);
    const uTurnLeft = buildUTurnBridge(rMid, rOuter, Math.PI * 1.5 - gapBottom, halfW, depth, 1);

    for (const g of [outerArc, midRight, midLeft, innerArc, uTurnRight, uTurnLeft]) {
      disposables.push(g);
      labyrinthGroup.add(new THREE.Mesh(g, goldMat));
    }
    root.add(labyrinthGroup);

    // 3. Outer Celestial Gold Orbit Hairline + 4 Cardinal Diamond Stars + Micro Particles
    const celestialGroup = new THREE.Group();
    const orbitGeo = new THREE.TorusGeometry(1.78, 0.011, 10, 96);
    const orbitMat = new THREE.MeshBasicMaterial({
      color: 0xd8b863,
      transparent: true,
      opacity: 0.55,
    });
    disposables.push(orbitGeo);
    celestialGroup.add(new THREE.Mesh(orbitGeo, orbitMat));

    const starGeo = buildDiamondStar(0.11);
    const starMat = new THREE.MeshBasicMaterial({ color: 0xf4de9b, side: THREE.DoubleSide });
    disposables.push(starGeo);
    for (let i = 0; i < 4; i += 1) {
      const a = (i * Math.PI) / 2;
      const star = new THREE.Mesh(starGeo, starMat);
      star.position.set(Math.cos(a) * 1.78, Math.sin(a) * 1.78, 0.04);
      celestialGroup.add(star);
    }

    // Subtle drifting dust particles
    const pCount = 32;
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i += 1) {
      const a = (i / pCount) * Math.PI * 2;
      const r = 1.66 + (i % 4) * 0.11;
      pPos[i * 3] = Math.cos(a) * r;
      pPos[i * 3 + 1] = Math.sin(a) * r;
      pPos[i * 3 + 2] = ((i % 5) - 2) * 0.08;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const pMat = new THREE.PointsMaterial({
      color: 0xecd289,
      size: 0.042,
      transparent: true,
      opacity: 0.65,
    });
    disposables.push(pGeo);
    celestialGroup.add(new THREE.Points(pGeo, pMat));
    root.add(celestialGroup);

    // Pointer-driven subtle 3D gyroscopic tilt
    let targetTiltX = 0;
    let targetTiltY = 0;
    const onPointerMove = (e: PointerEvent) => {
      const nx = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 0.34;
      const ny = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 0.34;
      targetTiltY = nx;
      targetTiltX = ny;
    };
    window.addEventListener("pointermove", onPointerMove, { passive: true });

    let rafId = 0;
    let lastTime = 0;
    let elapsed = 0;
    let lastPulse = pulseRef.current;
    let pulseBoost = 0;

    const animate = (now: number) => {
      rafId = window.requestAnimationFrame(animate);
      if (document.hidden) return;

      const cur = stateRef.current;
      const heavyLoad =
        cur === "AI_THINKING" || cur === "STREAMING_RESPONSE" || cur === "WORKFLOW_EXECUTION";
      const minInterval = heavyLoad ? 50 : 16; // Auto-throttle to 20fps during Ollama inference
      if (now - lastTime < minInterval) return;

      const dt = Math.min((now - lastTime) / 1000, 0.1) || 0.016;
      lastTime = now;
      elapsed += dt;

      if (pulseRef.current !== lastPulse) {
        lastPulse = pulseRef.current;
        pulseBoost = 0.25;
      }
      pulseBoost = Math.max(0, pulseBoost - dt * 0.85);

      const speed = CORE_STATE_META[cur].ringSpeed;
      const pal = getCorePalette(cur, themeRef.current === "alabaster");

      plasmaUniforms.uTime.value = elapsed;
      plasmaUniforms.uEnergy.value = speed + pulseBoost * 1.4;
      plasmaUniforms.uCoreColor.value.lerp(new THREE.Color(pal.core), 0.08);
      plasmaUniforms.uGlowColor.value.lerp(new THREE.Color(pal.glow), 0.08);
      goldMat.color.lerp(new THREE.Color(pal.gold), 0.08);
      coreLight.color.lerp(new THREE.Color(pal.core), 0.08);
      haloUniforms.uGlowColor.value.lerp(new THREE.Color(pal.core), 0.08);
      haloUniforms.uPulse.value = 0.5 + Math.sin(elapsed * 2.2) * 0.35 + pulseBoost * 1.2;

      // Sweeping metallic specular glint around the brushed-gold labyrinth
      const sweepSpeed = heavyLoad || cur === "MEMORY_RETRIEVAL" ? 1.85 : 0.45;
      sweepLight.position.x = Math.cos(elapsed * sweepSpeed) * 3.4;
      sweepLight.position.y = Math.sin(elapsed * sweepSpeed) * 3.4;

      const breathe = 1 + Math.sin(elapsed * 2.1 * Math.min(speed, 1.8)) * 0.045 + pulseBoost * 0.24;
      coreMesh.scale.setScalar(breathe);
      coreMesh.rotation.y += dt * 0.35 * speed;
      haloMesh.scale.setScalar(1 + Math.sin(elapsed * 2.1) * 0.08 + pulseBoost * 0.25);

      // Keep the gold labyrinth iconic — gentle depth float & cursor gyro tilt (never wild spinning)
      labyrinthGroup.position.z = Math.sin(elapsed * 1.3) * 0.04;
      celestialGroup.rotation.z -= dt * 0.11 * speed;

      root.rotation.x += (targetTiltX + Math.sin(elapsed * 0.7) * 0.04 - root.rotation.x) * 0.06;
      root.rotation.y += (targetTiltY + Math.cos(elapsed * 0.55) * 0.05 - root.rotation.y) * 0.06;

      renderer.render(scene, camera);
    };

    rafId = window.requestAnimationFrame(animate);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onPointerMove);
      disposables.forEach((g) => g.dispose());
      coreMat.dispose();
      haloMat.dispose();
      goldMat.dispose();
      orbitMat.dispose();
      starMat.dispose();
      pMat.dispose();
      renderer.dispose();
    };
  }, [useWebGL, size]);

  const progCirc = 2 * Math.PI * 92;
  const progDashOffset =
    activeState === "WORKFLOW_EXECUTION"
      ? progCirc * (1 - Math.max(0.06, Math.min(100, activeProgress) / 100))
      : progCirc;

  return (
    <motion.div
      layoutId={enableSharedLayout ? "omnis-living-core" : undefined}
      transition={spatialSpring}
      style={{ display: "inline-grid", placeItems: "center" }}
    >
      <button
        type="button"
        className={`omnis-core-btn ${size}`}
        data-state={activeState}
        data-testid={size === "dock" ? "omnis-core-dock" : "omnis-core-hero"}
        onClick={onClick}
        aria-label={ariaLabel ?? `OMNIS Living Core — ${meta.label}: ${meta.description}`}
        title={`OMNIS Core · ${meta.label}`}
      >
        {useWebGL ? (
          <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
        ) : (
          <div className="omnis-core-svg-wrap">
            <svg viewBox="0 0 200 200" style={{ width: "100%", height: "100%", overflow: "visible" }} aria-hidden="true">
              <defs>
                <radialGradient id={`omnisPlasma-${size}`} cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
                  <stop offset="34%" stopColor={meta.accent} stopOpacity="0.9" />
                  <stop offset="72%" stopColor={meta.accent} stopOpacity="0.24" />
                  <stop offset="100%" stopColor={meta.accent} stopOpacity="0" />
                </radialGradient>
                <linearGradient id={`omnisGold-${size}`} x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="#f3dd9b" />
                  <stop offset="48%" stopColor="#d8b863" />
                  <stop offset="100%" stopColor="#8d6819" />
                </linearGradient>
              </defs>

              {/* Outer Celestial Gold Orbit Hairline + 4 Cardinal Diamond Stars */}
              <g className="omnis-core-celestial" style={{ transformOrigin: "100px 100px" }}>
                <circle
                  cx="100"
                  cy="100"
                  r="90"
                  fill="none"
                  stroke={`url(#omnisGold-${size})`}
                  strokeWidth="1.2"
                  strokeOpacity="0.65"
                />
                <polygon points="100,4 102,8 106,10 102,12 100,16 98,12 94,10 98,8" fill="#f3dd9b" />
                <polygon points="196,100 192,102 190,106 188,102 184,100 188,98 190,94 192,98" fill="#f3dd9b" />
                <polygon points="100,196 102,192 106,190 102,188 100,184 98,188 94,190 98,192" fill="#f3dd9b" />
                <polygon points="4,100 8,102 10,106 12,102 16,100 12,98 10,94 8,98" fill="#f3dd9b" />
              </g>

              {/* Live Workflow Execution Progress Arc */}
              {activeState === "WORKFLOW_EXECUTION" && (
                <circle
                  cx="100"
                  cy="100"
                  r="92"
                  fill="none"
                  stroke={meta.accent}
                  strokeWidth="3.2"
                  strokeLinecap="round"
                  strokeDasharray={progCirc}
                  strokeDashoffset={progDashOffset}
                  transform="rotate(-90 100 100)"
                />
              )}

              {/* True-to-Logo 3-Track Continuous Brushed-Gold OMNIS Labyrinth */}
              <g className="omnis-core-labyrinth" fill="none" stroke={`url(#omnisGold-${size})`} strokeLinecap="round" strokeLinejoin="round">
                {/* Outer + Middle continuous U-turn labyrinth path */}
                <path
                  d="M 84 171 A 73 73 0 1 1 116 171 C 110 162 110 156 116 153 A 57 57 0 0 0 108 44 M 92 44 A 57 57 0 0 0 84 153 C 90 156 90 162 84 171"
                  strokeWidth="6.4"
                />
                {/* Inner concentric cradle track */}
                <path
                  d="M 85 139 A 42 42 0 1 1 115 139"
                  strokeWidth="6.2"
                />
              </g>

              {/* Living Electric-Cyan Plasma Core */}
              <g className="omnis-core-plasma-layer" style={{ transformOrigin: "100px 100px" }}>
                <circle cx="100" cy="100" r="34" fill={`url(#omnisPlasma-${size})`} />
                <circle cx="100" cy="100" r="22" fill={meta.accent} fillOpacity="0.34" />
                <circle cx="100" cy="100" r="11" fill="#ffffff" fillOpacity="0.72" />
              </g>
            </svg>
          </div>
        )}
      </button>
    </motion.div>
  );
}
