import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { cleanup, render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { WorkflowCenterPage } from "../pages/WorkflowCenterPage";
import { api, type WorkflowCapabilitiesResponse } from "../api/client";

const OFFLINE_CAPS: WorkflowCapabilitiesResponse = {
  ollama_reachable: true,
  installed_models: ["mxbai-embed-large"],
  has_coding_model: false,
  has_reasoning_model: false,
  has_embedding_model: true,
  has_vision_model: false,
  coding_models: [],
  reasoning_models: [],
  embedding_models: ["mxbai-embed-large"],
  vision_models: [],
  mode: "offline_scaffold",
  reason: "Only embedding model(s) installed (mxbai-embed-large).",
  recommended_tier: "standard",
  recommended_coding_model: "qwen2.5-coder:7b",
  recommended_coding_size_gb: 4.7,
  estimated_storage_gb: 6.7,
  disk_free_gb: 120.0,
  banner_title: "Offline Project Generation Mode",
  banner_message: "No local coding model is currently installed.",
};

describe("WorkflowCenterPage Truthfulness & Model Installation Assistant", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "autonomousWorkflows").mockResolvedValue([]);
  });

  afterEach(() => {
    cleanup();
  });

  it("displays Offline Project Generation Mode banner and launches one-click model install", async () => {
    vi.spyOn(api, "workflowCapabilities").mockResolvedValue(OFFLINE_CAPS);
    const installSpy = vi
      .spyOn(api, "streamOnboardingModelInstall")
      .mockImplementation(async (_tier, _custom, onEvent) => {
        onEvent({
          event_type: "complete",
          all_succeeded: true,
          jobs: [],
        });
      });

    render(
      <MemoryRouter>
        <WorkflowCenterPage />
      </MemoryRouter>,
    );

    expect(await screen.findByTestId("offline-workflow-banner")).toBeInTheDocument();
    expect(screen.getByTestId("workflow-center-mode-badge")).toHaveTextContent("Offline Scaffold Mode");
    expect(screen.getByText(/qwen2.5-coder:7b/)).toBeInTheDocument();
    expect(screen.getByText(/4.7 GB/)).toBeInTheDocument();

    const installBtn = screen.getByRole("button", { name: /Install Recommended Models/i });
    fireEvent.click(installBtn);

    await waitFor(() =>
      expect(installSpy).toHaveBeenCalledWith(
        "standard",
        undefined,
        expect.any(Function),
        expect.any(AbortSignal),
      ),
    );
  });

  it("displays AI Synthesis Mode badge and hides offline banner when a coding model is installed", async () => {
    vi.spyOn(api, "workflowCapabilities").mockResolvedValue({
      ...OFFLINE_CAPS,
      has_coding_model: true,
      has_reasoning_model: true,
      coding_models: ["qwen2.5-coder:7b"],
      mode: "ai_synthesis",
      reason: "",
      banner_title: "AI Synthesis Mode",
    });

    render(
      <MemoryRouter>
        <WorkflowCenterPage />
      </MemoryRouter>,
    );

    expect(await screen.findByTestId("workflow-center-mode-badge")).toHaveTextContent("AI Synthesis Mode");
    expect(screen.queryByTestId("offline-workflow-banner")).not.toBeInTheDocument();
  });
});
