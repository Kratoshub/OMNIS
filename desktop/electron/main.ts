import {
  app,
  BrowserWindow,
  globalShortcut,
  ipcMain,
  Menu,
  nativeImage,
  Notification,
  shell,
  Tray,
  type WebContents,
} from "electron";
import { execFile, execFileSync, spawn, type ChildProcess } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";

const PORT_CONFLICT_EXIT_CODE = 48;
const MAX_BACKEND_START_ATTEMPTS = 3;
const BACKEND_HEALTH_MAX_POLLS = 100; // 100 * 300ms = 30s cold-start tolerance
const BACKEND_HEALTH_POLL_MS = 300;
const MAX_LOG_BYTES = 5 * 1024 * 1024;

// Required on Windows 10/11 so Electron native OS notifications render reliably in Action Center (including dev mode)
if (process.platform === "win32") {
  app.setAppUserModelId("com.omnis.desktop");
}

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

let activeApiBase = process.env.OMNIS_API_URL ?? "";
const globalHotkey = process.env.OMNIS_GLOBAL_HOTKEY ?? "CommandOrControl+Shift+Space";
const activeRequests = new Map<string, AbortController>();
let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let wakeupTimer: NodeJS.Timeout | null = null;
let managedBackend: ChildProcess | null = null;
let latestDigestHeadline = "Personal Intelligence OS";
let isQuitting = false;
const recentLogLines: string[] = [];
const localSessionToken = crypto.randomBytes(32).toString("hex");

function redactSecrets(text: string): string {
  if (!text) return text;
  return text
    .replace(/(Bearer\s+)[A-Za-z0-9\-._~+/]+=*/gi, "$1[REDACTED]")
    .replace(/\bsk-(?:proj-|live-|ant-)?[A-Za-z0-9_\-]{12,}\b/g, "[REDACTED_API_KEY]")
    .replace(/\bya29\.[A-Za-z0-9_\-]{16,}\b/g, "[REDACTED_OAUTH_TOKEN]")
    .replace(/\b1\/\/[A-Za-z0-9_\-]{16,}\b/g, "[REDACTED_REFRESH_TOKEN]")
    .replace(
      /\b(OMNIS_API_TOKEN|OPENAI_API_KEY|ANTHROPIC_API_KEY|GOOGLE_CLIENT_SECRET|client_secret|access_token|refresh_token|password)\s*([=:])\s*['"]?[^\s,'";}\r\n]+['"]?/gi,
      "$1$2[REDACTED]",
    );
}

const startupDiagnostics: BackendStartupDiagnostics = {
  status: "starting",
  backendUrl: activeApiBase,
  port: null,
  pid: null,
  logPath: "",
  attempts: 0,
  startupMs: 0,
  exitCode: null,
  lastError: "",
  recentLogLines: [],
};

function getBackendLogPath(): string {
  const logsDir = path.join(app.getPath("userData"), "logs");
  fs.mkdirSync(logsDir, { recursive: true });
  return path.join(logsDir, "backend.log");
}

function appendBackendLog(line: string): void {
  const stamp = new Date().toISOString();
  const safeLine = redactSecrets(line);
  const formatted = `[${stamp}] ${safeLine}`;
  recentLogLines.push(formatted);
  if (recentLogLines.length > 40) {
    recentLogLines.splice(0, recentLogLines.length - 40);
  }
  try {
    const logPath = startupDiagnostics.logPath || getBackendLogPath();
    startupDiagnostics.logPath = logPath;
    if (fs.existsSync(logPath) && fs.statSync(logPath).size > MAX_LOG_BYTES) {
      fs.writeFileSync(logPath, `[${stamp}] [launcher] rotated backend.log (>5MB)\n`, "utf-8");
    }
    fs.appendFileSync(logPath, `${formatted}\n`, "utf-8");
  } catch {
    // Logging must never crash Electron startup.
  }
}

function findFreeLocalPort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      if (!addr || typeof addr === "string") {
        server.close(() => reject(new Error("Unable to allocate free localhost port")));
        return;
      }
      const { port } = addr;
      server.close((closeErr) => {
        if (closeErr) reject(closeErr);
        else resolve(port);
      });
    });
  });
}

