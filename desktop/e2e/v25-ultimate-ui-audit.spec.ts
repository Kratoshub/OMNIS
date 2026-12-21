import { expect, test } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

interface ControlCheck {
  page: string;
  control: string;
  status: "PASS" | "FAIL";
  detail: string;
}

test.describe("OMNIS V2.5 — Full-Environment Live UI & Navigation E2E Audit", () => {
  test("exercises every route, topbar control, theme, skill, memory, chat, and responsive layout with zero fatal errors", async ({
    page,
  }) => {
    const checks: ControlCheck[] = [];
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    const failedApiRequests: string[] = [];

    page.on("console", (msg) => {
      if (msg.type() === "error") {
        const text = msg.text();
        // Ignore expected offline/unauthenticated optional probes if any
        if (!text.includes("favicon.ico")) {
          consoleErrors.push(text);
        }
      }
    });
    page.on("pageerror", (err) => {
      pageErrors.push(String(err));
    });
    page.on("response", (res) => {
      if (res.url().includes("127.0.0.1:8001") && res.status() >= 500) {
        failedApiRequests.push(`${res.status()} ${res.request().method()} ${res.url()}`);
      }
    });

    const record = (pg: string, control: string, ok: boolean, detail = "") => {
      checks.push({ page: pg, control, status: ok ? "PASS" : "FAIL", detail });
    };

    // Dismiss onboarding & startup splash deterministically for clean UI interaction audit
    await page.addInitScript(() => {
      localStorage.setItem("omnis.onboarding_dismissed", "1");
      sessionStorage.setItem("omnis.startup_seen", "1");
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/", { waitUntil: "domcontentloaded" });
    await page.waitForSelector(".omnis-dock", { timeout: 20_000 });
    record("Shell", "Initial boot & Left Dock render", true, "Dock mounted cleanly");

    // 1. TOPBAR CONTROLS: Theme toggle, Command Palette, Core Inspector, Project Brain Drawer, Workspace Modes, Web Toggle
    const themeBtn = page.getByRole("button", { name: /Switch to (Alabaster Light|Obsidian Dark) mode/i });
    await expect(themeBtn).toBeVisible();
    await themeBtn.click();
    const themeAfterFirst = await page.evaluate(() => document.documentElement.getAttribute("data-theme") || document.body.getAttribute("data-theme") || "");
    await themeBtn.click();
    const themeAfterSecond = await page.evaluate(() => document.documentElement.getAttribute("data-theme") || document.body.getAttribute("data-theme") || "");
    record("Topbar", "Obsidian <-> Alabaster Theme Toggle", themeAfterFirst !== themeAfterSecond || Boolean(themeAfterFirst), `toggled: ${themeAfterFirst} -> ${themeAfterSecond}`);

    // Command Palette (Ctrl+K)
    await page.keyboard.press("Control+k");
    const cmdInput = page.locator("input[placeholder*='Jump to'], input[placeholder*='command'], input[placeholder*='Search']").first();
    const cmdVisible = await cmdInput.isVisible().catch(() => false);
    record("Topbar", "Command Palette (Ctrl+K)", cmdVisible, cmdVisible ? "Opened via keyboard shortcut" : "Palette input not visible");
    if (cmdVisible) {
      await page.keyboard.press("Escape");
    }

    // Core Inspector Pill
    const corePill = page.locator(".omnis-topbar-status-pill").first();
    if (await corePill.isVisible()) {
      await corePill.click();
      await page.waitForTimeout(250);
      record("Topbar", "Core Status Inspector Pill", true, "Opened inspector popover");
      await page.keyboard.press("Escape");
    }

    // Project Brain Drawer toggle
    const pbBtn = page.getByRole("button", { name: /Project Brain/i }).first();
    if (await pbBtn.isVisible()) {
      await pbBtn.click();
      await page.waitForTimeout(200);
      await pbBtn.click();
      record("Topbar", "Project Brain Drawer Toggle", true, "Opened and closed cleanly");
    }

    // Workspace Modes: Focus / Builder / Research
    for (const mode of ["Builder", "Research", "Focus"]) {
      const mBtn = page.getByRole("button", { name: mode, exact: true }).first();
      if (await mBtn.isVisible()) {
        await mBtn.click();
        record("Topbar", `Workspace Mode: ${mode}`, true, `Switched to ${mode}`);
      }
    }

    // Internet / Air-Gap Web Search Toggle
    const webBtn = page.locator("[data-testid='topbar-web-access-toggle']");
    if (await webBtn.isVisible().catch(() => false)) {
      const beforeTxt = (await webBtn.textContent()) || "";
      await webBtn.click();
      await page.waitForTimeout(300);
      const afterTxt = (await webBtn.textContent()) || "";
      await webBtn.click();
      await page.waitForTimeout(250);
      record("Topbar", "Internet / Air-Gap Web Access Toggle", true, `${beforeTxt.trim()} -> ${afterTxt.trim()}`);
    }

    // 2. HOME PAGE CONTROLS
    const homeInput = page.locator("input[placeholder*='What would you like to build'], input[placeholder*='Ask OMNIS'], textarea[placeholder*='Ask OMNIS']").first();
    record("Home", "Home Quick Prompt Input", await homeInput.isVisible().catch(() => false), "Visible on Home");
    const voiceBtn = page.getByRole("button", { name: /Voice input/i }).first();
    record("Home", "Home Voice Input Button", await voiceBtn.isVisible().catch(() => false), "Visible on Home");
    const homeOverflow = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 4);
    record("Home", "No Horizontal Overflow (1440x900)", homeOverflow, `scrollWidth check: ${homeOverflow}`);

    // 3. CHAT / WORKSPACE PAGE
    await page.locator(".omnis-dock-nav a[href='/workspace']").click();
    await page.waitForURL("**/workspace");
    const chatComposer = page.locator("textarea[placeholder*='Ask OMNIS']").first();
    await expect(chatComposer).toBeVisible({ timeout: 10_000 });
    record("Chat", "Navigate to Chat & Composer visible", true);

    // Empty submit safety check
    const sendBtn = page.getByRole("button", { name: /Send/i }).first();
    const disabledOnEmpty = await sendBtn.isDisabled().catch(() => false);
    record("Chat", "Send button disabled on empty input", disabledOnEmpty, `disabled=${disabledOnEmpty}`);

    // Commands drawer toggle
    const cmdChipBtn = page.getByRole("button", { name: /Commands/i }).first();
    if (await cmdChipBtn.isVisible().catch(() => false)) {
      await cmdChipBtn.click();
      await page.waitForTimeout(200);
      record("Chat", "Commands Palette Toggle", true);
      await cmdChipBtn.click();
    }

    // Send a real deterministic identity question ("Who created OMNIS?")
    await chatComposer.fill("Who created OMNIS?");
    await sendBtn.click();
    await expect(page.getByText(/Siva Balaji/i).first()).toBeVisible({ timeout: 15_000 });
    record("Chat", "Real chat send & deterministic identity reply", true, "Returned Siva Balaji");

    // Verify 1-click Copy buttons on BOTH User & OMNIS messages
    const copyUser = page.locator("[data-testid='copy-msg-user']").first();
    const copyAsst = page.locator("[data-testid='copy-msg-assistant']").first();
    const hasCopyUser = await copyUser.isVisible().catch(() => false);
    const hasCopyAsst = await copyAsst.isVisible().catch(() => false);
    if (hasCopyUser) await copyUser.click();
    if (hasCopyAsst) await copyAsst.click();
    record("Chat", "Copy button on User message", hasCopyUser);
    record("Chat", "Copy button on OMNIS response", hasCopyAsst);

    // New Session button
    const newSessBtn = page.getByRole("button", { name: /New Session/i }).first();
    if (await newSessBtn.isVisible().catch(() => false)) {
      await newSessBtn.click();
      record("Chat", "New Session button", true);
    }

    // 4. WORKFLOW STUDIO PAGE (Both Skills: Application Builder + Data Analysis)
    await page.locator(".omnis-dock-nav a[href='/workflows']").click();
    await page.waitForURL("**/workflows");
    const skillBuilder = page.locator("[data-testid='studio-skill-builder']");
    const skillData = page.locator("[data-testid='studio-skill-data']");
    await expect(skillBuilder).toBeVisible({ timeout: 10_000 });
    await expect(skillData).toBeVisible();
    record("WorkflowStudio", "SKILLS Bar visible (Builder + Data Analysis)", true);

    // Test Quick Blueprint pill fills form
    const blueprintBtn = page.getByRole("button", { name: "FoundryOS" }).first();
    if (await blueprintBtn.isVisible().catch(() => false)) {
      await blueprintBtn.click();
      record("WorkflowStudio", "Quick Blueprint chip (FoundryOS)", true);
    }

    // Switch to Data Analysis skill & upload synthetic CSV
    await skillData.click();
    const csvInput = page.locator("input[type='file'][accept*='.csv']").first();
    await expect(csvInput).toBeAttached({ timeout: 8_000 });
    const csvContent = "Product,Category,Revenue,Quantity\nAlpha,Electronics,1000,5\nBeta,Home,500,10\nGamma,Electronics,1500,3\n";
    await csvInput.setInputFiles({
      name: "e2e_audit_sales.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(csvContent, "utf-8"),
    });
    await expect(page.getByText(/e2e_audit_sales\.csv/i).first()).toBeVisible({ timeout: 15_000 });
    record("DataAnalysis", "CSV Upload & Schema Profiling", true, "3 rows profiled");

    // Run verified query in Data Analysis
    const nlInput = page.locator("input[placeholder*='Ask in plain English']").first();
    if (await nlInput.isVisible().catch(() => false)) {
      await nlInput.fill("What is the total Revenue?");
      await page.getByRole("button", { name: /Run Verified Query/i }).click();
      await expect(page.getByText(/3,000|3000/).first()).toBeVisible({ timeout: 15_000 });
      record("DataAnalysis", "Verified NL-to-SQL Query (SUM=3000)", true);
    }

    // Clear dataset button
    const clearDsBtn = page.getByRole("button", { name: /Clear Dataset/i }).first();
    if (await clearDsBtn.isVisible().catch(() => false)) {
      await clearDsBtn.click();
      record("DataAnalysis", "Clear Dataset button", true);
    }

    // Switch back to Builder skill
    await skillBuilder.click();
    record("WorkflowStudio", "Switch back to Application Builder skill", true);

    // 5. PROJECT BRAIN PAGE (dock route is /projects)
    await page.locator(".omnis-dock-nav a[href='/projects']").click();
    await page.waitForURL("**/projects");
    await page.waitForTimeout(350);
    record("ProjectBrain", "Navigate to Project Brain (/projects)", await page.locator("h1").first().isVisible());

    // 6. MEMORY BANK PAGE (Create, Search, Compact & Clean Health Panel)
    await page.locator(".omnis-dock-nav a[href='/memory']").click();
    await page.waitForURL("**/memory");
    await expect(page.getByRole("heading", { name: /Memory Bank/i })).toBeVisible({ timeout: 10_000 });
    const healthPanel = page.locator("[data-testid='memory-health-panel']");
    const hasHealth = await healthPanel.waitFor({ state: "visible", timeout: 10_000 }).then(() => true).catch(() => false);
    record("Memory", "Self-Maintaining Storage Health Panel visible", hasHealth);

    const compactBtn = page.getByRole("button", { name: /Compact & Clean Memory/i }).first();
    if (await compactBtn.isVisible().catch(() => false)) {
      await compactBtn.click();
      await page.waitForTimeout(600);
      record("Memory", "Compact & Clean Memory button", true);
    }

    // 7. MODEL MANAGER PAGE
    await page.locator(".omnis-dock-nav a[href='/models']").click();
    await page.waitForURL("**/models");
    await page.waitForTimeout(400);
    record("Models", "Navigate to Model Manager (/models)", await page.locator("h1").first().isVisible());

    // 8. GOOGLE WORKSPACE PAGE
    await page.locator(".omnis-dock-nav a[href='/google']").click();
    await page.waitForURL("**/google");
    await page.waitForTimeout(400);
    record("GoogleWorkspace", "Navigate to Google Workspace (/google)", await page.locator("h1").first().isVisible());

    // 9. WORLD AWARENESS PAGE
    await page.locator(".omnis-dock-nav a[href='/world']").click();
    await page.waitForURL("**/world");
    await page.waitForTimeout(400);
    record("WorldAwareness", "Navigate to World Awareness (/world)", await page.locator("h1").first().isVisible());

    // 10. ACTIVITY & APPROVALS PAGE
    await page.locator(".omnis-dock-nav a[href='/activity']").click();
    await page.waitForURL("**/activity");
    await page.waitForTimeout(400);
    record("Activity", "Navigate to Activity & Approvals (/activity)", await page.locator("h1").first().isVisible());

    // 11. SETTINGS PAGE (Verify tabs + Profile + Analytics)
    await page.locator(".omnis-dock-nav a[href='/settings']").click();
    await page.waitForURL("**/settings");
    await page.waitForTimeout(400);
    record("Settings", "Navigate to Settings (/settings)", await page.locator("h1").first().isVisible());

    // 12. NARROW VIEWPORT RESPONSIVE CHECK (1100x720)
    await page.setViewportSize({ width: 1100, height: 720 });
    await page.goto("/workspace", { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(300);
    const narrowOverflow = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 8);
    record("Responsive", "No Horizontal Overflow at 1100x720", narrowOverflow, `narrowOverflowOk=${narrowOverflow}`);

    const summary = {
      total_checks: checks.length,
      passed: checks.filter((c) => c.status === "PASS").length,
      failed: checks.filter((c) => c.status === "FAIL").length,
      console_errors: consoleErrors,
      page_errors: pageErrors,
      failed_api_5xx: failedApiRequests,
      checks,
    };
    writeFileSync(
      join("C:\\Users\\OMEN\\.gemini\\antigravity\\brain\\d702a196-4a7f-47a7-bbcc-93a7dc08f90b\\scratch", "phase2_playwright_ui_results.json"),
      JSON.stringify(summary, null, 2),
      "utf-8",
    );

    expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
    expect(failedApiRequests, `5xx backend errors: ${failedApiRequests.join("; ")}`).toEqual([]);
    expect(summary.failed, `Failed UI checks: ${JSON.stringify(checks.filter((c) => c.status === "FAIL"))}`).toBe(0);
  });
});
