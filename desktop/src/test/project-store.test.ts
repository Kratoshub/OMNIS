import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    experience: vi.fn(),
    projects: vi.fn(),
    missions: vi.fn(),
    tools: vi.fn(),
    allMemories: vi.fn(),
    listTasks: vi.fn(),
    approvals: vi.fn(),
    executions: vi.fn(),
    plans: vi.fn(),
  },
}));

vi.mock("../api/client", () => ({ api: apiMock, apiBaseUrl: "http://test" }));

import { useAppStore } from "../state/app-store";

const projectA = { id: "project-a", name: "Alpha" };
const projectB = { id: "project-b", name: "Beta", is_active: true };

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
}

function setSuccessfulRefreshDefaults() {
  apiMock.projects.mockResolvedValue([projectA, projectB]);
  apiMock.missions.mockResolvedValue([]);
  apiMock.tools.mockResolvedValue([]);
  apiMock.allMemories.mockResolvedValue([]);
  apiMock.listTasks.mockResolvedValue([]);
  apiMock.approvals.mockResolvedValue([]);
  apiMock.executions.mockResolvedValue([]);
  apiMock.plans.mockResolvedValue([]);
}

describe("active project lifecycle", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    setSuccessfulRefreshDefaults();
    useAppStore.setState({
      projects: [],
      activeProjectId: null,
      plans: [],
      terminalRuns: [],
      tasks: [],
      connected: false,
      busy: false,
      error: undefined,
    });
  });

  afterEach(() => window.localStorage.clear());

  it("restores the backend active project when the saved project no longer exists", async () => {
    window.localStorage.setItem("omnis.active_project_id", "deleted-project");
    apiMock.projects.mockResolvedValueOnce([projectA, projectB]);

    await useAppStore.getState().refresh();

    expect(useAppStore.getState().activeProjectId).toBe(projectB.id);
    expect(window.localStorage.getItem("omnis.active_project_id")).toBe(projectB.id);
    expect(apiMock.plans.mock.calls[0][0]).toBe(projectB.id);
  });

  it("removes a deleted active project immediately and preserves unrelated execution state", () => {
    const activeRun = { id: "run-1", state: "running" };
    useAppStore.setState({
      projects: [projectA, projectB],
      activeProjectId: projectA.id,
      plans: [{ id: "plan-a" }],
      terminalRuns: [activeRun],
      tasks: [{ id: "task-1", status: "in_progress" }],
    });

    useAppStore.getState().removeProjectFromState(projectA.id);

    expect(useAppStore.getState().projects).toEqual([projectB]);
    expect(useAppStore.getState().activeProjectId).toBe(projectB.id);
    expect(useAppStore.getState().plans).toEqual([]);
    expect(useAppStore.getState().terminalRuns).toEqual([activeRun]);
    expect(useAppStore.getState().tasks[0].status).toBe("in_progress");
  });

  it("adds a created project immediately and invalidates a stale refresh", async () => {
    const staleProjects = deferred<typeof projectA[]>();
    apiMock.projects
      .mockReturnValueOnce(staleProjects.promise)
      .mockResolvedValueOnce([projectA]);

    const staleRefresh = useAppStore.getState().refresh();
    useAppStore.getState().addProjectToState(projectA);
    const currentRefresh = useAppStore.getState().refresh();
    staleProjects.resolve([]);
    await Promise.all([staleRefresh, currentRefresh]);

    expect(useAppStore.getState().projects).toEqual([projectA]);
    expect(useAppStore.getState().activeProjectId).toBe(projectA.id);
    expect(window.localStorage.getItem("omnis.active_project_id")).toBe(projectA.id);
  });

  it("clears selection and plans after deleting the only project", () => {
    useAppStore.setState({
      projects: [projectA],
      activeProjectId: projectA.id,
      plans: [{ id: "plan-a" }],
    });

    useAppStore.getState().removeProjectFromState(projectA.id);

    expect(useAppStore.getState().projects).toEqual([]);
    expect(useAppStore.getState().activeProjectId).toBeNull();
    expect(useAppStore.getState().plans).toEqual([]);
    expect(window.localStorage.getItem("omnis.active_project_id")).toBeNull();
  });

  it("ignores an older plan load after a project is deleted during refresh", async () => {
    const stalePlans = deferred<Array<{ id: string }>>();
    apiMock.projects
      .mockResolvedValueOnce([projectA, projectB])
      .mockResolvedValueOnce([projectB]);
    apiMock.plans.mockImplementation((id: string) =>
      id === projectA.id ? stalePlans.promise : Promise.resolve([{ id: "plan-b" }]));
    useAppStore.setState({ projects: [projectA, projectB], activeProjectId: projectA.id });

    const firstRefresh = useAppStore.getState().refresh();
    await vi.waitFor(() => expect(
      apiMock.plans.mock.calls.some(([id]) => id === projectA.id),
    ).toBe(true));
    useAppStore.getState().removeProjectFromState(projectA.id);
    await useAppStore.getState().refresh();
    stalePlans.resolve([{ id: "stale-plan-a" }]);
    await firstRefresh;

    expect(useAppStore.getState().projects).toEqual([projectB]);
    expect(useAppStore.getState().activeProjectId).toBe(projectB.id);
    expect(useAppStore.getState().plans).toEqual([{ id: "plan-b" }]);
    expect(useAppStore.getState().connected).toBe(true);
    expect(useAppStore.getState().error).toBeUndefined();
  });

  it("does not start plan loading for a refresh superseded by a poll", async () => {
    const staleProjects = deferred<typeof projectA[]>();
    apiMock.projects
      .mockReturnValueOnce(staleProjects.promise)
      .mockResolvedValueOnce([projectB]);

    const pollRefresh = useAppStore.getState().refresh();
    await useAppStore.getState().refresh();
    staleProjects.resolve([projectA]);
    await pollRefresh;

    expect(useAppStore.getState().projects).toEqual([projectB]);
    expect(useAppStore.getState().activeProjectId).toBe(projectB.id);
    expect(apiMock.plans).toHaveBeenCalledTimes(1);
    expect(apiMock.plans.mock.calls[0][0]).toBe(projectB.id);
  });

  it("aborts a pending plans request when its project is deleted", async () => {
    const stalePlans = deferred<Array<{ id: string }>>();
    let requestSignal: AbortSignal | undefined;
    apiMock.projects.mockResolvedValue([projectA]);
    apiMock.plans.mockImplementation((_id: string, signal?: AbortSignal) => {
      requestSignal = signal;
      return stalePlans.promise;
    });
    useAppStore.setState({ projects: [projectA], activeProjectId: projectA.id });

    const refresh = useAppStore.getState().refresh();
    await vi.waitFor(() => expect(requestSignal).toBeInstanceOf(AbortSignal));
    useAppStore.getState().removeProjectFromState(projectA.id);

    expect(requestSignal?.aborted).toBe(true);
    stalePlans.resolve([{ id: "stale-plan-a" }]);
    await refresh;
    expect(useAppStore.getState().plans).toEqual([]);
  });
});