async function isVerifiedOmnisBackend(baseUrl: string, timeoutMs = 1500): Promise<boolean> {
  if (!baseUrl) return false;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const healthRes = await fetch(`${baseUrl}/health`, { signal: ctrl.signal });
    if (!healthRes.ok) return false;
    const healthJson = (await healthRes.json()) as { status?: unknown };
    if (healthJson?.status !== "ok") return false;
    const specRes = await fetch(`${baseUrl}/openapi.json`, { signal: ctrl.signal });
    if (!specRes.ok) return false;
    const specJson = (await specRes.json()) as { info?: { title?: unknown } };
    return specJson?.info?.title === "OMNIS";
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function ensureLocalBackendRunning(): Promise<void> {
  const startedAt = Date.now();
  startupDiagnostics.logPath = getBackendLogPath();
  startupDiagnostics.attempts = 0;
  startupDiagnostics.exitCode = null;
  startupDiagnostics.lastError = "";

  if (process.argv.includes("--smoke-test") || process.env.OMNIS_DISABLE_AUTO_BACKEND === "1") {
    if (!activeApiBase) activeApiBase = "http://127.0.0.1:0";
    startupDiagnostics.backendUrl = activeApiBase;
    startupDiagnostics.status = "external";
    return;
  }

  // If caller explicitly specified OMNIS_API_URL (or we are in Vite dev mode with a local backend on :8000), honor it.
  const externalCandidate =
    process.env.OMNIS_API_URL?.replace(/\/+$/, "")
    || (process.env.VITE_DEV_SERVER_URL ? "http://127.0.0.1:8000" : "");
  if (externalCandidate) {
    activeApiBase = externalCandidate;
    startupDiagnostics.backendUrl = activeApiBase;
    if (await isVerifiedOmnisBackend(activeApiBase, 2000)) {
      startupDiagnostics.status = "external";
      startupDiagnostics.startupMs = Date.now() - startedAt;
      appendBackendLog(`[launcher] Connected to external OMNIS backend at ${activeApiBase}`);
      return;
    }
    appendBackendLog(`[launcher] External backend ${activeApiBase} not healthy yet; attempting managed spawn`);
  }

  const isWin = process.platform === "win32";
  const sidecarExe = path.join(
    process.resourcesPath || "",
    "backend",
    isWin ? "omnis-backend.exe" : "omnis-backend",
  );
  const repoRoot = path.resolve(__dirname, "../..");
  const venvPython = isWin
    ? path.join(repoRoot, ".venv", "Scripts", "python.exe")
    : path.join(repoRoot, ".venv", "bin", "python");
  const startScript = path.join(repoRoot, "scripts", "start_backend.py");

  const hasSidecar = Boolean(sidecarExe && fs.existsSync(sidecarExe));
  const hasVenv = fs.existsSync(venvPython);
  if (!hasSidecar && !hasVenv) {
    startupDiagnostics.status = "launch_failed";
    startupDiagnostics.lastError = `Backend executable not found at ${sidecarExe}`;
    startupDiagnostics.startupMs = Date.now() - startedAt;
    appendBackendLog(`[launcher] ERROR: ${startupDiagnostics.lastError}`);
    return;
  }

  for (let attempt = 1; attempt <= MAX_BACKEND_START_ATTEMPTS; attempt += 1) {
    startupDiagnostics.attempts = attempt;
    let port: number;
    try {
      port = await findFreeLocalPort();
    } catch (err) {
      startupDiagnostics.status = "launch_failed";
      startupDiagnostics.lastError = err instanceof Error ? err.message : "Port allocation failed";
      appendBackendLog(`[launcher] ERROR allocating port: ${startupDiagnostics.lastError}`);
      return;
    }

    const candidateUrl = `http://127.0.0.1:${port}`;
    activeApiBase = candidateUrl;
    startupDiagnostics.backendUrl = candidateUrl;
    startupDiagnostics.port = port;
    startupDiagnostics.status = "starting";
    startupDiagnostics.exitCode = null;
    appendBackendLog(`[launcher] Attempt ${attempt}/${MAX_BACKEND_START_ATTEMPTS}: starting backend on ${candidateUrl}`);

    const userDataDir = app.getPath("userData");
    const defaultDbPath = path.join(userDataDir, "omnis.db");
    const defaultProjectsRoot = path.join(userDataDir, "projects");
    fs.mkdirSync(defaultProjectsRoot, { recursive: true });

    const basePath = process.env.PATH || "";
    const augmentedPath = process.platform === "darwin"
      ? `/opt/homebrew/bin:/usr/local/bin:${basePath}`
      : basePath;
    const childEnv: NodeJS.ProcessEnv = {
      ...process.env,
      PATH: augmentedPath,
      OMNIS_BACKEND_PORT: String(port),
      OMNIS_BACKEND_HOST: "127.0.0.1",
      OMNIS_DATABASE_PATH: process.env.OMNIS_DATABASE_PATH || defaultDbPath,
      OMNIS_PROJECTS_ROOT: process.env.OMNIS_PROJECTS_ROOT || defaultProjectsRoot,
    };

    let exitedEarly = false;
    let earlyExitCode: number | null = null;
    let sawPortConflict = false;
    let spawnErrorMsg = "";

    try {
      if (hasSidecar) {
        managedBackend = spawn(sidecarExe, [], {
          cwd: userDataDir,
          env: childEnv,
          windowsHide: true,
          stdio: ["ignore", "pipe", "pipe"],
        });
      } else {
        const args = fs.existsSync(startScript)
          ? [startScript, "--port", String(port)]
          : ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(port)];
        managedBackend = spawn(venvPython, args, {
          cwd: repoRoot,
          env: childEnv,
          windowsHide: true,
          stdio: ["ignore", "pipe", "pipe"],
        });
      }
    } catch (err) {
      startupDiagnostics.status = "launch_failed";
      startupDiagnostics.lastError = err instanceof Error ? err.message : String(err);
      appendBackendLog(`[launcher] Spawn exception: ${startupDiagnostics.lastError}`);
      continue;
    }

    startupDiagnostics.pid = managedBackend.pid ?? null;

    const handleChunk = (streamName: string, chunk: Buffer) => {
      const text = chunk.toString("utf-8");
      for (const rawLine of text.split(/\r?\n/)) {
        const line = rawLine.trim();
        if (!line) continue;
        appendBackendLog(`[${streamName}] ${line}`);
        if (line.includes("10048") || line.includes("PORT_CONFLICT") || line.toLowerCase().includes("address already in use")) {
          sawPortConflict = true;
        }
      }
    };
    managedBackend.stdout?.on("data", (d: Buffer) => handleChunk("stdout", d));
    managedBackend.stderr?.on("data", (d: Buffer) => handleChunk("stderr", d));
    managedBackend.on("error", (err: Error) => {
      spawnErrorMsg = err.message;
      exitedEarly = true;
      appendBackendLog(`[launcher] Child process error: ${err.message}`);
    });
    managedBackend.on("exit", (code: number | null, signal: NodeJS.Signals | null) => {
      exitedEarly = true;
      earlyExitCode = code;
      startupDiagnostics.exitCode = code;
      appendBackendLog(`[launcher] Backend exited (code=${String(code)}, signal=${String(signal)})`);
      managedBackend = null;
    });

    for (let poll = 0; poll < BACKEND_HEALTH_MAX_POLLS; poll += 1) {
      if (exitedEarly) break;
      if (await isVerifiedOmnisBackend(candidateUrl, 1000)) {
        startupDiagnostics.status = "ready";
        startupDiagnostics.startupMs = Date.now() - startedAt;
        startupDiagnostics.lastError = "";
        appendBackendLog(`[launcher] Backend healthy at ${candidateUrl} in ${startupDiagnostics.startupMs}ms`);
        return;
      }
      await new Promise((r) => setTimeout(r, BACKEND_HEALTH_POLL_MS));
    }

    if (sawPortConflict || earlyExitCode === PORT_CONFLICT_EXIT_CODE) {
      startupDiagnostics.status = "port_conflict";
      startupDiagnostics.lastError = `Port ${port} conflict detected; retrying on another free port`;
      appendBackendLog(`[launcher] ${startupDiagnostics.lastError}`);
      stopManagedBackend();
      continue;
    }

    if (spawnErrorMsg) {
      startupDiagnostics.status = "launch_failed";
      startupDiagnostics.lastError = spawnErrorMsg;
    } else if (exitedEarly) {
      startupDiagnostics.status = "crashed";
      startupDiagnostics.lastError = `Backend process exited unexpectedly with code ${String(earlyExitCode)}`;
    } else {
      startupDiagnostics.status = "crashed";
      startupDiagnostics.lastError = `Backend did not pass /health check at ${candidateUrl} within ${(BACKEND_HEALTH_MAX_POLLS * BACKEND_HEALTH_POLL_MS) / 1000}s`;
    }
    startupDiagnostics.startupMs = Date.now() - startedAt;
    appendBackendLog(`[launcher] Attempt ${attempt} failed: ${startupDiagnostics.lastError}`);
    stopManagedBackend();
  }
}

