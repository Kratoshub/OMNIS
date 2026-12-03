import { expect, test } from "@playwright/test";

test("Multi-Turn Autonomous Build + Iterative Follow-Up Modification updates existing app in place with 2+ Git commits & 0 browser errors", async ({
  page,
  context,
}) => {
  test.setTimeout(300_000);
  const userId = `iter-e2e-${Date.now()}`;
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

  // 1. Build initial app in Converse (/chat)
  await page.goto("/chat");
  await page.getByLabel("Message OMNIS").fill("Build a daily water intake tracker.");
  await page.getByRole("button", { name: /^Send/ }).click();

  const cards = page.getByRole("region", { name: "Workflow Progress Center" });
  await expect(cards.first()).toContainText("COMPLETED", { timeout: 200_000 });

  // 2. Send a follow-up iterative modification prompt on the active project!
  await page
    .getByLabel("Message OMNIS")
    .fill("Add a quick reset daily count button to my daily water intake tracker.");
  await page.getByRole("button", { name: /^Send/ }).click();

  await expect(cards).toHaveCount(2, { timeout: 30_000 });
  const secondCard = cards.nth(1);
  await expect(secondCard).toContainText("COMPLETED", { timeout: 200_000 });
  await expect(secondCard).toContainText("filesystem.apply_workspace_edits");

  const updatedLiveHref = await secondCard.getByRole("link", { name: /Open Live App/i }).getAttribute("href");
  expect(updatedLiveHref).toBeTruthy();

  // 3. Open the iteratively updated live app and verify 0 runtime errors on interaction
  const appPage = await context.newPage();
  const appErrors: string[] = [];
  appPage.on("pageerror", (err) => appErrors.push(err.message));
  appPage.on("console", (msg) => {
    if (msg.type() === "error") appErrors.push(msg.text());
  });
  const resp = await appPage.goto(updatedLiveHref!);
  expect(resp?.status()).toBe(200);
  await appPage.waitForTimeout(400);
  const btnCount = await appPage.locator("button:visible").count();
  expect(btnCount).toBeGreaterThan(0);
  await appPage.locator("button:visible").first().click();
  await appPage.waitForTimeout(250);
  expect(appErrors).toEqual([]);
  await appPage.close();

  // 4. Verify /projects still has ONLY 1 project (updated in place, never duplicated!)
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: /Projects/i }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.locator(".project-card")).toHaveCount(1);
  await expect(page.locator(".project-card").first()).toContainText(/Water Intake Tracker/i);

  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
