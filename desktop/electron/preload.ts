import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("omnisDesktop", {
  platform: process.platform,
  getBackendUrl: () => ipcRenderer.sendSync("omnis:get-backend-url") as string,
  getStartupDiagnostics: () => ipcRenderer.invoke("omnis:get-startup-diagnostics"),
  request: (url: string, init?: RequestInit, requestId?: string) =>
    ipcRenderer.invoke("omnis:request", { url, init, requestId }),
  cancel: (requestId: string) => ipcRenderer.send("omnis:cancel", requestId),
  stream: (
    url: string,
    init: RequestInit | undefined,
    requestId: string,
    onEvent: (event: { event_type: string; message: string; data: Record<string, unknown> }) => void,
  ) => new Promise<void>((resolve) => {
    const listener = (
      _event: Electron.IpcRendererEvent,
      payload: {
        requestId: string;
        event?: { event_type: string; message: string; data: Record<string, unknown> };
        done?: boolean;
      },
    ) => {
      if (payload.requestId !== requestId) return;
      if (payload.event) onEvent(payload.event);
      if (payload.done) {
        ipcRenderer.removeListener("omnis:stream-event", listener);
        resolve();
      }
    };
    ipcRenderer.on("omnis:stream-event", listener);
    ipcRenderer.send("omnis:stream", { url, init, requestId });
  }),
  onOpenCommandBar: (callback: () => void) => {
    const handler = () => callback();
    ipcRenderer.on("omnis:open-command-bar", handler);
    return () => ipcRenderer.removeListener("omnis:open-command-bar", handler);
  },
  onBeginSleep: (callback: () => void) => {
    const handler = () => callback();
    ipcRenderer.on("omnis:begin-sleep", handler);
    return () => ipcRenderer.removeListener("omnis:begin-sleep", handler);
  },
  onNavigate: (callback: (route: string) => void) => {
    const handler = (_event: Electron.IpcRendererEvent, route: string) => callback(String(route || "/"));
    ipcRenderer.on("omnis:navigate", handler);
    return () => ipcRenderer.removeListener("omnis:navigate", handler);
  },
  triggerWakeupDigest: (userId?: string, force = true) =>
    ipcRenderer.invoke("omnis:trigger-wakeup-digest", { userId, force }),
  windowControl: (action: "minimize" | "maximize" | "close" | "isMaximized") =>
    ipcRenderer.invoke("omnis:window-control", action),
});