function stopManagedBackend(): void {
  if (!managedBackend) return;
  const pid = managedBackend.pid;
  try {
    if (pid && process.platform === "win32") {
      try {
        execFileSync("taskkill", ["/PID", String(pid), "/T", "/F"], {
          stdio: "ignore",
          timeout: 4000,
          windowsHide: true,
        });
      } catch {
        managedBackend.kill();
      }
    } else if (pid && process.platform !== "win32") {
      try {
        process.kill(-pid, "SIGTERM");
      } catch {
        managedBackend.kill();
      }
    } else {
      managedBackend.kill();
    }
  } catch {
    // Ignore shutdown errors if already exited.
  } finally {
    managedBackend = null;
  }
}

async function requestApi(
  url: string,
  init?: RequestInit,
  requestId?: string,
): Promise<unknown> {
  let response: Response | undefined;
  const controller = requestId ? new AbortController() : undefined;
  if (requestId && controller) activeRequests.set(requestId, controller);
  const mergedHeaders = new Headers(init?.headers ?? {});
  if (!mergedHeaders.has("X-OMNIS-Session")) {
    mergedHeaders.set("X-OMNIS-Session", localSessionToken);
  }
  const requestInit: RequestInit = controller
    ? { ...init, headers: mergedHeaders, signal: controller.signal }
    : { ...init, headers: mergedHeaders };
  let lastFetchError = "";
  try {
    for (let attempt = 0; attempt < 10; attempt += 1) {
      try {
        response = await fetch(`${activeApiBase}${url}`, requestInit);
        break;
      } catch (error) {
        if (controller?.signal.aborted) throw error;
        const cause = error && typeof error === "object" && "cause" in error ? (error as { cause?: { code?: string; message?: string } }).cause : undefined;
        lastFetchError = cause?.code || cause?.message || (error instanceof Error ? error.message : String(error));
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
    }
    if (!response) {
      const logHint = startupDiagnostics.logPath ? ` See log: ${startupDiagnostics.logPath}` : "";
      const detailParts = [startupDiagnostics.lastError, lastFetchError].filter(Boolean);
      const detail = detailParts.length ? ` (${detailParts.join(" · ")})` : "";
      throw new Error(`OMNIS backend is unavailable at ${activeApiBase}${detail}.${logHint}`);
    }
    const text = await response.text();
    let body: unknown = null;
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = { detail: text.slice(0, 1000) };
      }
    }
    if (!response.ok) {
      const detail = body && typeof body === "object" && "detail" in body
        ? (body as { detail?: unknown }).detail
        : undefined;
      const message = typeof detail === "string"
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `OMNIS API returned ${response.status}`;
      throw new Error(message);
    }
    return body;
  } finally {
    if (requestId) activeRequests.delete(requestId);
  }
}

