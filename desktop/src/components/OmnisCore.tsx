import { useEffect, useId, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import * as THREE from "three";
import { spatialSpring } from "../motion";
import { CORE_STATE_META, type CoreState, getLiveAudioAmplitude, getLiveKeystrokeSeq, useCoreStore } from "../state/core-store";

interface OmnisCoreProps {
  size?: "hero" | "dock" | "boot" | "mini";
  stateOverride?: CoreState;
  progressOverride?: number;
  onClick?: () => void;
  ariaLabel?: string;
  enableSharedLayout?: boolean;
  decorative?: boolean;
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
    case "STABILIZING":
      return { core: 0xd8b863, glow: 0xecd289, gold: 0xf7de93 };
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

interface SharedCoreGeometries {
  coreGeo: THREE.SphereGeometry;
  haloGeo: THREE.PlaneGeometry;
  labyrinthGeos: THREE.ExtrudeGeometry[];
  orbitGeo: THREE.TorusGeometry;
  starGeo: THREE.ShapeGeometry;
  pGeo: THREE.BufferGeometry;
}

let cachedGeometries: SharedCoreGeometries | null = null;

/**
 * Exact full 360-degree closed brushed-gold ring matching the official OMNIS outer frame.
 */
function buildClosedRingGeometry(
  innerR: number,
  outerR: number,
  depth: number,
  segments = 96,
): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  shape.absarc(0, 0, outerR, 0, Math.PI * 2, false);
  const hole = new THREE.Path();
  hole.absarc(0, 0, innerR, 0, Math.PI * 2, true);
  shape.holes.push(hole);

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelThickness: 0.024,
    bevelSize: 0.02,
    bevelSegments: 3,
    curveSegments: segments,
  });
  geo.translate(0, 0, -depth / 2);
  return geo;
}

/** Semicircular rounded pill endcap for the top middle-ring tips */
function buildRoundCapGeometry(
  radius: number,
  angle: number,
  halfW: number,
  depth: number,
): THREE.ExtrudeGeometry {
  const cx = Math.cos(angle) * radius;
  const cy = Math.sin(angle) * radius;
  const shape = new THREE.Shape();
  shape.absarc(cx, cy, halfW, 0, Math.PI * 2, false);
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: true,
    bevelThickness: 0.024,
    bevelSize: 0.018,
    bevelSegments: 3,
    curveSegments: 20,
  });
  geo.translate(0, 0, -depth / 2);
  return geo;
}

/**
 * Build the heavy extruded 3D labyrinth geometries ONCE per session matching the exact
 * official OMNIS emblem:
 *   1. Unbroken 360-degree closed outer gold ring
 *   2. Middle ring (split at 12 o'clock with rounded tips) connected via bottom U-turns
 *      to the continuous upper-arch inner ring cradling the electric-cyan plasma orb.
 */
