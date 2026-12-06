import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { FirstRunOnboarding } from "../components/FirstRunOnboarding";
import { api, getApiBaseUrl, type OnboardingStatusResponse } from "../api/client";
import { useAppStore } from "../state/app-store";

const BASE_STATUS: OnboardingStatusResponse = {
  installation_id: "omnis-abc123def4567890",
  is_first_run: true,
  resumable: false,
  has_pending_downloads: false,
  state: {
    user_id: "desktop-user",
    installation_id: "omnis-abc123def4567890",
    status: "not_started",
    current_step: "awakening",
    selected_tier: null,
    custom_models: {},
    hardware_snapshot: null,
    first_conversation_id: null,
    started_at: null,
    updated_at: null,
    completed_at: null,
  },
  owner_profile: null,
  download_jobs: [],
  ollama: { reachable: true, installed_models: [] },
};

describe("FirstRunOnboarding", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
    );
  });

  it("walks Owner-first -> Hardware Scan -> Custom Tier Install -> Launch into /chat", async () => {
    const saveOwnerSpy = vi.spyOn(api, "saveOnboardingOwner").mockResolvedValue({
      installation_id: BASE_STATUS.installation_id,
      current_step: "hardware_scan",
    });

    const scanSpy = vi.spyOn(api, "streamOnboardingScan").mockImplementation(async (onEvent) => {
      onEvent({ event_type: "probe", probe: "os_cpu", status: "verified", label: "Operating System & Processor", detail: "Windows 11 · 16 threads" });
      onEvent({ event_type: "probe", probe: "memory", status: "verified", label: "System Memory (RAM)", detail: "32.0 GB total" });
      onEvent({ event_type: "probe", probe: "gpu", status: "verified", label: "Graphics & Accelerator", detail: "RTX 4070 · 12.0 GB VRAM" });
      onEvent({ event_type: "probe", probe: "storage", status: "verified", label: "Local Storage (Model Volume)", detail: "250.0 GB free" });
      onEvent({ event_type: "probe", probe: "ollama", status: "verified", label: "Local AI Engine (Ollama)", detail: "Ollama running · 0 local model(s) installed" });
      onEvent({
        event_type: "recommendation",
        installation_id: BASE_STATUS.installation_id,
        ollama: { reachable: true, installed_models: [] },
        recommendation: {
          recommended_tier: "plus",
          compute_tier: "plus",
          rationale: "32 GB RAM and 12 GB VRAM support 14B models locally.",
          warnings: [],
          missing_models: ["qwen2.5:14b"],
          estimated_download_gb: 9.0,
        },
        tiers: {
          lite: { tier: "lite", models: {}, unique_models: ["llama3.2:3b"], missing: ["llama3.2:3b"], estimated_download_gb: 2 },
          standard: { tier: "standard", models: {}, unique_models: ["llama3.1:8b"], missing: ["llama3.1:8b"], estimated_download_gb: 4.9 },
          plus: { tier: "plus", models: {}, unique_models: ["qwen2.5:14b"], missing: ["qwen2.5:14b"], estimated_download_gb: 9.0 },
          workstation: { tier: "workstation", models: {}, unique_models: ["qwen2.5-coder:32b"], missing: ["qwen2.5-coder:32b"], estimated_download_gb: 19.0 },
          custom: { tier: "custom", models: {}, unique_models: [], missing: [], estimated_download_gb: 0 },
        },
      });
    });

    const installSpy = vi
      .spyOn(api, "streamOnboardingModelInstall")
      .mockImplementation(async (_tier, _custom, onEvent) => {
        onEvent({
          event_type: "model_progress",
          job: {
            id: "j1",
            user_id: "desktop-user",
            model_name: "qwen2.5:7b",
            role: "general",
            status: "pulling",
            digest: "sha256:1",
            total_bytes: 1000,
            completed_bytes: 500,
            percent: 50,
            status_detail: "downloading",
            error_message: "",
            attempt_count: 1,
            started_at: null,
            updated_at: null,
            completed_at: null,
          },
          speed_bps: 10485760,
          eta_seconds: 12,
        });
        onEvent({
          event_type: "complete",
          all_succeeded: true,
          jobs: [
            {
              id: "j1",
              user_id: "desktop-user",
              model_name: "qwen2.5:7b",
              role: "general",
              status: "completed",
              digest: "sha256:1",
              total_bytes: 1000,
              completed_bytes: 1000,
              percent: 100,
              status_detail: "Installed and verified in Ollama",
              error_message: "",
              attempt_count: 1,
              started_at: null,
              updated_at: null,
              completed_at: null,
            },
          ],
        });
      });

    const initSpy = vi.spyOn(api, "initializeOnboarding").mockResolvedValue({
      installation_id: BASE_STATUS.installation_id,
      status: "completed",
      selected_tier: "custom",
      resolved_models: { general: "qwen2.5:7b" },
      conversation_id: "conv-first-1",
      redirect_url: "/chat",
      preset_tiers: ["lite", "standard", "plus", "workstation"],
    });

    const refreshConvSpy = vi.fn().mockResolvedValue(undefined);
    const selectConvSpy = vi.fn().mockResolvedValue(undefined);
    useAppStore.setState({
      refreshConversations: refreshConvSpy,
      selectConversation: selectConvSpy,
    });

    const onClose = vi.fn();
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<FirstRunOnboarding initialStatus={BASE_STATUS} onClose={onClose} />} />
          <Route path="/chat" element={<div data-testid="chat-landed">Chat Ready</div>} />
        </Routes>
      </MemoryRouter>,
    );

    // Step 1: Awakening shows Installation ID and completes handshake
    expect(screen.getByText(/omnis-abc123def4567890/)).toBeInTheDocument();
    const beginBtn = await screen.findByRole("button", { name: /Begin Setup/i });
    await waitFor(() => expect(beginBtn).not.toBeDisabled());
    fireEvent.click(beginBtn);

    // Step 2: Owner Profile precedes Hardware Scan
    const nameInput = screen.getByLabelText(/Display Name/i);
    fireEvent.change(nameInput, { target: { value: "Alex Mercer" } });
    fireEvent.click(screen.getByRole("button", { name: /Continue to Hardware Scan/i }));

    await waitFor(() => expect(saveOwnerSpy).toHaveBeenCalledTimes(1));

    // Step 3: Live Hardware Scan runs and displays verified telemetry
    await waitFor(() => expect(scanSpy).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/RTX 4070 · 12.0 GB VRAM/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Review AI Models/i }));

    // Step 4: Select Custom tier, edit tag, install models
    fireEvent.click(screen.getByRole("radio", { name: /Custom/i }));
    const generalInput = screen.getByLabelText(/general model/i);
    fireEvent.change(generalInput, { target: { value: "qwen2.5:7b" } });
    fireEvent.click(screen.getByRole("button", { name: /Install Selected Models/i }));

    await waitFor(() => expect(installSpy).toHaveBeenCalledWith("custom", expect.objectContaining({ general: "qwen2.5:7b" }), expect.any(Function), expect.any(AbortSignal)));
    expect(await screen.findByText(/Installed and verified in Ollama/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Continue to Launch/i }));

    // Step 5: Initialize & Launch into /chat
    fireEvent.click(screen.getByRole("button", { name: /Launch First Conversation/i }));

    await waitFor(() => expect(initSpy).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(selectConvSpy).toHaveBeenCalledWith("conv-first-1"));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(await screen.findByTestId("chat-landed")).toBeInTheDocument();
  });

  it("skips download immediately when recommended models are already installed and shows guided setup when Ollama is missing", async () => {
    vi.spyOn(api, "saveOnboardingOwner").mockResolvedValue({
      installation_id: BASE_STATUS.installation_id,
      current_step: "hardware_scan",
    });

    // Case 1: Recommended models already installed -> immediate skip
    vi.spyOn(api, "streamOnboardingScan").mockImplementation(async (onEvent) => {
      onEvent({
        event_type: "recommendation",
        installation_id: BASE_STATUS.installation_id,
        ollama: { reachable: true, installed_models: ["llama3.1:8b", "qwen2.5-coder:7b", "mxbai-embed-large"] },
        recommendation: {
          recommended_tier: "standard",
          compute_tier: "standard",
          rationale: "16 GB RAM supports Standard tier.",
          warnings: [],
          missing_models: [],
          estimated_download_gb: 0,
        },
        tiers: {
          lite: { tier: "lite", models: {}, unique_models: ["llama3.2:3b"], missing: ["llama3.2:3b"], estimated_download_gb: 2 },
          standard: { tier: "standard", models: {}, unique_models: ["llama3.1:8b"], missing: [], estimated_download_gb: 0 },
          plus: { tier: "plus", models: {}, unique_models: ["qwen2.5:14b"], missing: ["qwen2.5:14b"], estimated_download_gb: 9 },
          workstation: { tier: "workstation", models: {}, unique_models: ["qwen2.5-coder:32b"], missing: ["qwen2.5-coder:32b"], estimated_download_gb: 19 },
          custom: { tier: "custom", models: {}, unique_models: [], missing: [], estimated_download_gb: 0 },
        },
      });
    });

    const readyStatus: OnboardingStatusResponse = {
      ...BASE_STATUS,
      state: { ...BASE_STATUS.state, current_step: "hardware_scan" },
    };
    const { unmount } = render(
      <MemoryRouter initialEntries={["/"]}>
        <FirstRunOnboarding initialStatus={readyStatus} onClose={vi.fn()} />
      </MemoryRouter>,
    );

    const reviewBtn = await screen.findByRole("button", { name: /Review AI Models/i });
    await waitFor(() => expect(reviewBtn).not.toBeDisabled());
    fireEvent.click(reviewBtn);

    expect(await screen.findByText(/All models ready locally/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Install Recommended Models/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Continue to Launch/i })).toBeInTheDocument();
    unmount();

    // Case 2: Ollama missing -> Guided local setup + Re-check button
    const offlineStatus: OnboardingStatusResponse = {
      ...BASE_STATUS,
      ollama: { reachable: false, installed_models: [] },
      state: { ...BASE_STATUS.state, current_step: "models" },
    };
    render(
      <MemoryRouter initialEntries={["/"]}>
        <FirstRunOnboarding initialStatus={offlineStatus} onClose={vi.fn()} />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("ollama-guided-setup")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Re-check Ollama/i })).toBeInTheDocument();
  });

  it("discovers dynamic backend URL from Electron preload bridge", () => {
    const origBridge = window.omnisDesktop;
    window.omnisDesktop = {
      getBackendUrl: () => "http://127.0.0.1:54321",
      request: vi.fn(),
    };
    try {
      expect(getApiBaseUrl()).toBe("http://127.0.0.1:54321");
    } finally {
      window.omnisDesktop = origBridge;
    }
  });
});