async function streamApi(
  sender: WebContents,
  request: { url: string; init?: RequestInit; requestId: string },
): Promise<void> {
  const { requestId } = request;
  const controller = new AbortController();
  activeRequests.set(requestId, controller);
  const send = (payload: { event?: unknown; done?: boolean }) => {
    if (!sender.isDestroyed()) sender.send("omnis:stream-event", { requestId, ...payload });
  };
  try {
    let response: Response | undefined;
    for (let attempt = 0; attempt < 10; attempt += 1) {
      try {
        response = await fetch(`${activeApiBase}${request.url}`, {
          ...request.init,
          signal: controller.signal,
        });
        break;
      } catch (error) {
        if (controller.signal.aborted) return;
        if (attempt === 9) throw error;
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
    }
    if (!response) {
      const logHint = startupDiagnostics.logPath ? ` See log: ${startupDiagnostics.logPath}` : "";
      throw new Error(`OMNIS backend is unavailable at ${activeApiBase}.${logHint}`);
    }
    if (!response.ok) {
      const text = await response.text();
      let message = `OMNIS API returned ${response.status}`;
      try {
        const body = JSON.parse(text) as { detail?: unknown };
        if (typeof body.detail === "string") message = body.detail;
      } catch {
        if (text) message = text.slice(0, 1000);
      }
      send({ event: { event_type: "error", message, data: {} } });
      return;
    }
    if (!response.body) throw new Error("OMNIS response did not support streaming");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = "";
    while (true) {
      const { done, value } = await reader.read();
      if (controller.signal.aborted) return;
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split(/\r?\n/);
      pending = lines.pop() ?? "";
      for (const line of lines) {
        if (line) send({ event: JSON.parse(line) });
      }
      if (done) break;
    }
    if (pending.trim()) send({ event: JSON.parse(pending) });
  } catch (error) {
    if (!controller.signal.aborted) {
      send({
        event: {
          event_type: "error",
          message: error instanceof Error ? error.message : "OMNIS stream failed",
          data: {},
        },
      });
    }
  } finally {
    activeRequests.delete(requestId);
    send({ done: true });
  }
}

function createTrayIcon() {
  // 16x16 cyan/indigo OMNIS orb icon encoded as a tiny PNG data URL for cross-platform tray support
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">
    <rect width="32" height="32" rx="8" fill="#0d192a"/>
    <circle cx="16" cy="16" r="10" fill="none" stroke="#5be3d3" stroke-width="2.5"/>
    <circle cx="16" cy="16" r="4" fill="#c8a6ff"/>
  </svg>`;
  return nativeImage.createFromDataURL(`data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`);
}

function showAndTriggerCommandBar(window: BrowserWindow, openCommandBar = false) {
  if (window.isMinimized()) window.restore();
  if (!window.isVisible()) showWindowSmoothly(window, 240);
  window.focus();
  if (openCommandBar && !window.webContents.isDestroyed()) {
    window.webContents.send("omnis:open-command-bar");
  }
}

function showAndNavigate(window: BrowserWindow, route: string) {
  if (window.isMinimized()) window.restore();
  if (!window.isVisible()) showWindowSmoothly(window, 240);
  window.focus();
  if (route && !window.webContents.isDestroyed()) {
    window.webContents.send("omnis:navigate", route);
  }
}

let sseAbortController: AbortController | null = null;
let sseReconnectTimer: NodeJS.Timeout | null = null;
let trayAlertCount = 0;
const seenWorkflowToastKeys = new Set<string>();

function classifyLiveSseAlert(
  eventType: string,
  payload: Record<string, unknown>,
  prefs: Record<string, unknown>,
): { title: string; body: string; route: string; urgent?: boolean } | null {
  const ev = eventType.toLowerCase();
  if (prefs.muted === true || prefs.os_toasts_enabled === false) return null;
  if (
    prefs.in_quiet_hours_now === true
    && ev !== "system.notification.os_alert"
    && ev !== "google.meeting_soon"
  ) {
    return null;
  }

  if (
    (ev === "approval.created" || ev === "approval.pending" || (ev === "approval.changed" && Boolean(payload.added)))
    && prefs.alert_approvals !== false
  ) {
    return {
      title: `OMNIS Approval Needed: ${String(payload.title ?? payload.action ?? "Review Required").slice(0, 56)}`,
      body: String(payload.reason ?? payload.summary ?? "Open Approval Center to review and execute.").slice(0, 150),
      route: "/activity",
    };
  }
  if (ev === "workflow.updated" && prefs.alert_workflows !== false) {
    const wf = (payload.workflow ?? {}) as Record<string, unknown>;
    const wfId = String(wf.id ?? "");
    const wfState = String(wf.state ?? "").toUpperCase();
    if (wfId && ["COMPLETED", "FAILED", "AWAITING_APPROVAL"].includes(wfState)) {
      const dedupeKey = `${wfId}:${wfState}`;
      if (!seenWorkflowToastKeys.has(dedupeKey)) {
        seenWorkflowToastKeys.add(dedupeKey);
        if (seenWorkflowToastKeys.size > 80) seenWorkflowToastKeys.clear();
        const proj = String(wf.project_name ?? wf.objective ?? "Workflow Studio").slice(0, 50);
        const label = wfState === "COMPLETED" ? "Complete" : wfState === "FAILED" ? "Needs Attention" : "Approval Gate";
        return {
          title: `Workflow ${label}: ${proj}`,
          body: String(wf.blocker_reason ?? "Click to inspect or launch in Workflow Studio.").slice(0, 150),
          route: "/workflows",
        };
      }
    }
  }
  if (
    (ev === "workflow.completed" || ev === "workflow.failed" || ev === "workflow.awaiting_approval")
    && prefs.alert_workflows !== false
  ) {
    const proj = String(payload.project_name ?? payload.objective ?? "Workflow Studio").slice(0, 50);
    const label = ev === "workflow.completed" ? "Complete" : ev === "workflow.failed" ? "Needs Attention" : "Approval Needed";
    return {
      title: `Workflow ${label}: ${proj}`,
      body: String(payload.blocker_reason ?? payload.error ?? "Click to inspect or approve in Workflow Studio.").slice(0, 150),
      route: "/workflows",
      urgent: ev === "workflow.awaiting_approval" || ev === "workflow.failed",
    };
  }
  if (ev === "system.stabilization.triggered" && prefs.alert_stabilization !== false) {
    return {
      title: "OMNIS Core Stabilizing",
      body: String(payload.diagnosis ?? "Execution safely paused. Click to choose a recovery path.").slice(0, 150),
      route: "/workspace",
      urgent: true,
    };
  }
  if ((ev === "google.urgent_alert" || ev === "google.meeting_soon") && prefs.alert_google_urgent !== false) {
    return {
      title: String(payload.title ?? "Google Workspace Alert").slice(0, 64),
      body: String(payload.body ?? payload.summary ?? "Upcoming meeting or urgent workspace update.").slice(0, 150),
      route: "/google",
      urgent: ev === "google.meeting_soon",
    };
  }
  if (ev === "system.notification.os_alert") {
    return {
      title: String(payload.title ?? "OMNIS Real-Time Alert").slice(0, 64),
      body: String(payload.body ?? "Real-time notification pipeline verified.").slice(0, 150),
      route: String(payload.route ?? "/activity"),
      urgent: true,
    };
  }
  return null;
}

function startLiveEventStreamAlerts(window: BrowserWindow) {
  if (!activeApiBase || activeApiBase.endsWith(":0") || isQuitting) return;
  if (sseAbortController) sseAbortController.abort();
  const ctrl = new AbortController();
  sseAbortController = ctrl;

  const connect = async () => {
    let cachedPrefs: Record<string, unknown> = { os_toasts_enabled: true };
    let lastPrefFetch = 0;
    const getPrefs = async () => {
      if (Date.now() - lastPrefFetch > 10_000) {
        try {
          cachedPrefs = (await requestApi("/system/notifications/preferences")) as Record<string, unknown>;
          lastPrefFetch = Date.now();
        } catch {
          // keep last known prefs
        }
      }
      return cachedPrefs;
    };

    try {
      const res = await fetch(`${activeApiBase}/events/stream`, { signal: ctrl.signal });
      if (!res.ok || !res.body) throw new Error(`SSE HTTP ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!isQuitting && !ctrl.signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() ?? "";
        for (const chunk of chunks) {
          const dataLine = chunk
            .split("\n")
            .find((l) => l.startsWith("data:"))
            ?.slice(5)
            .trim();
          if (!dataLine) continue;
          try {
            const evt = JSON.parse(dataLine) as { event_type?: string; payload?: Record<string, unknown> };
            const evType = String(evt.event_type ?? "");
            const evPayload = (evt.payload ?? {}) as Record<string, unknown>;
            if (!evType) continue;
            const prefs = await getPrefs();
            const alert = classifyLiveSseAlert(evType, evPayload, prefs);
            if (!alert) continue;
            trayAlertCount += 1;
            if (tray) {
              tray.setToolTip(`OMNIS (${trayAlertCount} alert${trayAlertCount === 1 ? "" : "s"}) — ${alert.title}`);
            }
            const osDnd = alert.urgent ? false : await detectOsDoNotDisturb();
            if (!osDnd && Notification.isSupported()) {
              const notif = new Notification({
                title: alert.title,
                body: alert.body,
                icon: createTrayIcon(),
                silent: false,
              });
              notif.on("click", () => {
                trayAlertCount = 0;
                showAndNavigate(window, alert.route);
              });
              notif.show();
            }
          } catch {
            // ignore malformed SSE chunk
          }
        }
      }
    } catch {
      if (!isQuitting && !ctrl.signal.aborted) {
        sseReconnectTimer = setTimeout(() => startLiveEventStreamAlerts(window), 8000);
      }
    }
  };
  void connect();
}

