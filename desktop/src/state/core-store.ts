import { create } from "zustand";

export type CoreState =
  | "IDLE"
  | "USER_TYPING"
  | "AI_THINKING"
  | "STREAMING_RESPONSE"
  | "MEMORY_RETRIEVAL"
  | "WORKFLOW_EXECUTION"
  | "SUCCESS"
  | "AWAITING_APPROVAL"
  | "STABILIZING"
  | "ERROR";

export type ThemeMode = "obsidian" | "alabaster";
export type GraphicsTier = "auto" | "webgl" | "lite";
export type WorkspaceMode = "focus" | "builder" | "research";
export type ConnectivityMode = "local" | "hybrid" | "online";
export type AwakeningPace = "cinematic" | "crisp" | "instant";

export interface CoreStateMeta {
  label: string;
  colorName: string;
  description: string;
  why: string;
  guidance: string;
  accent: string;
  ringSpeed: number;
}

export const CORE_STATE_META: Record<CoreState, CoreStateMeta> = {
  IDLE: {
    label: "Ambient",
    colorName: "Cyan",
    description: "OMNIS is awake, calm, and ready.",
    why: "Steady cyan means all local systems are healthy and standing by.",
    guidance: "Type a command below, open a project, or press Ctrl+K to jump anywhere.",
    accent: "#38e8ff",
    ringSpeed: 1.0,
  },
  USER_TYPING: {
    label: "Listening",
    colorName: "Bright Cyan",
    description: "Attuned to your live command input.",
    why: "Bright cyan pulses react to your keystrokes as OMNIS prepares context.",
    guidance: "Press Enter when ready to send your request.",
    accent: "#6ff2ff",
    ringSpeed: 1.45,
  },
  AI_THINKING: {
    label: "Reasoning",
    colorName: "Electric Cyan",
    description: "Analyzing context, memory, and architecture.",
    why: "Accelerated cyan plasma & gold orbit mean the AI model is actively reasoning.",
    guidance: "No action needed — wait a moment for the response or progress update.",
    accent: "#38e8ff",
    ringSpeed: 2.7,
  },
  STREAMING_RESPONSE: {
    label: "Synthesizing",
    colorName: "Cyan Pulse",
    description: "Streaming intelligence tokens in real time.",
    why: "Energy ripples synchronize with live token output from your active model.",
    guidance: "Open Chat to watch the live stream or continue typing your next step.",
    accent: "#38e8ff",
    ringSpeed: 2.35,
  },
  MEMORY_RETRIEVAL: {
    label: "Recalling",
    colorName: "Brushed Gold",
    description: "Retrieving grounded memories and workspace context.",
    why: "Gold shimmer indicates OMNIS is syncing or recalling from Second Brain & connected Workspace.",
    guidance: "Let sync complete — grounded context will attach automatically.",
    accent: "#ecd289",
    ringSpeed: 1.9,
  },
  WORKFLOW_EXECUTION: {
    label: "Building",
    colorName: "Cyan Orbit",
    description: "Executing autonomous full-stack engineering stages.",
    why: "The outer ring tracks live workflow progress across architecture, code, and verification.",
    guidance: "Open Workflow Studio to monitor live build stages or pause anytime.",
    accent: "#38e8ff",
    ringSpeed: 2.15,
  },
  SUCCESS: {
    label: "Verified",
    colorName: "Emerald Green",
    description: "Operation completed and verified cleanly.",
    why: "Emerald bloom confirms your last action, sync, or build finished without errors.",
    guidance: "Everything is stable — you can continue with your next task.",
    accent: "#22c55e",
    ringSpeed: 1.2,
  },
  AWAITING_APPROVAL: {
    label: "Awaiting Approval",
    colorName: "Amber Gold",
    description: "A privileged action or build gate awaits your review.",
    why: "Amber glow means OMNIS paused a sensitive action (like sending an email or modifying files) for your safety.",
    guidance: "Review and explicitly Approve or Reject the pending request so OMNIS can proceed.",
    accent: "#f59e0b",
    ringSpeed: 1.05,
  },
  STABILIZING: {
    label: "Stabilizing",
    colorName: "Calm Gold",
    description: "Execution safely paused — state snapshotted and preserved.",
    why: "Slow gold rotation means OMNIS froze active reasoning/workflows cleanly without losing your project or memory.",
    guidance: "Choose Resume, Safe Resume, Terminate Workflow, or Reset Context in the Stabilization Panel.",
    accent: "#ecd289",
    ringSpeed: 0.55,
  },
  ERROR: {
    label: "Attention Needed",
    colorName: "Crimson Red",
    description: "An issue occurred — inspect status calmly.",
    why: "Crimson red indicates a failed request, offline local engine (Ollama), or interrupted sync.",
    guidance: "Check if Ollama/backend is running, retry the action, or click Stabilize Core below to reset cleanly.",
    accent: "#ef4444",
    ringSpeed: 0.65,
  },
};

