import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import App from "../App";
import { OmnisCore } from "../components/OmnisCore";
import { StartupExperience } from "../components/StartupExperience";
import { type CoreState, useCoreStore } from "../state/core-store";

describe("OMNIS v2 Obsidian Glass OS", () => {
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
      coreInspectorOpen: false,
      commandPaletteOpen: false,
      alwaysPlayIntro: false,
    });
    document.documentElement.setAttribute("data-theme", "obsidian");
    document.documentElement.setAttribute("data-graphics", "auto");
  });

  it("plays and skips first-launch cinematic video intro and persists intro_seen", () => {
    render(<StartupExperience forceMode="video" />);
    const overlay = screen.getByTestId("omnis-startup-overlay");
    expect(overlay).toHaveAttribute("data-mode", "video");
    expect(overlay.querySelector("video")).toHaveAttribute("src", "./omnis-intro.mp4");

    fireEvent.click(screen.getByRole("button", { name: /Skip Intro/i }));
    expect(localStorage.getItem("omnis.v2.intro_seen")).toBe("1");
  });

  it("renders fast micro-boot animation for returning launches", () => {
    render(<StartupExperience forceMode="micro" />);
    const overlay = screen.getByTestId("omnis-startup-overlay");
    expect(overlay).toHaveAttribute("data-mode", "micro");
    expect(screen.getByText("OMNIS")).toBeInTheDocument();
  });

  it("renders true-to-logo Living Core across all 9 activity states without WebGL errors", () => {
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
    for (const st of states) {
      const { unmount } = render(<OmnisCore size="hero" stateOverride={st} progressOverride={72} />);
      const core = screen.getByTestId("omnis-core-hero");
      expect(core).toHaveAttribute("data-state", st);
      expect(core.querySelector("svg")).not.toBeNull();
      unmount();
    }
  });

  it("renders the cinematic Home hub, pulses Core on typing, toggles Alabaster theme, opens Project Brain & Command Palette", async () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("omnis-core-hero")).toBeInTheDocument();
    expect(screen.getByTestId("omnis-core-dock")).toBeInTheDocument();
    expect(screen.getByTestId("omnis-core-mini")).toBeInTheDocument();
    expect(screen.getByTestId("omnis-ambient-pulse")).toBeInTheDocument();
    expect(document.querySelectorAll('img[src*="omnis-icon.png"]').length).toBe(0);
    expect(screen.getByPlaceholderText(/What would you like to build today/i)).toBeInTheDocument();
    expect(screen.getByText(/Continue Project/i)).toBeInTheDocument();
    expect(screen.getByText(/Workflow Studio/i)).toBeInTheDocument();
    // On Home, time sits in the frameless top-left ambient HUD (not in topbar)
    expect(screen.getByTestId("home-ambient-clock-calendar")).toBeInTheDocument();
    expect(screen.queryByTestId("topbar-ambient-clock")).not.toBeInTheDocument();

    // Typing in universal composer pulses all Living Cores (hero, dock, composer mini)
    fireEvent.change(screen.getByLabelText("Universal command to OMNIS"), {
      target: { value: "Build a CRM" },
    });
    expect(useCoreStore.getState().coreState).toBe("USER_TYPING");
    expect(screen.getByTestId("omnis-core-hero")).toHaveAttribute("data-state", "USER_TYPING");
    expect(screen.getByTestId("omnis-core-dock")).toHaveAttribute("data-state", "USER_TYPING");
    expect(screen.getByTestId("omnis-core-mini")).toHaveAttribute("data-state", "USER_TYPING");

    // Toggle Alabaster Light Mode
    fireEvent.click(screen.getByRole("button", { name: /Switch to Alabaster Light/i }));
    expect(document.documentElement.getAttribute("data-theme")).toBe("alabaster");

    // Open expandable Project Brain Drawer — Home mini card hides so it never overlaps composer
    expect(screen.getByTestId("home-project-brain-mini")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /◈ Project Brain$/i }));
    expect(screen.getByTestId("project-brain-drawer")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByTestId("home-project-brain-mini")).not.toBeInTheDocument();
    });

    // Open Core Intelligence Control Center Popover
    fireEvent.click(screen.getByTestId("omnis-core-hero"));
    expect(screen.getByTestId("omnis-intelligence-control-center")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Local" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hybrid" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Online" })).toBeInTheDocument();

    // Open Ctrl+K Command Palette
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.getByTestId("omnis-command-palette")).toBeInTheDocument();
  });

  it("renders Workspace, 9-stage Workflow Studio, Projects, Memory, Models, Activity, and Settings", () => {
    const routes: Array<[string, RegExp]> = [
      ["/workspace", /Universal Intelligence Workspace/i],
      ["/workflows", /Workflow Studio/i],
      ["/projects", /FIRST-CLASS PROJECT INTELLIGENCE/i],
      ["/brain", /FIRST-CLASS PROJECT INTELLIGENCE/i],
      ["/memory", /Memory Bank/i],
      ["/models", /Model Manager/i],
      ["/activity", /Activity & Approvals/i],
      ["/settings", /Environment Configuration/i],
    ];

    for (const [path, matcher] of routes) {
      const { unmount } = render(
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>,
      );
      expect(screen.getByText(matcher)).toBeInTheDocument();
      // On all non-Home pages, the morphing clock sits cleanly in the topbar slot
      expect(screen.getByTestId("topbar-ambient-clock")).toBeInTheDocument();
      unmount();
    }
  });

  it("switches Living Core graphics tier to Lite 2D and toggles intro preference in Settings", () => {
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <App />
      </MemoryRouter>,
    );

    const select = screen.getByLabelText("Living Core graphics quality");
    fireEvent.change(select, { target: { value: "lite" } });
    expect(useCoreStore.getState().graphicsTier).toBe("lite");
    expect(document.documentElement.getAttribute("data-graphics")).toBe("lite");

    const paceSelect = screen.getByLabelText("Core awakening pace");
    fireEvent.change(paceSelect, { target: { value: "crisp" } });
    expect(useCoreStore.getState().awakeningPace).toBe("crisp");

    // Preview Sleep Shutdown wind-down cleanly
    fireEvent.click(screen.getByRole("button", { name: /Preview Sleep Shutdown/i }));
    expect(screen.getByTestId("omnis-sleep-overlay")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });

    // Inspect Plugins tab (OmniRoute, Ponytail & OS Device Automation slots)
    fireEvent.click(screen.getByRole("tab", { name: /Plugins & Automation/i }));
    expect(screen.getByText("OmniRoute Plugin")).toBeInTheDocument();
    expect(screen.getByText("Ponytail Plugin")).toBeInTheDocument();
    expect(screen.getByText("OS Device Automation")).toBeInTheDocument();
  });
});
