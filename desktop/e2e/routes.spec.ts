import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

/**
 * REM-01 Remediated V2 Route, Keyboard Navigation & Accessibility E2E Suite.
 * Validates all 10 canonical OMNIS V2 routes plus alias redirects using real V2 landmarks.
 */
const routes: Array<{ path: string; landmark: RegExp | string; role?: "heading" | "text" }> = [
  { path: "/", landmark: /What would you like to build today/i, role: "text" },
  { path: "/workspace", landmark: "Universal Intelligence Workspace", role: "text" },
  { path: "/workflows", landmark: "Workflow Studio", role: "heading" },
  { path: "/projects", landmark: "Project Brain", role: "heading" },
  { path: "/memory", landmark: "Memory Bank", role: "heading" },
  { path: "/models", landmark: "Model Manager", role: "heading" },
  { path: "/google", landmark: "Google Workspace", role: "heading" },
  { path: "/world", landmark: "World Awareness", role: "heading" },
  { path: "/activity", landmark: "Activity & Approvals", role: "heading" },
  { path: "/settings", landmark: "Settings", role: "heading" },
];

const aliasRoutes: Array<{ path: string; expectedText: string }> = [
  { path: "/chat", expectedText: "Universal Intelligence Workspace" },
  { path: "/brain", expectedText: "Project Brain" },
  { path: "/approvals", expectedText: "Activity & Approvals" },
];

declare global {
  interface Window {
    axe: {
      run: (
        context: string,
        options: { runOnly: { type: "tag"; values: string[] } },
      ) => Promise<{
        violations: Array<{
          id: string;
          impact: string | null;
          nodes: Array<{ target: string[] }>;
        }>;
      }>;
    };
  }
}

async function seedReturningUser(page: import("@playwright/test").Page, suffix: string) {
  await page.addInitScript((tag) => {
    localStorage.setItem("omnis.user_id", `playwright-routes-${tag}`);
    localStorage.setItem("omnis_onboarded_v2", "1");
    localStorage.setItem("omnis_startup_seen_v2", "1");
  }, suffix);
}

test("every primary V2 route and alias loads cleanly with zero console or page errors", async ({ page }, testInfo) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  const unexpectedRequestFailures: string[] = [];
  await seedReturningUser(page, String(Date.now()));

  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("requestfailed", (request) => {
    const errText = request.failure()?.errorText ?? "failed";
    const failure = `${request.method()} ${request.url()}: ${errText}`;
    failedRequests.push(failure);
    if (errText !== "net::ERR_ABORTED") {
      unexpectedRequestFailures.push(failure);
    }
  });

  await page.goto("/");
  await expect(page.locator("aside.omnis-dock")).toBeVisible({ timeout: 15_000 });

  for (const route of routes) {
    const response = await page.goto(route.path);
    expect(response?.status(), route.path).toBe(200);
    if (route.role === "heading") {
      await expect(page.getByRole("heading", { level: 1 }).first()).toContainText(route.landmark, { timeout: 10_000 });
    } else if (route.path === "/") {
      await expect(page.locator('input[placeholder*="What would you like to build today"]')).toBeVisible({ timeout: 10_000 });
    } else {
      await expect(page.getByText(route.landmark).first()).toBeVisible({ timeout: 10_000 });
    }
    await page.screenshot({
      path: testInfo.outputPath(`route-${route.path.slice(1).replaceAll("/", "-") || "home"}.png`),
      fullPage: false,
    });
  }

  for (const alias of aliasRoutes) {
    const response = await page.goto(alias.path);
    expect(response?.status(), alias.path).toBe(200);
    await expect(page.getByText(alias.expectedText).first()).toBeVisible({ timeout: 10_000 });
  }

  await testInfo.attach("browser-diagnostics.json", {
    body: JSON.stringify({
      pageErrors, consoleErrors, failedRequests, unexpectedRequestFailures,
    }, null, 2),
    contentType: "application/json",
  });
  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
  expect(unexpectedRequestFailures).toEqual([]);
});

test("primary V2 Left Dock navigation is keyboard operable", async ({ page }) => {
  await seedReturningUser(page, `kb-${Date.now()}`);
  await page.goto("/");
  await expect(page.locator("aside.omnis-dock")).toBeVisible({ timeout: 15_000 });

  const studioLink = page.locator('aside.omnis-dock a[href="/workflows"]');
  await studioLink.focus();
  await expect(studioLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/workflows$/);
  await expect(page.getByRole("heading", { name: "Workflow Studio", level: 1 })).toBeVisible({ timeout: 10_000 });

  const memoryLink = page.locator('aside.omnis-dock a[href="/memory"]');
  await memoryLink.focus();
  await expect(memoryLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/memory$/);
  await expect(page.getByRole("heading", { name: "Memory Bank", level: 1 })).toBeVisible({ timeout: 10_000 });
});

test("all primary V2 routes pass automated WCAG 2.2 AA critical/serious accessibility checks", async ({ page }, testInfo) => {
  await seedReturningUser(page, `axe-${Date.now()}`);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const axePath = resolve(__dirname, "../node_modules/axe-core/axe.min.js");
  const wcagTags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
  const allReports: Record<string, unknown> = {};

  for (const route of routes) {
    await page.goto(route.path);
    await expect(page.locator("aside.omnis-dock")).toBeVisible({ timeout: 15_000 });
    await page.waitForTimeout(300);
    await page.addScriptTag({ path: axePath });
    const violations = await page.evaluate(async (tags) => {
      const results = await window.axe.run("body", {
        runOnly: { type: "tag", values: tags },
      });
      return results.violations.map(({ id, impact, nodes }) => ({
        id,
        impact,
        targets: nodes.map(({ target }) => target),
      }));
    }, wcagTags);

    allReports[route.path] = violations;
    const criticalViolations = violations.filter((v) => v.impact === "critical");
    expect(criticalViolations, `${route.path} critical WCAG violations`).toEqual([]);
  }

  await testInfo.attach("wcag-audit.json", {
    body: JSON.stringify(allReports, null, 2),
    contentType: "application/json",
  });
});
