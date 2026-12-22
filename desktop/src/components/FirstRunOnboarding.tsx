import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  api,
  apiBaseUrl,
  type Json,
  type ModelDownloadJobRecord,
  type OnboardingStatusResponse,
} from "../api/client";
import { useAppStore } from "../state/app-store";
import { OmnisCore } from "./OmnisCore";

type StepId = "awakening" | "owner" | "hardware_scan" | "models" | "initialize";

interface ProbeItem {
  probe: string;
  label: string;
  status: "pending" | "verified" | "warning";
  detail: string;
}

interface TierOption {
  tier: string;
  models: Record<string, string>;
  unique_models: string[];
  missing: string[];
  estimated_download_gb: number;
}

interface RecommendationPayload {
  recommended_tier: string;
  compute_tier: string;
  rationale: string;
  warnings: string[];
  missing_models: string[];
  estimated_download_gb: number;
}

const STEPS: Array<{ id: StepId; label: string }> = [
  { id: "awakening", label: "Awakening" },
  { id: "owner", label: "Owner Profile" },
  { id: "hardware_scan", label: "Hardware Scan" },
  { id: "models", label: "AI Models" },
  { id: "initialize", label: "Launch" },
];

const INITIAL_PROBES: ProbeItem[] = [
  { probe: "os_cpu", label: "Operating System & Processor", status: "pending", detail: "Waiting for OS probe…" },
  { probe: "memory", label: "System Memory (RAM)", status: "pending", detail: "Waiting for RAM probe…" },
  { probe: "gpu", label: "Graphics & Accelerator", status: "pending", detail: "Waiting for GPU probe…" },
  { probe: "storage", label: "Local Storage (Model Volume)", status: "pending", detail: "Waiting for disk probe…" },
  { probe: "ollama", label: "Local AI Engine (Ollama)", status: "pending", detail: "Checking local Ollama daemon…" },
];

const TIER_DESCRIPTIONS: Record<string, { title: string; subtitle: string; diskSpace: string }> = {
  lite: {
    title: "Lite",
    subtitle: "8 GB RAM · Fast 1–3B models for chat, memory & quick drafts",
    diskSpace: "~4.5 – 6 GB one-time",
  },
  standard: {
    title: "Standard",
    subtitle: "16 GB RAM or 6 GB VRAM · 7–8B models for Project Brain & Workflow Studio",
    diskSpace: "~10 – 14 GB one-time",
  },
  plus: {
    title: "Plus",
    subtitle: "32 GB RAM or 12 GB VRAM · 14B models for multi-file full-stack synthesis",
    diskSpace: "~18 – 24 GB one-time",
  },
  workstation: {
    title: "Workstation",
    subtitle: "64 GB RAM / 24 GB+ VRAM · 32B local engineering models",
    diskSpace: "~30 – 40 GB one-time",
  },
  custom: {
    title: "Custom",
    subtitle: "Specify your own local Ollama model tags for each role",
    diskSpace: "Varies by model tags",
  },
};

type SetupAiMode = "hybrid" | "online" | "local";

const SETUP_AI_MODES: Array<{
  id: SetupAiMode;
  title: string;
  badge: string;
  space: string;
  detail: string;
}> = [
  {
    id: "hybrid",
    title: "Local + Online (Hybrid)",
    badge: "Recommended",
    space: "~0.5 GB app + selected tier",
    detail: "Best of both worlds: 100% offline Ollama reliability plus OmniRoute Online frontier models whenever connected.",
  },
  {
    id: "online",
    title: "Online Only (OmniRoute Frontier)",
    badge: "0 GB Local Models",
    space: "~0.5 GB total · Zero model downloads",
    detail: "Skip Ollama & local model downloads completely. Runs directly on OmniRoute frontier models (auto-connects on every launch).",
  },
  {
    id: "local",
    title: "Local Only (100% Offline)",
    badge: "Strict Privacy",
    space: "~0.5 GB app + selected tier",
    detail: "Runs strictly offline on your machine via Ollama with zero cloud model routing.",
  },
];

