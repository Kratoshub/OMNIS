import { app, BrowserWindow, ipcMain, type WebContents } from "electron";
import path from "node:path";

const apiBase = process.env.OMNIS_API_URL ?? "http://127.0.0.1:8000";
const activeRequests = new Map<string, AbortController>();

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
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  void (devUrl ? window.loadURL(devUrl) : window.loadFile(path.join(__dirname, "../dist/index.html")));
  return window;
}

ipcMain.handle(
  "omnis:request",
  (_event, request: { url: string; init?: RequestInit; requestId?: string }) =>
    requestApi(request.url, request.init, request.requestId),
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

app.whenReady().then(() => {
  const window = createWindow();
  if (process.argv.includes("--smoke-test")) {
    window.webContents.once("did-finish-load", () => app.quit());
    window.webContents.once("did-fail-load", () => app.exit(1));
  }
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
