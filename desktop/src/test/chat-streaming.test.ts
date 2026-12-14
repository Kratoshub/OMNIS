import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, type ExperienceStreamEvent } from "../api/client";
import { useAppStore } from "../state/app-store";

const responseEvent: ExperienceStreamEvent = {
  event_type: "response",
  message: "First token, then the rest.",
  data: { model: "test-model", confidence: 0.9 },
};

describe("chat streaming state", () => {
  beforeEach(() => {
    vi.spyOn(api, "listConversations").mockResolvedValue([{
      id: "conversation-1", title: "Test conversation", archived: false,
      created_at: "", updated_at: "", preview: "",
    }]);
    vi.spyOn(api, "conversationMessages").mockRejectedValue(new Error("skip sync"));
    vi.spyOn(api, "memorySuggestions").mockResolvedValue([]);
    vi.spyOn(api, "projects").mockResolvedValue([]);
    vi.spyOn(api, "missions").mockResolvedValue([]);
    vi.spyOn(api, "tools").mockResolvedValue([]);
    vi.spyOn(api, "allMemories").mockResolvedValue([]);
    vi.spyOn(api, "listTasks").mockResolvedValue([]);
    vi.spyOn(api, "approvals").mockResolvedValue([]);
    vi.spyOn(api, "executions").mockResolvedValue([]);
    useAppStore.setState({
      activeConversationId: "conversation-1",
      conversations: [{
        id: "conversation-1", title: "Test conversation", archived: false,
        created_at: "", updated_at: "", preview: "",
      }],
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    useAppStore.setState({
      messages: [],
      activeProjectId: null,
      activeConversationId: null,
      conversations: [],
      busy: false,
      cognitiveProgress: undefined,
      error: undefined,
    });
    localStorage.clear();
  });

  it("keeps provisional tokens hidden until the final response is verified", async () => {
    vi.spyOn(api, "streamExperience").mockImplementation(
      async (_message, _projectId, _runtimeId, onEvent) => {
        onEvent({ event_type: "token", message: "First token, ", data: {} });
        expect(useAppStore.getState().messages.at(-1)?.content).toBe("");
        onEvent({ event_type: "token", message: "then the rest.", data: {} });
        onEvent({ event_type: "status", message: "ANSWERED", data: {} });
        onEvent({ ...responseEvent, message: "Final verified answer." });
        expect(useAppStore.getState().messages.at(-1)?.content).toBe("Final verified answer.");
        expect(useAppStore.getState().cognitiveProgress).toBeUndefined();
      },
    );

    await useAppStore.getState().sendMessage("Say hello");

    const messages = useAppStore.getState().messages;
    expect(messages.map((message) => message.role)).toEqual(["user", "assistant"]);
    expect(messages[1]).toMatchObject({
      content: "Final verified answer.",
      streaming: false,
      trace: { model: "test-model" },
    });
    expect(useAppStore.getState().cognitiveProgress).toBeUndefined();
    expect(useAppStore.getState().busy).toBe(false);
  });

  it("refreshes persisted state when a chat response requests approval", async () => {
    vi.spyOn(api, "projects").mockResolvedValue([]);
    vi.spyOn(api, "missions").mockResolvedValue([]);
    vi.spyOn(api, "tools").mockResolvedValue([]);
    vi.spyOn(api, "allMemories").mockResolvedValue([]);
    vi.spyOn(api, "listTasks").mockResolvedValue([]);
    const approval = { id: "change-1", kind: "changeset", state: "PENDING" };
    const approvals = vi.spyOn(api, "approvals").mockResolvedValue([approval]);
    vi.spyOn(api, "executions").mockResolvedValue([]);
    vi.spyOn(api, "streamExperience").mockImplementation(
      async (_message, _projectId, _runtimeId, onEvent) => {
        onEvent({ event_type: "status", message: "AWAITING_APPROVAL", data: {} });
        onEvent(responseEvent);
      },
    );

    await useAppStore.getState().sendMessage("Create a landing page");

    expect(approvals).toHaveBeenCalled();
    expect(useAppStore.getState().approvals).toEqual([approval]);
    expect(useAppStore.getState().busy).toBe(false);
  });

  it("cancels the active stream and preserves the partial response", async () => {
    vi.spyOn(api, "streamExperience").mockImplementation(
      async (_message, _projectId, _runtimeId, onEvent, signal) => {
        onEvent({ event_type: "token", message: "Partial", data: {} });
        await new Promise<void>((_resolve, reject) => {
          signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
        });
      },
    );

    const pending = useAppStore.getState().sendMessage("Long response");
    useAppStore.getState().cancelMessage();
    await pending;

    expect(useAppStore.getState().messages.at(-1)).toMatchObject({
      content: "Partial",
      streaming: false,
      trace: { cancelled: true },
    });
    expect(useAppStore.getState().busy).toBe(false);
    expect(useAppStore.getState().error).toBeUndefined();
  });
});