function detectOsDoNotDisturb(): Promise<boolean> {
  if (process.env.OMNIS_FORCE_DND === "1") return Promise.resolve(true);
  if (process.platform !== "win32") return Promise.resolve(false);
  return new Promise((resolve) => {
    execFile(
      "powershell.exe",
      [
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        "(Get-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Notifications\\Settings' -Name 'NOC_GLOBAL_SETTING_TOASTS_ENABLED' -ErrorAction SilentlyContinue).NOC_GLOBAL_SETTING_TOASTS_ENABLED",
      ],
      { timeout: 1000, windowsHide: true },
      (_err, stdout) => {
        const trimmed = String(stdout ?? "").trim();
        resolve(trimmed === "0");
      },
    );
  });
}

function buildTrayMenu(window: BrowserWindow) {
  return Menu.buildFromTemplate([
    {
      label: `Briefing: ${latestDigestHeadline.slice(0, 64)}`,
      click: () => showAndTriggerCommandBar(window, false),
    },
    { type: "separator" },
    {
      label: "Open OMNIS",
      click: () => showAndTriggerCommandBar(window, false),
    },
    {
      label: "Send Morning Digest Now",
      click: () => { void runMorningWakeupCheck(window, "desktop-user", true); },
    },
    {
      label: `Command Bar (${globalHotkey})`,
      click: () => showAndTriggerCommandBar(window, true),
    },
    { type: "separator" },
    {
      label: "Quit OMNIS",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
}

async function runMorningWakeupCheck(
  window: BrowserWindow,
  userId = "desktop-user",
  force = false,
): Promise<Record<string, unknown>> {
  try {
    const osDndActive = await detectOsDoNotDisturb();
    const res = (await requestApi("/system/wakeup-schedule/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, os_dnd_active: osDndActive, force }),
    })) as Record<string, unknown>;
    const digest = (res?.digest ?? {}) as Record<string, unknown>;
    if (typeof digest.headline === "string" && digest.headline) {
      latestDigestHeadline = digest.headline;
      if (tray) {
        tray.setToolTip(`OMNIS — ${latestDigestHeadline}`);
        tray.setContextMenu(buildTrayMenu(window));
      }
    }
    if (res?.should_notify && Notification.isSupported()) {
      const notif = new Notification({
        title: String(digest.title ?? "OMNIS Morning Briefing"),
        body: `${String(digest.headline ?? "")}\nNext: ${String(digest.top_priority ?? "Open Mission Center")}`,
        silent: false,
      });
      notif.on("click", () => showAndTriggerCommandBar(window, false));
      notif.show();
    }
    return res;
  } catch {
    return { should_notify: false, suppressed_reason: "backend_unavailable" };
  }
}

function setupTray(window: BrowserWindow) {
  try {
    tray = new Tray(createTrayIcon());
    tray.setToolTip("OMNIS — Personal Intelligence OS");
    tray.setContextMenu(buildTrayMenu(window));
    tray.on("click", () => showAndTriggerCommandBar(window, false));
  } catch {
    // Tray creation can fail in headless/CI environments; degrade gracefully.
    tray = null;
  }
}

function setupMorningWakeupScheduler(window: BrowserWindow) {
  if (wakeupTimer) clearInterval(wakeupTimer);
  wakeupTimer = setInterval(() => {
    void runMorningWakeupCheck(window, "desktop-user", false);
  }, 45_000);
}

function setupGlobalHotkey(window: BrowserWindow) {
  try {
    globalShortcut.register(globalHotkey, () => {
      showAndTriggerCommandBar(window, true);
    });
  } catch {
    // Global shortcut registration can fail in restricted environments; degrade gracefully.
  }
}

let windowOpacityTimer: NodeJS.Timeout | null = null;
let isClosingGracefully = false;
let sleepFallbackTimer: NodeJS.Timeout | null = null;

function animateWindowOpacity(
  win: BrowserWindow,
  from: number,
  to: number,
  durationMs: number,
): Promise<void> {
  return new Promise((resolve) => {
    if (windowOpacityTimer) {
      clearInterval(windowOpacityTimer);
      windowOpacityTimer = null;
    }
    if (win.isDestroyed()) {
      resolve();
      return;
    }
    const clampedFrom = Math.max(0, Math.min(1, from));
    const clampedTo = Math.max(0, Math.min(1, to));
    win.setOpacity(clampedFrom);
    if (durationMs <= 0 || Math.abs(clampedTo - clampedFrom) < 0.005) {
      win.setOpacity(clampedTo);
      resolve();
      return;
    }
    const startedAt = Date.now();
    windowOpacityTimer = setInterval(() => {
      if (win.isDestroyed()) {
        if (windowOpacityTimer) clearInterval(windowOpacityTimer);
        windowOpacityTimer = null;
        resolve();
        return;
      }
      const progress = Math.min(1, (Date.now() - startedAt) / durationMs);
      // Cubic ease-out for silky VisionOS-grade opacity transition
      const eased = 1 - Math.pow(1 - progress, 3);
      const next = clampedFrom + (clampedTo - clampedFrom) * eased;
      win.setOpacity(Math.max(0, Math.min(1, next)));
      if (progress >= 1) {
        if (windowOpacityTimer) clearInterval(windowOpacityTimer);
        windowOpacityTimer = null;
        resolve();
      }
    }, 16);
  });
}

function showWindowSmoothly(win: BrowserWindow, durationMs = 300): void {
  if (win.isDestroyed()) return;
  win.setOpacity(0);
  win.show();
  void animateWindowOpacity(win, 0, 1, durationMs);
}

async function fadeOutAndFinishClose(win: BrowserWindow): Promise<void> {
  if (win.isDestroyed()) return;
  if (sleepFallbackTimer) {
    clearTimeout(sleepFallbackTimer);
    sleepFallbackTimer = null;
  }
  await animateWindowOpacity(win, win.getOpacity(), 0, 380);
  if (win.isDestroyed()) return;
  if (!isQuitting && tray && !process.argv.includes("--smoke-test")) {
    win.hide();
    win.setOpacity(1);
    isClosingGracefully = false;
    return;
  }
  isClosingGracefully = true;
  win.destroy();
}

function createWindow(): BrowserWindow {
  const isMac = process.platform === "darwin";
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 700,
    show: false,
    opacity: 0,
    backgroundColor: "#050505",
    titleBarStyle: isMac ? "hiddenInset" : "hidden",
    ...(isMac ? { trafficLightPosition: { x: 14, y: 12 } } : {}),
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  if (!isMac) {
    window.setMenuBarVisibility(false);
  }
  window.once("ready-to-show", () => {
    showWindowSmoothly(window, 300);
  });
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) {
      void shell.openExternal(url);
    }
    return { action: "deny" };
  });
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  void (devUrl ? window.loadURL(devUrl) : window.loadFile(path.join(__dirname, "../dist/index.html")));
  window.on("close", (event) => {
    if (isClosingGracefully || process.argv.includes("--smoke-test")) {
      return;
    }
    event.preventDefault();
    if (sleepFallbackTimer) return;
    try {
      window.webContents.send("omnis:begin-sleep");
    } catch {
      void fadeOutAndFinishClose(window);
      return;
    }
    // Safety fallback so window always closes gracefully even if renderer is busy
    sleepFallbackTimer = setTimeout(() => {
      void fadeOutAndFinishClose(window);
    }, 3600);
  });
  mainWindow = window;
  return window;
}

