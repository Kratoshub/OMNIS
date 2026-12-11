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

export const CORE_STATE_META: Record<
  CoreState,
  { label: string; description: string; accent: string; ringSpeed: number }
> = {
  IDLE: {
    label: "Ambient",
    description: "OMNIS is awake, listening, and ready.",
    accent: "#38e8ff",
    ringSpeed: 1,
  },
  USER_TYPING: {
    label: "Listening",
    description: "Attuned to your active input.",
    accent: "#5ff0ff",
    ringSpeed: 1.5,
  },
  AI_THINKING: {
    label: "Reasoning",
    description: "Local intelligence is analyzing context and planning.",
    accent: "#38e8ff",
    ringSpeed: 2.8,
  },
  STREAMING_RESPONSE: {
    label: "Synthesizing",
    description: "Streaming response tokens in real time.",
    accent: "#38e8ff",
    ringSpeed: 2.4,
  },
  MEMORY_RETRIEVAL: {
    label: "Recalling",
    description: "Retrieving grounded memories and project decisions.",
    accent: "#d8b863",
    ringSpeed: 1.9,
  },
  WORKFLOW_EXECUTION: {
    label: "Building",
    description: "Executing autonomous engineering workflow stages.",
    accent: "#38e8ff",
    ringSpeed: 2.2,
  },
  SUCCESS: {
    label: "Verified",
    description: "Operation completed and verified cleanly.",
    accent: "#2ce5a7",
    ringSpeed: 1.2,
  },
  AWAITING_APPROVAL: {
    label: "Awaiting Approval",
    description: "A privileged action or plan needs your review.",
    accent: "#f5b74f",
    ringSpeed: 1.1,
  },
  ERROR: {
    label: "Attention Needed",
    description: "An issue occurred — inspect details calmly.",
    accent: "#f06478",
    ringSpeed: 0.7,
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
    // Ignore storage quota or private-mode errors
  }
}

export function applyThemeToDocument(theme: ThemeMode): void {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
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

applyThemeToDocument(initialTheme);

interface CoreStoreState {
  coreState: CoreState;
  coreDetail: string;
  workflowProgress: number;
  pulseNonce: number;
  theme: ThemeMode;
  graphicsTier: GraphicsTier;
  workspaceMode: WorkspaceMode;
  projectBrainOpen: boolean;
  alwaysPlayIntro: boolean;
  replayIntroNonce: number;
  setCoreState: (state: CoreState, detail?: string, workflowProgress?: number) => void;
  triggerKeystrokePulse: () => void;
  setTheme: (theme: ThemeMode) => void;
  toggleTheme: () => void;
  setGraphicsTier: (tier: GraphicsTier) => void;
  setWorkspaceMode: (mode: WorkspaceMode) => void;
  toggleProjectBrain: (open?: boolean) => void;
  setAlwaysPlayIntro: (enabled: boolean) => void;
  replayIntro: () => void;
}

let typingResetTimer: number | undefined;
let transientResetTimer: number | undefined;

export const useCoreStore = create<CoreStoreState>((set, get) => ({
  coreState: "IDLE",
  coreDetail: CORE_STATE_META.IDLE.description,
  workflowProgress: 0,
  pulseNonce: 0,
  theme: initialTheme,
  graphicsTier: initialGraphics,
  workspaceMode: initialMode,
  projectBrainOpen: false,
  alwaysPlayIntro: initialAlwaysIntro,
  replayIntroNonce: 0,

  setCoreState: (coreState, detail, workflowProgress) => {
    if (transientResetTimer !== undefined) {
      window.clearTimeout(transientResetTimer);
      transientResetTimer = undefined;
    }
    set((prev) => ({
      coreState,
      coreDetail: detail ?? CORE_STATE_META[coreState].description,
      workflowProgress: workflowProgress ?? (coreState === "WORKFLOW_EXECUTION" ? prev.workflowProgress : 0),
      pulseNonce: prev.pulseNonce + 1,
    }));
    if (coreState === "SUCCESS" || coreState === "MEMORY_RETRIEVAL") {
      transientResetTimer = window.setTimeout(() => {
        if (get().coreState === coreState) {
          set({ coreState: "IDLE", coreDetail: CORE_STATE_META.IDLE.description });
        }
      }, 3200);
    }
  },

  triggerKeystrokePulse: () => {
    const current = get().coreState;
    if (current === "AI_THINKING" || current === "STREAMING_RESPONSE" || current === "WORKFLOW_EXECUTION") {
      return;
    }
    if (typingResetTimer !== undefined) window.clearTimeout(typingResetTimer);
    set((prev) => ({
      coreState: "USER_TYPING",
      coreDetail: CORE_STATE_META.USER_TYPING.description,
      pulseNonce: prev.pulseNonce + 1,
    }));
    typingResetTimer = window.setTimeout(() => {
      if (get().coreState === "USER_TYPING") {
        set({ coreState: "IDLE", coreDetail: CORE_STATE_META.IDLE.description });
      }
    }, 1100);
  },

  setTheme: (theme) => {
    writeStorage("omnis.v2.theme", theme);
    applyThemeToDocument(theme);
    set({ theme });
  },

  toggleTheme: () => {
    const next: ThemeMode = get().theme === "obsidian" ? "alabaster" : "obsidian";
    get().setTheme(next);
  },

  setGraphicsTier: (graphicsTier) => {
    writeStorage("omnis.v2.graphics", graphicsTier);
    set({ graphicsTier });
  },

  setWorkspaceMode: (workspaceMode) => {
    writeStorage("omnis.v2.mode", workspaceMode);
    set({
      workspaceMode,
      projectBrainOpen: workspaceMode === "builder" ? true : get().projectBrainOpen,
    });
  },

  toggleProjectBrain: (open) => {
    set((prev) => ({ projectBrainOpen: typeof open === "boolean" ? open : !prev.projectBrainOpen }));
  },

  setAlwaysPlayIntro: (alwaysPlayIntro) => {
    writeStorage("omnis.v2.always_intro", alwaysPlayIntro ? "1" : "0");
    set({ alwaysPlayIntro });
  },

  replayIntro: () => {
    set((prev) => ({ replayIntroNonce: prev.replayIntroNonce + 1 }));
  },
}));
