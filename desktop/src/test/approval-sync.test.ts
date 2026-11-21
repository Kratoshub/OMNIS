import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { useAppStore } from "../state/app-store";

describe("approval synchronization", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    useAppStore.setState({ approvals: [], error: undefined });
  });

  it("refreshes execution and workspace state when approval events arrive", async () => {
    const approval = { id: "change-1", kind: "changeset", state: "PENDING" };
    const workspaceRefresh = vi.spyOn(useAppStore.getState(), "refresh").mockResolvedValue();

    useAppStore.getState().applyEvents([
      { id: 8, type: "approval.changed", data: { added: [approval] } },
    ]);

    await vi.waitFor(() => expect(workspaceRefresh).toHaveBeenCalledOnce());
  });

  it("ignores an older approval response that arrives after a newer refresh", async () => {
    let resolveOlder!: (items: { id: string }[]) => void;
    let resolveNewer!: (items: { id: string }[]) => void;
    const older = new Promise<{ id: string }[]>((resolve) => { resolveOlder = resolve; });
    const newer = new Promise<{ id: string }[]>((resolve) => { resolveNewer = resolve; });
    vi.spyOn(api, "approvals").mockReturnValueOnce(older).mockReturnValueOnce(newer);

    const olderRequest = useAppStore.getState().refreshApprovals();
    const newerRequest = useAppStore.getState().refreshApprovals();
    resolveNewer([{ id: "latest" }]);
    await newerRequest;
    resolveOlder([{ id: "stale" }]);
    await olderRequest;

    expect(useAppStore.getState().approvals).toEqual([{ id: "latest" }]);
  });
});