function getSharedCoreGeometries(): SharedCoreGeometries {
  if (cachedGeometries) return cachedGeometries;

  const coreGeo = new THREE.SphereGeometry(0.55, 36, 36);
  const haloGeo = new THREE.PlaneGeometry(2.3, 2.3);

  const halfW = 0.064;
  const depth = 0.14;
  const gapBottom = 0.384; // 22 deg — crisp bottom keyhole channel matching official brand sheet
  const gapTop = 0.275; // ~15.8 deg — top middle-ring opening
  const rOuter = 1.48;
  const rMid = 1.18;
  const rInner = 0.88;

  const aBottomRight = -Math.PI / 2 + gapBottom;
  const aBottomLeft = Math.PI * 1.5 - gapBottom;
  const aTopRight = Math.PI / 2 - gapTop;
  const aTopLeft = Math.PI / 2 + gapTop;

  const labyrinthGeos = [
    // 1. Unbroken 360-degree closed outer gold frame
    buildClosedRingGeometry(rOuter - halfW, rOuter + halfW, depth),
    // 2. Middle ring right & left arcs (open at 12 o'clock with smooth rounded endcaps)
    buildArcRibbonGeometry(rMid - halfW, rMid + halfW, aBottomRight, aTopRight, depth),
    buildArcRibbonGeometry(rMid - halfW, rMid + halfW, aTopLeft, aBottomLeft, depth),
    buildRoundCapGeometry(rMid, aTopRight, halfW, depth),
    buildRoundCapGeometry(rMid, aTopLeft, halfW, depth),
    // 3. Continuous inner ring arch over 12 o'clock cradling the plasma sphere
    buildArcRibbonGeometry(rInner - halfW, rInner + halfW, aBottomRight, aBottomLeft, depth, 72),
    // 4. Bottom U-turn bridges connecting INNER <-> MIDDLE (NOT outer!)
    buildUTurnBridge(rInner, rMid, aBottomRight, halfW, depth, -1),
    buildUTurnBridge(rInner, rMid, aBottomLeft, halfW, depth, 1),
  ];

  const orbitGeo = new THREE.TorusGeometry(1.78, 0.011, 10, 96);
  const starGeo = buildDiamondStar(0.11);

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

  cachedGeometries = { coreGeo, haloGeo, labyrinthGeos, orbitGeo, starGeo, pGeo };
  return cachedGeometries;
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
  decorative = false,
}: OmnisCoreProps) {
  const uid = useId().replace(/:/g, "");
  const storeState = useCoreStore((s) => s.coreState);
  const storeProgress = useCoreStore((s) => s.workflowProgress);
  const graphicsTier = useCoreStore((s) => s.graphicsTier);
  const theme = useCoreStore((s) => s.theme);
  const pulseNonce = useCoreStore((s) => s.pulseNonce);

  const activeState = stateOverride ?? storeState;
  const activeProgress = progressOverride ?? storeProgress;
  const meta = CORE_STATE_META[activeState];

  const [webglFailed, setWebglFailed] = useState(false);
  const [webglReady, setWebglReady] = useState(false);
  const [pulseKick, setPulseKick] = useState(false);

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
    && size !== "mini"
    && !webglFailed
    && !prefersReducedMotion
    && graphicsTier !== "lite"
    && detectWebGLSupport();

  // Trigger a crisp plasma energy pulse ONLY on lightweight 2D SVG/Dock/Mini cores
  // (3D WebGL handles keystrokes directly at 60fps without CSS class snapping or flicker)
  useEffect(() => {
    if (pulseNonce === 0 || useWebGL) return;
    setPulseKick(true);
    const t = window.setTimeout(() => setPulseKick(false), 210);
    return () => window.clearTimeout(t);
  }, [pulseNonce, useWebGL]);

  useEffect(() => {
    setWebglReady(false);
    if (!useWebGL) return;

    let cancelled = false;
    let rafId = 0;
    let cleanupScene: (() => void) | null = null;

    // Defer WebGL context creation briefly until the page entrance transition completes
    // so navigating to Home runs at locked 60fps with zero main-thread frame drops.
    const mountDelayMs = size === "boot" ? 24 : 260;
    const initTimer = window.setTimeout(() => {
      if (cancelled || !containerRef.current) return;
      const container = containerRef.current;
      const pixelDim = size === "hero" ? 284 : 210;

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

      const geos = getSharedCoreGeometries();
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
      const initPal = getCorePalette(stateRef.current, themeRef.current === "alabaster");
      const plasmaUniforms = {
        uTime: { value: 0 },
        uEnergy: { value: 1.0 },
        uCoreColor: { value: new THREE.Color(initPal.core) },
        uGlowColor: { value: new THREE.Color(initPal.glow) },
      };
      const coreMat = new THREE.ShaderMaterial({
        vertexShader: PLASMA_VERTEX_SHADER,
        fragmentShader: PLASMA_FRAGMENT_SHADER,
        uniforms: plasmaUniforms,
        transparent: true,
      });
      const coreMesh = new THREE.Mesh(geos.coreGeo, coreMat);
      root.add(coreMesh);

      // Soft additive volumetric cyan aura behind plasma orb
      const haloUniforms = {
        uGlowColor: { value: new THREE.Color(initPal.core) },
        uPulse: { value: 0.4 },
      };
      const haloMat = new THREE.ShaderMaterial({
        vertexShader: HALO_VERTEX_SHADER,
        fragmentShader: HALO_FRAGMENT_SHADER,
        uniforms: haloUniforms,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const haloMesh = new THREE.Mesh(geos.haloGeo, haloMat);
      haloMesh.position.z = -0.18;
      root.add(haloMesh);

      // 2. Exact Brushed-Gold 3-Track OMNIS Labyrinth Emblem (Cached Extruded 3D)
      const labyrinthGroup = new THREE.Group();
      const goldMat = new THREE.MeshStandardMaterial({
        color: initPal.gold,
        emissive: 0x735619,
        emissiveIntensity: 0.56,
        metalness: 0.62,
        roughness: 0.28,
      });
      for (const g of geos.labyrinthGeos) {
        labyrinthGroup.add(new THREE.Mesh(g, goldMat));
      }
      labyrinthGroup.position.z = 0.09;
      root.add(labyrinthGroup);

      // 3. Outer Celestial Gold Orbit Hairline + 4 Cardinal Diamond Stars + Micro Particles
      const celestialGroup = new THREE.Group();
      celestialGroup.position.z = -0.07;
      const orbitMat = new THREE.MeshBasicMaterial({
        color: 0xd8b863,
        transparent: true,
        opacity: 0.55,
      });
      celestialGroup.add(new THREE.Mesh(geos.orbitGeo, orbitMat));

      // Live 3D Workflow Progress Halo Ring (illuminates cleanly during WORKFLOW_EXECUTION)
      const progArcGeo = new THREE.RingGeometry(1.74, 1.82, 72, 1, Math.PI / 2, Math.PI * 2);
      const progArcMat = new THREE.MeshBasicMaterial({
        color: 0x38e8ff,
        transparent: true,
        opacity: 0,
        side: THREE.DoubleSide,
      });
      const progArcMesh = new THREE.Mesh(progArcGeo, progArcMat);
      progArcMesh.position.z = 0.06;
      root.add(progArcMesh);

      // Nano-Banana Style Kinetic Thinking Energy Arc (luminous gold-cyan comet racing along rings)
      const energyArcGeo = new THREE.RingGeometry(1.56, 1.63, 48, 1, 0, Math.PI * 0.65);
      const energyArcMat = new THREE.MeshBasicMaterial({
        color: 0xecd289,
        transparent: true,
        opacity: 0,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const energyArcMesh = new THREE.Mesh(energyArcGeo, energyArcMat);
      energyArcMesh.position.z = 0.14;
      root.add(energyArcMesh);

      // Expanding Outward Intelligence Wave Ring (pulses outward during thinking/recall/success)
      const rippleGeo = new THREE.RingGeometry(0.95, 1.01, 64);
      const rippleMat = new THREE.MeshBasicMaterial({
        color: 0x38e8ff,
        transparent: true,
        opacity: 0,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const rippleMesh = new THREE.Mesh(rippleGeo, rippleMat);
      rippleMesh.position.z = -0.04;
      root.add(rippleMesh);

      const starMat = new THREE.MeshBasicMaterial({ color: 0xf4de9b, side: THREE.DoubleSide });
      for (let i = 0; i < 4; i += 1) {
        const a = (i * Math.PI) / 2;
        const star = new THREE.Mesh(geos.starGeo, starMat);
        star.position.set(Math.cos(a) * 1.78, Math.sin(a) * 1.78, 0.04);
        celestialGroup.add(star);
      }

      const pMat = new THREE.PointsMaterial({
        color: 0xecd289,
        size: 0.042,
        transparent: true,
        opacity: 0.65,
      });
      celestialGroup.add(new THREE.Points(geos.pGeo, pMat));
      root.add(celestialGroup);

      // Pointer-driven subtle 3D gyroscopic tilt
      let targetTiltX = 0;
      let targetTiltY = 0;
      const onPointerMove = (e: PointerEvent) => {
        const nx = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 0.44;
        const ny = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 0.44;
        targetTiltY = nx;
        targetTiltX = ny;
      };
      window.addEventListener("pointermove", onPointerMove, { passive: true });

      let lastTime = 0;
      let elapsed = 0;
      let beatPhase = 0;
      let sweepPhase = 0;
      let labyrinthPhase = 0;
      let ripplePhase = 0;
      let lastPulse = pulseRef.current;
      let lastKeystrokeSeq = getLiveKeystrokeSeq();
      let targetPulse = 0;
      let smoothPulse = 0;
      let smoothSpeed = CORE_STATE_META[stateRef.current].ringSpeed;
      let smoothBeatFreq = 1.55;
      let smoothSweepSpeed = 0.52;
      let smoothLabSpeed = 0.55;
      let smoothLabAmp = 0.018;
      let smoothEmissiveBoost = 0;
      let smoothRippleFade = 0;

      // Pre-allocated scratch colors so the 60fps render loop performs zero GC allocations
      const tmpCoreColor = new THREE.Color();
      const tmpGlowColor = new THREE.Color();
      const tmpGoldColor = new THREE.Color();
      const tmpEnergyColor = new THREE.Color();

      // Paint first WebGL frame immediately, then fade smoothly over the SVG underlay
      renderer.render(scene, camera);
      if (!cancelled) setWebglReady(true);

      const animate = (now: number) => {
        rafId = window.requestAnimationFrame(animate);
        if (document.hidden) return;

        // Run smoothly at native 60fps across ALL 9 states (never throttle reasoning/loading to 20fps!)
        if (lastTime > 0 && now - lastTime < 14) return;
        const dt = lastTime > 0 ? Math.min((now - lastTime) / 1000, 0.05) : 0.016;
        lastTime = now;
        elapsed += dt;

        const cur = stateRef.current;
        const heavyLoad =
          cur === "AI_THINKING" || cur === "STREAMING_RESPONSE" || cur === "WORKFLOW_EXECUTION";
        const damp = Math.min(1, dt * 6.5);

        // Smoothly absorb discrete state pulses & live 60fps keystrokes without sudden jumps or flicker
        if (pulseRef.current !== lastPulse) {
          lastPulse = pulseRef.current;
          targetPulse = Math.min(0.28, targetPulse + 0.14);
        }
        const liveKeySeq = getLiveKeystrokeSeq();
        if (liveKeySeq !== lastKeystrokeSeq) {
          lastKeystrokeSeq = liveKeySeq;
          targetPulse = Math.min(0.26, targetPulse + 0.08);
        }
        targetPulse = Math.max(0, targetPulse - dt * 1.15);
        smoothPulse += (targetPulse - smoothPulse) * Math.min(1, dt * 8.5);

        const targetSpeed = CORE_STATE_META[cur].ringSpeed;
        smoothSpeed += (targetSpeed - smoothSpeed) * Math.min(1, dt * 4.5);
        const speed = smoothSpeed;
        const pal = getCorePalette(cur, themeRef.current === "alabaster");
        tmpCoreColor.set(pal.core);
        tmpGlowColor.set(pal.glow);
        tmpGoldColor.set(pal.gold);

        // Monotonically integrated heartbeat phase — 100% flicker-free across every colour transition!
        const targetBeatFreq = cur === "IDLE" ? 1.55 : Math.min(3.2, 1.55 * speed);
        smoothBeatFreq += (targetBeatFreq - smoothBeatFreq) * damp;
        beatPhase += dt * smoothBeatFreq;
        const primaryBeat = Math.pow(0.5 + 0.5 * Math.sin(beatPhase), 3.0);
        const secondaryBeat = Math.pow(0.5 + 0.5 * Math.sin(beatPhase - 0.62), 6.0);
        const heartbeat = primaryBeat * 0.058 + secondaryBeat * 0.032;

        const targetEmissive =
          cur === "MEMORY_RETRIEVAL" ? 0.28 : cur === "STABILIZING" ? 0.24 : cur === "AWAITING_APPROVAL" ? 0.18 : 0;
        smoothEmissiveBoost += (targetEmissive - smoothEmissiveBoost) * damp;

        const audioAmp = getLiveAudioAmplitude();
        plasmaUniforms.uTime.value = elapsed;
        plasmaUniforms.uEnergy.value = speed + heartbeat * 4.2 + smoothPulse * 1.4 + audioAmp * 2.2;
        plasmaUniforms.uCoreColor.value.lerp(tmpCoreColor, damp);
        plasmaUniforms.uGlowColor.value.lerp(tmpGlowColor, damp);
        goldMat.color.lerp(tmpGoldColor, damp);
        goldMat.emissiveIntensity = 0.54 + heartbeat * 1.8 + smoothPulse * 0.4 + smoothEmissiveBoost + audioAmp * 0.55;
        coreLight.color.lerp(tmpCoreColor, damp);
        coreLight.intensity = 3.4 + heartbeat * 9.5 + smoothPulse * 1.6 + audioAmp * 3.8;
        haloUniforms.uGlowColor.value.lerp(tmpCoreColor, damp);
        haloUniforms.uPulse.value = 0.38 + heartbeat * 4.4 + smoothPulse * 1.05 + audioAmp * 1.8;

        const targetSweepSpeed = heavyLoad || cur === "MEMORY_RETRIEVAL" ? 1.95 : 0.52;
        smoothSweepSpeed += (targetSweepSpeed - smoothSweepSpeed) * damp;
        sweepPhase += dt * smoothSweepSpeed;
        sweepLight.position.x = Math.cos(sweepPhase) * 3.5;
        sweepLight.position.y = Math.sin(sweepPhase) * 3.5;

        const breathe = 1 + heartbeat + smoothPulse * 0.14 + audioAmp * 0.12;
        coreMesh.scale.setScalar(breathe);
        coreMesh.rotation.y += dt * (0.42 + heartbeat * 1.6) * speed;
        coreMesh.position.x += (targetTiltY * 0.14 - coreMesh.position.x) * 0.08;
        coreMesh.position.y += (-targetTiltX * 0.14 - coreMesh.position.y) * 0.08;
        haloMesh.scale.setScalar(1 + heartbeat * 2.0 + smoothPulse * 0.18);

        // Smoothly integrated labyrinth harmonic sway (zero phase jump when entering/leaving AI_THINKING)
        const targetLabSpeed = heavyLoad ? 1.45 : 0.55;
        const targetLabAmp = heavyLoad ? 0.068 : 0.018;
        smoothLabSpeed += (targetLabSpeed - smoothLabSpeed) * damp;
        smoothLabAmp += (targetLabAmp - smoothLabAmp) * damp;
        labyrinthPhase += dt * smoothLabSpeed;
        labyrinthGroup.position.z = 0.09 + Math.sin(elapsed * 1.25) * 0.04;
        labyrinthGroup.rotation.z = Math.sin(labyrinthPhase) * smoothLabAmp;
        celestialGroup.rotation.z -= dt * 0.14 * speed;

        // Smooth Kinetic Energy Arc during Thinking / Streaming / Building / Memory Recall
        const targetEnergyOpacity = heavyLoad ? 0.8 : cur === "MEMORY_RETRIEVAL" ? 0.55 : 0;
        energyArcMat.opacity += (targetEnergyOpacity - energyArcMat.opacity) * damp;
        tmpEnergyColor.setHex(cur === "MEMORY_RETRIEVAL" ? 0xf5d67b : 0x62f0ff);
        energyArcMat.color.lerp(tmpEnergyColor, damp);
        energyArcMesh.rotation.z -= dt * (heavyLoad ? 2.6 : 1.1);

        // Smooth envelope-faded ripple wave (zero abrupt opacity snap)
        const rippleActive = heavyLoad || cur === "SUCCESS";
        smoothRippleFade += ((rippleActive ? 1 : 0) - smoothRippleFade) * damp;
        if (smoothRippleFade > 0.01) {
          ripplePhase = (ripplePhase + dt * (heavyLoad ? 0.85 : 0.55)) % 1;
          rippleMesh.scale.setScalar(0.86 + ripplePhase * 1.2);
          rippleMat.color.lerp(tmpCoreColor, damp);
          rippleMat.opacity = Math.sin(ripplePhase * Math.PI) * (cur === "SUCCESS" ? 0.52 : 0.32) * smoothRippleFade;
        } else {
          rippleMat.opacity = 0;
        }

        // Live 3D Workflow Execution Progress Ring
        const targetProgOpacity = cur === "WORKFLOW_EXECUTION" ? 0.78 : 0;
        progArcMat.opacity += (targetProgOpacity - progArcMat.opacity) * 0.12;
        if (cur === "WORKFLOW_EXECUTION") {
          const frac = Math.max(0.08, Math.min(1, progressRef.current / 100));
          progArcMesh.scale.setScalar(0.99 + heartbeat * 0.35);
          progArcMesh.rotation.z = -elapsed * 0.35 * (1 - frac * 0.5);
        }

        root.rotation.x += (targetTiltX + Math.sin(elapsed * 0.7) * 0.04 - root.rotation.x) * 0.08;
        root.rotation.y += (targetTiltY + Math.cos(elapsed * 0.55) * 0.05 - root.rotation.y) * 0.08;

        renderer.render(scene, camera);
      };

      rafId = window.requestAnimationFrame(animate);

      cleanupScene = () => {
        window.cancelAnimationFrame(rafId);
        window.removeEventListener("pointermove", onPointerMove);
        progArcGeo.dispose();
        progArcMat.dispose();
        energyArcGeo.dispose();
        energyArcMat.dispose();
        rippleGeo.dispose();
        rippleMat.dispose();
        coreMat.dispose();
        haloMat.dispose();
        goldMat.dispose();
        orbitMat.dispose();
        starMat.dispose();
        pMat.dispose();
        renderer.dispose();
        renderer.domElement.remove();
        container.innerHTML = "";
      };
    }, mountDelayMs);

    return () => {
      cancelled = true;
      window.clearTimeout(initTimer);
      cleanupScene?.();
      setWebglReady(false);
    };
  }, [useWebGL, size]);

  const progCirc = 2 * Math.PI * 92;
  const progDashOffset =
    activeState === "WORKFLOW_EXECUTION"
      ? progCirc * (1 - Math.max(0.06, Math.min(100, activeProgress) / 100))
      : progCirc;

  const showCompactDetail = size === "dock" || size === "mini";
  const testId =
    size === "dock"
      ? "omnis-core-dock"
      : size === "mini"
        ? "omnis-core-mini"
        : "omnis-core-hero";

  const coreLayers = (
    <>
      {/* Subtle organic heartbeat pulse ripple radiating behind Hero Core */}
      {size === "hero" && <span className="omnis-core-heartbeat-ring" aria-hidden="true" />}

      {/* Instant-paint SVG Living Core (always frame-0 smooth, active full-time in 2D / Dock / Mini) */}
      <div
        key="svg-layer"
        className="omnis-core-layer omnis-core-svg-wrap"
        style={{
          opacity: useWebGL && webglReady ? 0 : 1,
          pointerEvents: "none",
        }}
      >
        <svg viewBox="0 0 200 200" style={{ width: "100%", height: "100%", overflow: "visible" }} aria-hidden="true">
          <defs>
            <radialGradient id={`omnisPlasma-${uid}`} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.96" />
              <stop offset="28%" stopColor={meta.accent} stopOpacity="0.92" />
              <stop offset="68%" stopColor={meta.accent} stopOpacity="0.28" />
              <stop offset="100%" stopColor={meta.accent} stopOpacity="0" />
            </radialGradient>
            <radialGradient id={`omnisOrbFill-${uid}`} cx="38%" cy="34%" r="64%">
              <stop offset="0%" stopColor="#e6fdff" stopOpacity="0.95" />
              <stop offset="32%" stopColor={meta.accent} stopOpacity="0.88" />
              <stop offset="82%" stopColor="#043347" stopOpacity="0.92" />
              <stop offset="100%" stopColor={meta.accent} stopOpacity="0.72" />
            </radialGradient>
            <linearGradient id={`omnisGold-${uid}`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#f6e3a4" />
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
              stroke={`url(#omnisGold-${uid})`}
              strokeWidth={showCompactDetail ? "2.4" : "1.3"}
              strokeOpacity="0.72"
            />
            {!showCompactDetail && (
              <>
                <polygon points="100,4 102,8 106,10 102,12 100,16 98,12 94,10 98,8" fill="#f3dd9b" />
                <polygon points="196,100 192,102 190,106 188,102 184,100 188,98 190,94 192,98" fill="#f3dd9b" />
                <polygon points="100,196 102,192 106,190 102,188 100,184 98,188 94,190 98,192" fill="#f3dd9b" />
                <polygon points="4,100 8,102 10,106 12,102 16,100 12,98 10,94 8,98" fill="#f3dd9b" />
              </>
            )}
          </g>

          {/* Nano-Banana Kinetic Thinking / Streaming Gold-Cyan Orbital Comet Arc */}
          {(activeState === "AI_THINKING"
            || activeState === "STREAMING_RESPONSE"
            || activeState === "MEMORY_RETRIEVAL") && (
            <circle
              className="omnis-core-thinking-arc"
              cx="100"
              cy="100"
              r="84"
              fill="none"
              stroke={activeState === "MEMORY_RETRIEVAL" ? "#f5d67b" : meta.accent}
              strokeWidth={showCompactDetail ? "4.6" : "2.8"}
              strokeLinecap="round"
              strokeDasharray="118 410"
              style={{ transformOrigin: "100px 100px" }}
            />
          )}

          {/* Live Workflow Execution Progress Arc */}
          {activeState === "WORKFLOW_EXECUTION" && (
            <circle
              cx="100"
              cy="100"
              r="92"
              fill="none"
              stroke={meta.accent}
              strokeWidth={showCompactDetail ? "5" : "3.2"}
              strokeLinecap="round"
              strokeDasharray={progCirc}
              strokeDashoffset={progDashOffset}
              transform="rotate(-90 100 100)"
            />
          )}

          {/* Exact Official OMNIS Emblem: Closed 360° Outer Ring + Continuous Middle↔Inner U-Turn Labyrinth */}
          <g className="omnis-core-labyrinth" fill="none" stroke={`url(#omnisGold-${uid})`} strokeLinecap="round" strokeLinejoin="round">
            {/* Unbroken 360-degree outer gold circle */}
            <circle
              cx="100"
              cy="100"
              r="76"
              strokeWidth={showCompactDetail ? "8.2" : "6.8"}
            />
            {/* Continuous Middle (top-gapped) <-> Inner (top-arched) U-turn path */}
            <path
              d="M 83.5 42.3 A 60 60 0 0 0 77.5 155.6 A 9 9 0 0 0 84.3 138.9 A 42 42 0 1 1 115.7 138.9 A 9 9 0 0 0 122.5 155.6 A 60 60 0 0 0 116.5 42.3"
              strokeWidth={showCompactDetail ? "8.0" : "6.6"}
            />
          </g>

          {/* Living Electric-Cyan Plasma Orb with Ethereal Swirling Plasma Filaments */}
          <g className="omnis-core-plasma-layer" style={{ transformOrigin: "100px 100px" }}>
            <circle cx="100" cy="100" r="35" fill={`url(#omnisPlasma-${uid})`} />
            <circle
              cx="100"
              cy="100"
              r="24"
              fill={`url(#omnisOrbFill-${uid})`}
              stroke={meta.accent}
              strokeWidth="1.35"
              strokeOpacity="0.9"
            />
            <g className="omnis-core-plasma-arcs" style={{ transformOrigin: "100px 100px" }}>
              <path
                d="M 82 97 C 90 83, 108 82, 118 95"
                fill="none"
                stroke="#e0fdff"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeOpacity="0.82"
              />
              <path
                d="M 84 108 C 94 119, 110 116, 117 103"
                fill="none"
                stroke={meta.accent}
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeOpacity="0.86"
              />
              <path
                d="M 90 90 C 98 101, 104 99, 112 111"
                fill="none"
                stroke="#ffffff"
                strokeWidth="1.2"
                strokeLinecap="round"
                strokeOpacity="0.58"
              />
            </g>
            <circle cx="100" cy="100" r="7.5" fill="#ffffff" fillOpacity="0.28" />
            <ellipse cx="92" cy="90" rx="6.5" ry="3.5" transform="rotate(-26 92 90)" fill="#ffffff" fillOpacity="0.56" />
          </g>
        </svg>
      </div>

      {/* Live Three.js WebGL Layer — only mounted in 3D mode, crossfades smoothly over SVG once ready */}
      {useWebGL && (
        <div
          key="webgl-layer"
          ref={containerRef}
          className="omnis-core-layer"
          style={{
            opacity: webglReady ? 1 : 0,
            pointerEvents: "none",
          }}
        />
      )}
    </>
  );

  if (decorative) {
    return (
      <span
        className={`omnis-core-btn ${size} decorative ${pulseKick ? "pulse-kick" : ""}`}
        data-state={activeState}
        data-testid={testId}
        aria-hidden="true"
      >
        {coreLayers}
      </span>
    );
  }

  return (
    <motion.div
      layoutId={enableSharedLayout ? "omnis-living-core" : undefined}
      transition={spatialSpring}
      style={{ display: "inline-grid", placeItems: "center" }}
    >
      <button
        type="button"
        className={`omnis-core-btn ${size} ${pulseKick ? "pulse-kick" : ""}`}
        data-state={activeState}
        data-testid={testId}
        onClick={onClick}
        aria-label={ariaLabel ?? `OMNIS Living Core — ${meta.label}: ${meta.description}`}
        title={`OMNIS Core · ${meta.label}`}
      >
        {coreLayers}
      </button>
    </motion.div>
  );
}
