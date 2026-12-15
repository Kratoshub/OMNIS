/**
 * OMNIS V2 CP-4 — Signature Built-In OMNIS Voice & Bundled Audio-Reactive STT.
 *
 * - Zero user API keys required or accepted.
 * - Identical built-in OMNIS voice output across Offline, Online, and Hybrid modes.
 * - Feeds real-time audio amplitude directly into the Living Core's 60fps loop.
 * - Auto-types speech into Chat/Home and triggers execution on speech completion.
 */
import { getApiBaseUrl } from "../api/client";
import { setLiveAudioAmplitude, useCoreStore } from "../state/core-store";

interface SpeechRecEvent {
  resultIndex: number;
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
}

interface SpeechRecLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((e: SpeechRecEvent) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

let activeAudioEl: HTMLAudioElement | null = null;
let activeAudioRaf: number | null = null;
let activeRecognition: SpeechRecLike | null = null;
let activeMicStream: MediaStream | null = null;
let activeMicRaf: number | null = null;
let activeAudioCtx: AudioContext | null = null;

function stopMicMeter(): void {
  if (activeMicRaf !== null) {
    cancelAnimationFrame(activeMicRaf);
    activeMicRaf = null;
  }
  if (activeMicStream) {
    for (const track of activeMicStream.getTracks()) track.stop();
    activeMicStream = null;
  }
  if (activeAudioCtx) {
    void activeAudioCtx.close().catch(() => {});
    activeAudioCtx = null;
  }
  setLiveAudioAmplitude(0);
}

export function stopOmnisVoiceOutput(): void {
  if (activeAudioRaf !== null) {
    cancelAnimationFrame(activeAudioRaf);
    activeAudioRaf = null;
  }
  if (activeAudioEl) {
    activeAudioEl.pause();
    activeAudioEl.src = "";
    activeAudioEl = null;
  }
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  setLiveAudioAmplitude(0);
}

/** Speak text using OMNIS's built-in local signature voice (identical across all modes, zero keys). */
export async function speakWithOmnisVoice(text: string): Promise<void> {
  const clean = text.trim();
  if (!clean) return;
  stopOmnisVoiceOutput();
  const userId = localStorage.getItem("omnis.user_id") ?? "desktop-user";
  const baseUrl = getApiBaseUrl().replace(/\/+$/, "");

  try {
    const resp = await fetch(`${baseUrl}/system/voice/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, text: clean }),
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const blob = await resp.blob();
    if (blob.size < 120) throw new Error("Empty WAV");
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    activeAudioEl = audio;

    // Gentle synchronized pulse into Living Core while speaking
    const startedAt = performance.now();
    const tick = () => {
      if (!activeAudioEl || activeAudioEl.paused || activeAudioEl.ended) {
        setLiveAudioAmplitude(0);
        return;
      }
      const t = (performance.now() - startedAt) / 1000;
      const amp = 0.28 + 0.24 * Math.abs(Math.sin(t * 7.5)) + 0.14 * Math.abs(Math.cos(t * 13.0));
      setLiveAudioAmplitude(amp);
      activeAudioRaf = requestAnimationFrame(tick);
    };

    audio.onended = () => {
      URL.revokeObjectURL(url);
      stopOmnisVoiceOutput();
    };
    audio.onerror = () => {
      URL.revokeObjectURL(url);
      stopOmnisVoiceOutput();
    };
    await audio.play();
    activeAudioRaf = requestAnimationFrame(tick);
  } catch {
    // Graceful built-in browser speech fallback (still zero API keys)
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      const utter = new SpeechSynthesisUtterance(clean.slice(0, 600));
      utter.rate = 0.98;
      utter.pitch = 0.94;
      utter.onstart = () => setLiveAudioAmplitude(0.35);
      utter.onend = () => setLiveAudioAmplitude(0);
      utter.onerror = () => setLiveAudioAmplitude(0);
      window.speechSynthesis.speak(utter);
    }
  }
}

export function stopOmnisListening(): void {
  try {
    activeRecognition?.stop();
  } catch {
    // ignore
  }
  activeRecognition = null;
  stopMicMeter();
}

export interface ListenCallbacks {
  onTranscript: (text: string, isFinal: boolean) => void;
  onComplete: (finalText: string) => void;
  onError: (msg: string) => void;
  onEnd: () => void;
}

/** Start bundled microphone Speech-to-Text synchronized with Living Core audio amplitude.
 *
 * Inside Electron (where Chromium blocks Google's cloud webkitSpeechRecognition with a `network` error),
 * automatically routes through OMNIS's 100% local Windows Speech Recognition backend (`/system/voice/listen`).
 */
export async function startOmnisListening(callbacks: ListenCallbacks): Promise<boolean> {
  stopOmnisListening();
  stopOmnisVoiceOutput();

  // Start real microphone RMS amplitude meter -> Living Core 60fps loop
  try {
    if (navigator.mediaDevices?.getUserMedia) {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      activeMicStream = stream;
      const ctx = new AudioContext();
      activeAudioCtx = ctx;
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const buf = new Uint8Array(analyser.frequencyBinCount);
      const pump = () => {
        if (!activeMicStream) return;
        analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i += 1) {
          const norm = (buf[i] - 128) / 128;
          sum += norm * norm;
        }
        const rms = Math.sqrt(sum / buf.length);
        setLiveAudioAmplitude(Math.min(1, rms * 4.5));
        activeMicRaf = requestAnimationFrame(pump);
      };
      activeMicRaf = requestAnimationFrame(pump);
    }
  } catch {
    // Continue recognition cleanly even if WebAudio RMS meter is blocked
  }

  const runLocalBackendStt = async (): Promise<boolean> => {
    useCoreStore.getState().setCoreState("USER_TYPING", "Listening locally via Windows Speech Recognition…");
    try {
      const res = await fetch(`${getApiBaseUrl()}/system/voice/listen`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ timeout_seconds: 8 }),
      });
      const data = (await res.json()) as { ok?: boolean; transcript?: string; error?: string };
      stopMicMeter();
      const spoken = String(data?.transcript ?? "").trim();
      if (spoken) {
        callbacks.onTranscript(spoken, true);
        callbacks.onComplete(spoken);
        callbacks.onEnd();
        return true;
      }
      if (data?.error) {
        callbacks.onError(data.error);
      }
      callbacks.onEnd();
      return false;
    } catch (err) {
      stopMicMeter();
      callbacks.onError(err instanceof Error ? err.message : "Local voice recognition failed.");
      callbacks.onEnd();
      return false;
    }
  };

  // Inside Electron desktop runtime, Chromium's cloud webkitSpeechRecognition always throws `network`;
  // use OMNIS's 100% local Windows STT directly!
  const isElectron = typeof window !== "undefined" && Boolean((window as unknown as { omnisDesktop?: unknown }).omnisDesktop);
  const win = window as unknown as Record<string, unknown>;
  const SpeechCtor = (win.SpeechRecognition || win.webkitSpeechRecognition) as
    | (new () => SpeechRecLike)
    | undefined;

  if (isElectron || !SpeechCtor) {
    return runLocalBackendStt();
  }

  let latestFinal = "";
  let latestInterim = "";
  const rec = new SpeechCtor();
  rec.continuous = false;
  rec.interimResults = true;
  rec.lang = "en-US";
  activeRecognition = rec;

  useCoreStore.getState().setCoreState("USER_TYPING", "Listening to your voice command...");

  rec.onresult = (event) => {
    let finalChunk = "";
    let interimChunk = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const res = event.results[i];
      const txt = res[0]?.transcript ?? "";
      if (res.isFinal) finalChunk += txt;
      else interimChunk += txt;
    }
    if (finalChunk) latestFinal = `${latestFinal} ${finalChunk}`.trim();
    latestInterim = interimChunk.trim();
    const combined = `${latestFinal} ${latestInterim}`.trim();
    if (combined) {
      callbacks.onTranscript(combined, Boolean(finalChunk && !interimChunk));
    }
  };

  rec.onerror = (ev) => {
    activeRecognition = null;
    if (ev.error === "network" || ev.error === "service-not-allowed") {
      void runLocalBackendStt();
      return;
    }
    stopMicMeter();
    if (ev.error && ev.error !== "aborted" && ev.error !== "no-speech") {
      callbacks.onError(`Voice capture error: ${ev.error}`);
    }
    callbacks.onEnd();
  };

  rec.onend = () => {
    stopMicMeter();
    activeRecognition = null;
    const spoken = (latestFinal || latestInterim).trim();
    if (spoken) {
      callbacks.onComplete(spoken);
    }
    callbacks.onEnd();
  };

  try {
    rec.start();
    return true;
  } catch {
    activeRecognition = null;
    return runLocalBackendStt();
  }
}
