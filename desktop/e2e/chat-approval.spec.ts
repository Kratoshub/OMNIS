import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test.skip(
  process.env.OMNIS_LIVE_MODEL_E2E !== "1",
  "requires an available local Ollama coding model",
);

test("chat-created build approval persists and advances into execution", async ({ page }, testInfo) => {
  test.setTimeout(90_000);
  const suffix = Date.now();
  const userId = `playwright-chat-approval-${suffix}`;
  const projectResponse = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: `Landing page ${suffix}` },
  });
  expect(projectResponse.status()).toBe(201);
  const project = await projectResponse.json() as { id: string };
  await page.addInitScript(({ id, projectId }) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.active_project_id", projectId);
  }, { id: userId, projectId: project.id });

  const pageErrors: string[] = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto("/chat");
  await page.getByPlaceholder("Ask OMNIS to do something...").fill("Build me a landing page");
  await page.getByRole("button", { name: /Send/ }).click();
  const response = page.locator(".response-card").last();
  await expect(response).toContainText(/prepared for review/i, { timeout: 75_000 });

  const runtimeResponse = await page.request.get(`${apiBase}/runtimes?user_id=${userId}`);
  expect(runtimeResponse.status()).toBe(200);
  const runtimes = await runtimeResponse.json() as Array<{
    id: string; state: string; coding_session_id?: string;
  }>;
  expect(runtimes).toHaveLength(1);
  expect(runtimes[0].state).toBe("AWAITING_APPROVAL");

  await page.goto("/approvals");
  const planApproval = page.locator(".approval-card").filter({
    has: page.getByRole("button", { name: "Approve" }),
  }).filter({ hasText: "PLAN" });
  await expect(planApproval.first()).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("chat-created-approval.png"),
    fullPage: true,
  });
  await page.reload();
  const restoredPlanApproval = page.locator(".approval-card").filter({ hasText: "PLAN" }).first();
  await expect(restoredPlanApproval).toBeVisible();
  await restoredPlanApproval.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("status")).toContainText("Approval submitted.");
  await expect.poll(async () => {
    const refreshed = await page.request.get(`${apiBase}/runtime/${runtimes[0].id}?user_id=${userId}`);
    return (await refreshed.json() as { state: string }).state;
  }).toBe("RUNNING");

  let persistedApprovals = await page.request.get(`${apiBase}/approvals?user_id=${userId}`);
  expect(persistedApprovals.status()).toBe(200);
  const generatedApprovals = await persistedApprovals.json() as Array<{
    kind: string; title?: string; command?: string; coding_action_id?: string;
  }>;
  const actionApprovals = generatedApprovals.filter((item) => item.coding_action_id);
  expect(actionApprovals.length).toBeGreaterThan(0);
  for (const item of actionApprovals) {
    const title = String(item.title ?? item.command);
    const card = page.locator(".approval-card").filter({ hasText: title });
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "Approve" }).click();
    await expect(card).toHaveCount(0);
  }
  persistedApprovals = await page.request.get(`${apiBase}/approvals?user_id=${userId}`);
  const executionApprovals = await persistedApprovals.json() as Array<{ kind: string; id: string }>;
  expect(executionApprovals.some((item) =>
    item.kind === "runtime_execution" && item.id === runtimes[0].id,
  )).toBe(true);
  await expect(page.getByRole("button", { name: "Run approved changes" })).toBeVisible();
  expect(pageErrors).toEqual([]);
});
