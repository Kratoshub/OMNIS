import { expect, test } from "@playwright/test";

test("OMNIS Plugin Ecosystem: Core 7 Plugins Hub, High-Risk Approval Gate, and End-to-End 'Build a professional company website.' Multi-Plugin Chain", async ({
  page,
}) => {
  test.setTimeout(90_000);
  const userId = `plugin-os-${Date.now()}`;

  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // 1. Open /tools and verify OMNIS Plugin Hub renders all 7 Core OS Plugins + 10-Point Specs
  await page.goto("/tools");
  const hub = page.getByRole("region", { name: "OMNIS Plugin Hub" });
  await expect(hub).toBeVisible({ timeout: 15_000 });

  for (const pluginTitle of [
    "File System Plugin",
    "Git Version Control Plugin",
    "Terminal, Package & Build Plugin",
    "Database & Schema Plugin",
    "Browser & Visual Verification Plugin",
    "Docker & Deployment Runtime Plugin",
    "Email & Google Workspace Plugin",
  ]) {
    await expect(hub.getByRole("article", { name: `Plugin: ${pluginTitle}` })).toBeVisible();
  }

  // Inspect 10-Point Specification & run read-only toolchain preflight on Terminal Plugin
  const termCard = hub.getByRole("article", { name: "Plugin: Terminal, Package & Build Plugin" });
  await termCard.locator("summary", { hasText: /10-Point Plugin Specification/ }).click();
  await expect(termCard).toContainText("Verification Strategy:");
  await termCard.getByRole("button", { name: /Run check_toolchain/ }).click();
  await expect(termCard.getByLabel("Execution result for Terminal, Package & Build Plugin")).toContainText(
    "Status: SUCCESS",
  );

  // Trigger High-Risk Approval Gate on Database Plugin (drop_table) -> Approve & Execute inline
  const dbCard = hub.getByRole("article", { name: "Plugin: Database & Schema Plugin" });
  await dbCard.getByRole("button", { name: /Run drop_table/ }).click();
  const dbResult = dbCard.getByLabel("Execution result for Database & Schema Plugin");
  await expect(dbResult).toContainText("AWAITING_APPROVAL");
  await dbResult.getByRole("button", { name: "Approve & Execute Plugin Action" }).click();
  await expect(dbResult).toContainText("Status: SUCCESS", { timeout: 10_000 });
  await expect(dbResult).toContainText('"human_approved": true');

  // 2. Navigate to Converse (/chat) and send "Build a professional company website."
  await page.goto("/chat");
  await page.getByLabel("Message OMNIS").fill("Build a professional company website.");
  await page.getByRole("button", { name: /^Send/ }).click();

  const wfCard = page.getByRole("region", { name: "Workflow Progress Center" }).first();
  await expect(wfCard).toBeVisible({ timeout: 25_000 });
  await expect(wfCard).toContainText("COMPLETED");
  await expect(wfCard).toContainText("100%");

  // Verify the Multi-Plugin Execution & Verification Proof Chain inside the workflow card!
  const pluginChain = wfCard.getByLabel("Plugin execution chain");
  await expect(pluginChain).toBeVisible();
  await expect(pluginChain).toContainText("filesystem.scaffold_project");
  await expect(pluginChain).toContainText("database.configure_project_db");
  await expect(pluginChain).toContainText("docker_runtime.generate_deployment_bundle");
  await expect(pluginChain).toContainText("terminal_build.run_build_and_tests");
  await expect(pluginChain).toContainText("browser_verifier.verify_and_capture");
  await expect(pluginChain).toContainText("Snapshot: dist/visual-preview.svg");
  await expect(pluginChain).toContainText("git.init_and_commit");
  await expect(pluginChain).toContainText("Git SHA:");
});
