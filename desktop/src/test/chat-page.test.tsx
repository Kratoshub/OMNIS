import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPage } from "../pages/ChatPage";

const mocked = vi.hoisted(() => ({ state: {} as Record<string, unknown> }));

afterEach(() => cleanup());

vi.mock("../state/app-store", () => ({
  useAppStore: Object.assign(
    (selector?: (state: Record<string, unknown>) => unknown) =>
      selector ? selector(mocked.state) : mocked.state,
    { getState: () => mocked.state },
  ),
}));

describe("chat intelligence response", () => {
  beforeEach(() => {
    mocked.state = {
      messages: [],
      conversations: [],
      activeConversationId: null,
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
  });



  it("shows reported answer metadata and marks unavailable intelligence explicitly", () => {
    mocked.state = {
      ...mocked.state,
      messages: [{
        id: "answer-1",
        role: "assistant",
        content: "ANSWERED\n\nThe project is ready for review.",
        timestamp: "2026-11-04T10:00:00Z",
        trace: {
          confidence: 0.84,
          evidence: {
            evidence_count: 1,
            files: [{ path: "src/main.ts", kind: "repository_file" }],
            symbols: [],
            routes: [],
            tests: [],
            memories: [],
            executions: [],
          },
          verification: { verification_passed: false, reason: "A test result is missing." },
          reflection: { hallucination_risk: "low", assumptions: [] },
          selected_agents: ["repository_analysis"],
        },
      }],
    };

    render(<ChatPage />);

    expect(screen.getByRole("heading", { name: "How OMNIS reached this response" })).toBeInTheDocument();
    expect(screen.getByText("84%")).toBeInTheDocument();
    expect(screen.getByText("src/main.ts")).toBeInTheDocument();
    expect(screen.getAllByText("Not passed").length).toBeGreaterThan(0);
    expect(screen.getByText("A test result is missing.")).toBeInTheDocument();
    expect(screen.getByText("Mission impact was not assessed for this response.")).toBeInTheDocument();
    expect(screen.getByText("Knowledge updates were not reported for this response.")).toBeInTheDocument();
    expect(screen.getByText("No learning record was reported for this response.")).toBeInTheDocument();
    expect(screen.getByText(/Reported agents: Repository Analysis/)).toBeInTheDocument();
  });

  it("does not imply live stage, model, confidence, or evidence telemetry", () => {
    mocked.state = {
      ...mocked.state,
      messages: [{
        id: "pending-answer",
        role: "assistant",
        content: "",
        timestamp: "2026-11-06T08:00:00Z",
        streaming: true,
      }],
      busy: true,
      cognitiveProgress: true,
    };

    render(<ChatPage />);

    expect(screen.getByText("OMNIS is working on your request")).toBeInTheDocument();
    expect(screen.getByText(/does not expose live agent stages/)).toBeInTheDocument();
    expect(screen.queryByText(/Current model/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Confidence building/)).not.toBeInTheDocument();
  });

  it("renders streamed code fences without delayed paragraph replay", () => {
    mocked.state = {
      ...mocked.state,
      messages: [{
        id: "answer-code",
        role: "assistant",
        content: "Here is the example.\n\n```python\nprint('hello')\n```",
        timestamp: "2026-11-07T10:00:00Z",
        streaming: false,
      }],
    };

    render(<ChatPage />);

    expect(screen.getByText("Here is the example.")).toBeInTheDocument();
    expect(screen.getByText("python")).toBeInTheDocument();
    expect(screen.getByText("print('hello')")).toBeInTheDocument();
  });

  it("renders long-form markdown as headings, lists, emphasis, links, and code", () => {
    mocked.state = {
      ...mocked.state,
      messages: [{
        id: "answer-markdown",
        role: "assistant",
        content: "## Plan\n\n**First**, open `index.html`.\n\n- Build\n- Verify\n\n[Docs](https://example.com)",
        timestamp: "2026-11-07T10:00:00Z",
        streaming: false,
      }],
    };

    render(<ChatPage />);

    expect(screen.getByRole("heading", { name: "Plan" })).toBeInTheDocument();
    expect(screen.getByText("First")).toBeInTheDocument();
    expect(screen.getByText("index.html")).toBeInTheDocument();
    expect(screen.getByRole("list").children).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Docs" })).toHaveAttribute(
      "href", "https://example.com",
    );
  });

  it("copies a completed response and confirms the action", async () => {
    const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    mocked.state = {
      ...mocked.state,
      messages: [{
        id: "answer-copy",
        role: "assistant",
        content: "A copied answer.",
        timestamp: "2026-11-07T10:00:00Z",
        streaming: false,
      }],
    };

    try {
      render(<ChatPage />);
      fireEvent.click(screen.getByRole("button", { name: "Copy response" }));

      expect(await screen.findByRole("button", { name: "Copied response" })).toBeInTheDocument();
      expect(writeText).toHaveBeenCalledWith("A copied answer.");
    } finally {
      if (clipboardDescriptor) {
        Object.defineProperty(navigator, "clipboard", clipboardDescriptor);
      } else {
        Reflect.deleteProperty(navigator, "clipboard");
      }
    }
  });

  it("encodes selected files and sends their names with the message", async () => {
    const sendMessage = vi.fn().mockResolvedValue(undefined);
    mocked.state = { ...mocked.state, sendMessage };
    render(<ChatPage />);

    fireEvent.change(screen.getByLabelText("Choose attachments"), {
      target: { files: [new File(["const answer = 42;"], "answer.ts", { type: "text/typescript" })] },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Message OMNIS" }), {
      target: { value: "Explain this file" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send/ }));

    await waitFor(() => expect(sendMessage).toHaveBeenCalledWith(
      "Explain this file",
      [{ name: "answer.ts", content_base64: btoa("const answer = 42;") }],
    ));
  });

  it("sends response actions without adding a repeated user turn", () => {
    const sendMessage = vi.fn();
    mocked.state = {
      ...mocked.state,
      sendMessage,
      messages: [
        { id: "question-1", role: "user", content: "Explain this file", timestamp: "" },
        { id: "answer-1", role: "assistant", content: "Here is the explanation.", timestamp: "" },
      ],
    };
    render(<ChatPage />);

    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(sendMessage).toHaveBeenCalledWith("Explain this file", [], "continue");
  });

  it("exposes new chat, history search, and per-chat management actions", () => {
    const createConversation = vi.fn();
    const selectConversation = vi.fn();
    const archiveConversation = vi.fn();
    const deleteConversation = vi.fn();
    mocked.state = {
      ...mocked.state,
      conversations: [{
        id: "chat-1", title: "Release planning", preview: "Offline release steps",
        archived: false, created_at: "", updated_at: "",
      }],
      createConversation,
      selectConversation,
      archiveConversation,
      deleteConversation,
    };

    render(<ChatPage />);

    fireEvent.click(screen.getByRole("button", { name: "New chat ＋" }));
    fireEvent.click(screen.getByRole("button", { name: /Release planning/ }));
    fireEvent.click(screen.getByRole("button", { name: "Archive chat" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete chat" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete chat" }));

    expect(createConversation).toHaveBeenCalledOnce();
    expect(selectConversation).toHaveBeenCalledWith("chat-1");
    expect(archiveConversation).toHaveBeenCalledWith("chat-1", true);
    expect(deleteConversation).toHaveBeenCalledWith("chat-1");
    expect(screen.getByRole("textbox", { name: "Search chats" })).toBeInTheDocument();
  });
});