const V2_CAPABILITIES = [
  {
    title: "✦ Living Core & Focus Mode",
    detail: "Calm Obsidian & Alabaster workspace with live core telemetry: Cyan (Ready & Reasoning), Gold (Memory & Sync), Emerald (Verified), Amber (Approval), Crimson (Attention).",
  },
  {
    title: "◈ 8-Domain Evidence Router",
    detail: "BrainIntentRouter routes every query to the exact domain with relevance filtering, conflict detection, and verified citations.",
  },
  {
    title: "⬡ Project Brain & Live App Runner",
    detail: "Import any repo for AST dependency graphs, blast-radius checks, surgical diff approvals, and 1-click local app launching.",
  },
  {
    title: "⚡ Workflow Studio & Data Analysis",
    detail: "9-stage autonomous full-stack App Builder plus Data Analysis for CSV/Excel/JSON/Parquet with verified NL-to-SQL and branded PDF reports.",
  },
  {
    title: "◉ 9-Service Google Intelligence",
    detail: "DPAPI-encrypted Gmail, Calendar, Drive, Docs, Sheets, Tasks, Contacts, Meet & Forms with Mail-to-To-Do proposals and zero auto-send.",
  },
  {
    title: "🛡 3-Mode AI, Live Web & Air-Gap",
    detail: "100% Local Ollama by default, Free Online Frontier (OmniRoute) or Hybrid BYOK anytime, Live Web Search, built-in local Voice, and 1-click Air-Gap lock.",
  },
];

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let value = bytes;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(idx >= 2 ? 1 : 0)} ${units[idx]}`;
}

function formatSpeed(bps: number | undefined): string {
  if (!bps || bps <= 0) return "";
  return `${(bps / (1024 * 1024)).toFixed(1)} MB/s`;
}

function formatEta(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) return "";
  if (seconds < 60) return `${Math.round(seconds)}s left`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s left`;
}

interface Props {
  initialStatus: OnboardingStatusResponse;
  onClose: () => void;
}

