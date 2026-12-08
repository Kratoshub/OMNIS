import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("Phase 10 Real Autonomy Simulation: 'Build a SaaS landing page.' executes Planning -> Coding -> Testing -> Self-Healing Repair -> 100% Verification without follow-up prompts, plus ETA Breach & 8-Category Notification Center", async ({
  page,
}) => {
  test.setTimeout(90_000);
  const userId = `autonomy-e2e-${Date.now()}`;

  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // 1. User gives ONE single objective in Converse: "Build a SaaS landing page."
  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");
  await composer.fill("Build a SaaS landing page.");
  await page.getByRole("button", { name: /^Send/ }).click();

  // 2. Verify inline Workflow Progress Center reaches 100% COMPLETED automatically (zero "continue" prompts!)
  const wfCard = page.getByRole("region", { name: "Workflow Progress Center" }).first();
  await expect(wfCard).toBeVisible({ timeout: 25_000 });
  await expect(wfCard).toContainText("COMPLETED", { timeout: 25_000 });
  await expect(wfCard).toContainText("100%");
  await expect(wfCard.getByRole("progressbar", { name: "Workflow completion percentage" })).toHaveAttribute(
    "aria-valuenow",
    "100",
  );

  // Verify Tasks Complete, Self-Healing Repair, and All 4 Validation Gates
  await expect(wfCard).toContainText("6 complete · 0 remaining");
  await expect(wfCard).toContainText("100% success rate");
  await expect(wfCard).toContainText(/Errors detected:\s*[1-9]/);
  await expect(wfCard).toContainText(/Errors fixed:\s*[1-9]/);

  const gatesRow = wfCard.getByLabel("Validation gates");
  await expect(gatesRow).toContainText("lint: PASS");
  await expect(gatesRow).toContainText("type check: PASS");
  await expect(gatesRow).toContainText("build: PASS");
  await expect(gatesRow).toContainText("tests: PASS");

  // Verify Self-Healing Repair History & Proactive Status Stream
  await expect(wfCard.getByLabel("Self-healing repair log")).toContainText("ANNUAL_DISCOUNT = 0.20");
  const statusStream = wfCard.getByLabel("Proactive status updates");
  await expect(statusStream).toContainText("62% complete.");
  await expect(statusStream).toContainText("Tests are failing.");
  await expect(statusStream).toContainText("Auto-repair succeeded.");
  await expect(statusStream).toContainText("Execution completed successfully.");

  // Verify Multi-Model Orchestrator selected specialized models per stage
  await wfCard.locator("summary", { hasText: /Multi-Model Routing Decisions/ }).click();
  await expect(wfCard).toContainText("deepseek-r1:14b");
  await expect(wfCard).toContainText("qwen2.5-coder:14b");
  await expect(wfCard).toContainText("qwen2.5-coder:7b");
  await expect(wfCard).toContainText("llama3.1:8b");

  // 3. Verify real Project, Mission, and Completed Tasks were created in backend
  const projsRes = await page.request.get(`${apiBase}/projects`, { params: { user_id: userId } });
  const projects = (await projsRes.json()) as Array<{ id: string; name: string }>;
  expect(projects.some((p) => /SaaS Landing Page/i.test(p.name))).toBe(true);

  const tasksRes = await page.request.get(`${apiBase}/tasks`, { params: { user_id: userId } });
  const tasks = (await tasksRes.json()) as Array<{ title: string; status: string }>;
  expect(tasks.length).toBeGreaterThanOrEqual(6);
  expect(tasks.filter((t) => t.status === "completed").length).toBeGreaterThanOrEqual(6);

  // 4. Trigger Phase 7 Deadline Breach Simulation & verify on /workflows (Workflow Progress Center)
  const wfsRes = await page.request.get(`${apiBase}/system/workflows`, { params: { user_id: userId } });
  const workflows = (await wfsRes.json()) as Array<{ id: string }>;
  expect(workflows.length).toBeGreaterThanOrEqual(1);
  const wfId = workflows[0].id;

  const breachRes = await page.request.post(`${apiBase}/system/workflows/${wfId}/check-breach`, {
    data: {
      user_id: userId,
      simulated_elapsed_seconds: 1200,
      blocker: "Heavy bundle verification exceeded baseline ETA",
    },
  });
  expect(breachRes.ok()).toBeTruthy();

  await page.goto("/workflows");
  await expect(page.getByRole("heading", { name: "Workflow Progress Center" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("Workflow exceeded estimated completion time.");
  await expect(page.getByRole("alert")).toContainText("Heavy bundle verification exceeded baseline ETA");

  // 5. Open Phase 8 OMNIS Notification Center via Shell Bell & test all 8 categories + actions
  await page.getByRole("link", { name: /Open Notification Center/i }).click();
  await expect(page.getByRole("heading", { name: "Unified Notification Hub" })).toBeVisible();

  const tablist = page.getByRole("tablist", { name: "Notification categories" });
  for (const catLabel of [
    "All",
    "Execution",
    "Projects",
    "Approvals",
    "Tasks",
    "Memory",
    "Repository Changes",
    "System Health",
    "Missions",
  ]) {
    await expect(tablist.getByRole("tab", { name: new RegExp(`^${catLabel}\\b`) })).toBeVisible();
  }

  // Filter to Execution category and verify Deadline Breach notification
  await tablist.getByRole("tab", { name: /^Execution\b/ }).click();
  const breachCard = page.getByRole("article", {
    name: /Notification: Workflow exceeded estimated completion time/i,
  });
  await expect(breachCard).toBeVisible();

  // Test Mark read -> Snooze on Breach Notification
  const readDone = page.waitForResponse((r) => r.url().includes("/notifications/") && r.url().includes("/read"));
  await breachCard.getByRole("button", { name: "Mark read" }).click();
  await readDone;

  const snoozeDone = page.waitForResponse((r) => r.url().includes("/notifications/") && r.url().includes("/snooze"));
  await breachCard.getByRole("button", { name: "Snooze" }).click();
  await snoozeDone;
  await expect(breachCard).toHaveCount(0);

  // Switch to Projects category, test Open related item -> navigates to /projects
  await tablist.getByRole("tab", { name: /^Projects\b/ }).click();
  const projNotif = page.locator(".notif-card").first();
  await expect(projNotif).toContainText("SaaS Landing Page");
  await projNotif.getByRole("link", { name: /Open project/i }).click();
  await expect(page).toHaveURL(/\/projects/);
});
