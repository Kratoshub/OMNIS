import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const SHOTS = join(__dirname, "..", "visual-review");
mkdirSync(SHOTS, { recursive: true });

const routes = [
  "/", "/chat", "/missions", "/projects", "/memory", "/approvals", "/tasks", "/monitor",
  "/consciousness", "/intelligence", "/architecture", "/world", "/growth", "/repairs", "/tools", "/setup",
];
const viewports = [
  { name: "desktop", width: 1440, height: 900 },
  { name: "phone", width: 390, height: 844 },
];

for (const viewport of viewports) {
  test.describe(`visual review (${viewport.name})`, () => {
    test.use({ viewport: { width: viewport.width, height: viewport.height } });

    for (const route of routes) {
      test(`${route} renders cleanly`, async ({ page }) => {
        const problems: string[] = [];
        page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
        page.on("console", (message) => {
          // Backend-offline fetch noise is expected in some states; real script errors are not.
          if (message.type() === "error" && !/Failed to load resource|net::ERR|EventSource/i.test(message.text())) {
            problems.push(`console: ${message.text()}`);
          }
        });
        await page.goto(route);
        await page.waitForLoadState("networkidle");
        await expect(page.locator("main#main-content")).toBeVisible();
        await expect(page.getByText("OMNIS interface error")).toHaveCount(0);

        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow, `horizontal overflow on ${route}`).toBeLessThanOrEqual(1);
        expect(problems).toEqual([]);

        const slug = route === "/" ? "home" : route.slice(1);
        await page.screenshot({ path: join(SHOTS, `${viewport.name}-${slug}.png`), fullPage: true });
      });
    }
  });
}

test("command bar opens with Ctrl+K, finds a page and hands text to chat without sending", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  await page.keyboard.press("Control+k");
  const box = page.getByRole("combobox", { name: "Command" });
  await expect(box).toBeVisible();
  await expect(box).toBeFocused();
  await box.fill("approv");
  await expect(page.getByRole("option", { name: /Approvals/ })).toBeVisible();
  await page.screenshot({ path: join(SHOTS, "command-bar.png") });
  await box.fill("summarise my week");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/chat\?ask=summarise%20my%20week/);
  await expect(page.getByRole("textbox").last()).toHaveValue("summarise my week");
});

test("sidebar highlights exactly one item per route", async ({ page }) => {
  for (const route of ["/", "/projects", "/chat", "/memory"]) {
    await page.goto(route);
    await expect(page.locator("nav a.active")).toHaveCount(1);
  }
});

test("setup page explains hardware and tiers", async ({ page }) => {
  await page.goto("/setup");
  await expect(page.getByRole("heading", { name: "Fit OMNIS to this computer" })).toBeVisible();
  await expect(page.getByLabel("Standard tier")).toBeVisible();
  await expect(page.getByLabel("Lite tier")).toBeVisible();
  await expect(page.getByLabel("Plus tier")).toBeVisible();
});