const ALLOWED_IPC_CHANNELS = new Set([
  "omnis:get-backend-url",
  "omnis:get-startup-diagnostics",
  "omnis:request",
  "omnis:trigger-wakeup-digest",
  "omnis:stream",
  "omnis:cancel",
  "omnis:window-control",
]);

function assertTrustedIpcSender(
  event: Electron.IpcMainEvent | Electron.IpcMainInvokeEvent,
  channel: string,
): void {
  if (!ALLOWED_IPC_CHANNELS.has(channel)) {
    throw new Error(`IPC channel rejected: ${channel}`);
  }
  if (mainWindow && event.sender !== mainWindow.webContents) {
    throw new Error(`Untrusted IPC sender rejected for ${channel}`);
  }
  if (mainWindow && event.senderFrame && event.senderFrame !== mainWindow.webContents.mainFrame) {
    throw new Error(`Subframe IPC sender rejected for ${channel}`);
  }
  const frameUrl = event.senderFrame?.url ?? "";
  const isLocalFile = frameUrl.startsWith("file://");
  const isLocalDev = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(frameUrl);
  if (frameUrl && !isLocalFile && !isLocalDev) {
    throw new Error(`Untrusted IPC origin rejected for ${channel}: ${frameUrl}`);
  }
}

function assertRelativeApiPath(url: string): string {
  if (typeof url !== "string" || !url.startsWith("/") || url.startsWith("//")) {
    throw new Error(`Blocked non-relative API path in IPC request: ${String(url)}`);
  }
  return url;
}

