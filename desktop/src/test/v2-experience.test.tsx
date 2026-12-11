import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { CinematicIntro } from "../components/CinematicIntro";
import { OmnisCore3D } from "../components/OmnisCore3D";
import { Shell } from "../components/Shell";
import { SettingsPage } from "../pages/SettingsPage";
import { type CoreState, useCoreStore } from "../state/core-store";

describe("OMNIS v2 experience", () => {
  afterEach(() => {
    cleanup();
    localStorage.clear();
    useCoreStore.setState({
      coreState: "IDLE",
      workflowProgress: 0,
      theme: "obsidian",
      graphicsTier: "auto",
      workspaceMode: "focus",
      projectBrainOpen: false,
      alwaysPlayIntro: false,
    });
    document.documentElement.setAttribute("data-theme", "obsidian");
  });

  it("plays and skips the first-launch cinematic video intro and persists seen state", () => {
    render(<CinematicIntro forceMode="video" />);
    const overlay = screen.getByTestId("omnis-cinematic-intro");
    expect(overlay).toHaveAttribute("data-mode", "video");
    expect(overlay.querySelector("video")).toHaveAttribute("src", "./omnis-intro.mp4");

    fireEvent.click(screen.getByRole("button", { name: /Skip Intro/i }));
    expect(localStorage.getItem("omnis.v2.intro_seen")).toBe("1");
  });

  it("renders the fast micro-boot animation for returning launches", () => {
    render(<CinematicIntro forceMode="micro" />);
    const overlay = screen.getByTestId("omnis-cinematic-intro");
    expect(overlay).toHaveAttribute("data-mode", "micro");
    expect(screen.getByText("OMNIS")).toBeInTheDocument();
  });

  it("reflects all 9 Living Core states in the SVG fallback renderer", () => {
    const states: CoreState[] = [
      "IDLE",
      "USER_TYPING",
      "AI_THINKING",
      "STREAMING_RESPONSE",
      "MEMORY_RETRIEVAL",
      "WORKFLOW_EXECUTION",
      "SUCCESS",
      "AWAITING_APPROVAL",
      "ERROR",
    ];
    for (const state of states) {
      const { unmount } = render(<OmnisCore3D size="hero" stateOverride={state} progressOverride={65} />);
      const core = screen.getByTestId("omnis-core-hero");
      expect(core).toHaveAttribute("data-state", state);
      expect(core.querySelector("svg")).not.toBeNull();
      unmount();
    }
  });

  it("switches workspace modes, toggles theme, and opens the floating Project Brain panel", () => {
    render(
      <MemoryRouter>
        <Shell>
          <div>Workspace Content</div>
        </Shell>
      </MemoryRouter>,
    );

    // Toggle Alabaster Light theme
    fireEvent.click(screen.getByRole("button", { name: /Switch to Alabaster Light/i }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("alabaster");

    // Switch to Builder mode -> automatically opens Project Brain
    fireEvent.click(screen.getByRole("button", { name: "Builder" }));
    expect(screen.getByTestId("project-brain-panel")).toBeInTheDocument();
    expect(screen.getByText("Architecture")).toBeInTheDocument();
    expect(screen.getByText("Dependencies")).toBeInTheDocument();
    expect(screen.getByText("Decisions & Memory")).toBeInTheDocument();
  });

  it("renders the tabbed v2 Settings page and updates graphics & intro preferences", () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>,
    );

    const select = screen.getByLabelText("Living Core graphics quality");
    fireEvent.change(select, { target: { value: "lite" } });
    expect(useCoreStore.getState().graphicsTier).toBe("lite");

    const introCheckbox = screen.getByRole("checkbox", { name: /Always play full video/i });
    fireEvent.click(introCheckbox);
    expect(useCoreStore.getState().alwaysPlayIntro).toBe(true);
  });
});