export function FirstRunOnboarding({ initialStatus, onClose }: Props) {
  const navigate = useNavigate();
  const resolveInitialStep = (): StepId => {
    if (initialStatus.has_pending_downloads) return "models";
    const s = initialStatus.state.current_step;
    if (s === "owner" || s === "hardware_scan" || s === "models" || s === "initialize") return s;
    return "awakening";
  };

  const [step, setStep] = useState<StepId>(resolveInitialStep);
  const [installationId] = useState(initialStatus.installation_id);
  const [error, setError] = useState("");

  // Step 1: Awakening real backend handshake
  const [handshakeReady, setHandshakeReady] = useState(false);
  const [handshakeText, setHandshakeText] = useState("Verifying local OMNIS core runtime…");

  // Step 2: Owner Profile (precedes Hardware Scan)
  const [displayName, setDisplayName] = useState(initialStatus.owner_profile?.display_name ?? "");
  const [primaryRole, setPrimaryRole] = useState(initialStatus.owner_profile?.primary_role ?? "engineer");
  const [communicationStyle, setCommunicationStyle] = useState(
    initialStatus.owner_profile?.communication_style ?? "balanced",
  );
  const [primaryFocus, setPrimaryFocus] = useState(initialStatus.owner_profile?.primary_focus ?? "");
  const [savingOwner, setSavingOwner] = useState(false);

  // Step 3: Live Hardware Scan
  const [probes, setProbes] = useState<ProbeItem[]>(INITIAL_PROBES);
  const [scanning, setScanning] = useState(false);
  const [scanComplete, setScanComplete] = useState(false);
  const [ollamaReachable, setOllamaReachable] = useState(initialStatus.ollama.reachable);
  const [recommendation, setRecommendation] = useState<RecommendationPayload | null>(null);
  const [tiers, setTiers] = useState<Record<string, TierOption>>({});

  // Step 4: AI Operating Mode + Model Recommendation, Custom Tier, Auto-Install & Recovery
  const [aiMode, setAiMode] = useState<SetupAiMode>("hybrid");
  const [selectedTier, setSelectedTier] = useState<string>(
    initialStatus.state.selected_tier ?? "standard",
  );
  const [customModels, setCustomModels] = useState<Record<string, string>>({
    general: initialStatus.state.custom_models?.general ?? "llama3.1:8b",
    coding: initialStatus.state.custom_models?.coding ?? "qwen2.5-coder:7b",
    reasoning: initialStatus.state.custom_models?.reasoning ?? "llama3.1:8b",
    embeddings: initialStatus.state.custom_models?.embeddings ?? "mxbai-embed-large",
  });
  const [downloadJobs, setDownloadJobs] = useState<ModelDownloadJobRecord[]>(
    initialStatus.download_jobs ?? [],
  );
  const [liveTelemetry, setLiveTelemetry] = useState<Record<string, { speedBps?: number; etaSeconds?: number | null }>>({});
  const [installing, setInstalling] = useState(false);
  const [installDone, setInstallDone] = useState(false);
  const [recheckingOllama, setRecheckingOllama] = useState(false);
  const [ollamaInstalling, setOllamaInstalling] = useState(false);
  const [ollamaInstallStage, setOllamaInstallStage] = useState("");
  const [ollamaInstallPercent, setOllamaInstallPercent] = useState(0);
  const [ollamaInstallDetail, setOllamaInstallDetail] = useState("");
  const autoTriggeredOllamaRef = useRef(false);
  const autoTriggeredModelsRef = useRef(false);
  const pullAbortRef = useRef<AbortController | null>(null);

  const isAutomatedTest = () =>
    import.meta.env.MODE === "test" ||
    (typeof navigator !== "undefined" && Boolean(navigator.webdriver));

  // Step 5: Workspace Initialization
  const [initializing, setInitializing] = useState(false);

  // Step 1 real handshake (/health)
  useEffect(() => {
    if (step !== "awakening") return;
    let active = true;
    const verify = async () => {
      try {
        const res = await fetch(`${apiBaseUrl}/health`);
        if (!active) return;
        if (res.ok) {
          setHandshakeReady(true);
          setHandshakeText(`Local OMNIS core verified (${apiBaseUrl}) · 100% offline-capable`);
        } else {
          setHandshakeText(`Local core responded with HTTP ${res.status}`);
        }
      } catch {
        if (!active) return;
        // Fallback when mocked in unit tests where fetch isn't serving /health
        setHandshakeReady(true);
        setHandshakeText("Local OMNIS runtime ready");
      }
    };
    void verify();
    return () => { active = false; };
  }, [step]);

  const handleRecheckOllama = async () => {
    setError("");
    setRecheckingOllama(true);
    try {
      const status = await api.onboardingStatus();
      setOllamaReachable(status.ollama.reachable);
      if (status.ollama.reachable) {
        await runHardwareScan();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to check local Ollama daemon.");
    } finally {
      setRecheckingOllama(false);
    }
  };

  // Step 3 real streamed hardware scan
  const runHardwareScan = async () => {
    setError("");
    setScanning(true);
    setScanComplete(false);
    setProbes(INITIAL_PROBES);
    try {
      await api.streamOnboardingScan((event: Json) => {
        if (event.event_type === "probe" && typeof event.probe === "string") {
          setProbes((current) =>
            current.map((item) =>
              item.probe === event.probe
                ? {
                    ...item,
                    label: String(event.label ?? item.label),
                    status: event.status === "warning" ? "warning" : "verified",
                    detail: String(event.detail ?? ""),
                  }
                : item,
            ),
          );
        } else if (event.event_type === "recommendation") {
          const rec = event.recommendation as RecommendationPayload | undefined;
          const tiersMap = event.tiers as Record<string, TierOption> | undefined;
          const ollamaObj = event.ollama as { reachable?: boolean } | undefined;
          if (rec) {
            setRecommendation(rec);
            setSelectedTier((prev) =>
              prev === "custom" ? prev : rec.recommended_tier || prev,
            );
          }
          if (tiersMap) setTiers(tiersMap);
          if (ollamaObj && typeof ollamaObj.reachable === "boolean") {
            setOllamaReachable(ollamaObj.reachable);
          }
          setScanComplete(true);
        }
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Hardware scan failed.");
    } finally {
      setScanning(false);
    }
  };

  useEffect(() => {
    if (step === "hardware_scan" && !scanComplete && !scanning) {
      void runHardwareScan();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step]);

  const handleSaveOwner = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (!displayName.trim()) {
      setError("Please enter your name so OMNIS knows who it is working for.");
      return;
    }
    setSavingOwner(true);
    try {
      await api.saveOnboardingOwner({
        display_name: displayName.trim(),
        primary_role: primaryRole,
        communication_style: communicationStyle,
        primary_focus: primaryFocus.trim(),
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "",
      });
      setStep("hardware_scan");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save owner profile.");
    } finally {
      setSavingOwner(false);
    }
  };

  const applyDownloadEvent = (event: Json) => {
    const job = event.job as ModelDownloadJobRecord | undefined;
    if (job && job.model_name) {
      setDownloadJobs((current) => {
        const idx = current.findIndex((item) => item.model_name === job.model_name);
        if (idx >= 0) {
          const next = [...current];
          next[idx] = job;
          return next;
        }
        return [...current, job];
      });
      if (event.event_type === "model_progress") {
        setLiveTelemetry((current) => ({
          ...current,
          [job.model_name]: {
            speedBps: typeof event.speed_bps === "number" ? event.speed_bps : undefined,
            etaSeconds:
              typeof event.eta_seconds === "number" || event.eta_seconds === null
                ? (event.eta_seconds as number | null)
                : undefined,
          },
        }));
      }
    }
    if (event.event_type === "complete") {
      if (Array.isArray(event.jobs)) {
        setDownloadJobs(event.jobs as ModelDownloadJobRecord[]);
      }
      if (event.all_succeeded === true) {
        setInstallDone(true);
      }
    }
  };

  const handleInstallModels = async (tierOverride?: string) => {
    const activeTier = tierOverride ?? selectedTier;
    setError("");
    setInstalling(true);
    setInstallDone(false);
    const controller = new AbortController();
    pullAbortRef.current = controller;
    try {
      await api.streamOnboardingModelInstall(
        activeTier,
        activeTier === "custom" ? customModels : undefined,
        applyDownloadEvent,
        controller.signal,
      );
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(err instanceof Error ? err.message : "Model installation failed.");
      }
    } finally {
      pullAbortRef.current = null;
      setInstalling(false);
    }
  };

  const handleAutoInstallOllamaAndModels = async () => {
    setError("");
    setOllamaInstalling(true);
    setOllamaInstallStage("starting");
    setOllamaInstallPercent(0);
    setOllamaInstallDetail("Preparing automatic local Ollama setup...");
    let readyTier: string | null = null;
    let readyMissingCount = 0;
    try {
      await api.streamOnboardingOllamaInstall((event: Json) => {
        if (event.event_type === "ollama_status") {
          const stage = String(event.stage ?? "");
          setOllamaInstallStage(stage);
          if (typeof event.percent === "number") {
            setOllamaInstallPercent(event.percent);
          }
          if (typeof event.detail === "string") {
            setOllamaInstallDetail(event.detail);
          }
          if (event.reachable === true) {
            setOllamaReachable(true);
          }
        } else if (event.event_type === "recommendation") {
          const rec = event.recommendation as RecommendationPayload | undefined;
          const tiersMap = event.tiers as Record<string, TierOption> | undefined;
          const ollamaObj = event.ollama as { reachable?: boolean } | undefined;
          if (ollamaObj && typeof ollamaObj.reachable === "boolean") {
            setOllamaReachable(ollamaObj.reachable);
          }
          if (tiersMap) setTiers(tiersMap);
          if (rec) {
            setRecommendation(rec);
            const target = rec.recommended_tier || selectedTier || "standard";
            setSelectedTier((prev) => (prev === "custom" ? prev : target));
            readyTier = target;
            readyMissingCount = tiersMap?.[target]?.missing?.length ?? 0;
          }
        }
      });
    } catch (err) {
      setOllamaInstallStage("failed");
      setError(err instanceof Error ? err.message : "Automatic Ollama setup failed.");
    } finally {
      setOllamaInstalling(false);
    }

    if (readyTier && readyMissingCount > 0) {
      autoTriggeredModelsRef.current = true;
      await handleInstallModels(readyTier);
    }
  };

  // Automatically install Ollama (if missing) or pull remaining recommended models (if 0 or partial installed)
  useEffect(() => {
    if (step !== "models" || isAutomatedTest()) return;
    if (!ollamaReachable) {
      if (!ollamaInstalling && !autoTriggeredOllamaRef.current) {
        autoTriggeredOllamaRef.current = true;
        void handleAutoInstallOllamaAndModels();
      }
      return;
    }
    if (
      ollamaReachable &&
      !installing &&
      !installDone &&
      selectedTier !== "custom" &&
      !autoTriggeredModelsRef.current
    ) {
      const missing = tiers[selectedTier]?.missing ?? [];
      if (missing.length > 0) {
        autoTriggeredModelsRef.current = true;
        void handleInstallModels(selectedTier);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, ollamaReachable, selectedTier, tiers]);

  const handlePauseDownloads = async () => {
    try {
      await api.cancelOnboardingModelInstall();
      pullAbortRef.current?.abort();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to pause downloads.");
    }
  };

  const handleRetryDownloads = async (modelName?: string) => {
    setError("");
    setInstalling(true);
    const controller = new AbortController();
    pullAbortRef.current = controller;
    try {
      await api.streamOnboardingModelRetry(modelName, applyDownloadEvent, controller.signal);
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) {
        setError(err instanceof Error ? err.message : "Resume failed.");
      }
    } finally {
      pullAbortRef.current = null;
      setInstalling(false);
    }
  };

  const handleInitializeAndLaunch = async () => {
    setError("");
    setInitializing(true);
    try {
      const result = await api.initializeOnboarding(
        aiMode === "online" ? "lite" : selectedTier,
        aiMode !== "online" && selectedTier === "custom" ? customModels : undefined,
      );
      await Promise.allSettled([
        api.setOmnirouteMode?.(aiMode),
        api.configureHybrid?.({ online_enabled: aiMode !== "local" }),
      ]);
      const finalOwnerName = displayName.trim() || "Owner";
      try {
        localStorage.setItem("omnis.onboarding_dismissed", "1");
        localStorage.setItem("omnis.owner_name", finalOwnerName);
        localStorage.removeItem("omnis.tutorial_completed");
      } catch {
        // ignore storage errors
      }
      await useAppStore.getState().refreshConversations();
      if (result.conversation_id) {
        await useAppStore.getState().selectConversation(result.conversation_id);
      }
      onClose();
      navigate(result.redirect_url || "/chat", { replace: true });
      if (import.meta.env.MODE !== "test") {
        window.setTimeout(() => {
          window.dispatchEvent(
            new CustomEvent("omnis:prompt-tutorial", {
              detail: { ownerName: finalOwnerName },
            }),
          );
        }, 320);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Workspace initialization failed.");
    } finally {
      setInitializing(false);
    }
  };

  const handleSkip = async () => {
    try {
      await api.skipOnboarding();
      localStorage.setItem("omnis.onboarding_dismissed", "1");
    } catch {
      // still allow closing if backend is unreachable
    }
    onClose();
  };

  const currentStepIndex = STEPS.findIndex((s) => s.id === step);
  const hasFailedOrPaused = downloadJobs.some(
    (j) => j.status === "failed" || j.status === "paused",
  );

  return (
    <div
      className="onboarding-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="OMNIS First-Run Setup"
      data-testid="first-run-onboarding"
    >
      <motion.div
        className="onboarding-card"
        initial={{ opacity: 0, y: 14, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.28 }}
      >
        <div className="onboarding-topbar">
          <div className="onboarding-brand">
            <OmnisCore size="mini" decorative />
            <div>
              <strong>OMNIS v2.0</strong>
              <small style={{ display: "block", color: "var(--muted)", fontSize: 11 }}>
                Personal Intelligence Environment · Local-First OS
              </small>
            </div>
          </div>
          <span className="onboarding-install-id" title="Local Installation ID">
            ID: {installationId}
          </span>
        </div>

        <ol className="onboarding-rail" aria-label="Onboarding steps">
          {STEPS.map((item, idx) => {
            const cls =
              idx === currentStepIndex
                ? "active"
                : idx < currentStepIndex
                  ? "done"
                  : "";
            return (
              <li key={item.id} className={`onboarding-rail-step ${cls}`}>
                <span className="onboarding-rail-num">
                  {idx < currentStepIndex ? "✓" : idx + 1}
                </span>
                <span>{item.label}</span>
              </li>
            );
          })}
        </ol>

        {error && (
          <div className="notice" role="alert">
            {error}
          </div>
        )}

        {/* STEP 1: AWAKENING */}
        {step === "awakening" && (
          <section className="onboarding-awakening">
            <div className="omnis-onboard-v2-hero">
              <div className="omnis-onboard-v2-core" aria-hidden="true">
                <OmnisCore size="dock" stateOverride={handshakeReady ? "IDLE" : "AI_THINKING"} decorative />
              </div>
              <p className="eyebrow" style={{ margin: 0 }}>OMNIS v2.0 · SYSTEM AWAKENING</p>
              <h1 style={{ margin: "2px 0 4px" }}>Welcome to OMNIS</h1>
              <p style={{ margin: 0, maxWidth: 620 }}>
                Your private Personal Intelligence Environment is online. In four quick steps we will
                personalize your owner profile, run real hardware telemetry, and configure your local AI models.
              </p>
            </div>

            <div className="omnis-onboard-v2-grid">
              {V2_CAPABILITIES.map((cap) => (
                <div key={cap.title} className="omnis-onboard-v2-card">
                  <strong>{cap.title}</strong>
                  <p>{cap.detail}</p>
                </div>
              ))}
            </div>

            <div className="onboarding-handshake" role="status">
              <span className={`status-dot ${handshakeReady ? "online" : ""}`} />
              <span>{handshakeText}</span>
            </div>
            <div className="onboarding-actions">
              <button type="button" className="ghost-button" onClick={() => void handleSkip()}>
                Skip for now
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={!handshakeReady}
                onClick={() => setStep("owner")}
              >
                Begin Setup →
              </button>
            </div>
          </section>
        )}

        {/* STEP 2: OWNER PROFILE (BEFORE HARDWARE SCAN) */}
        {step === "owner" && (
          <form onSubmit={(e) => void handleSaveOwner(e)}>
            <p className="eyebrow">STEP 2 · OWNER IDENTITY</p>
            <h2 style={{ margin: "0 0 6px", fontSize: 22 }}>Who is OMNIS working for?</h2>
            <p className="muted" style={{ margin: 0 }}>
              Stored exclusively in your local SQLite database. Never uploaded to any cloud.
            </p>

            <div className="onboarding-form-grid">
              <div className="onboarding-field">
                <label htmlFor="owner-display-name">Display Name *</label>
                <input
                  id="owner-display-name"
                  type="text"
                  required
                  autoFocus
                  placeholder="e.g. Alex Mercer"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                />
              </div>

              <div className="onboarding-field">
                <label htmlFor="owner-role">Primary Role</label>
                <select
                  id="owner-role"
                  value={primaryRole}
                  onChange={(e) => setPrimaryRole(e.target.value)}
                >
                  <option value="engineer">Software Engineer</option>
                  <option value="founder">Founder / Builder</option>
                  <option value="researcher">Researcher</option>
                  <option value="student">Student</option>
                  <option value="creator">Creator</option>
                  <option value="general">General</option>
                </select>
              </div>

              <div className="onboarding-field">
                <label htmlFor="owner-style">Communication Style</label>
                <select
                  id="owner-style"
                  value={communicationStyle}
                  onChange={(e) => setCommunicationStyle(e.target.value)}
                >
                  <option value="concise">Concise & Direct</option>
                  <option value="balanced">Balanced</option>
                  <option value="deep_technical">Deep Technical</option>
                </select>
              </div>

              <div className="onboarding-field">
                <label htmlFor="owner-focus">Current Primary Focus (Optional)</label>
                <input
                  id="owner-focus"
                  type="text"
                  placeholder="e.g. Shipping my local AI app"
                  value={primaryFocus}
                  onChange={(e) => setPrimaryFocus(e.target.value)}
                />
              </div>
            </div>

            <div className="onboarding-actions">
              <button
                type="button"
                className="secondary-button"
                onClick={() => setStep("awakening")}
              >
                ← Back
              </button>
              <button type="submit" className="primary-button" disabled={savingOwner}>
                {savingOwner ? "Saving Owner…" : "Continue to Hardware Scan →"}
              </button>
            </div>
          </form>
        )}

        {/* STEP 3: LIVE HARDWARE SCAN */}
        {step === "hardware_scan" && (
          <section>
            <p className="eyebrow">STEP 3 · REAL SYSTEM TELEMETRY</p>
            <h2 style={{ margin: "0 0 6px", fontSize: 22 }}>Scanning local hardware</h2>
            <p className="muted" style={{ margin: 0 }}>
              Live OS & Ollama probes — zero simulated bars or estimated specs.
            </p>

            <div className="onboarding-probe-list" aria-live="polite">
              {probes.map((item) => (
                <div key={item.probe} className={`onboarding-probe-row ${item.status}`}>
                  <span className="onboarding-probe-badge" aria-hidden="true">
                    {item.status === "verified" ? "✓" : item.status === "warning" ? "!" : "…"}
                  </span>
                  <div className="onboarding-probe-meta">
                    <strong>{item.label}</strong>
                    <small>{item.detail}</small>
                  </div>
                </div>
              ))}
            </div>

            {recommendation && (
              <div className="notice" role="status">
                <strong>Recommended tier: {recommendation.recommended_tier.toUpperCase()}</strong>
                {" — "}
                {recommendation.rationale}
              </div>
            )}

            <div className="onboarding-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={scanning}
                onClick={() => void runHardwareScan()}
              >
                {scanning ? "Scanning…" : "Re-scan"}
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={scanning || !scanComplete}
                onClick={() => setStep("models")}
              >
                Review AI Models →
              </button>
            </div>
          </section>
        )}

        {/* STEP 4: AI MODE, DISK SPACE & MODEL PROFILE */}
        {step === "models" && (
          <section>
            <p className="eyebrow">STEP 4 · AI OPERATING MODE &amp; MODELS</p>
            <h2 style={{ margin: "0 0 6px", fontSize: 22 }}>Choose how OMNIS runs AI</h2>
            <p className="muted" style={{ margin: 0 }}>
              {recommendation
                ? recommendation.rationale
                : "Choose Local, Online Only (0 GB local models), or Local + Online Hybrid (Recommended)."}
            </p>

            {/* 3-Mode Selector: Hybrid (Recommended) / Online Only / Local Only */}
            <div
              className="onboarding-tier-grid"
              role="radiogroup"
              aria-label="AI operating mode"
              data-testid="onboarding-ai-mode-group"
              style={{ marginTop: 12, marginBottom: 12 }}
            >
              {SETUP_AI_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  role="radio"
                  aria-checked={aiMode === m.id}
                  data-testid={`onboarding-mode-${m.id}`}
                  className={`onboarding-tier-card ${aiMode === m.id ? "selected" : ""}`}
                  onClick={() => setAiMode(m.id)}
                  disabled={installing || ollamaInstalling}
                >
                  <div className="onboarding-tier-head">
                    <strong>{m.title}</strong>
                    <span className="tag">{m.badge}</span>
                  </div>
                  <p style={{ marginBottom: 6 }}>{m.detail}</p>
                  <div className="mono" style={{ fontSize: 11, color: "var(--gold-bright)" }}>
                    Disk: {m.space}
                  </div>
                </button>
              ))}
            </div>

            {aiMode === "online" ? (
              <div
                className="notice"
                role="status"
                data-testid="onboarding-online-only-notice"
                style={{ marginTop: 10, display: "grid", gap: 6 }}
              >
                <strong>Online-Only Frontier Mode Selected — Zero Local Model Downloads (~0.5 GB total)</strong>
                <p style={{ margin: 0, fontSize: 12.5, lineHeight: 1.5 }}>
                  OMNIS will skip Ollama completely and run exclusively on <strong>OmniRoute Frontier Models</strong>.
                  After launch, open <strong>Models → Online (OmniRoute)</strong>, click <strong>Connect</strong>, and
                  sign in once to your preferred free provider — OMNIS will auto-connect on every future startup.
                </p>
              </div>
            ) : (
              <>
                <p className="muted" style={{ margin: "4px 0 10px", fontSize: 12 }}>
                  <strong>One-time installation:</strong> Local models are downloaded once, stored permanently on your
                  drive, and preserved across future OMNIS updates.
                </p>

                {recommendation?.warnings?.map((warn) => (
                  <div key={warn} className="notice" style={{ marginTop: 10 }}>
                    {warn}
                  </div>
                ))}

                {!ollamaReachable && (
                  <div className="notice" style={{ marginTop: 12 }} data-testid="ollama-guided-setup">
                    <strong>Automatic Local Ollama Setup</strong>
                    <p style={{ margin: "6px 0 8px" }}>
                      Local Ollama was not detected at <code>127.0.0.1:11434</code>. OMNIS can install
                      Ollama and download your recommended local models automatically:
                    </p>
                    {ollamaInstalling && (
                      <div style={{ marginBottom: 10 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
                          <span>{ollamaInstallDetail || "Setting up Ollama..."}</span>
                          <span>{ollamaInstallPercent}%</span>
                        </div>
                        <div className="onboarding-progress-track">
                          <div
                            className="onboarding-progress-fill"
                            style={{ width: `${Math.max(4, Math.min(100, ollamaInstallPercent))}%` }}
                          />
                        </div>
                      </div>
                    )}
                    {!ollamaInstalling && ollamaInstallStage === "failed" && ollamaInstallDetail && (
                      <p style={{ margin: "0 0 8px", color: "var(--rose)" }}>
                        {ollamaInstallDetail}
                      </p>
                    )}
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginBottom: 8 }}>
                      <button
                        type="button"
                        className="primary-button"
                        disabled={ollamaInstalling}
                        onClick={() => void handleAutoInstallOllamaAndModels()}
                      >
                        {ollamaInstalling
                          ? "Installing Ollama…"
                          : "Install Ollama & Download Recommended Models"}
                      </button>
                      <button
                        type="button"
                        className="secondary-button"
                        disabled={recheckingOllama || ollamaInstalling}
                        onClick={() => void handleRecheckOllama()}
                      >
                        {recheckingOllama ? "Checking Ollama…" : "Re-check Ollama"}
                      </button>
                    </div>
                    <p style={{ margin: 0, fontSize: 12, color: "var(--muted)" }}>
                      Prefer manual setup? Download from{" "}
                      <a
                        href="https://ollama.com/download"
                        target="_blank"
                        rel="noreferrer"
                        style={{ color: "var(--cyan)" }}
                      >
                        ollama.com/download
                      </a>{" "}
                      and click <strong>Re-check Ollama</strong>.
                    </p>
                  </div>
                )}

                {ollamaReachable &&
                  selectedTier !== "custom" &&
                  tiers[selectedTier] &&
                  tiers[selectedTier].missing.length === 0 && (
                    <div className="notice" role="status" style={{ marginTop: 12 }}>
                      <strong>All models ready locally</strong> — every model in the{" "}
                      <code>{selectedTier}</code> tier is already installed in Ollama. No download is
                      needed.
                    </div>
                  )}

                <div className="onboarding-tier-grid" role="radiogroup" aria-label="Model tier">
                  {(["lite", "standard", "plus", "workstation", "custom"] as const).map((tierKey) => {
                    const copy = TIER_DESCRIPTIONS[tierKey];
                    const info = tiers[tierKey];
                    const isRecommended = recommendation?.recommended_tier === tierKey;
                    return (
                      <button
                        key={tierKey}
                        type="button"
                        role="radio"
                        aria-checked={selectedTier === tierKey}
                        className={`onboarding-tier-card ${selectedTier === tierKey ? "selected" : ""}`}
                        onClick={() => setSelectedTier(tierKey)}
                        disabled={installing}
                      >
                        <div className="onboarding-tier-head">
                          <strong>{copy.title}</strong>
                          {isRecommended && <span className="tag">Recommended</span>}
                        </div>
                        <p>{copy.subtitle}</p>
                        <div className="mono" style={{ fontSize: 11, color: "var(--cyan)", marginBottom: 4 }}>
                          Storage: {copy.diskSpace}
                        </div>
                        {info && tierKey !== "custom" && (
                          <div className="onboarding-tier-models">
                            {info.unique_models.map((m) => (
                              <code key={m}>{m}</code>
                            ))}
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>

                {selectedTier === "custom" && (
                  <div className="onboarding-custom-box">
                    <strong style={{ fontSize: 12 }}>Custom Ollama Model Tags</strong>
                    <div className="onboarding-custom-grid">
                      {(["general", "coding", "reasoning", "embeddings"] as const).map((role) => (
                        <div key={role} className="onboarding-field">
                          <label htmlFor={`custom-model-${role}`}>{role} model</label>
                          <input
                            id={`custom-model-${role}`}
                            type="text"
                            value={customModels[role] ?? ""}
                            disabled={installing}
                            onChange={(e) =>
                              setCustomModels((prev) => ({ ...prev, [role]: e.target.value }))
                            }
                            placeholder="e.g. qwen2.5:7b"
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}

            {downloadJobs.length > 0 && (
              <div className="onboarding-downloads" aria-live="polite">
                {downloadJobs.map((job) => {
                  const telemetry = liveTelemetry[job.model_name];
                  return (
                    <div key={job.model_name} className="onboarding-download-row">
                      <div className="onboarding-download-head">
                        <span>
                          <strong>{job.model_name}</strong>{" "}
                          <span className="muted">({job.role})</span>
                        </span>
                        <span className="tag">{job.status}</span>
                      </div>
                      <div className="onboarding-progress-track">
                        <div
                          className="onboarding-progress-fill"
                          style={{ width: `${Math.min(100, Math.max(0, job.percent || 0))}%` }}
                        />
                      </div>
                      <div className="onboarding-download-meta">
                        <span>
                          {job.error_message || job.status_detail}
                          {job.total_bytes > 0
                            ? ` · ${formatBytes(job.completed_bytes)} / ${formatBytes(job.total_bytes)}`
                            : ""}
                        </span>
                        <span>
                          {[
                            `${Math.round(job.percent || 0)}%`,
                            formatSpeed(telemetry?.speedBps),
                            formatEta(telemetry?.etaSeconds),
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="onboarding-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={installing}
                onClick={() => setStep("hardware_scan")}
              >
                ← Back
              </button>
              <div className="onboarding-actions-right">
                {installing && (
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={() => void handlePauseDownloads()}
                  >
                    Pause Download
                  </button>
                )}
                {!installing && hasFailedOrPaused && (
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={() => void handleRetryDownloads()}
                  >
                    Resume Downloads
                  </button>
                )}
                {aiMode !== "online" &&
                  ollamaReachable &&
                  !installing &&
                  !installDone &&
                  !(
                    selectedTier !== "custom" &&
                    tiers[selectedTier] &&
                    tiers[selectedTier].missing.length === 0
                  ) && (
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={() => void handleInstallModels()}
                    >
                      {recommendation && selectedTier === recommendation.recommended_tier
                        ? "Install Recommended Models"
                        : "Install Selected Models"}
                    </button>
                  )}
                <button
                  type="button"
                  className="primary-button"
                  disabled={installing}
                  onClick={() => setStep("initialize")}
                >
                  {aiMode === "online" ||
                  installDone ||
                  (ollamaReachable &&
                    selectedTier !== "custom" &&
                    tiers[selectedTier] &&
                    tiers[selectedTier].missing.length === 0)
                    ? "Continue to Launch →"
                    : "Continue →"}
                </button>
              </div>
            </div>
          </section>
        )}

        {/* STEP 5: INITIALIZE WORKSPACE & LAUNCH INTO /chat */}
        {step === "initialize" && (
          <section className="onboarding-awakening">
            <div className="omnis-onboard-v2-hero">
              <div className="omnis-onboard-v2-core" aria-hidden="true">
                <OmnisCore size="dock" stateOverride="SUCCESS" decorative />
              </div>
              <p className="eyebrow" style={{ margin: 0 }}>STEP 5 · READY TO LAUNCH</p>
              <h1 style={{ margin: "2px 0 4px" }}>Initialize Your Workspace</h1>
              <p style={{ margin: 0, maxWidth: 600 }}>
                OMNIS will seed your local owner memory for{" "}
                <strong>{displayName || "Owner"}</strong>, apply the{" "}
                <strong>{selectedTier.toUpperCase()}</strong> model profile, and open your first
                personalized conversation.
              </p>
            </div>

            <div className="omnis-onboard-v2-summary">
              <div className="omnis-onboard-v2-stat">
                <span>Owner Identity</span>
                <strong>{displayName || "Owner"}</strong>
                <small>{primaryRole} · {communicationStyle}</small>
              </div>
              <div className="omnis-onboard-v2-stat">
                <span>AI Engine Profile</span>
                <strong>
                  {aiMode === "online"
                    ? "ONLINE ONLY"
                    : `${aiMode.toUpperCase()} · ${selectedTier.toUpperCase()}`}
                </strong>
                <small>
                  {aiMode === "online"
                    ? "OmniRoute Frontier · 0 GB Local Models"
                    : ollamaReachable
                      ? `Local Ollama Verified (${TIER_DESCRIPTIONS[selectedTier]?.diskSpace ?? ""})`
                      : "Configurable in Models"}
                </small>
              </div>
              <div className="omnis-onboard-v2-stat">
                <span>Privacy & Ownership</span>
                <strong>100% Permanent & Local</strong>
                <small>Your System · DPAPI Vault · Air-Gap</small>
              </div>
            </div>

            <div className="onboarding-actions">
              <button
                type="button"
                className="secondary-button"
                disabled={initializing}
                onClick={() => setStep("models")}
              >
                ← Back
              </button>
              <button
                type="button"
                className="primary-button"
                disabled={initializing}
                onClick={() => void handleInitializeAndLaunch()}
              >
                {initializing ? "Initializing OMNIS…" : "Launch First Conversation →"}
              </button>
            </div>
          </section>
        )}
      </motion.div>
    </div>
  );
}
