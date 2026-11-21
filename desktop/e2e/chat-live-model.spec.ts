import { expect, test } from "@playwright/test";

test.skip(
  process.env.OMNIS_LIVE_MODEL_E2E !== "1",
  "requires an available local Ollama model",
);

test("live chat returns a correct, verified answer within the response budget", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("omnis.user_id", `playwright-live-${Date.now()}`);
  });
  await page.goto("/chat");

  await page.getByPlaceholder("Ask OMNIS to do something...").fill("Are Python sets mutable?");
  const startedAt = Date.now();
  await page.getByRole("button", { name: /Send/ }).click();

  const response = page.locator(".response-card").last();
  await expect(response).toContainText(/python sets are mutable/i, { timeout: 20_000 });
  await expect(page.getByPlaceholder("Ask OMNIS to do something..."))
    .toBeEnabled({ timeout: 20_000 });
  await expect(response.locator(".response-metrics")).toContainText("Verification");
  await expect(response.locator(".response-metrics")).toContainText("Passed");
  expect(Date.now() - startedAt).toBeLessThan(20_000);
});

test("live NDJSON chat emits model tokens before the verified response", async ({ page }) => {
  const response = await page.request.post("http://127.0.0.1:8001/experience/stream", {
    data: {
      user_id: `playwright-live-stream-${Date.now()}`,
      message: "Does HTTP status code 404 mean not found?",
    },
  });

  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toContain("application/x-ndjson");
  const events = (await response.text())
    .trim()
    .split(/\r?\n/)
    .map((line) => JSON.parse(line) as {
      event_type: string;
      message: string;
      data: Record<string, unknown>;
    });

  const tokenEvents = events.filter((event) => event.event_type === "token");
  const responseIndex = events.findIndex((event) => event.event_type === "response");
  expect(tokenEvents.length).toBeGreaterThan(0);
  expect(events[0].event_type).toBe("token");
  expect(responseIndex).toBeGreaterThan(events.findIndex((event) => event.event_type === "status"));
  expect(events[responseIndex].message).toMatch(/not found/i);
  expect(events[responseIndex].data.verification).toMatchObject({ verification_passed: true });
});

test("live Playwright conversations preserve length, code, project context, and follow-ups", async ({ page }) => {
  test.setTimeout(600_000);
  await page.addInitScript(() => {
    localStorage.setItem("omnis.user_id", `playwright-product-${Date.now()}`);
  });
  await page.goto("/chat");

  const ask = async (prompt: string) => {
    const composer = page.getByPlaceholder("Ask OMNIS to do something...");
    await composer.fill(prompt);
    await page.getByRole("button", { name: /Send/ }).click();
    const response = page.locator(".response-card").last();
    const content = response.locator(".response-content");
    await expect(composer).toBeEnabled({ timeout: 420_000 });
    await expect(content).not.toBeEmpty({ timeout: 30_000 });
    return { response, content };
  };
  const newChat = async () => {
    await page.getByRole("button", { name: "New chat ＋" }).click();
    await expect(page.locator(".conversation-item.selected")).toContainText("New chat");
  };

  const short = await ask("Are Python sets mutable?");
  await expect(short.content).toContainText(/mutable/i);

  await newChat();
  const essay = await ask(
    "Write a detailed 1500-word essay about local-first software design. "
    + "Use headings, practical examples, and a conclusion.",
  );
  const essayText = await essay.content.innerText();
  const essayWords = essayText.match(/\b[\p{L}\p{N}'-]+\b/gu) ?? [];
  expect(essayWords.length).toBeGreaterThanOrEqual(1200);
  await expect(essay.response.locator(".response-metrics"))
    .toContainText("Output budget 2956 tokens");
  await expect(essay.response.locator(".response-metrics"))
    .toContainText("Verification");

  await newChat();
  const coding = await ask(
    "Show me a Python function that checks whether a string is a palindrome, "
    + "then explain its time complexity.",
  );
  await expect(coding.content).toContainText(/palindrome/i);
  await expect(coding.content.locator("pre")).toBeVisible();

  await newChat();
  const planning = await ask(
    "What is a sensible phased project plan for building a local-first notes app?",
  );
  await expect(planning.content).toContainText(/phase|plan|step/i);

  await newChat();
  const name = await ask("My name is John.");
  await expect(name.content).not.toBeEmpty();
  await newChat();
  const nameAnswer = await ask("What is my name?");
  await expect(nameAnswer.content).toContainText(/John/);

  await newChat();
  await ask("I prefer examples in Python.");
  const followUp = await ask("Which language should you use for examples?");
  await expect(followUp.content).toContainText(/Python/);

  await page.reload();
  await expect(page.getByRole("region", { name: "Conversation" }))
    .toContainText(/Which language should you use for examples\?/);
});
