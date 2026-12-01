import { expect, test } from "@playwright/test";

test("OMNIS Offline Vendor UI Pack: /tools status + live Ollama app synthesis with GSAP, Lucide SVGs, Chart.js, 7-theme live switching & 0 errors", async ({
  page,
  context,
}) => {
  test.setTimeout(240_000);
  const userId = `ui-pack-e2e-${Date.now()}`;
  const pageErrors: string[] = [];
  const consoleErrors: string[] = [];

  await context.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  page.on("pageerror", (err) => pageErrors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });

  // 1. Verify /tools surfaces OMNIS Offline Vendor UI Pack v1.0.0 + all 7 themes
  await page.goto("/tools");
  const uiPackPanel = page.getByRole("region", { name: "OMNIS Offline Vendor UI Pack" });
  await expect(uiPackPanel).toBeVisible({ timeout: 20_000 });
  await expect(uiPackPanel).toContainText("100% Offline");
  await expect(uiPackPanel).toContainText("Zero CDN");
  await expect(uiPackPanel).toContainText("GSAP 3.12.5");
  await expect(uiPackPanel).toContainText("Lucide 0.468.0");
  await expect(uiPackPanel).toContainText("Chart.js 4.4.7");
  for (const theme of ["modern-dark", "modern-light", "cyber", "enterprise", "startup", "minimal", "executive"]) {
    await expect(uiPackPanel).toContainText(`Theme: ${theme}`);
  }

  // 2. Synthesize a real expense tracker dashboard in /chat
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: /Converse/i }).click();
  await expect(page).toHaveURL(/\/chat$/);

  await page.getByLabel("Message OMNIS").fill("Build a personal expense tracker dashboard.");
  await page.getByRole("button", { name: /^Send/ }).click();

  const wfCard = page.getByRole("region", { name: "Workflow Progress Center" }).first();
  await expect(wfCard).toBeVisible({ timeout: 200_000 });
  await expect(wfCard).toContainText("COMPLETED", { timeout: 200_000 });
  await expect(wfCard).toContainText("UI Pack:");

  const liveHref = await wfCard.getByRole("link", { name: /Open Live App/i }).getAttribute("href");
  expect(liveHref).toBeTruthy();

  // 3. Open the synthesized app in a live browser tab and test the entire /omnis_ui runtime!
  const appPage = await context.newPage();
  const appErrors: string[] = [];
  const externalUrls: string[] = [];
  appPage.on("pageerror", (err) => appErrors.push(err.message));
  appPage.on("console", (msg) => {
    if (msg.type() === "error") appErrors.push(msg.text());
  });
  appPage.on("request", (req) => {
    const u = req.url();
    if (!u.startsWith("http://127.0.0.1:") && !u.startsWith("data:") && !u.startsWith("blob:")) {
      externalUrls.push(u);
    }
  });

  const resp = await appPage.goto(liveHref!);
  expect(resp?.status()).toBe(200);
  await appPage.waitForTimeout(450);

  // Verify GSAP, Lucide, Chart.js, OmnisTheme, OmnisMotion, and OmnisUI are all loaded offline!
  const runtimeState = await appPage.evaluate(() => {
    const w = window as unknown as Record<string, unknown>;
    return {
      hasOmnisUI: Boolean(w.OmnisUI),
      hasGsap: Boolean(w.gsap),
      hasLucide: Boolean(w.lucide),
      hasChart: Boolean(w.Chart),
      hasThemeEngine: Boolean(w.OmnisTheme),
      hasMotionEngine: Boolean(w.OmnisMotion),
      initialTheme: document.documentElement.getAttribute("data-omnis-theme"),
      lucideSvgCount: document.querySelectorAll("svg.lucide").length,
    };
  });
  expect(runtimeState.hasOmnisUI).toBe(true);
  expect(runtimeState.hasGsap).toBe(true);
  expect(runtimeState.hasLucide).toBe(true);
  expect(runtimeState.hasChart).toBe(true);
  expect(runtimeState.hasThemeEngine).toBe(true);
  expect(runtimeState.hasMotionEngine).toBe(true);
  expect(runtimeState.initialTheme).toBeTruthy();

  // Verify auto-mounted theme switcher switches all 7 themes live and updates CSS variables!
  const themeSelect = appPage.locator("#omnis-theme-select");
  await expect(themeSelect).toBeVisible();

  const darkBg = await appPage.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await themeSelect.selectOption("modern-light");
  await expect(appPage.locator("html")).toHaveAttribute("data-omnis-theme", "modern-light");
  await expect
    .poll(() => appPage.evaluate(() => getComputedStyle(document.body).backgroundColor), { timeout: 3_000 })
    .not.toBe(darkBg);

  for (const theme of ["cyber", "enterprise", "startup", "minimal", "executive", "modern-dark"]) {
    await themeSelect.selectOption(theme);
    await expect(appPage.locator("html")).toHaveAttribute("data-omnis-theme", theme);
  }

  // Test OmnisUI.toast() + Lucide dynamic MutationObserver icon hydration + Ctrl+K Command Palette!
  await appPage.evaluate(() => {
    const w = window as unknown as { OmnisUI: { toast: (m: string, v: string) => void } };
    w.OmnisUI.toast("Expense saved offline!", "success");
  });
  await expect(appPage.locator(".ui-toast")).toContainText("Expense saved offline!");
  const toastSvgCount = await appPage.locator(".ui-toast svg.lucide").count();
  expect(toastSvgCount).toBeGreaterThan(0);

  await appPage.keyboard.press("Control+k");
  await expect(appPage.locator("#omnis-cmdk-backdrop")).toBeVisible();
  await appPage.keyboard.press("Escape");
  await expect(appPage.locator("#omnis-cmdk-backdrop")).toHaveCount(0);

  expect(externalUrls).toEqual([]);
  expect(appErrors).toEqual([]);
  await appPage.close();

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
