import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";

describe("experience streaming API", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("parses NDJSON events incrementally across chunk boundaries", async () => {
    const first = `${JSON.stringify({ event_type: "token", message: "one", data: {} })}\n`;
    const second = `${JSON.stringify({ event_type: "response", message: "one", data: {} })}\n`;
    const fetchMock = vi.fn().mockResolvedValue(new Response(new ReadableStream<Uint8Array>({
      start(controller) {
        const encoder = new TextEncoder();
        controller.enqueue(encoder.encode(first.slice(0, 10)));
        controller.enqueue(encoder.encode(first.slice(10) + second.slice(0, 8)));
        controller.enqueue(encoder.encode(second.slice(8)));
        controller.close();
      },
    }), { headers: { "content-type": "application/x-ndjson" } }));
    vi.stubGlobal("fetch", fetchMock);
    const events: string[] = [];

    await api.streamExperience(
      "hello", undefined, undefined,
      (event) => events.push(`${event.event_type}:${event.message}`),
      new AbortController().signal, "conversation-1",
    );

    expect(fetchMock).toHaveBeenCalledOnce();
    expect(String(fetchMock.mock.calls[0][0])).toContain("/experience/stream");
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({
      conversation_id: "conversation-1",
    });
    expect(events).toEqual(["token:one", "response:one"]);
  });

  it("rejects malformed stream events instead of silently ignoring them", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      "{not-json}\n", { headers: { "content-type": "application/x-ndjson" } },
    )));

    await expect(api.streamExperience(
      "hello", undefined, undefined, () => undefined, new AbortController().signal,
    )).rejects.toThrow();
  });

  it("serializes attachments and response controls in the stream request", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(
      `${JSON.stringify({ event_type: "response", message: "done", data: {} })}\n`,
      { headers: { "content-type": "application/x-ndjson" } },
    ));
    vi.stubGlobal("fetch", fetchMock);

    await api.streamExperience(
      "Explain this file", undefined, undefined, () => undefined,
      new AbortController().signal, "conversation-2",
      {
        attachments: [{ name: "notes.txt", content_base64: "bm90ZXM=" }],
        responseInstruction: "continue",
        includeUserTurn: false,
      },
    );

    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({
      conversation_id: "conversation-2",
      attachments: [{ name: "notes.txt", content_base64: "bm90ZXM=" }],
      response_instruction: "continue",
      include_user_turn: false,
    });
  });
});
