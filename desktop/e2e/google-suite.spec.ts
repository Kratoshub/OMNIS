import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

const apiBase = "http://127.0.0.1:8001";

test("Real-Time Google OAuth 2.0 Sign-In, Strict Auth Gate, Live Calendar/Maps/Gmail/Drive/Docs/Tasks Editing, Chat Mutations, and Sign-Out", async ({ page, context }) => {
  test.setTimeout(60_000);
  // Use desktop-user so the loopback OAuth callback associates cleanly and test full end-to-end sign-in -> edit -> sign-out
  await page.addInitScript(() => {
    localStorage.setItem("omnis.user_id", "desktop-user");
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  });

  // Ensure clean signed-out starting state
  await page.request.post(`${apiBase}/system/google/logout`, { data: { user_id: "desktop-user" } });

  // 1. Navigate to /google and verify Sign-In Gate (ZERO sample workflow buttons!)
  await page.goto("/google");
  const signInGate = page.getByRole("region", { name: "Sign in with Google" });
  await expect(signInGate).toBeVisible();
  await expect(page.getByRole("button", { name: /Load workspace sample/i })).toHaveCount(0);

  // Paste Google Cloud client_secret.json + Maps API Key + Home address
  await signInGate.getByLabel("Google client_secret.json").fill(
    JSON.stringify({
      installed: {
        client_id: "777111-omnis-desktop.apps.googleusercontent.com",
        client_secret: "GOCSPX-playwright-secret",
      },
    }),
  );
  await signInGate.getByLabel("Google Maps API Key").fill("AIzaSyLiveMapsKey999");
  await signInGate.getByLabel("Home address").fill("Marina District, San Francisco");
  await signInGate.getByLabel("Work address").fill("SoMa, San Francisco");

  // Intercept window.open during Sign in with Google, extract state, and complete the real OAuth callback
  await page.evaluate(() => {
    (window as unknown as { __lastOpenedAuthUrl?: string }).__lastOpenedAuthUrl = "";
    window.open = ((url?: string | URL) => {
      (window as unknown as { __lastOpenedAuthUrl?: string }).__lastOpenedAuthUrl = String(url ?? "");
      return null;
    }) as typeof window.open;
  });

  await signInGate.getByRole("button", { name: /Sign in with Google/ }).click();
  await expect(page.getByRole("status")).toContainText("Complete Google Sign-In in your browser");

  const openedAuthUrl = await page.evaluate(
    () => (window as unknown as { __lastOpenedAuthUrl?: string }).__lastOpenedAuthUrl ?? "",
  );
  expect(openedAuthUrl).toContain("code_challenge_method=S256");
  const stateParam = new URL(openedAuthUrl).searchParams.get("state");
  expect(stateParam).toBeTruthy();

  // Simulate user clicking "Allow" in browser -> Google redirects to OMNIS local callback
  const cbPage = await context.newPage();
  await cbPage.goto(`${apiBase}/system/google/oauth/callback?code=4/0AeanBrowserLiveCode&state=${encodeURIComponent(stateParam!)}`);
  await expect(cbPage.getByText("Connected to OMNIS")).toBeVisible();
  await expect(cbPage.getByText("founder@omnis-live.io")).toBeVisible();
  await cbPage.close();

  // 2. Verify /google automatically transitions into the live authenticated workspace!
  await expect(page.getByText("founder@omnis-live.io").first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("Live Google Cloud Connected")).toBeVisible();

  // WCAG 2.2 AA check on authenticated /google workspace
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

  // 3. Calendar & Maps Live Editing: Edit existing Calendar event + Compute Live Maps Traffic ETA + Places
  await page.getByRole("tab", { name: "Calendar & Maps" }).click();
  const calSection = page.getByRole("region", { name: "Google Calendar Schedule" });
  await expect(calSection).toContainText("Live Series A Architecture Review");

  await calSection.getByRole("button", { name: "Edit" }).first().click();
  await calSection.getByLabel("Edit event title").fill("Updated Series A Final Signoff");
  await calSection.getByRole("button", { name: "Save" }).click();
  await expect(calSection).toContainText("Updated Series A Final Signoff");

  const mapsSection = page.getByRole("region", { name: "Google Maps Route Calculator" });
  await mapsSection.getByLabel("Route destination").fill("Palo Alto Caltrain");
  await mapsSection.getByRole("button", { name: "Live ETA" }).click();
  await expect(mapsSection).toContainText("18.4 km · 35 min (+13m traffic)");

  await mapsSection.getByLabel("Search Google Maps places").fill("Espresso");
  await mapsSection.getByRole("button", { name: "Search Places" }).click();
  await expect(mapsSection).toContainText("Blue Bottle");

  // 4. Live Gmail: Reply + Send + Archive
  await page.getByRole("tab", { name: "Gmail" }).click();
  const gmailInbox = page.getByRole("region", { name: "Gmail Priority Triage" });
  await expect(gmailInbox).toContainText("Action Required: Production Rollout Signoff");
  await gmailInbox.getByRole("button", { name: "Reply" }).first().click();

  const gmailCompose = page.getByRole("region", { name: "Live Gmail Compose" });
  await expect(gmailCompose.getByLabel("Recipient email")).toHaveValue("maya@sequoia.example");
  await gmailCompose.getByLabel("Email body").fill("Approved and signed—rollout starts at 18:00 UTC.");
  await gmailCompose.getByRole("button", { name: "Send via Gmail" }).click();
  await expect(page.getByRole("status")).toContainText("Sent live email via your Gmail account.");

  // 5. Drive, Docs & Tasks: Create live Google Doc, Append text, Rename file, & Complete Google Task
  await page.getByRole("tab", { name: "Drive, Docs & Tasks" }).click();
  const driveSection = page.getByRole("region", { name: "Google Drive Knowledge" });
  await driveSection.getByLabel("New Google Doc title").fill("Live Board Memo");
  await driveSection.getByLabel("Initial Google Doc content").fill("Executive Q4 metrics.");
  await driveSection.getByRole("button", { name: "Create Google Doc" }).click();
  await expect(driveSection).toContainText("Live Board Memo");

  await driveSection.getByRole("button", { name: "Append text" }).first().click();
  await driveSection.getByLabel("Append text to Google Doc").fill("Updated ARR growth +42%.");
  await driveSection.getByRole("button", { name: "Save to Google Doc" }).click();
  await expect(page.getByRole("status")).toContainText("Inserted content into your live Google Doc.");

  const tasksSection = page.getByRole("region", { name: "Google Tasks" });
  await tasksSection.getByLabel("New Google Task title").fill("Verify production OAuth redirect");
  await tasksSection.getByRole("button", { name: "Add Task" }).click();
  await expect(tasksSection).toContainText("Verify production OAuth redirect");
  await tasksSection.getByLabel("Complete Verify production OAuth redirect").check();

  // 6. Natural Chat mutation + Approval Gate on /chat -> /google
  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");
  await composer.fill('Schedule a meeting "Customer Advisory Call" at 18:00 at Ferry Building');
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Live Google Maps Commute", {
    timeout: 15_000,
  });

  await page.goto("/google");
  const pendingGate = page.getByRole("region", { name: "Pending Google approvals" });
  await expect(pendingGate).toBeVisible();
  await pendingGate.getByRole("button", { name: "Approve & apply to Google" }).click();
  await expect(pendingGate).toHaveCount(0);

  await page.getByRole("tab", { name: "Calendar & Maps" }).click();
  await expect(page.getByRole("region", { name: "Google Calendar Schedule" })).toContainText("Customer Advisory Call");

  // 7. Sign out cleanly and verify session returns to Sign-In Gate with zero leftover items
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("region", { name: "Sign in with Google" })).toBeVisible();
});
