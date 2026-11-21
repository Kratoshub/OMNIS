/// <reference types="vite/client" />

interface Window {
  omnisDesktop?: {
    request: (url: string, init?: RequestInit, requestId?: string) => Promise<unknown>;
    stream?: (
      url: string,
      init: RequestInit | undefined,
      requestId: string,
      onEvent: (event: { event_type: string; message: string; data: Record<string, unknown> }) => void,
    ) => Promise<void>;
    cancel?: (requestId: string) => void;
  };
}