export const CORE_COLOR_LEGEND: { colorName: string; hex: string; meaning: string }[] = [
  { colorName: "Cyan", hex: "#38e8ff", meaning: "Ready, listening, reasoning, streaming, or building workflows" },
  { colorName: "Gold", hex: "#ecd289", meaning: "Recalling Second Brain memory or syncing Workspace context" },
  { colorName: "Emerald", hex: "#22c55e", meaning: "Action, sync, or verification completed cleanly" },
  { colorName: "Amber", hex: "#f59e0b", meaning: "Paused safely — waiting for your explicit approval" },
  { colorName: "Crimson Red", hex: "#ef4444", meaning: "Error or offline engine — inspect reason & click Stabilize" },
];

function readStorage(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Ignore storage unavailability
  }
}

export function applyVisualAttributes(theme: ThemeMode, graphics: GraphicsTier, coreState: CoreState): void {
  if (typeof document === "undefined") return;
  document.documentElement.setAttribute("data-theme", theme);
  document.documentElement.setAttribute("data-graphics", graphics);
  document.documentElement.setAttribute("data-core-state", coreState);
}

const initialTheme = (readStorage("omnis.v2.theme", "obsidian") === "alabaster"
  ? "alabaster"
  : "obsidian") as ThemeMode;
const initialGraphics = (["auto", "webgl", "lite"].includes(readStorage("omnis.v2.graphics", "auto"))
  ? readStorage("omnis.v2.graphics", "auto")
  : "auto") as GraphicsTier;
const initialMode = (["focus", "builder", "research"].includes(readStorage("omnis.v2.mode", "focus"))
  ? readStorage("omnis.v2.mode", "focus")
  : "focus") as WorkspaceMode;
const initialAlwaysIntro = readStorage("omnis.v2.always_intro", "0") === "1";
const initialAwakeningPace = (
  ["cinematic", "crisp", "instant"].includes(readStorage("omnis.v2.awakening_pace", "cinematic"))
    ? readStorage("omnis.v2.awakening_pace", "cinematic")
    : "cinematic"
) as AwakeningPace;

applyVisualAttributes(initialTheme, initialGraphics, "IDLE");

export type OmniRouteConnectionPhase =
  | "disconnected"
  | "starting"
  | "auth_required"
  | "awaiting_provider"
  | "connected";

export interface RuntimeTelemetry {
  ownerName: string;
  ollamaReachable: boolean;
  activeModel: string;
  installedModels: string[];
  ramGb: number | null;
  vramGb: number | null;
  cpuCount: number | null;
  latencyMs: number | null;
  connectivityMode: ConnectivityMode;
  onlineProviderName: string;
  omnirouteReachable: boolean;
  omniroutePhase: OmniRouteConnectionPhase;
  omnirouteModelsCount: number;
  omnirouteActiveModel: string;
  runnerActive: boolean;
  runningWorkflows: number;
}

export interface StabilizationReport {
  snapshot_id: string;
  triggered_at: string;
  anomaly_type: string;
  trigger_reason: string;
  diagnosis: string;
  previous_core_state: string;
  elapsed_ms: number;
  active_model: string;
  conversation_id?: string | null;
  active_project?: { id: string; name: string; root_path?: string } | null;
  paused_workflows: Array<{ id: string; project_name: string; current_stage: string; progress_percent: number }>;
  running_apps_count: number;
  memory_nodes_preserved: number;
  preserved: {
    project_brain: boolean;
    second_brain_memory: boolean;
    google_workspace: boolean;
    workspace_state: boolean;
  };
}

interface CoreStoreState {
  coreState: CoreState;
  coreDetail: string;
  workflowProgress: number;
  pulseNonce: number;
  transitionNonce: number;
  theme: ThemeMode;
  graphicsTier: GraphicsTier;
  workspaceMode: WorkspaceMode;
  projectBrainOpen: boolean;
  coreInspectorOpen: boolean;
  commandPaletteOpen: boolean;
  stabilizationOpen: boolean;
  stabilizationReport: StabilizationReport | null;
  autoStabilizeEnabled: boolean;
  alwaysPlayIntro: boolean;
  awakeningPace: AwakeningPace;
  replayIntroNonce: number;
  replayAwakeningNonce: number;
  sleepShuttingDown: boolean;
  telemetry: RuntimeTelemetry;
  latestActivity: { title: string; timestamp: string; category: string } | null;

