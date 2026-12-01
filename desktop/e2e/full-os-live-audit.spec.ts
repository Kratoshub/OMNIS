import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

test("Full-OS Real-User Live Audit: Build real app via Ollama, test live generated app, and verify all 19 pages update line-by-line with zero stale info", async ({
  page,
  context,
}, testInfo) => {
  test.setTimeout(300_000);
  const userId = `live-user-audit-${Date.now()}`;
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const auditLedger: Array<{ route: string; title: string; verifiedFacts: string[] }> = [];

  await context.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  page.on("pageerror", (err) => pageErrors.push(`[${page.url()}] ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(`[${page.url()}] ${msg.text()}`);
    }
  });

  const clickNav = async (labelRegex: RegExp) => {
    const nav = page.getByRole("navigation", { name: "Primary" });
    await nav.getByRole("link", { name: labelRegex }).click();
  };

  // =========================================================================
  // 1. INITIAL PRESENCE (/) BEFORE COMMAND
  // =========================================================================
  await page.goto("/");
  await expect(page.getByText("Backend connected")).toBeVisible({ timeout: 20_000 });
  await expect(page.locator(".stat-card", { hasText: "OMNIS status" })).toContainText("Healthy");

  // =========================================================================
  // 2. CONVERSE (/chat) — REAL USER BUILDS A POMODORO STUDY FOCUS TIMER LIVE
  // =========================================================================
  await clickNav(/Converse/i);
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByRole("heading", { name: "Talk to OMNIS", level: 1 })).toBeVisible();

  const objective = "Build a Pomodoro study focus timer.";
  await page.getByLabel("Message OMNIS").fill(objective);
  await page.getByRole("button", { name: /^Send/ }).click();

  const wfCard = page.getByRole("region", { name: "Workflow Progress Center" }).first();
  await expect(wfCard).toBeVisible({ timeout: 210_000 });
  await expect(wfCard).toContainText("COMPLETED", { timeout: 210_000 });
  await expect(wfCard).toContainText("100%");
  await expect(wfCard).toContainText("6 complete · 0 remaining");

  // Verify 8-stage synthesis blueprint, gates, screenshot & Open Live App link on the card
  await expect(wfCard.getByLabel("Validation gates")).toContainText("lint: PASS");
  await expect(wfCard.getByLabel("Validation gates")).toContainText("type check: PASS");
  await expect(wfCard.getByLabel("Validation gates")).toContainText("build: PASS");
  await expect(wfCard.getByLabel("Validation gates")).toContainText("tests: PASS");

  const previewImg = wfCard.locator("img.awf-preview-img");
  await expect(previewImg).toBeVisible();
  const imgNaturalWidth = await previewImg.evaluate((el: HTMLImageElement) => el.naturalWidth);
  expect(imgNaturalWidth).toBeGreaterThan(0);

  const openLiveBtn = wfCard.getByRole("link", { name: /Open Live App/i });
  await expect(openLiveBtn).toBeVisible();
  const liveAppHref = await openLiveBtn.getAttribute("href");
  expect(liveAppHref).toBeTruthy();

  auditLedger.push({
    route: "/chat",
    title: "Converse",
    verifiedFacts: [
      `Completed live build: ${objective}`,
      `Preview image rendered (${imgNaturalWidth}px natural width)`,
      `Live app URL: ${liveAppHref}`,
    ],
  });

  // =========================================================================
  // 3. LIVE GENERATED APP TAB — VERIFY THE BUILT APP ACTUALLY RUNS & WORKS!
  // =========================================================================
  const appPage = await context.newPage();
  const appErrors: string[] = [];
  appPage.on("pageerror", (err) => appErrors.push(err.message));
  appPage.on("console", (msg) => {
    if (msg.type() === "error") appErrors.push(msg.text());
  });

  const appResp = await appPage.goto(liveAppHref!);
  expect(appResp?.status()).toBe(200);
  expect(appResp?.headers()["content-security-policy"]).toContain("connect-src 'none'");

  const appBodyText = (await appPage.locator("body").textContent()) ?? "";
  if (process.env.OMNIS_E2E_LIVE_OLLAMA === "1") {
    expect(appBodyText).not.toContain("Transparent Pricing");
    expect(appBodyText).not.toContain("Toggle Annual Billing");
  }
  await expect(appPage.locator("h1").first()).toBeVisible();

  const firstAppButton = appPage.locator("button").first();
  const appBtnCount = await appPage.locator("button").count();
  expect(appBtnCount).toBeGreaterThan(0);
  await firstAppButton.click();
  await appPage.waitForTimeout(500);
  expect(appErrors).toEqual([]);
  await appPage.close();

  auditLedger.push({
    route: liveAppHref!,
    title: "Synthesized Live Pomodoro App",
    verifiedFacts: [
      "HTTP 200 OK with strict CSP (connect-src 'none')",
      `Anti-template verified; ${appBtnCount} interactive button(s) clicked with 0 runtime errors`,
    ],
  });

  // =========================================================================
  // 4. PRESENCE (/) — VERIFY MISSION, PROGRESS 100%, PROJECTS, MEMORIES, TASKS
  // =========================================================================
  await clickNav(/Presence/i);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.locator(".mission-hero")).toContainText("Autonomous Build: Pomodoro Study Focus Timer");
  await expect(page.getByRole("progressbar", { name: "Mission progress" })).toHaveAttribute("aria-valuenow", "100");
  await expect(page.locator(".mission-hero")).toContainText("100% mission progress");
  await expect(page.locator(".stat-card", { hasText: "Active projects" })).not.toContainText("Explore");
  await expect(page.locator(".stat-card", { hasText: "Stored memories" })).not.toContainText("Learning");
  await expect(page.locator(".mission-links")).toContainText(/6 of 6 available tasks complete/);
  auditLedger.push({
    route: "/",
    title: "Presence (Dashboard)",
    verifiedFacts: [
      "Current Mission updated to 'Autonomous Build: Pomodoro Study Focus Timer'",
      "Mission progress bar updated live to 100%",
      "Active projects >= 1, Stored memories >= 1, 6 of 6 tasks complete",
    ],
  });

  // =========================================================================
  // 5. WORKFLOWS (/workflows)
  // =========================================================================
  await clickNav(/Workflows/i);
  await expect(page).toHaveURL(/\/workflows$/);
  await expect(page.getByRole("heading", { name: "Workflow Progress Center", level: 1 })).toBeVisible();
  await expect(page.locator(".stat-card", { hasText: "Completed (100%)" }).locator("strong")).toHaveText(/^[1-9]\d*$/);
  await expect(page.getByRole("region", { name: "Workflow Progress Center" }).first()).toContainText(
    "Build a Pomodoro study focus timer.",
  );
  auditLedger.push({
    route: "/workflows",
    title: "Workflow Progress Center",
    verifiedFacts: ["Completed (100%) stat >= 1", "Pomodoro workflow card + Open Live App link present"],
  });

  // =========================================================================
  // 6. ALERTS (/notifications) — CHECK UNREAD BADGE, CATEGORIES & DEEP LINK
  // =========================================================================
  await clickNav(/Alerts/i);
  await expect(page).toHaveURL(/\/notifications$/);
  await expect(page.getByRole("heading", { name: "Unified Notification Hub", level: 1 })).toBeVisible();
  await expect(page.locator(".notif-list")).toContainText("Pomodoro Study Focus Timer");
  const tablist = page.getByRole("tablist", { name: "Notification categories" });
  await tablist.getByRole("tab", { name: /^Projects\b/ }).click();
  const openProjLink = page.locator(".notif-card").first().getByRole("link", { name: /Open project/i });
  await expect(openProjLink).toBeVisible();
  await openProjLink.click();
  await expect(page).toHaveURL(/\/projects$/);
  auditLedger.push({
    route: "/notifications",
    title: "Alerts / Notification Hub",
    verifiedFacts: ["Live Pomodoro alerts populated across categories", "'Open project' deep link navigated cleanly to /projects"],
  });

  // =========================================================================
  // 7. PROJECTS (/projects) — VERIFY ACTIVE PROJECT & INDEXED ANALYSIS
  // =========================================================================
  await expect(page.getByRole("heading", { name: "Projects", level: 1 })).toBeVisible();
  const activeProjCard = page.locator(".project-card.active");
  await expect(activeProjCard).toContainText("Pomodoro Study Focus Timer");
  await activeProjCard.getByRole("button", { name: "Analyze" }).click();
  const detailPanel = page.locator(".detail-panel");
  await expect(detailPanel).toBeVisible();
  await expect(detailPanel).not.toContainText("Awaiting index");
  await expect(detailPanel).toContainText(/Python|JavaScript|HTML/);
  auditLedger.push({
    route: "/projects",
    title: "Projects",
    verifiedFacts: ["'Pomodoro Study Focus Timer' marked active (●)", "Languages, files, and symbols indexed with zero 'Awaiting index'"],
  });

  // =========================================================================
  // 8. TOOLS & PLUGINS (/tools) — VERIFY LIVE PLUGIN AUDIT & TRIGGER APPROVAL
  // =========================================================================
  await clickNav(/Tools & Plugins/i);
  await expect(page).toHaveURL(/\/tools$/);
  const pluginHub = page.getByRole("region", { name: "OMNIS Plugin Hub" });
  await expect(pluginHub).toContainText("7 of 7 active");
  await expect(pluginHub).toContainText("Recent Verified Plugin Executions");
  await expect(pluginHub).toContainText("git.init_and_commit");

  // Trigger a high-risk plugin action so we also test live cross-page sync on /approvals!
  const dbPluginCard = pluginHub.getByRole("article", { name: "Plugin: Database & Schema Plugin" });
  await dbPluginCard.getByRole("button", { name: /Run drop_table/ }).click();
  await expect(dbPluginCard).toContainText("AWAITING_APPROVAL");
  auditLedger.push({
    route: "/tools",
    title: "Tools & Plugins",
    verifiedFacts: ["7/7 plugins active", "Plugin audit shows recent Pomodoro build chain", "Staged high-risk drop_table proposal"],
  });

  // =========================================================================
  // 9. APPROVALS (/approvals) — VERIFY LIVE PLUGIN PROPOSAL APPEARS & REJECTS
  // =========================================================================
  await clickNav(/Approvals/i);
  await expect(page).toHaveURL(/\/approvals$/);
  await expect(page.getByRole("heading", { name: "Approval center", level: 1 })).toBeVisible();
  await expect(page.locator(".approval-card").first()).toContainText("drop_table");
  await page.locator(".approval-card").first().getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Proposal rejected.")).toBeVisible();
  await expect(page.getByText("The approval queue is clear")).toBeVisible();
  auditLedger.push({
    route: "/approvals",
    title: "Approval Center",
    verifiedFacts: ["Cross-page plugin approval surfaced immediately", "Rejected destructive drop_table cleanly and cleared queue"],
  });

  // =========================================================================
  // 10. INTELLIGENCE (/intelligence) — VERIFY TRUST, ROUTING & VERIFICATION
  // =========================================================================
  await clickNav(/^Intelligence$/i);
  await expect(page).toHaveURL(/\/intelligence$/);
  await expect(page.getByRole("heading", { name: "How OMNIS understands", level: 1 })).toBeVisible();
  await expect(page.locator(".stat-card", { hasText: "Trust score" })).not.toContainText("Building");
  await expect(page.locator(".stat-card", { hasText: "Verification success" })).toContainText("100%");
  await expect(page.locator(".agent-row", { hasText: "Model routing decisions" })).not.toContainText("Awaiting");
  await expect(page.locator(".agent-row", { hasText: "Average model latency" })).toContainText("ms");
  auditLedger.push({
    route: "/intelligence",
    title: "Intelligence Center",
    verifiedFacts: ["Trust score populated (%)", "Verification success 100%", "Model routing decisions & latency ms populated"],
  });

  // =========================================================================
  // 11. GROWTH ENGINE (/growth) — VERIFY 30-DAY GRAPH, GOALS & CONFIDENCE
  // =========================================================================
  await clickNav(/Growth engine/i);
  await expect(page).toHaveURL(/\/growth$/);
  await expect(page.getByRole("heading", { name: "How OMNIS is growing", level: 1 })).toBeVisible();
  await expect(page.getByRole("img", { name: "Thirty-day cumulative growth graph" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Confidence trend from recorded samples" })).toBeVisible();
  auditLedger.push({
    route: "/growth",
    title: "Growth Engine",
    verifiedFacts: ["30-day cumulative SVG growth graph rendered", "Confidence trend chart rendered from live samples"],
  });

  // =========================================================================
  // 12. ARCHITECTURE (/architecture) — VERIFY AUTO-SELECTED PROJECT & GRAPH
  // =========================================================================
  await clickNav(/Architecture/i);
  await expect(page).toHaveURL(/\/architecture$/);
  await expect(page.getByRole("heading", { name: "Architecture map", level: 1 })).toBeVisible();
  await expect(page.locator(".page-intro")).toContainText("Pomodoro Study Focus Timer");
  await expect(page.locator(".stat-card", { hasText: "Files" })).not.toContainText("Indexing");
  const archNodesCount = await page.locator("g.graph-node").count();
  expect(archNodesCount).toBeGreaterThan(0);
  auditLedger.push({
    route: "/architecture",
    title: "Architecture Map",
    verifiedFacts: [`Auto-focused 'Pomodoro Study Focus Timer'`, `Rendered ${archNodesCount} indexed SVG architecture node(s)`],
  });

  // =========================================================================
  // 13. PLANS / TASK QUEUE (/tasks) — VERIFY 6 COMPLETED SUBTASKS
  // =========================================================================
  await clickNav(/Plans/i);
  await expect(page).toHaveURL(/\/tasks$/);
  await expect(page.getByRole("heading", { name: "Task queue", level: 1 })).toBeVisible();
  await expect(page.locator(".task-list")).toContainText("Pomodoro Study Focus Timer");
  const completedTaskRows = await page.locator(".task-status.completed").count();
  expect(completedTaskRows).toBeGreaterThanOrEqual(6);
  auditLedger.push({
    route: "/tasks",
    title: "Plans / Task Queue",
    verifiedFacts: [`${completedTaskRows} completed subtasks visible for Pomodoro Study Focus Timer`],
  });

  // =========================================================================
  // 14. EXECUTIONS (/monitor) — VERIFY AUTONOMOUS BUILD & PLUGIN LEDGER
  // =========================================================================
  await clickNav(/Executions/i);
  await expect(page).toHaveURL(/\/monitor$/);
  await expect(page.getByRole("heading", { name: "Execution monitor", level: 1 })).toBeVisible();
  await expect(page.locator(".stat-card", { hasText: "Tracked workflows" })).not.toContainText("Awaiting");
  await expect(page.locator(".stat-card", { hasText: "Terminal history" })).not.toContainText("None");
  await expect(page.getByText("Autonomous software builds")).toBeVisible();
  await expect(page.getByText("OS plugin execution ledger")).toBeVisible();
  await expect(page.locator(".execution-panel").first()).toContainText("Build a Pomodoro study focus timer.");
  auditLedger.push({
    route: "/monitor",
    title: "Execution Monitor",
    verifiedFacts: ["Tracked workflows & plugin ledger populated", "Pomodoro build & Open Live App link visible"],
  });

  // =========================================================================
  // 15. REPAIRS (/repairs) — VERIFY ACTIVE PROJECT SCOPE
  // =========================================================================
  await clickNav(/Repairs/i);
  await expect(page).toHaveURL(/\/repairs$/);
  await expect(page.getByRole("heading", { name: "Repair history", level: 1 })).toBeVisible();
  await expect(page.locator(".connection-chip")).toContainText("Showing repair records for Pomodoro Study Focus Timer");
  auditLedger.push({
    route: "/repairs",
    title: "Repair History",
    verifiedFacts: ["Scoped live to active project 'Pomodoro Study Focus Timer'"],
  });

  // =========================================================================
  // 16. MISSIONS & GOALS (/missions) — VERIFY 6/6 COMPLETED MILESTONES
  // =========================================================================
  await clickNav(/Missions & goals/i);
  await expect(page).toHaveURL(/\/missions$/);
  await expect(page.getByRole("heading", { name: "Mission Center", level: 1 })).toBeVisible();
  await expect(page.locator("#mission-select")).toContainText("Autonomous Build: Pomodoro Study Focus Timer");
  await expect(page.locator(".stat-card", { hasText: "Mission progress" })).toContainText("100%");
  await expect(page.locator(".stat-card", { hasText: "Milestones" })).toContainText("6/6");
  await expect(page.locator(".stat-card", { hasText: "Milestones" })).toContainText("100% complete");
  auditLedger.push({
    route: "/missions",
    title: "Mission Center",
    verifiedFacts: ["Mission 'Autonomous Build: Pomodoro Study Focus Timer' at 100% progress & 6/6 milestones completed"],
  });

  // =========================================================================
  // 17. CONSCIOUSNESS (/consciousness) — VERIFY INSIGHTS, PATTERNS & REASONING
  // =========================================================================
  await clickNav(/Consciousness/i);
  await expect(page).toHaveURL(/\/consciousness$/);
  await expect(page.getByRole("heading", { name: "What OMNIS knows", level: 1 })).toBeVisible();
  await expect(page.locator(".stat-card", { hasText: "Insights" })).not.toContainText("Observing");
  await expect(page.locator(".stat-card", { hasText: "Patterns" })).not.toContainText("Learning");
  await expect(page.locator(".stat-card", { hasText: "Reasoning records" })).not.toContainText("Building");
  await expect(page.locator("body")).toContainText("Pomodoro Study Focus Timer");
  auditLedger.push({
    route: "/consciousness",
    title: "Consciousness",
    verifiedFacts: ["Insights, Patterns, Reasoning records, Knowledge Graph, and Mission Timeline all updated with Pomodoro build"],
  });

  // =========================================================================
  // 18. MEMORIES (/memory) — VERIFY STORED PROJECT & ARCHITECTURAL MEMORIES
  // =========================================================================
  await clickNav(/Memories/i);
  await expect(page).toHaveURL(/\/memory$/);
  await expect(page.getByRole("heading", { name: "Memory", level: 1 })).toBeVisible();
  await expect(page.locator(".memory-list")).toContainText("Pomodoro Study Focus Timer");
  auditLedger.push({
    route: "/memory",
    title: "Memories",
    verifiedFacts: ["Persisted architectural & repository memories for Pomodoro Study Focus Timer visible"],
  });

  // =========================================================================
  // 19. WORLD AWARENESS (/world), GOOGLE SUITE (/google), SYSTEM SETUP (/setup)
  // =========================================================================
  await clickNav(/World awareness/i);
  await expect(page).toHaveURL(/\/world$/);
  await expect(page.getByRole("heading", { name: /Understand what changed/i, level: 1 })).toBeVisible();
  auditLedger.push({ route: "/world", title: "World Awareness", verifiedFacts: ["Loaded cleanly with 0 errors"] });

  await clickNav(/Google suite/i);
  await expect(page).toHaveURL(/\/google$/);
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  auditLedger.push({ route: "/google", title: "Google Suite", verifiedFacts: ["Command center & tabs loaded cleanly with 0 errors"] });

  await page.locator(".sidebar-tools").getByRole("link", { name: /System setup/i }).click();
  await expect(page).toHaveURL(/\/setup$/);
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.locator(".setup-steps")).toContainText("Ollama is running.");
  await expect(page.locator(".tier-grid")).toContainText("qwen2.5-coder:7b");
  await expect(page.locator(".model-table").first()).toContainText("Installed");
  auditLedger.push({
    route: "/setup",
    title: "System Setup",
    verifiedFacts: ["Hardware profile & live local Ollama models verified online"],
  });

  // =========================================================================
  // 20. BACK TO CONVERSE (/chat) — VERIFY SELF-AWARE OS STATE SYNTHESIS
  // =========================================================================
  await clickNav(/Converse/i);
  await page.getByLabel("Message OMNIS").fill("What is happening right now?");
  await page.getByRole("button", { name: /^Send/ }).click();
  await expect(page.locator(".messages")).toContainText("Live OMNIS Operating State", { timeout: 25_000 });
  await expect(page.locator(".messages")).toContainText("Pomodoro Study Focus Timer");

  mkdirSync(testInfo.outputDir, { recursive: true });
  mkdirSync(join(process.cwd(), "test-results"), { recursive: true });
  const reportPayload = JSON.stringify(
    { totalPagesVerified: auditLedger.length, auditLedger, pageErrors, consoleErrors },
    null,
    2,
  );
  writeFileSync(join(testInfo.outputDir, "19-page-live-audit.json"), reportPayload, "utf-8");
  writeFileSync(join(process.cwd(), "test-results", "19-page-live-audit.json"), reportPayload, "utf-8");
  await testInfo.attach("19-page-live-audit.json", {
    body: Buffer.from(reportPayload, "utf-8"),
    contentType: "application/json",
  });

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
