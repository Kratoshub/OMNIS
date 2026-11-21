import { describe, expect, it } from "vitest";
import { normalizeAssistantReply } from "../state/app-store";

describe("assistant reply normalization", () => {
  it("replaces missing or undefined backend messages with actionable text", () => {
    expect(normalizeAssistantReply(undefined)).toBe(
      "OMNIS couldn't generate a usable response. Please try again.",
    );
    expect(normalizeAssistantReply(" undefined ")).toBe(
      "OMNIS couldn't generate a usable response. Please try again.",
    );
    expect(normalizeAssistantReply("  A grounded response.  ")).toBe(
      "A grounded response.",
    );
  });

  it("removes standalone undefined or null paragraphs without losing the answer", () => {
    expect(normalizeAssistantReply("Grounded answer.\n\nundefined")).toBe(
      "Grounded answer.",
    );
    expect(normalizeAssistantReply("null\n\nGrounded answer.")).toBe(
      "Grounded answer.",
    );
    expect(normalizeAssistantReply("Grounded answer.\nundefined")).toBe(
      "Grounded answer.",
    );
  });

  it("removes legacy transport status prefixes without rewriting the answer", () => {
    expect(normalizeAssistantReply("ANSWERED\n\nSame first paragraph.\n\nSame first paragraph."))
      .toBe("Same first paragraph.\n\nSame first paragraph.");
    expect(normalizeAssistantReply("REQUEST_FAILED\n\nOllama is unavailable."))
      .toBe("Ollama is unavailable.");
  });
});
