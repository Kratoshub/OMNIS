/// <reference types="vite/client" />

interface BackendStartupDiagnostics {
  status: "ready" | "starting" | "crashed" | "port_conflict" | "launch_failed" | "external";
  backendUrl: string;
  port: number | null;
  pid: number | null;
  logPath: string;
  attempts: number;
  startupMs: number;
  exitCode: number | null;
  lastError: string;
  recentLogLines: string[];
}

interface Window {
  omnisDesktop?: {
    platform?: string;
    getBackendUrl?: () => string;
    getStartupDiagnostics?: () => Promise<BackendStartupDiagnostics>;
    request: (url: string, init?: RequestInit, requestId?: string) => Promise<unknown>;
    stream?: (
      url: string,
      init: RequestInit | undefined,
      requestId: string,
      onEvent: (event: { event_type: string; message: string; data: Record<string, unknown> }) => void,
    ) => Promise<void>;
    cancel?: (requestId: string) => void;
    onOpenCommandBar?: (callback: () => void) => () => void;
    onBeginSleep?: (callback: () => void) => () => void;
    onNavigate?: (callback: (route: string) => void) => () => void;
    triggerWakeupDigest?: (userId?: string, force?: boolean) => Promise<unknown>;
    windowControl?: (action: "minimize" | "maximize" | "close" | "isMaximized") => Promise<boolean>;
  };
}
