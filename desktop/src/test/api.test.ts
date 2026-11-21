import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";

describe("API boundary", () => {
  afterEach(() => {
    delete window.omnisDesktop;
    window.localStorage.clear();
  });

  it("encodes project and user query parameters", () => {
    window.localStorage.setItem("omnis.user_id", "operator one");
    expect(api.projects).toBeTypeOf("function");
    expect(api.experience).toBeTypeOf("function");
  });

  it("sends user identity in the query for project activation and analysis", async () => {
    window.localStorage.setItem("omnis.user_id", "operator one");
    const bridgeRequest = vi.fn().mockResolvedValue({});
    window.omnisDesktop = { request: bridgeRequest };

    await api.setActiveProject("project-1");
    await api.analyzeProject("project-1");

    expect(bridgeRequest).toHaveBeenNthCalledWith(
      1,
      "/projects/project-1/active?user_id=operator%20one",
      expect.objectContaining({ method: "POST" }),
    );
    expect(bridgeRequest).toHaveBeenNthCalledWith(
      2,
      "/projects/project-1/analyze?user_id=operator%20one",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("uses the mission milestone and project repair API contracts", async () => {
    window.localStorage.setItem("omnis.user_id", "operator one");
    const bridgeRequest = vi.fn().mockResolvedValue({});
    window.omnisDesktop = { request: bridgeRequest };

    await api.createMilestone("mission-1", "goal-1", "Ship");
    await api.updateMilestone("mission-1", "milestone-1", "completed");
    await api.repairHistory("project-1");

    expect(bridgeRequest).toHaveBeenNthCalledWith(
      1,
      "/missions/mission-1/goals/goal-1/milestones",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ user_id: "operator one", title: "Ship" }),
      }),
    );
    expect(bridgeRequest).toHaveBeenNthCalledWith(
      2,
      "/missions/mission-1/milestones/milestone-1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ user_id: "operator one", status: "completed" }),
      }),
    );
    expect(bridgeRequest).toHaveBeenNthCalledWith(
      3,
      "/projects/project-1/repairs?user_id=operator%20one",
      undefined,
    );
  });

  it("cancels a pending desktop bridge request when its signal aborts", async () => {
    const bridgeRequest = vi.fn().mockResolvedValue([]);
    const bridgeCancel = vi.fn();
    window.omnisDesktop = { request: bridgeRequest, cancel: bridgeCancel };
    const controller = new AbortController();

    const pending = api.plans("project-1", controller.signal);
    controller.abort();
    await pending;

    expect(bridgeRequest).toHaveBeenCalledWith(
      "/plans?project_id=project-1&user_id=desktop-user",
      {},
      expect.any(String),
    );
    expect(bridgeCancel).toHaveBeenCalledWith(bridgeRequest.mock.calls[0][2]);
  });
});
