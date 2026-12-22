import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { InteractiveTutorial } from "../components/InteractiveTutorial";
import { SettingsPage } from "../pages/SettingsPage";
import { api } from "../api/client";

describe("InteractiveTutorial & Settings Profile/Guide Upgrades", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("walks through the Start Tutorial prompt, all 11 guided sections, and the Welcome finale", async () => {
    render(<InteractiveTutorial />);

    // Initially closed
    expect(screen.queryByTestId("omnis-tutorial-prompt")).toBeNull();

    // Trigger post-setup prompt event
    act(() => {
      window.dispatchEvent(
        new CustomEvent("omnis:prompt-tutorial", { detail: { ownerName: "Siva" } }),
      );
    });

    expect(await screen.findByTestId("omnis-tutorial-prompt")).toBeInTheDocument();
    expect(screen.getByText(/Start OMNIS Tutorial\?/i)).toBeInTheDocument();

    // Start the tour
    fireEvent.click(screen.getByTestId("tutorial-prompt-start-btn"));
    expect(await screen.findByTestId("omnis-tutorial-card")).toBeInTheDocument();
    expect(screen.getByText("1 / 12")).toBeInTheDocument();
    expect(screen.getByText(/Your Calm Command Center/i)).toBeInTheDocument();

    // Advance through all 12 steps (including the OmniRoute 3-Step Quick Setup step)
    let sawOmniRouteGuide = false;
    for (let step = 1; step <= 12; step += 1) {
      if (screen.queryByText(/How to Set Up OmniRoute/i)) {
        sawOmniRouteGuide = true;
      }
      fireEvent.click(screen.getByTestId("tutorial-next-btn"));
    }
    expect(sawOmniRouteGuide).toBe(true);

    // Welcome finale screen appears with user's name
    expect(await screen.findByTestId("omnis-tutorial-welcome")).toBeInTheDocument();
    expect(screen.getByText(/Welcome to OMNIS, Siva!/i)).toBeInTheDocument();

    // Enter OMNIS closes cleanly and records completion
    fireEvent.click(screen.getByTestId("tutorial-enter-omnis-btn"));
    await waitFor(() => {
      expect(screen.queryByTestId("omnis-tutorial-welcome")).toBeNull();
    });
    expect(localStorage.getItem("omnis.tutorial_completed")).toBe("1");
  });

  it("allows editing Owner Name in Settings -> Profile and launching the tutorial from Settings -> Guide", async () => {
    vi.spyOn(api, "profileOverview").mockResolvedValue({
      owner_name: "Initial User",
      projects_count: 2,
      memories_count: 14,
      google_connected: false,
      ollama_models_count: 3,
      audit_chain_valid: true,
      firewall_active: true,
    });
    vi.spyOn(api, "onboardingStatus").mockResolvedValue({
      is_first_run: false,
      resumable: false,
      installation_id: "test-install",
      has_pending_downloads: false,
      state: {
        user_id: "desktop-user",
        installation_id: "test-install",
        status: "completed",
        current_step: "initialize",
        selected_tier: "standard",
        custom_models: {},
        hardware_snapshot: {},
        first_conversation_id: null,
        started_at: "",
        completed_at: "",
        updated_at: "",
      },
      owner_profile: {
        user_id: "desktop-user",
        display_name: "Initial User",
        primary_role: "engineer",
        communication_style: "balanced",
        preferred_title: "",
        primary_focus: "",
        timezone: "Asia/Kolkata",
        created_at: "",
        updated_at: "",
      },
      download_jobs: [],
      ollama: { reachable: true, installed_models: [] },
    });
    const saveOwnerSpy = vi.spyOn(api, "saveOnboardingOwner").mockResolvedValue({
      display_name: "Siva Balaji",
    });

    const startEvents: CustomEvent[] = [];
    const listener = (ev: Event) => startEvents.push(ev as CustomEvent);
    window.addEventListener("omnis:start-tutorial", listener);

    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>,
    );

    // Switch to Profile tab
    fireEvent.click(screen.getByRole("tab", { name: "Profile" }));
    expect(await screen.findByText("Initial User")).toBeInTheDocument();

    // Edit Owner Name
    fireEvent.click(screen.getByTestId("profile-edit-name-btn"));
    const input = screen.getByTestId("profile-owner-name-input");
    fireEvent.change(input, { target: { value: "Siva Balaji" } });
    fireEvent.click(screen.getByTestId("profile-save-name-btn"));

    await waitFor(() => {
      expect(saveOwnerSpy).toHaveBeenCalledWith(
        expect.objectContaining({ display_name: "Siva Balaji", primary_role: "engineer" }),
      );
    });
    expect(await screen.findByTestId("profile-owner-name-heading")).toHaveTextContent("Siva Balaji");

    // Switch to Guide tab and trigger interactive tutorial
    fireEvent.click(screen.getByRole("tab", { name: "Guide" }));
    expect(await screen.findByTestId("settings-guide-section")).toBeInTheDocument();
    expect(screen.getByText(/How to Get the Most Out of OMNIS/i)).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("settings-start-tutorial-btn"));
    expect(startEvents.length).toBe(1);
    expect(startEvents[0].detail?.ownerName).toBe("Siva Balaji");

    window.removeEventListener("omnis:start-tutorial", listener);
  });
});