ipcMain.on("omnis:get-backend-url", (event) => {
  assertTrustedIpcSender(event, "omnis:get-backend-url");
  event.returnValue = activeApiBase;
});
ipcMain.handle("omnis:get-startup-diagnostics", (event) => {
  assertTrustedIpcSender(event, "omnis:get-startup-diagnostics");
  return {
    ...startupDiagnostics,
    recentLogLines: [...recentLogLines],
  };
});
ipcMain.handle(
  "omnis:request",
  (event, request: { url: string; init?: RequestInit; requestId?: string }) => {
    assertTrustedIpcSender(event, "omnis:request");
    return requestApi(assertRelativeApiPath(request.url), request.init, request.requestId);
  },
);
ipcMain.handle(
  "omnis:trigger-wakeup-digest",
  (event, payload: { userId?: string; force?: boolean }) => {
    assertTrustedIpcSender(event, "omnis:trigger-wakeup-digest");
    return mainWindow
      ? runMorningWakeupCheck(mainWindow, payload?.userId ?? "desktop-user", payload?.force ?? true)
      : { should_notify: false };
  },
);
ipcMain.on(
  "omnis:stream",
  (event, request: { url: string; init?: RequestInit; requestId: string }) => {
    assertTrustedIpcSender(event, "omnis:stream");
    void streamApi(event.sender, {
      ...request,
      url: assertRelativeApiPath(request.url),
    });
  },
);
ipcMain.on("omnis:cancel", (event, requestId: string) => {
  assertTrustedIpcSender(event, "omnis:cancel");
  activeRequests.get(requestId)?.abort();
});
ipcMain.handle(
  "omnis:window-control",
  (event, action: "minimize" | "maximize" | "close" | "isMaximized") => {
    assertTrustedIpcSender(event, "omnis:window-control");
    if (!mainWindow || mainWindow.isDestroyed()) return false;
    if (action === "minimize") {
      mainWindow.minimize();
      return true;
    }
    if (action === "maximize") {
      if (mainWindow.isMaximized()) mainWindow.unmaximize();
      else mainWindow.maximize();
      return mainWindow.isMaximized();
    }
    if (action === "close") {
      void fadeOutAndFinishClose(mainWindow);
      return true;
    }
    if (action === "isMaximized") {
      return mainWindow.isMaximized();
    }
    throw new Error(`Unsupported window control action: ${String(action)}`);
  },
);

