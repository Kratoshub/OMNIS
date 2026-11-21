import { createServer } from "node:http";
import { expect, test } from "@playwright/test";

test("chat only displays the final response after streaming and verification complete", async ({ page }) => {
  const server = createServer((request, response) => {
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
    response.setHeader("Access-Control-Allow-Headers", "content-type");
    if (request.method === "OPTIONS") {
      response.writeHead(204);
      response.end();
      return;
    }
    response.writeHead(200, { "content-type": "application/x-ndjson" });
    response.write(`${JSON.stringify({
      event_type: "token", message: "A streamed first token.", data: { delta: "A streamed first token." },
    })}\n`);
    setTimeout(() => {
      response.write(`${JSON.stringify({
        event_type: "token", message: " Then more text.", data: { delta: " Then more text." },
      })}\n`);
    }, 250);
    setTimeout(() => {
      response.write(`${JSON.stringify({ event_type: "intent", message: "QUESTION", data: {} })}\n`);
      response.write(`${JSON.stringify({ event_type: "status", message: "ANSWERED", data: {} })}\n`);
      response.write(`${JSON.stringify({
        event_type: "response", message: "A streamed first token. Then more text.",
        data: { model: "stream-test-model" },
      })}\n`);
      response.end();
    }, 1500);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("stream test server did not start");

  try {
    await page.route("**/experience/stream", async (route) => {
      const url = new URL(route.request().url());
      url.port = String(address.port);
      await route.continue({ url: url.toString() });
    });
    await page.goto("/chat");
    await page.getByPlaceholder("Ask OMNIS to do something...").fill("Stream a test answer");
    await page.getByRole("button", { name: /Send/ }).click();

    await expect(page.locator(".response-card .cognitive-progress")).toBeVisible();
    await expect(page.locator(".response-content")).toHaveCount(0);
    await expect(page.locator(".response-content")).toContainText("A streamed first token. Then more text.");
    await expect(page.getByRole("button", { name: "Stop response" })).toHaveCount(0);
  } finally {
    await new Promise<void>((resolve, reject) => {
      server.close((error) => error ? reject(error) : resolve());
    });
  }
});

test("stopping chat aborts the stream and keeps the partial answer", async ({ page }) => {
  let markClientClosed: (() => void) | undefined;
  const clientClosed = new Promise<void>((resolve) => {
    markClientClosed = resolve;
  });
  const server = createServer((request, response) => {
    response.setHeader("Access-Control-Allow-Origin", "*");
    response.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
    response.setHeader("Access-Control-Allow-Headers", "content-type");
    if (request.method === "OPTIONS") {
      response.writeHead(204);
      response.end();
      return;
    }
    response.writeHead(200, { "content-type": "application/x-ndjson" });
    response.write(`${JSON.stringify({
      event_type: "token", message: "Partial answer", data: { delta: "Partial answer" },
    })}\n`);
    const timer = setTimeout(() => {
      if (!response.destroyed) response.end(`${JSON.stringify({
        event_type: "response", message: "Partial answer and completion", data: {},
      })}\n`);
    }, 5000);
    response.on("close", () => {
      clearTimeout(timer);
      markClientClosed?.();
    });
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  if (!address || typeof address === "string") throw new Error("stream test server did not start");

  try {
    await page.route("**/experience/stream", async (route) => {
      const url = new URL(route.request().url());
      url.port = String(address.port);
      await route.continue({ url: url.toString() });
    });
    await page.goto("/chat");
    await page.getByPlaceholder("Ask OMNIS to do something...").fill("Stop the response");
    await page.getByRole("button", { name: /Send/ }).click();
    const progressIndicator = page.locator(".response-card .cognitive-progress");
    await expect(progressIndicator).toBeVisible();
    await page.getByRole("button", { name: "Stop response" }).click();
    await expect(page.getByRole("button", { name: "Stop response" })).toHaveCount(0);
    const responseText = page.locator(".response-content");
    await expect(responseText).toContainText("Partial answer");
    await expect(responseText).not.toContainText("completion");
    await clientClosed;
  } finally {
    await new Promise<void>((resolve, reject) => {
      server.close((error) => error ? reject(error) : resolve());
    });
  }
});

test("chat uploads a file and preserves it when continuing the response", async ({ page }) => {
  const requests: Array<Record<string, unknown>> = [];
  await page.addInitScript(() =>
    localStorage.setItem("omnis.user_id", `playwright-attachment-${Date.now()}`));
  await page.route("**/experience/stream", async (route) => {
    requests.push(route.request().postDataJSON() as Record<string, unknown>);
    await route.fulfill({
      status: 200,
      contentType: "application/x-ndjson",
      body: [
        JSON.stringify({ event_type: "token", message: "I found a release note.", data: {} }),
        JSON.stringify({ event_type: "status", message: "SUCCESS", data: {} }),
        JSON.stringify({ event_type: "response", message: "I found a release note.", data: {} }),
      ].join("\n") + "\n",
    });
  });
  await page.goto("/chat");

  await page.getByRole("button", { name: "Attach files" }).click();
  await page.getByLabel("Choose attachments").setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Release notes"),
  });
  await expect(page.locator(".attachment-chip").filter({ hasText: "notes.txt" })).toBeVisible();
  await page.getByPlaceholder("Ask OMNIS to do something...").fill("Summarize the attachment");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".response-content").last()).toContainText("I found a release note.");
  expect(requests[0]).toMatchObject({
    message: "Summarize the attachment",
    attachments: [{
      name: "notes.txt",
      content_base64: Buffer.from("Release notes").toString("base64"),
    }],
    include_user_turn: true,
  });

  await page.getByRole("button", { name: "Continue" }).click();
  await expect.poll(() => requests.length).toBe(2);
  expect(requests[1]).toMatchObject({
    message: "Summarize the attachment",
    attachments: [{
      name: "notes.txt",
      content_base64: Buffer.from("Release notes").toString("base64"),
    }],
    response_instruction: "continue",
    include_user_turn: false,
  });
});
