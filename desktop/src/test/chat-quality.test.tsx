import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatPage } from "../pages/ChatPage";

const mocked = vi.hoisted(() => ({ state: {} as Record<string, unknown> }));

vi.mock("../state/app-store", () => ({
  useAppStore: Object.assign(
    (selector?: (state: Record<string, unknown>) => unknown) =>
      selector ? selector(mocked.state) : mocked.state,
    { getState: () => mocked.state },
  ),
}));

describe("chat response quality UI", () => {
  it("keeps the full answer and reveals actual model details on request", async () => {
    mocked.state = {
      conversations: [],
      activeConversationId: null,
      messages: [{
        id: "answer-quality",
        role: "assistant",
        content: "A dictionary stores key-value pairs.\n\nA dictionary stores key-value pairs.",
        timestamp: "2026-11-06T08:00:00Z",
        trace: {
          model: "mistral:7b",
          task: "general_conversation",
          confidence: 0.9,
          selected_agents: [],
        },
      }],
      busy: false,
      cognitiveProgress: undefined,
      sendMessage: vi.fn(),
      initializeConversations: vi.fn(),
      refreshConversations: vi.fn(),
      createConversation: vi.fn(),
      selectConversation: vi.fn(),
      renameConversation: vi.fn(),
      archiveConversation: vi.fn(),
      deleteConversation: vi.fn(),
      cancelMessage: vi.fn(),
    };

    render(<ChatPage />);

    const responses = screen.getAllByText((_, element) =>
      element?.classList.contains("response-paragraph") ?? false,
    );
    expect(responses.map((response) => response.textContent).join("\n\n")).toBe(
      "A dictionary stores key-value pairs.\n\nA dictionary stores key-value pairs.",
    );
    expect(document.querySelectorAll(".message.assistant")).toHaveLength(1);
    expect(screen.queryByText("undefined")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Why this conclusion?" }));
    expect(screen.getByText("OMNIS response model")).toBeInTheDocument();
    expect(screen.getByText("mistral:7b · general conversation")).toBeInTheDocument();
  });

  it("keeps a single animated progress indicator inside the pending assistant response", () => {
    mocked.state = {
      conversations: [],
      activeConversationId: null,
      messages: [{
        id: "pending-answer",
        role: "assistant",
        content: "",
        timestamp: "2026-11-06T08:00:00Z",
        streaming: true,
      }],
      busy: true,
      cognitiveProgress: true,
      sendMessage: vi.fn(),
      initializeConversations: vi.fn(),
      refreshConversations: vi.fn(),
      createConversation: vi.fn(),
      selectConversation: vi.fn(),
      renameConversation: vi.fn(),
      archiveConversation: vi.fn(),
      deleteConversation: vi.fn(),
      cancelMessage: vi.fn(),
    };

    render(<ChatPage />);

    expect(screen.getByText("OMNIS is working on your request")).toBeInTheDocument();
    expect(document.querySelectorAll(".cognitive-typing i")).toHaveLength(3);
    expect(document.querySelectorAll(".response-card .cognitive-progress")).toHaveLength(1);
    expect(document.querySelectorAll(".messages > .cognitive-progress")).toHaveLength(0);
    expect(screen.getByText(/API does not expose live agent stages/)).toHaveClass("visually-hidden");
  });
});