function setupMacApplicationMenu(): void {
  if (process.platform !== "darwin") return;
  const template: Electron.MenuItemConstructorOptions[] = [
    {
      label: app.name,
      submenu: [
        { role: "about" },
        { type: "separator" },
        { role: "services" },
        { type: "separator" },
        { role: "hide" },
        { role: "hideOthers" },
        { role: "unhide" },
        { type: "separator" },
        {
          label: "Quit OMNIS",
          accelerator: "Command+Q",
          click: () => {
            isQuitting = true;
            app.quit();
          },
        },
      ],
    },
    {
      label: "Edit",
      submenu: [
        { role: "undo" },
        { role: "redo" },
        { type: "separator" },
        { role: "cut" },
        { role: "copy" },
        { role: "paste" },
        { role: "pasteAndMatchStyle" },
        { role: "delete" },
        { role: "selectAll" },
      ],
    },
    {
      label: "Window",
      submenu: [
        { role: "minimize" },
        { role: "zoom" },
        { type: "separator" },
        { role: "front" },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

app.whenReady().then(async () => {
  setupMacApplicationMenu();
  await ensureLocalBackendRunning();
  const window = createWindow();
  if (process.argv.includes("--smoke-test")) {
    window.webContents.once("did-finish-load", async () => {
      try {
        await new Promise((r) => setTimeout(r, 800));
        const mounted = await window.webContents.executeJavaScript(
          "Boolean(document.getElementById('root') && document.getElementById('root').childElementCount > 0)",
        );
        if (!mounted) {
          console.error("Smoke test failed: #root did not mount any UI");
          app.exit(1);
          return;
        }
        isQuitting = true;
        app.quit();
      } catch (err) {
        console.error("Smoke test error:", err);
        app.exit(1);
      }
    });
    window.webContents.once("did-fail-load", () => app.exit(1));
  } else {
    setupTray(window);
    setupGlobalHotkey(window);
    setupMorningWakeupScheduler(window);
    startLiveEventStreamAlerts(window);
  }
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
    else if (mainWindow) showAndTriggerCommandBar(mainWindow, false);
  });
});

app.on("before-quit", () => {
  isQuitting = true;
  if (wakeupTimer) {
    clearInterval(wakeupTimer);
    wakeupTimer = null;
  }
  if (sseReconnectTimer) {
    clearTimeout(sseReconnectTimer);
    sseReconnectTimer = null;
  }
  sseAbortController?.abort();
  stopManagedBackend();
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin" && (!tray || isQuitting)) app.quit();
});

// Phase 3 Stability Guards: never crash silently on uncaught errors or unhandled rejections
process.on("uncaughtException", (error) => {
  appendBackendLog(`[electron] uncaughtException: ${error?.stack || error?.message || String(error)}`);
});

process.on("unhandledRejection", (reason) => {
  const detail = reason instanceof Error ? reason.stack || reason.message : String(reason);
  appendBackendLog(`[electron] unhandledRejection: ${detail}`);
});
