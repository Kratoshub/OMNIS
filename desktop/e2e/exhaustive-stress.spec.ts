import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("MCP automation hub executes syntax verification, JSON transform, approval-gated sandbox code, permission revocation, and server registration", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("omnis.user_id", `pw-mcp-${Date.now()}`));
  await page.goto("/tools");
  await expect(page.getByRole("heading", { name: "Fast Code Execution & Automation Bridge" })).toBeVisible();

  // 1. Sub-millisecond AST syntax verification (read-only)
  await page.getByRole("button", { name: "Run MCP automation" }).click();
  const resultBox = page.getByTestId("mcp-result");
  await expect(resultBox).toContainText('"valid": true');
  await expect(resultBox).toContainText('"greet"');

  // 2. JSON normalizer (read-only)
  await page.getByLabel("Automation tool").selectOption("automation.transform_json");
  await page.getByRole("button", { name: "Run MCP automation" }).click();
  await expect(resultBox).toContainText('"a_key"');
  await expect(resultBox).toContainText('"z_key"');

  // 3. High-risk Python sandbox code execution: must block for approval first, then execute
  await page.getByLabel("Automation tool").selectOption("code.execute_sandbox");
  await page.getByRole("button", { name: "Run MCP automation" }).click();
  const approveButton = page.getByRole("button", { name: "Approve & execute sandbox" });
  await expect(approveButton).toBeVisible();
  await approveButton.click();
  await expect(resultBox).toContainText('"stdout": "285\\n"');
  await expect(resultBox).toContainText('"exit_code": 0');

  // 4. Revoke permission and verify call is blocked, then re-grant
  await page.getByRole("button", { name: "Revoke permission" }).first().click();
  await expect(page.getByText("Permission revoked")).toBeVisible();
  await page.getByRole("button", { name: "Run MCP automation" }).click();
  await expect(resultBox).toContainText("revoked");
  await page.getByRole("button", { name: "Grant permission" }).first().click();
  await expect(page.getByText("Permission granted").first()).toBeVisible();

  // 5. Register a custom MCP server via UI form
  const customId = `custom-mcp-${Date.now()}`;
  await page.getByLabel("New MCP server ID").fill(customId);
  await page.getByLabel("New MCP server name").fill("Custom Automation Server");
  await page.getByLabel("New MCP endpoint").fill("http://127.0.0.1:9199");
  await page.getByRole("button", { name: "Register MCP server" }).click();
  await expect(page.getByText("Custom Automation Server")).toBeVisible();

  // 6. Tool search & filter controls
  const searchInput = page.getByPlaceholder("Search by name, description, or risk");
  await searchInput.fill("nonexistent_tool_xyz");
  await expect(page.getByText("No matching tools")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.getByRole("heading", { name: "file.search" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "system.diagnostics" })).toBeVisible();
});

