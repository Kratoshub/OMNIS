import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { EmptyState } from "../components/Shell";
import { StrategicContextPanel } from "../components/StrategicContextPanel";
import { GrowthPage } from "../pages/GrowthPage";
import { RepairsPage } from "../pages/RepairsPage";
import { ArchitecturePage } from "../pages/ArchitecturePage";
import { ApprovalsPage } from "../pages/ApprovalsPage";
import { MemoryPage } from "../pages/MemoryPage";
import { TasksPage } from "../pages/TasksPage";
import { ProjectsPage } from "../pages/ProjectsPage";
import { MonitorPage } from "../pages/MonitorPage";
import { IntelligencePage } from "../pages/IntelligencePage";
import { api, type GrowthReport } from "../api/client";

const appStoreMock = vi.hoisted(() => ({
  projects: [] as { id: string; name: string; path?: string }[],
  activeProjectId: undefined as string | undefined,
  terminalRuns: [] as Record<string, unknown>[],
  approvals: [] as Record<string, unknown>[],
  memories: [] as Record<string, unknown>[],
  tasks: [] as Record<string, unknown>[],
  connected: true,
  busy: false,
  refresh: vi.fn(),
  setActiveProject: vi.fn(),
  addProjectToState: vi.fn(),
  removeProjectFromState: vi.fn(),
}));

vi.mock("../state/app-store", () => ({
  useAppStore: Object.assign((selector?: (state: Record<string, unknown>) => unknown) => {
    const state = {
    messages: [], conversations: [], activeConversationId: null,
    projects: appStoreMock.projects, activeProjectId: appStoreMock.activeProjectId,
    missions: [], memories: appStoreMock.memories, plans: [], terminalRuns: appStoreMock.terminalRuns, tools: [],
    tasks: appStoreMock.tasks,
    approvals: appStoreMock.approvals,
    connected: appStoreMock.connected, busy: appStoreMock.busy, error: undefined,
    refresh: appStoreMock.refresh,
    sendMessage: vi.fn(), setActiveProject: appStoreMock.setActiveProject,
    initializeConversations: vi.fn(), refreshConversations: vi.fn(),
    createConversation: vi.fn(), selectConversation: vi.fn(),
    renameConversation: vi.fn(), archiveConversation: vi.fn(), deleteConversation: vi.fn(),
    cancelMessage: vi.fn(),
    addProjectToState: appStoreMock.addProjectToState,
    removeProjectFromState: appStoreMock.removeProjectFromState, clearError: vi.fn(),
    };
    return selector ? selector(state) : state;
  }, { getState: () => ({
    clearError: vi.fn(),
    refresh: appStoreMock.refresh,
  }) }),
}));

