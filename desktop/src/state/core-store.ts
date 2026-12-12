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
  | "ERROR";

export type ThemeMode = "obsidian" | "alabaster";
export type GraphicsTier = "auto" | "webgl" | "lite";
export type WorkspaceMode = "focus" | "builder" | "research";
export type ConnectivityMode = "local" | "hybrid" | "online";
export type AwakeningPace = "cinematic" | "crisp" | "instant";

export const CORE_STATE_META: Record<
  CoreState,
  { label: string; description: string; accent: string; ringSpeed: number }
> = {
  IDLE: {
    label: "Ambient",
    description: "OMNIS is awake, calm, and ready.",
    accent: "#38e8ff",
    ringSpeed: 1.0,
  },
  USER_TYPING: {
    label: "Listening",
    description: "Attuned to your live command input.",
    accent: "#6ff2ff",
    ringSpeed: 1.45,
  },
  AI_THINKING: {
    label: "Reasoning",
    description: "Analyzing context, memory, and architecture.",
    accent: "#38e8ff",
    ringSpeed: 2.7,
  },
  STREAMING_RESPONSE: {
    label: "Synthesizing",
    description: "Streaming intelligence tokens in real time.",
    accent: "#38e8ff",
    ringSpeed: 2.35,
  },
  MEMORY_RETRIEVAL: {
    label: "Recalling",
    description: "Retrieving grounded memories and past decisions.",
    accent: "#ecd289",
    ringSpeed: 1.9,
  },
  WORKFLOW_EXECUTION: {
    label: "Building",
    description: "Executing autonomous full-stack engineering stages.",
    accent: "#38e8ff",
    ringSpeed: 2.15,
  },
  SUCCESS: {
    label: "Verified",
    description: "Operation completed and verified cleanly.",
    accent: "#22c55e",
    ringSpeed: 1.2,
  },
  AWAITING_APPROVAL: {
    label: "Awaiting Approval",
    description: "A privileged action or build gate awaits your review.",
    accent: "#f59e0b",
    ringSpeed: 1.05,
  },
  ERROR: {
    label: "Attention Needed",
    description: "An issue occurred — inspect status calmly.",
    accent: "#ef4444",
    ringSpeed: 0.65,
  },
};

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
  runnerActive: boolean;
  runningWorkflows: number;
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
    if (typingResetTimer !== undefined) window.clearTimeout(typingResetTimer);
    applyVisualAttributes(get().theme, get().graphicsTier, "USER_TYPING");
    set((prev) => ({
      coreState: "USER_TYPING",
      coreDetail: CORE_STATE_META.USER_TYPING.description,
      pulseNonce: prev.pulseNonce + 1,
    }));
    typingResetTimer = window.setTimeout(() => {
      if (get().coreState === "USER_TYPING") {
        applyVisualAttributes(get().theme, get().graphicsTier, "IDLE");
        set({ coreState: "IDLE", coreDetail: CORE_STATE_META.IDLE.description });
      }
    }, 1050);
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
    }, 1400);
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
}));
