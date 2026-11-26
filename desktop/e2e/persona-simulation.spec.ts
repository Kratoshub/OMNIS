import { expect, test } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const apiBase = "http://127.0.0.1:8001";

test("Persona 1 (Founder): first-time onboarding tour -> launchpad -> unified startup workspace creation + live Context Engine without page switching", async ({ page }) => {
  const userId = `persona-founder-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.removeItem("omnis.onboarding_dismissed");
  }, userId);

  await page.goto("/");
  const onboarding = page.getByLabel("First-time user onboarding");
  await expect(onboarding).toBeVisible();
  await expect(onboarding).toContainText("WHAT IS OMNIS?");
  await expect(onboarding).toContainText("WHAT MAKES IT DIFFERENT?");
  await expect(onboarding).toContainText("WHY SHOULD I TRUST IT?");
  await expect(onboarding).toContainText("WHAT SHOULD I DO FIRST?");

  // Click Founder launchpad button
  await onboarding.getByRole("button", { name: /Founder: “Help me build my startup”/ }).click();
  await expect(page).toHaveURL(/\/chat\?ask=Help%20me%20build%20my%20startup/);

  const composer = page.getByLabel("Message OMNIS");
  await expect(composer).toHaveValue("Help me build my startup");
  await page.getByRole("button", { name: /Send/ }).click();

  // Verify Unified Agentic Workflow card renders inline in chat
  const workflowCard = page.getByLabel("Unified Agentic Workflow");
  await expect(workflowCard).toBeVisible({ timeout: 15_000 });
  await expect(workflowCard).toContainText("Startup");
  await expect(workflowCard).toContainText("Mission: Startup");
  await expect(workflowCard).toContainText("0/3 done");
  await expect(workflowCard).toContainText("Awaiting Approval");

  // Verify Visible Context Engine panel automatically reflects the new Project, Mission, Memory, and Pending Approval
  const contextPanel = page.getByLabel("Visible Context Engine");
  await expect(contextPanel.getByLabel("Current Project")).toContainText("Startup");
  await expect(contextPanel.getByLabel("Active Mission")).toContainText("Mission: Startup");
  await expect(contextPanel.getByLabel("Pending Approvals")).toContainText("1");
  await expect(contextPanel.getByLabel("Execution State")).toContainText("AWAITING APPROVAL");
});

test("Persona 2 (Engineer): 'Build a SaaS product' -> 7-stage agentic workflow -> inline Approve, Execute & Verify -> 100% progress in one view", async ({ page }) => {
  const userId = `persona-engineer-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);

  await page.goto("/chat");
  await page.getByRole("button", { name: "Build a SaaS product" }).click();
  await page.getByRole("button", { name: /Send/ }).click();

  const workflowCard = page.getByLabel("Unified Agentic Workflow");
  await expect(workflowCard).toBeVisible({ timeout: 15_000 });
  await expect(workflowCard.getByLabel("Agentic workflow stages")).toContainText("Plan");
  await expect(workflowCard.getByLabel("Agentic workflow stages")).toContainText("Break down work");
  await expect(workflowCard.getByLabel("Agentic workflow stages")).toContainText("Request approvals");

  // Approve, Execute & Verify directly inside the chat card without switching pages
  await workflowCard.getByRole("button", { name: "Approve, Execute & Verify Workflow" }).click();
  await expect(workflowCard).toContainText("Verified & Completed", { timeout: 15_000 });
  await expect(workflowCard).toContainText("3/3 done");
  await expect(workflowCard).toContainText("100%");
  await expect(workflowCard).toContainText("Verified execution of plan");

  // Context Engine panel reflects 0 pending approvals and 100% mission progress
  const contextPanel = page.getByLabel("Visible Context Engine");
  await expect(contextPanel.getByLabel("Active Mission")).toContainText("100%");
  await expect(contextPanel.getByLabel("Pending Approvals")).toContainText("0");
  await expect(contextPanel.getByLabel("Execution State")).toContainText("VERIFIED");
});

test("Persona 3 (Student) & Persona 4 (Researcher): automatic personal intelligence extraction across categories, editable/forgettable traits, and attachment context tracking", async ({ page }) => {
  const userId = `persona-student-researcher-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);

  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");
  await composer.fill(
    "My goal is to master distributed consensus by June. I'm interested in local AI systems. I prefer concise bullet points. Every morning I study one systems paper. I usually test my code with pytest.",
  );
  await page.getByRole("button", { name: /Send/ }).click();

  // Switch to the Personal Intelligence tab inside the Visible Context Engine panel
  const contextPanel = page.getByLabel("Visible Context Engine");
  const personalTab = contextPanel.getByRole("tab", { name: /Personal/ });
  await expect(personalTab).toContainText(/Personal \([45]\)/, { timeout: 15_000 });
  await personalTab.click();

  const personalSection = contextPanel.getByLabel("Personal Intelligence Memory");
  await expect(personalSection).toContainText("master distributed consensus by June");
  await expect(personalSection).toContainText("concise bullet points");
  await expect(personalSection).toContainText("study one systems paper");
  await expect(personalSection).toContainText("test my code with pytest");

  // Add a custom trait and Forget one trait transparently
  await personalSection.getByLabel("Personal trait key").fill("study_cadence");
  await personalSection.getByLabel("Personal trait value").fill("Pomodoro 50/10 sessions");
  await personalSection.getByRole("button", { name: "Remember trait" }).click();
  await expect(personalSection).toContainText("Pomodoro 50/10 sessions");

  const countBefore = await personalSection.locator(".personal-trait-item").count();
  await personalSection.getByRole("button", { name: "Forget" }).first().click();
  await expect(personalSection.locator(".personal-trait-item")).toHaveCount(countBefore - 1);

  // Switch back to Live Context tab and verify toggle button works cleanly
  await contextPanel.getByRole("tab", { name: "Live Context" }).click();
  await page.getByRole("button", { name: "Hide Context Engine" }).click();
  await expect(contextPanel).toHaveCount(0);
  await page.getByRole("button", { name: "Show Context Engine" }).click();
  await expect(page.getByLabel("Visible Context Engine")).toBeVisible();
});

test("Background file-system watcher: external file edits on disk are detected, indexed via durable jobs, and update the live Architecture Map", async ({ page }) => {
  const userId = `persona-watcher-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);

  const created = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: `WatchedRepo-${Date.now()}` },
  });
  expect(created.status()).toBe(201);
  const project = (await created.json()) as { id: string; root_path: string };

  // Write a Python file directly to disk as if an external IDE saved it
  writeFileSync(
    join(project.root_path, "live_watcher_service.py"),
    "class LiveWatchedEngine:\n    def execute(self) -> str:\n        return 'watched'\n",
    "utf-8",
  );

  await page.goto("/architecture");
  await expect(page.getByText("File watcher active")).toBeVisible();
  await page.getByRole("button", { name: "Sync external edits" }).click();
  await expect(page.getByText(/Live watcher indexed external changes|verified all files/)).toBeVisible();
  await expect(page.getByRole("button", { name: /LiveWatchedEngine|live_watcher_service\.py/ }).first()).toBeVisible();
});
