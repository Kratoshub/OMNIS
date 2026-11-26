import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommandBar } from "../components/CommandBar";
import { SetupPage } from "../pages/SetupPage";

vi.mock("../state/app-store", () => ({
  useAppStore: Object.assign((selector?: (s: Record<string, unknown>) => unknown) => {
    const state = { connected: true, error: "", clearError: vi.fn() };
    return selector ? selector(state) : state;
  }, { getState: () => ({ clearError: vi.fn() }) }),
}));

afterEach(cleanup);

const profile = {
  hardware: { ram_gb: 16, vram_gb: 0, cpu_count: 8 },
  recommended_tier: "standard", configured_tier: "standard",
  tiers: {
    lite: { models: ["llama3.2:3b"], missing: ["llama3.2:3b"] },
    standard: { models: ["llama3:8b"], missing: ["llama3:8b"] },
    plus: { models: ["qwen2.5:14b"], missing: [] },
  },
  ollama: { reachable: true, base_url: "http://127.0.0.1:11434" },
  active_models: { default_general_model: { role: "General conversation", model: "llama3:8b", installed: false } },
  embedding_model: { model: "mxbai-embed-large", installed: true },
  cascade: { enabled: true, escalation_model: "qwen2.5-coder:14b" },
  pull_commands: ["ollama pull llama3:8b"],
};

vi.mock("../api/client", async (original) => ({
  ...(await original<typeof import("../api/client")>()),
  api: { systemProfile: vi.fn(async () => profile) },
}));

function Where() {
  const location = useLocation();
  return <output data-testid="where">{location.pathname}{location.search}</output>;
}

describe("command bar", () => {
  it("opens with Ctrl+K, filters pages and hands free text to chat without sending", async () => {
    render(<MemoryRouter><CommandBar /><Where /></MemoryRouter>);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = await screen.findByRole("combobox");
    fireEvent.change(box, { target: { value: "approv" } });
    expect(screen.getByRole("option", { name: /Approvals/ })).toBeInTheDocument();
    fireEvent.change(box, { target: { value: "summarise my week" } });
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/chat?ask=summarise%20my%20week"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("closes on Escape", async () => {
    render(<MemoryRouter><CommandBar /></MemoryRouter>);
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    const box = await screen.findByRole("combobox");
    fireEvent.keyDown(box, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});

describe("setup wizard", () => {
  it("shows hardware, recommends a tier and lists models to pull", async () => {
    render(<MemoryRouter><SetupPage /></MemoryRouter>);
    expect(await screen.findByText(/no dedicated GPU/)).toHaveTextContent("16 GB RAM");
    expect(screen.getByLabelText("Standard tier")).toHaveTextContent("Recommended for you");
    expect(screen.getByText("ollama pull llama3:8b")).toBeInTheDocument();
    expect(screen.getByText(/Smart escalation is/)).toHaveTextContent("on");
  });
});