  setCoreState: (state: CoreState, detail?: string, workflowProgress?: number) => void;
  triggerKeystrokePulse: () => void;
  triggerPageTransition: () => void;
  setTheme: (theme: ThemeMode) => void;
  toggleTheme: () => void;
  setGraphicsTier: (tier: GraphicsTier) => void;
  setWorkspaceMode: (mode: WorkspaceMode) => void;
  toggleProjectBrain: (open?: boolean) => void;
  toggleCoreInspector: (open?: boolean) => void;
  toggleCommandPalette: (open?: boolean) => void;
  setStabilizationOpen: (open: boolean) => void;
  setStabilizationReport: (report: StabilizationReport | null) => void;
  setAutoStabilizeEnabled: (enabled: boolean) => void;
  setAlwaysPlayIntro: (enabled: boolean) => void;
  setAwakeningPace: (pace: AwakeningPace) => void;
  replayIntro: () => void;
  replayAwakening: () => void;
  startSleepShutdown: (onComplete?: () => void) => void;
  cancelSleepShutdown: () => void;
  patchTelemetry: (patch: Partial<RuntimeTelemetry>) => void;
  setLatestActivity: (item: { title: string; timestamp: string; category: string } | null) => void;
}

let typingResetTimer: number | undefined;
let transientResetTimer: number | undefined;
let sleepShutdownTimer: number | undefined;
let sleepDoneCallback: (() => void) | undefined;
let liveKeystrokeSeq = 0;
let liveAudioAmplitude = 0;

/** Zero-re-render monotonic counter read directly by OmnisCore's 60fps WebGL loop. */
export function getLiveKeystrokeSeq(): number {
  return liveKeystrokeSeq;
}

/** Zero-re-render live microphone / OMNIS voice amplitude (0.0 – 1.0) for audio-reactive Living Core. */
export function setLiveAudioAmplitude(amp: number): void {
  liveAudioAmplitude = Math.max(0, Math.min(1, Number.isFinite(amp) ? amp : 0));
}

export function getLiveAudioAmplitude(): number {
  return liveAudioAmplitude;
}