describe("desktop shell", () => {
  afterEach(() => {
    cleanup();
    appStoreMock.projects = [];
    appStoreMock.activeProjectId = undefined;
    appStoreMock.terminalRuns = [];
    appStoreMock.approvals = [];
    appStoreMock.memories = [];
    appStoreMock.tasks = [];
    appStoreMock.connected = true;
    appStoreMock.busy = false;
    appStoreMock.refresh.mockReset();
    appStoreMock.setActiveProject.mockReset();
    appStoreMock.addProjectToState.mockReset();
    appStoreMock.removeProjectFromState.mockReset();
    vi.restoreAllMocks();
  });

  it("creates, activates, analyzes, and deletes projects", async () => {
    appStoreMock.projects = [{ id: "project-1", name: "OMNIS", path: "C:/OMINS" }];
    const create = vi.spyOn(api, "createProject").mockResolvedValue({ id: "project-2", name: "New project" });
    const activate = vi.spyOn(api, "setActiveProject").mockResolvedValue({ id: "project-1", name: "OMNIS" });
    const analyze = vi.spyOn(api, "analyzeProject").mockResolvedValue({
      name: "OMNIS", languages: ["Python"], frameworks: ["FastAPI"], files: ["app/main.py"],
      symbols: ["create_app"], dependencies: ["fastapi"], entry_points: ["app/main.py"],
    });
    const remove = vi.spyOn(api, "deleteProject").mockResolvedValue(undefined);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<ProjectsPage />);

    fireEvent.change(screen.getByPlaceholderText("New project name"), { target: { value: "  Project Two  " } });
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith("Project Two"));
    expect(appStoreMock.addProjectToState).toHaveBeenCalledWith({
      id: "project-2", name: "New project",
    });

    fireEvent.click(screen.getByRole("button", { name: "Analyze" }));
    expect(await screen.findByText("FastAPI")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Set active" }));
    await waitFor(() => expect(activate).toHaveBeenCalledWith("project-1"));

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith("project-1"));
    expect(appStoreMock.removeProjectFromState).toHaveBeenCalledWith("project-1");
    expect(appStoreMock.refresh).toHaveBeenCalled();
  });

  it("keeps projects unchanged when project deletion is cancelled", () => {
    appStoreMock.projects = [{ id: "project-1", name: "OMNIS" }];
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const remove = vi.spyOn(api, "deleteProject");
    render(<ProjectsPage />);

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    expect(remove).not.toHaveBeenCalled();
    expect(appStoreMock.removeProjectFromState).not.toHaveBeenCalled();
  });

  it("shows execution monitor state for active and completed runs", () => {
    vi.spyOn(api, "runtimeHistory").mockResolvedValue([]);
    appStoreMock.terminalRuns = [
      { id: "run-1", command: ["pytest"], state: "RUNNING", exit_code: null },
      { id: "run-2", command: ["npm", "test"], state: "COMPLETED", exit_code: 0 },
      { id: "run-3", command: ["ruff", "check"], state: "FAILED", exit_code: 1 },
    ];
    render(<MemoryRouter><MonitorPage /></MemoryRouter>);

    expect(screen.getByRole("heading", { name: "Execution monitor" })).toBeInTheDocument();
    expect(screen.getByText(/currently running/i)).toBeInTheDocument();
    expect(screen.getByText("Succeeded")).toBeInTheDocument();
    expect(screen.getByText("Failed · exit code 1")).toBeInTheDocument();
  });

  it("runs an approved terminal command and refreshes persisted execution state", async () => {
    vi.spyOn(api, "runtimeHistory").mockResolvedValue([]);
    const executeTerminal = vi.spyOn(api, "executeTerminal").mockResolvedValue({
      id: "run-approved", state: "COMPLETED", exit_code: 0, stdout: "Python 3",
    });
    appStoreMock.terminalRuns = [{
      id: "run-approved", command: ["python", "--version"], state: "APPROVED",
      exit_code: null, created_at: "2026-11-07T10:00:00Z",
    }];
    render(<MemoryRouter><MonitorPage /></MemoryRouter>);

    expect(await screen.findByText("Ready to run")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Run approved command" }));

    await waitFor(() => expect(executeTerminal).toHaveBeenCalledWith("run-approved"));
    await waitFor(() => expect(appStoreMock.refresh).toHaveBeenCalled());
  });

  it("loads persisted agent workflow details and links to required approvals", async () => {
    vi.spyOn(api, "runtimeHistory").mockResolvedValue([{
      id: "runtime-1",
      goal: "Build a landing page",
      state: "AWAITING_APPROVAL",
      updated_at: "2026-11-07T10:00:00Z",
      coding_session_id: "coding-1",
      context: { generated_artifacts: { files: ["index.html", "tests/test_site.py"] } },
    }]);
    vi.spyOn(api, "runtimeEvents").mockResolvedValue([
      { event_type: "RUNTIME_PREPARED", details: { state: "AWAITING_APPROVAL" } },
    ]);
    vi.spyOn(api, "codingActions").mockResolvedValue([
      { kind: "FILE_CHANGE", description: "Create index.html", state: "PENDING" },
    ]);

    render(<MemoryRouter><MonitorPage /></MemoryRouter>);

    expect(await screen.findByText("Build a landing page")).toBeInTheDocument();
    expect(screen.getByText(/index.html, tests\/test_site.py/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Review required approvals/ })).toHaveAttribute("href", "/approvals");
    fireEvent.click(screen.getByRole("button", { name: "View progress and evidence" }));
    expect(await screen.findByText(/RUNTIME_PREPARED/)).toBeInTheDocument();
    expect(screen.getByText(/Create index.html/)).toBeInTheDocument();
  });

  it("loads intelligence telemetry and reports backend failures", async () => {
    const metrics = vi.spyOn(api, "intelligenceMetrics")
      .mockResolvedValue({ trust: { verified_responses: 2, trust_score: 0.9 } });
    const { unmount } = render(<MemoryRouter><IntelligencePage /></MemoryRouter>);
    await waitFor(() => expect(metrics).toHaveBeenCalled());
    expect(await screen.findByText("90%")).toBeInTheDocument();

    metrics.mockRejectedValue(new Error("Telemetry service unavailable"));
    unmount();
    render(<MemoryRouter><IntelligencePage /></MemoryRouter>);
    expect(await screen.findByText("Trust telemetry is temporarily unavailable")).toBeInTheDocument();
  });

  it("renders the OMNIS command center", () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(screen.getByText(/^Good (morning|afternoon|evening|night)$/)).toBeInTheDocument();
    expect(screen.getByText("Talk to OMNIS")).toBeInTheDocument();
  });

  it("renders the dedicated mission center and actionable empty state", () => {
    render(<MemoryRouter initialEntries={["/missions"]}><App /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Mission Center" })).toBeInTheDocument();
    expect(screen.getByText("No mission is active yet")).toBeInTheDocument();
  });

  it("explains that repairs require a selected project", () => {
    render(<MemoryRouter><RepairsPage /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Repair history" })).toBeInTheDocument();
    expect(screen.getByText("No project is selected")).toBeInTheDocument();
  });

  it("allows architecture graph nodes to be inspected with keyboard input", async () => {
    appStoreMock.projects = [{ id: "p1", name: "OMNIS" }];
    appStoreMock.activeProjectId = "p1";
    vi.spyOn(api, "projectGraph").mockResolvedValue({
      nodes: [{ id: "service:auth", type: "service", label: "AuthService", detail: "Handles authentication" }],
      edges: [],
      summary: { files: 1, symbols: 1, dependencies: 0, relationships: 0 },
    });

    const { unmount } = render(<ArchitecturePage />);
    try {
      const node = await screen.findByRole("button", { name: "service: AuthService" });
      node.focus();
      fireEvent.keyDown(node, { key: "Enter" });
      expect(await screen.findByRole("heading", { name: "AuthService" })).toBeInTheDocument();
    } finally {
      unmount();
      appStoreMock.projects = [];
      appStoreMock.activeProjectId = undefined;
      vi.restoreAllMocks();
    }
  });

  it("routes generated plan, file, test, and execution approvals to their owners", async () => {
    appStoreMock.approvals = [
      { id: "plan-1", kind: "plan", runtime_id: "runtime-1", title: "Build portfolio" },
      { id: "change-1", kind: "changeset", coding_action_id: "file-action", title: "index.html" },
      { id: "test-1", kind: "terminal", coding_action_id: "test-action", command: "python tests/test_omnis_generated.py" },
      { id: "runtime-1", kind: "runtime_execution", runtime_id: "runtime-1", title: "Run portfolio workflow" },
    ];
    const approveRuntime = vi.spyOn(api, "approveRuntime").mockResolvedValue({});
    const approveAction = vi.spyOn(api, "approveCodingAction").mockResolvedValue({});
    const executeRuntime = vi.spyOn(api, "executeRuntime").mockResolvedValue({});
    const { unmount } = render(<MemoryRouter><ApprovalsPage /></MemoryRouter>);
    try {
      const planApproval = screen.getByText("Build portfolio").closest("article");
      expect(planApproval).not.toBeNull();
      fireEvent.click(planApproval!.querySelector("button.primary-button")!);
      await waitFor(() => expect(approveRuntime).toHaveBeenCalledWith("runtime-1"));

      const fileApproval = screen.getByText("index.html").closest("article");
      expect(fileApproval).not.toBeNull();
      fireEvent.click(fileApproval!.querySelector("button.primary-button")!);
      await waitFor(() => expect(approveAction).toHaveBeenCalledWith("file-action"));

      const testApproval = screen.getByText("python tests/test_omnis_generated.py").closest("article");
      expect(testApproval).not.toBeNull();
      fireEvent.click(testApproval!.querySelector("button.primary-button")!);
      await waitFor(() => expect(approveAction).toHaveBeenCalledWith("test-action"));

      fireEvent.click(screen.getByRole("button", { name: "Run approved changes" }));
      await waitFor(() => expect(executeRuntime).toHaveBeenCalledWith("runtime-1"));
    } finally {
      unmount();
      appStoreMock.approvals = [];
      vi.restoreAllMocks();
    }
  });

  it("searches, stores, deletes, and refreshes persisted memories", async () => {
    const savedMemory = {
      id: "memory-1", type: "fact", source: "user", content: "Prefers concise summaries",
      timestamp: "2026-11-06T10:00:00Z", confidence: 0.9, importance: 0.7,
      scope: "user", provenance: { source: "user-provided" },
    };
    const search = vi.spyOn(api, "memories").mockResolvedValue([savedMemory]);
    const create = vi.spyOn(api, "createMemory").mockResolvedValue(savedMemory);
    const remove = vi.spyOn(api, "deleteMemory").mockResolvedValue(undefined);
    render(<MemoryPage />);

    fireEvent.change(screen.getByPlaceholderText("Search memories..."), { target: { value: "concise" } });
    fireEvent.click(screen.getByRole("button", { name: "Search memories" }));
    expect(await screen.findByText("Prefers concise summaries")).toBeInTheDocument();
    expect(search).toHaveBeenCalledWith("concise");

    fireEvent.change(screen.getByPlaceholderText("Store a memory..."), { target: { value: "A new preference" } });
    fireEvent.click(screen.getByRole("button", { name: "Remember" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith("A new preference"));
    expect(await screen.findByText("Memory stored.")).toBeInTheDocument();
    expect(appStoreMock.refresh).toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith("memory-1"));
    expect(await screen.findByText("Memory deleted.")).toBeInTheDocument();
  });

  it("explains, edits, and pins a memory through the existing API", async () => {
    appStoreMock.memories = [{
      id: "memory-2", type: "fact", source: "user_statement",
      content: "Prefers concise summaries",
      timestamp: "2026-11-06T10:00:00Z", confidence: 0.9, importance: 0.7,
      scope: "user", provenance: { source: "chat" },
    }];
    const update = vi.spyOn(api, "updateMemory").mockResolvedValue({});
    render(<MemoryPage />);

    fireEvent.click(screen.getByText("Source and explanation"));
    expect(screen.getByText(/Source: user_statement/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Edit memory" }), {
      target: { value: "Prefers short, clear summaries" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith(
      "memory-2", { content: "Prefers short, clear summaries" },
    ));

    fireEvent.click(screen.getByRole("button", { name: "Pin" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith(
      "memory-2", { provenance: { source: "chat", pinned: true } },
    ));
  });

  it("searches task status updates and displays an actionable empty queue", async () => {
    appStoreMock.tasks = [{ id: "task-1", title: "Verify project build", status: "pending" }];
    const update = vi.spyOn(api, "updateTask").mockResolvedValue({});
    const { rerender } = render(<MemoryRouter><TasksPage /></MemoryRouter>);

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "completed" } });
    await waitFor(() => expect(update).toHaveBeenCalledWith("task-1", "completed"));
    expect(appStoreMock.refresh).toHaveBeenCalled();

    appStoreMock.tasks = [];
    rerender(<MemoryRouter><TasksPage /></MemoryRouter>);
    expect(screen.getByText("OMNIS is ready to turn intent into tracked work")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Plan work with OMNIS/ })).toHaveAttribute("href", "/chat");
  });

  it("reviews and rejects pending approval actions with persisted refresh", async () => {
    appStoreMock.approvals = [{
      id: "change-1", kind: "changeset", title: "Update config",
    }];
    const rejected = vi.spyOn(api, "rejectApproval").mockResolvedValue({});
    vi.spyOn(api, "changeSet").mockResolvedValue({ id: "change-1", content: "approved diff" });
    render(<MemoryRouter><ApprovalsPage /></MemoryRouter>);

    fireEvent.click(screen.getByRole("button", { name: "Review details" }));
    expect(await screen.findByText(/approved diff/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(rejected).toHaveBeenCalledWith("change-1"));
    expect(await screen.findByText("Proposal rejected.")).toBeInTheDocument();
    expect(appStoreMock.refresh).toHaveBeenCalled();
  });

  it("explains why an empty state matters and how to proceed", () => {
    render(<EmptyState
      title="No mission is active"
      purpose="Missions give work a shared direction."
      whyItMatters="They help OMNIS prioritize decisions."
      nextStep="Create a mission to establish a focus."
    />);
    expect(screen.getByText("Missions give work a shared direction.")).toBeInTheDocument();
    expect(screen.getByText("They help OMNIS prioritize decisions.")).toBeInTheDocument();
    expect(screen.getByText(/Create a mission to establish a focus/)).toBeInTheDocument();
  });

  it("shows all strategic dimensions and their supporting evidence", () => {
    render(<StrategicContextPanel assessment={{
      why_this_matters: "A verified event may affect an active engineering goal.",
      technology_relevance: {
        level: "Relevant",
        assessment: "FastAPI is recorded in the OMNIS project stack.",
        matches: [{ technology: "FastAPI", project: "OMNIS" }],
      },
      potential_impact: {
        level: "Moderate",
        score: 0.55,
        basis: "Linked mission and project context.",
      },
      mission_impact: { assessment: "Linked to one mission.", items: [{ id: "m1", title: "Build OMNIS" }] },
      project_impact: { assessment: "Linked to one project.", items: [{ id: "p1", name: "OMNIS" }] },
      repository_impact: { assessment: "Linked to the repository.", items: [{ path: "C:/OMINS" }] },
      risk: { level: "Elevated", assessment: "An explicit vulnerability signal was found." },
      opportunity: { level: "Signal", assessment: "An upgrade signal needs validation." },
      recommendation: { action: "Review", reason: "Assess exposure before changing dependencies." },
      priority: { level: "High", score: 0.8, basis: "Confidence and impact." },
      confidence: { value: 0.9, basis: "Verified source confidence." },
      evidence: [{ source: "Security advisory", url: "https://example.test/advisory" }],
    }} />);
    expect(screen.getByText("Why this matters")).toBeInTheDocument();
    expect(screen.getByText(/Technology relevance · Relevant/)).toBeInTheDocument();
    expect(screen.getByText("Potential impact")).toBeInTheDocument();
    expect(screen.getByText(/Moderate\s+· 55%/)).toBeInTheDocument();
    expect(screen.getByText("Mission impact")).toBeInTheDocument();
    expect(screen.getByText("Project impact")).toBeInTheDocument();
    expect(screen.getByText("Repository impact")).toBeInTheDocument();
    expect(screen.getByText(/Risk · Elevated/)).toBeInTheDocument();
    expect(screen.getByText(/Opportunity · Signal/)).toBeInTheDocument();
    expect(screen.getByText(/Recommendation · Review/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Security advisory" })).toHaveAttribute("href", "https://example.test/advisory");
  });

  it("explains when a record's API response has no strategic assessment", () => {
    render(<StrategicContextPanel assessment={undefined} />);
    expect(screen.getByText(/API response did not include a strategic assessment/)).toBeInTheDocument();
    expect(screen.getByText(/restart the OMNIS backend and reload/)).toBeInTheDocument();
    expect(screen.getByText(/not inferred without an assessment/)).toBeInTheDocument();
  });

  it("renders growth metrics from the backend report", async () => {
    const report: GrowthReport = {
      period_start: "2026-10-06",
      period_end: "2026-11-04",
      knowledge_count: { total: 3, memories: 1, insights: 1, graph_entities: 1 },
      learning_velocity: { recent: 3, previous: 1, change: 2, trend: "accelerating", unit: "records" },
      mission_growth: { missions: 1, active_missions: 1, goals: 2, completed_goals: 1, activity_events: 3, progress: 50 },
      repository_understanding: { projects: 1, files: 8, symbols: 4, dependencies: 2 },
      world_awareness: { events: 2, verified_events: 2, insights: 1, verified_rate: 1 },
      confidence_trends: { sample_count: 2, average: 0.84, trend: "improving", points: [{ date: "2026-11-03", average: 0.8, samples: 1 }, { date: "2026-11-04", average: 0.88, samples: 1 }] },
      repair_success: { attempts: 1, successful: 1, rate: 1 },
      verification_success: { attempts: 2, passed: 2, rate: 1 },
      learning_timeline: [{ kind: "memory", title: "Preference", summary: "Stored from a conversation", timestamp: "2026-11-04T10:00:00Z" }],
      evolution_graph: Array.from({ length: 30 }, (_, index) => ({
        date: new Date(Date.parse("2026-10-06T00:00:00Z") + index * 86_400_000).toISOString().slice(0, 10),
        knowledge: index ? 3 : 0,
        mission: index ? 2 : 0,
        world: index ? 2 : 0,
      })),
    };
    vi.spyOn(api, "growth").mockResolvedValue(report);
    render(<GrowthPage />);
    await waitFor(() => expect(screen.getByText("Knowledge count")).toBeInTheDocument());
    expect(screen.getByText("Recorded growth across 30 days")).toBeInTheDocument();
    expect(screen.getByText("Recent recorded growth")).toBeInTheDocument();
    expect(screen.getByText("Preference")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Learning timeline entries" })).toHaveAttribute("tabindex", "0");
    vi.restoreAllMocks();
  });
});
