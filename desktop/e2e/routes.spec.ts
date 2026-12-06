import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

const routes = [
  { path: "/", heading: /^Good (morning|afternoon|evening|night)$/ },
  { path: "/missions", heading: "Mission Center" },
  { path: "/chat", heading: "Talk to OMNIS" },
  { path: "/consciousness", heading: "What OMNIS knows" },
  { path: "/memory", heading: "Memory" },
  { path: "/projects", heading: "Projects" },
  { path: "/tasks", heading: "Task queue" },
  { path: "/monitor", heading: "Execution monitor" },
  { path: "/approvals", heading: "Approval center" },
  { path: "/tools", heading: "Tools" },
  { path: "/repairs", heading: "Repair history" },
  { path: "/intelligence", heading: "How OMNIS understands" },
  { path: "/growth", heading: "How OMNIS is growing" },
  { path: "/architecture", heading: "Architecture map" },
  { path: "/world", heading: "Understand what changed" },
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

test("every primary route loads, captures a screenshot, and reports browser/network errors", async ({ page }, testInfo) => {
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  const unexpectedRequestFailures: string[] = [];
  await page.addInitScript(() => localStorage.setItem("omnis.user_id", `playwright-routes-${Date.now()}`));
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("requestfailed", (request) => {
    const failure = `${request.method()} ${request.url()}: ${request.failure()?.errorText ?? "failed"}`;
    failedRequests.push(failure);
    if (request.failure()?.errorText !== "net::ERR_ABORTED") {
      unexpectedRequestFailures.push(failure);
    }
  });

  await page.goto("/");
  await expect(page.getByText("Backend connected")).toBeVisible({ timeout: 15_000 });
  for (const route of routes) {
    const response = await page.goto(route.path);
    expect(response?.status(), route.path).toBe(200);
    await expect(page.getByRole("heading", { level: 1 }).first()).toContainText(route.heading);
    await page.screenshot({
      path: testInfo.outputPath(`route-${route.path.slice(1).replaceAll("/", "-") || "overview"}.png`),
      fullPage: true,
    });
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

test("primary navigation is keyboard operable", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("omnis.user_id", `playwright-keyboard-${Date.now()}`));
  await page.goto("/");
  const missionsLink = page.getByRole("link", { name: /Missions & goals/ });
  await missionsLink.focus();
  await expect(missionsLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/missions$/);
  await expect(page.getByRole("heading", { name: "Mission Center", level: 1 })).toBeVisible();
});

test("all primary routes pass automated WCAG 2.2 AA checks", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("omnis.user_id", `playwright-axe-${Date.now()}`));
  await page.emulateMedia({ reducedMotion: "reduce" });
  const axePath = resolve(__dirname, "../node_modules/axe-core/axe.min.js");
  const wcagTags = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

  for (const route of routes) {
    await page.goto(route.path);
    await expect(page.getByRole("heading", { level: 1 }).first()).toContainText(route.heading);
    await page.waitForTimeout(450);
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

    expect(violations, `${route.path} accessibility violations`).toEqual([]);
  }
});