export const useCoreStore = create<CoreStoreState>((set, get) => ({
  coreState: "IDLE",
  coreDetail: CORE_STATE_META.IDLE.description,
  workflowProgress: 0,
  pulseNonce: 0,
  transitionNonce: 0,
  theme: initialTheme,
  graphicsTier: initialGraphics,
  workspaceMode: initialMode,
  projectBrainOpen: false,
  coreInspectorOpen: false,
  commandPaletteOpen: false,
  stabilizationOpen: false,
  stabilizationReport: null,
  autoStabilizeEnabled: readStorage("omnis.v2.auto_stabilize", "1") !== "0",
  alwaysPlayIntro: initialAlwaysIntro,
  awakeningPace: initialAwakeningPace,
  replayIntroNonce: 0,
  replayAwakeningNonce: 0,
  sleepShuttingDown: false,
  telemetry: {
    ownerName: readStorage("omnis.owner_name", ""),
    ollamaReachable: false,
    activeModel: "",
    installedModels: [],
    ramGb: null,
    vramGb: null,
    cpuCount: null,
    latencyMs: null,
    connectivityMode: "local",
    onlineProviderName: "",
    omnirouteReachable: false,
    omniroutePhase: "disconnected",
    omnirouteModelsCount: 0,
    omnirouteActiveModel: "",
    runnerActive: false,
    runningWorkflows: 0,
  },
  latestActivity: null,

  setCoreState: (coreState, detail, workflowProgress) => {
    if (transientResetTimer !== undefined) {
      window.clearTimeout(transientResetTimer);
      transientResetTimer = undefined;
    }
    const { theme, graphicsTier } = get();
    applyVisualAttributes(theme, graphicsTier, coreState);
    set((prev) => ({
      coreState,
      coreDetail: detail ?? CORE_STATE_META[coreState].description,
      workflowProgress:
        workflowProgress ?? (coreState === "WORKFLOW_EXECUTION" ? prev.workflowProgress : 0),
      pulseNonce: prev.pulseNonce + 1,
    }));
    if (coreState === "SUCCESS" || coreState === "MEMORY_RETRIEVAL") {
      transientResetTimer = window.setTimeout(() => {
        if (get().coreState === coreState) {
          applyVisualAttributes(get().theme, get().graphicsTier, "IDLE");
          set({ coreState: "IDLE", coreDetail: CORE_STATE_META.IDLE.description });
        }
      }, 3200);
    }
  },

  triggerKeystrokePulse: () => {
    const current = get().coreState;
    if (
      current === "AI_THINKING"
      || current === "STREAMING_RESPONSE"
      || current === "WORKFLOW_EXECUTION"
    ) {
      return;
    }
    // Notify the 60fps WebGL Core directly without triggering a React re-render on every character
    liveKeystrokeSeq += 1;
    if (typingResetTimer !== undefined) window.clearTimeout(typingResetTimer);
    if (current !== "USER_TYPING") {
      applyVisualAttributes(get().theme, get().graphicsTier, "USER_TYPING");
      set({
        coreState: "USER_TYPING",
        coreDetail: CORE_STATE_META.USER_TYPING.description,
      });
    }
    typingResetTimer = window.setTimeout(() => {
      if (get().coreState === "USER_TYPING") {
        applyVisualAttributes(get().theme, get().graphicsTier, "IDLE");
        set({ coreState: "IDLE", coreDetail: CORE_STATE_META.IDLE.description });
      }
    }, 1100);
  },

  triggerPageTransition: () => {
    set((prev) => ({ transitionNonce: prev.transitionNonce + 1 }));
  },

  setTheme: (theme) => {
    writeStorage("omnis.v2.theme", theme);
    applyVisualAttributes(theme, get().graphicsTier, get().coreState);
    set({ theme });
  },

  toggleTheme: () => {
    get().setTheme(get().theme === "obsidian" ? "alabaster" : "obsidian");
  },

  setGraphicsTier: (graphicsTier) => {
    writeStorage("omnis.v2.graphics", graphicsTier);
    applyVisualAttributes(get().theme, graphicsTier, get().coreState);
    set({ graphicsTier });
  },

  setWorkspaceMode: (workspaceMode) => {
    writeStorage("omnis.v2.mode", workspaceMode);
    set((prev) => ({
      workspaceMode,
      projectBrainOpen: workspaceMode === "builder" ? true : prev.projectBrainOpen,
    }));
  },

  toggleProjectBrain: (open) => {
    set((prev) => ({
      projectBrainOpen: typeof open === "boolean" ? open : !prev.projectBrainOpen,
    }));
  },

  toggleCoreInspector: (open) => {
    set((prev) => ({
      coreInspectorOpen: typeof open === "boolean" ? open : !prev.coreInspectorOpen,
    }));
  },

  toggleCommandPalette: (open) => {
    set((prev) => ({
      commandPaletteOpen: typeof open === "boolean" ? open : !prev.commandPaletteOpen,
    }));
  },

  setAlwaysPlayIntro: (alwaysPlayIntro) => {
    writeStorage("omnis.v2.always_intro", alwaysPlayIntro ? "1" : "0");
    set({ alwaysPlayIntro });
  },

  setAwakeningPace: (awakeningPace) => {
    writeStorage("omnis.v2.awakening_pace", awakeningPace);
    set({ awakeningPace });
  },

  replayIntro: () => {
    set((prev) => ({ replayIntroNonce: prev.replayIntroNonce + 1 }));
  },

  replayAwakening: () => {
    set((prev) => ({ replayAwakeningNonce: prev.replayAwakeningNonce + 1 }));
  },

  startSleepShutdown: (onComplete) => {
    if (get().sleepShuttingDown) {
      // Second click closes immediately — never trap the user
      if (sleepShutdownTimer !== undefined) window.clearTimeout(sleepShutdownTimer);
      const cb = sleepDoneCallback ?? onComplete;
      sleepDoneCallback = undefined;
      set({ sleepShuttingDown: false });
      cb?.();
      return;
    }
    sleepDoneCallback = onComplete;
    set({ sleepShuttingDown: true });
    sleepShutdownTimer = window.setTimeout(() => {
      const cb = sleepDoneCallback;
      sleepDoneCallback = undefined;
      set({ sleepShuttingDown: false });
      cb?.();
    }, 3200);
  },

  cancelSleepShutdown: () => {
    if (sleepShutdownTimer !== undefined) window.clearTimeout(sleepShutdownTimer);
    sleepDoneCallback = undefined;
    set({ sleepShuttingDown: false });
  },

  patchTelemetry: (patch) => {
    if (patch.ownerName) writeStorage("omnis.owner_name", patch.ownerName);
    set((prev) => ({ telemetry: { ...prev.telemetry, ...patch } }));
  },

  setLatestActivity: (latestActivity) => set({ latestActivity }),

  setStabilizationOpen: (stabilizationOpen) => set({ stabilizationOpen }),

  setStabilizationReport: (stabilizationReport) => set({ stabilizationReport }),

  setAutoStabilizeEnabled: (autoStabilizeEnabled) => {
    writeStorage("omnis.v2.auto_stabilize", autoStabilizeEnabled ? "1" : "0");
    set({ autoStabilizeEnabled });
  },
}));
