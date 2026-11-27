import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

test("Full Google Ecosystem & Maps E2E: sidebar hub, Maps route/places, Gmail->Tasks & Drive->Memory pipelines, natural Chat commands, human approval gates, automated schedules, Briefing fusion, and WCAG AA", async ({ page }) => {
  const userId = `google-e2e-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // 1. Navigate to Google Suite via Five-Pillar Sidebar (S · Sarvajña -> Google suite)
  await page.goto("/");
  await page.getByRole("link", { name: /Google suite/ }).click();
  await expect(page).toHaveURL(/\/google$/);
  await expect(page.getByRole("heading", { name: "Google Suite & Maps Command Center", level: 1 })).toBeVisible();

  // 2. Load workspace sample and verify Calendar, Maps, Gmail, Drive, Tasks & Proactive Alerts
  await page.getByRole("button", { name: "Load workspace sample" }).click();
  await expect(page.getByText(/Google Maps: Leave in .* min for 'Product Architecture & Investor Sync'/)).toBeVisible();
  await expect(page.getByText(/Gmail priority follow-up: 'Action Required: Sign updated Series A data-room checklist'/)).toBeVisible();

  // 3. Cross-tool bridges: Extract Gmail -> OMNIS Tasks & Index Drive -> OMNIS Memory
  await page.getByRole("button", { name: "Extract Gmail → OMNIS Tasks" }).click();
  await expect(page.getByRole("status")).toContainText("Extracted 1 priority Gmail thread(s) into OMNIS Tasks.");
  await page.getByRole("button", { name: "Index Drive → OMNIS Memory" }).click();
  await expect(page.getByRole("status")).toContainText("Indexed 2 Google Drive document(s) into OMNIS Long-Term Memory.");

  // 4. Calendar & Maps tab: Live Route ETA + Places Search
  await page.getByRole("tab", { name: "Calendar & Maps" }).click();
  const mapsPanel = page.getByRole("region", { name: "Google Maps Route Calculator" });
  await mapsPanel.getByLabel("Route destination").fill("Stanford Research Park, Palo Alto");
  await mapsPanel.getByRole("button", { name: "Compute ETA" }).click();
  await expect(mapsPanel).toContainText("Home → Stanford Research Park, Palo Alto");

  await mapsPanel.getByLabel("Search Google Maps places").fill("Founder coworking");
  await mapsPanel.getByRole("button", { name: "Search Places" }).click();
  await expect(mapsPanel).toContainText("Founder Coworking Hub");

  // 5. Automations & API Keys tab: Run automated schedule & add custom schedule
  await page.getByRole("tab", { name: "Automations & API Keys" }).click();
  const autoPanel = page.getByRole("region", { name: "Automated Google Schedules" });
  await autoPanel.getByLabel("Automation name").fill("Morning 10m Traffic & Inbox Watch");
  await autoPanel.getByRole("button", { name: "Add schedule" }).click();
  await expect(autoPanel).toContainText("Morning 10m Traffic & Inbox Watch");
  await autoPanel.getByRole("button", { name: "Run now" }).first().click();
  await expect(page.getByRole("status")).toBeVisible();

  // WCAG 2.2 AA accessibility verification on /google
  const axePath = resolve(__dirname, "../node_modules/axe-core/axe.min.js");
  await page.addScriptTag({ path: axePath });
  const violations = await page.evaluate(async () => {
    const win = window as unknown as {
      axe: { run: (ctx: string, opts: unknown) => Promise<{ violations: Array<{ id: string }> }> };
    };
    const results = await win.axe.run("body", {
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
    });
    return results.violations.map((v) => v.id);
  });
  expect(violations).toEqual([]);

  // 6. Natural commands & info queries directly in OMNIS Chat (/chat)
  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");

  await composer.fill("Check traffic to Cupertino Campus");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Google Maps Route & Live Traffic", {
    timeout: 15_000,
  });

  await composer.fill('Schedule a meeting "Series A Partner Sync" at 16:30 at Sand Hill Road');
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Google Maps Commute Preview", {
    timeout: 15_000,
  });

  await composer.fill('Draft an email to maya@sequoia.example with subject "Signed Appendix" saying "Attached and verified"');
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("paused it behind your human approval gate", {
    timeout: 15_000,
  });

  await composer.fill("Automate Google sync every 10 minutes");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Command-Scheduled Google Sync (every 10m)", {
    timeout: 15_000,
  });

  await composer.fill("What is on my Google Calendar?");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Product Architecture & Investor Sync", {
    timeout: 15_000,
  });

  // 7. Return to /google and approve both queued actions behind the Human Safety Gate
  await page.goto("/google");
  const approvalBanner = page.getByRole("region", { name: "Pending Google approvals" });
  await expect(approvalBanner).toContainText("2 Google action(s) awaiting your approval");
  await approvalBanner.getByRole("button", { name: "Approve & execute" }).first().click();
  await expect(approvalBanner).toContainText("1 Google action(s) awaiting your approval");
  await approvalBanner.getByRole("button", { name: "Approve & execute" }).first().click();
  await expect(approvalBanner).toHaveCount(0);

  // Verify approved Calendar event & sent Gmail message appear in their respective tabs
  await page.getByRole("tab", { name: "Calendar & Maps" }).click();
  await expect(page.getByRole("region", { name: "Google Calendar Schedule" })).toContainText("Series A Partner Sync");
  await page.getByRole("tab", { name: "Gmail Triage" }).click();
  await expect(page.getByRole("region", { name: "Gmail Priority Triage" })).toContainText("Sent: Signed Appendix");

  // 8. Verify Mission Center (/) Morning Briefing & Attention Engine surface Google Maps & Gmail alerts
  await page.goto("/");
  await expect(page.getByLabel("Morning Briefing")).toContainText("Google Maps: Leave in");
  await expect(page.getByLabel("Attention Engine")).toContainText("Product Architecture & Investor Sync");
});
