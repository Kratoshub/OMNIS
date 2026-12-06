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
import { execFile, spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const apiBase = process.env.OMNIS_API_URL ?? "http://127.0.0.1:8000";
const globalHotkey = process.env.OMNIS_GLOBAL_HOTKEY ?? "CommandOrControl+Shift+Space";
const activeRequests = new Map<string, AbortController>();
let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let wakeupTimer: NodeJS.Timeout | null = null;
let managedBackend: ChildProcess | null = null;
let latestDigestHeadline = "Personal Intelligence OS";
let isQuitting = false;

async function isBackendHealthy(timeoutMs = 1200): Promise<boolean> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${apiBase}/health`, { signal: ctrl.signal });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

async function ensureLocalBackendRunning(): Promise<void> {
  if (process.argv.includes("--smoke-test") || process.env.OMNIS_DISABLE_AUTO_BACKEND === "1") {
    return;
  }
  if (await isBackendHealthy()) {
    return;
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

  if (sidecarExe && fs.existsSync(sidecarExe)) {
    const userDataDir = app.getPath("userData");
    const defaultDbPath = path.join(userDataDir, "omnis.db");
    const defaultProjectsRoot = path.join(userDataDir, "projects");
    fs.mkdirSync(defaultProjectsRoot, { recursive: true });
    managedBackend = spawn(sidecarExe, [], {
      cwd: userDataDir,
      env: {
        ...process.env,
        OMNIS_DATABASE_PATH: process.env.OMNIS_DATABASE_PATH || defaultDbPath,
        OMNIS_PROJECTS_ROOT: process.env.OMNIS_PROJECTS_ROOT || defaultProjectsRoot,
      },
      windowsHide: true,
      stdio: "ignore",
    });
  } else if (fs.existsSync(venvPython)) {
    const args = fs.existsSync(startScript)
      ? [startScript]
      : ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"];
    managedBackend = spawn(venvPython, args, {
      cwd: repoRoot,
      windowsHide: true,
      stdio: "ignore",
    });
  }

  if (!managedBackend) return;
  managedBackend.on("exit", () => {
    managedBackend = null;
  });

  for (let i = 0; i < 25; i += 1) {
    if (await isBackendHealthy(800)) return;
    await new Promise((r) => setTimeout(r, 300));
  }
}

function stopManagedBackend(): void {
  if (!managedBackend) return;
  try {
    managedBackend.kill();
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
  const requestInit = controller ? { ...init, signal: controller.signal } : init;
  try {
    for (let attempt = 0; attempt < 10; attempt += 1) {
      try {
        response = await fetch(`${apiBase}${url}`, requestInit);
        break;
      } catch (error) {
        if (controller?.signal.aborted) throw error;
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
    }
    if (!response) {
      throw new Error(`OMNIS backend is unavailable at ${apiBase}. Start it with: uvicorn app.main:app --host 127.0.0.1 --port 8000`);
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
        response = await fetch(`${apiBase}${request.url}`, {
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
    if (!response) throw new Error(`OMNIS backend is unavailable at ${apiBase}`);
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
  if (!window.isVisible()) window.show();
  window.focus();
  if (openCommandBar && !window.webContents.isDestroyed()) {
    window.webContents.send("omnis:open-command-bar");
  }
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

function createWindow(): BrowserWindow {
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 1100,
    minHeight: 700,
    backgroundColor: "#08111f",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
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
    if (!isQuitting && tray && !process.argv.includes("--smoke-test")) {
      event.preventDefault();
      window.hide();
    }
  });
  mainWindow = window;
  return window;
}

ipcMain.handle(
  "omnis:request",
  (_event, request: { url: string; init?: RequestInit; requestId?: string }) =>
    requestApi(request.url, request.init, request.requestId),
);
ipcMain.handle(
  "omnis:trigger-wakeup-digest",
  (_event, payload: { userId?: string; force?: boolean }) =>
    mainWindow
      ? runMorningWakeupCheck(mainWindow, payload?.userId ?? "desktop-user", payload?.force ?? true)
      : { should_notify: false },
);
ipcMain.on(
  "omnis:stream",
  (event, request: { url: string; init?: RequestInit; requestId: string }) => {
    void streamApi(event.sender, request);
  },
);
ipcMain.on("omnis:cancel", (_event, requestId: string) =>
  activeRequests.get(requestId)?.abort(),
);

app.whenReady().then(async () => {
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
  stopManagedBackend();
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin" && (!tray || isQuitting)) app.quit();
});