test("Setup page exercises hardware re-check, personal profile CRUD + Forget, and hybrid BYOK + privacy redaction preview", async ({ page }) => {
  const userId = `pw-setup-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/setup");
  await expect(page.getByRole("heading", { name: "Fit OMNIS to this computer" })).toBeVisible();

  // 1. Re-check hardware button
  await page.getByRole("button", { name: "Re-check" }).click();
  await expect(page.getByLabel("Standard tier")).toBeVisible();

  // 2. Save personal preference and then Forget it
  await page.getByLabel("Preference key").fill("editor_theme");
  await page.getByLabel("Preference value").fill("Dark obsidian with high contrast");
  await page.getByLabel("Why OMNIS should know this").fill("Accessibility preference");
  await page.getByRole("button", { name: "Save preference" }).click();
  await expect(page.getByText("Dark obsidian with high contrast")).toBeVisible();
  await page.getByRole("button", { name: "Forget" }).click();
  await expect(page.getByText("No personal profile entries saved yet.")).toBeVisible();

  // 3. Configure Hybrid Online Mode & test Privacy Redaction
  await page.getByLabel("Allow consented online escalation").check();
  await page.getByLabel("BYOK API key").fill("sk-live1234567890abcdefghij");
  await page.getByRole("button", { name: "Save hybrid config" }).click();
  await expect(page.getByText("Online enabled")).toBeVisible();

  await page.getByLabel("Prompt to test privacy redaction").fill(
    "Send report to dev@omnis.local using token sk-secret1234567890abcdefghij",
  );
  await page.getByRole("button", { name: "Preview redaction" }).click();
  const preview = page.getByTestId("redaction-result");
  await expect(preview).toContainText("[REDACTED:EMAIL]");
  await expect(preview).toContainText("[REDACTED:SECRET_KEY]");
  await expect(preview).not.toContainText("dev@omnis.local");
});

test("Missions, goals, milestones, projects, architecture views, memory pin/edit, and proactive nudges all function end-to-end", async ({ page }) => {
  const suffix = Date.now();
  const userId = `pw-e2e-full-${suffix}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);

  // 1. Create Mission, Goal, Milestone, and complete milestone
  await page.goto("/missions");
  await page.getByLabel("Mission name").fill(`Launch OMNIS ${suffix}`);
  await page.getByLabel("Desired outcome").fill("Zero-latency local intelligence");
  await page.getByRole("button", { name: "Create mission" }).click();
  await expect(page.getByText("0%")).toBeVisible();

  await page.getByLabel("Add a goal").fill("Ship fast MCP server");
  await page.getByRole("button", { name: "Add goal" }).click();
  await expect(page.getByText("Ship fast MCP server").first()).toBeVisible();

  const milestoneInput = page.getByLabel("Milestone");
  await milestoneInput.fill("Sub-ms syntax check");
  await page.getByRole("button", { name: "Add milestone" }).click();
  const statusSelect = page.getByLabel("Status for Sub-ms syntax check");
  await expect(statusSelect).toBeVisible();
  await statusSelect.selectOption("completed");
  await expect(page.getByText("100%").first()).toBeVisible();

  // 2. Create Project, Set active, Analyze, and explore Architecture Map views
  await page.goto("/projects");
  await page.getByPlaceholder("New project name").fill(`Workspace-${suffix}`);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { name: `Workspace-${suffix}` })).toBeVisible();
  await page.getByRole("button", { name: "Set active" }).first().click();
  await page.getByRole("button", { name: "Analyze" }).first().click();
  await expect(page.getByText("REPOSITORY UNDERSTANDING")).toBeVisible();

  await page.goto("/architecture");
  for (const label of ["Dependencies", "Routes", "Services", "Database", "Tests", "Architecture"]) {
    await page.getByRole("button", { name: label, exact: true }).click();
  }
  await page.getByPlaceholder("Ask: what uses AuthService?").fill("AuthService");
  await page.getByRole("button", { name: "Explore" }).click();
  await expect(page.getByText("Query focus")).toBeVisible();

  // 3. Trigger a pending terminal approval and verify Proactive Nudge on Dashboard
  const projectsResp = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  const projects = (await projectsResp.json()) as Array<{ id: string }>;
  await page.request.post(`${apiBase}/terminal/preview`, {
    data: { user_id: userId, project_id: projects[0].id, command: ["python", "--version"], timeout_seconds: 10 },
  });

  await page.goto("/");
  const nudgeRegion = page.getByLabel("Proactive nudges");
  await expect(nudgeRegion).toContainText(/approval/i);
  while (await nudgeRegion.getByRole("button", { name: /Dismiss/ }).count() > 0) {
    await nudgeRegion.getByRole("button", { name: /Dismiss/ }).first().click();
  }
  await expect(nudgeRegion).toHaveCount(0);
});

test("Low-latency SLA: critical backend and MCP automation endpoints respond quickly", async ({ request }) => {
  const checks: Array<{ name: string; run: () => Promise<unknown>; maxMs: number }> = [
    { name: "GET /health", maxMs: 250, run: () => request.get(`${apiBase}/health`) },
    {
      name: "POST /system/mcp/call (code.verify_syntax)",
      maxMs: 250,
      run: () =>
        request.post(`${apiBase}/system/mcp/call`, {
          data: {
            server_id: "omnis-automation",
            tool_name: "code.verify_syntax",
            arguments: { code: "def fast(x):\n    return x + 1", language: "python" },
          },
        }),
    },
    {
      name: "POST /system/hybrid/preview-redaction",
      maxMs: 250,
      run: () =>
        request.post(`${apiBase}/system/hybrid/preview-redaction`, {
          data: { prompt: "Email test@example.com with sk-1234567890abcdefghij" },
        }),
    },
    { name: "GET /tools", maxMs: 300, run: () => request.get(`${apiBase}/tools?user_id=perf-user`) },
  ];

  // Warmup call
  await request.get(`${apiBase}/health`);

  for (const check of checks) {
    const started = Date.now();
    const response = (await check.run()) as { ok: () => boolean };
    const elapsed = Date.now() - started;
    expect(response.ok(), `${check.name} HTTP status`).toBe(true);
    expect(elapsed, `${check.name} took ${elapsed}ms (limit ${check.maxMs}ms)`).toBeLessThan(check.maxMs);
  }
});
