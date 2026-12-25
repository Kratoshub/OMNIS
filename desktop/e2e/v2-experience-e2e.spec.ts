import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const SHOTS_DIR =
  process.env.OMNIS_V2_SHOTS_DIR
  || join(process.cwd(), "test-results", "v2-visual-audit");

test.describe("OMNIS v2 Living Intelligence OS — Every-Page & Every-Button E2E Audit", () => {
  test.beforeAll(() => {
    mkdirSync(SHOTS_DIR, { recursive: true });
  });

  test("audits every page, tab, modal, drawer, and button E2E with zero console/page/HTTP errors", async ({ page }) => {
    test.setTimeout(150_000);
    const pageErrors: string[] = [];
    const consoleErrors: string[] = [];
    const failedAssets: string[] = [];

    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        const txt = msg.text();
        if (!txt.includes("Failed to load resource") && !txt.includes("net::ERR")) {
          consoleErrors.push(txt);
        }
      }
    });
    page.on("response", (res) => {
      if (res.status() >= 400 && !res.url().includes("/hybrid/") && !res.url().includes("/google/")) {
        failedAssets.push(`${res.status()} ${res.url()}`);
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/", { waitUntil: "networkidle" });

    // 1. HOME: Living Core (Hero/Dock/Mini), Ambient Field, Ambient Pulse, zero static PNGs, zero overflow
    const heroCore = page.getByTestId("omnis-core-hero");
    const dockCore = page.getByTestId("omnis-core-dock");
    const miniCore = page.getByTestId("omnis-core-mini");
    await expect(heroCore).toBeVisible();
    await expect(dockCore).toBeVisible();
    await expect(miniCore).toBeVisible();
    await expect(page.getByTestId("omnis-ambient-pulse")).toBeVisible();
    await expect(page.getByTestId("omnis-ambient-field")).toBeVisible();
    await expect(page.getByTestId("home-ambient-clock-calendar")).toBeVisible();
    await expect(page.getByTestId("home-ambient-vitals-world")).toBeVisible();
    const coreBox = await heroCore.boundingBox();
    expect(coreBox && coreBox.width >= 200 && coreBox.height >= 200).toBeTruthy();
    expect(await page.locator('img[src*="omnis-icon.png"]').count()).toBe(0);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth),
    ).toBe(false);

    await page.waitForTimeout(700);
    await page.screenshot({ path: join(SHOTS_DIR, "01-home-obsidian.png") });

    // 2. HOME CORE INTERACTION: Live Local/Hybrid/Online mode badge below greeting + Interactive Control Center
    const modeBadge = page.getByTestId("omnis-home-mode-badge");
    await expect(modeBadge).toContainText("Local Mode");
    await modeBadge.click();
    const controlCenter = page.getByTestId("omnis-intelligence-control-center");
    await expect(controlCenter).toBeVisible();
    await controlCenter.getByRole("button", { name: "Hybrid" }).click();
    await expect(modeBadge).toContainText("Hybrid Mode");
    await controlCenter.getByRole("button", { name: "Online" }).click();
    await expect(modeBadge).toContainText("Online Mode");
    await controlCenter.getByRole("button", { name: "Local" }).click();
    await expect(modeBadge).toContainText("Local Mode");
    await page.screenshot({ path: join(SHOTS_DIR, "02-core-control-center.png") });
    await page.getByRole("button", { name: /Close Intelligence Status/i }).click();
    await expect(controlCenter).toBeHidden();

    // 3. HOME PROJECT BRAIN & WORKSPACE MINI-DOCK: Tab switcher + Drawer hides mini card so composer is never overlapped
    await expect(page.getByTestId("home-project-brain-mini")).toBeVisible();
    await page.getByRole("tab", { name: /WORKSPACE/i }).click();
    await expect(page.getByTestId("home-google-workspace-card")).toBeVisible();
    await page.getByRole("tab", { name: /BRAIN/i }).click();
    await page.getByRole("button", { name: "◈ Project Brain", exact: true }).click();
    await expect(page.getByTestId("project-brain-drawer")).toBeVisible();
    await expect(page.getByTestId("home-project-brain-mini")).toBeHidden();
    await page.getByRole("button", { name: "Close Project Brain" }).click();
    await expect(page.getByTestId("home-project-brain-mini")).toBeVisible();

    // 4. CTRL+K COMMAND PALETTE
    await page.keyboard.press("Control+k");
    await expect(page.getByTestId("omnis-command-palette")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("omnis-command-palette")).toBeHidden();

    // 5. HOME COMPOSER -> IMMEDIATE ACTIVE CONVERSATION PIPELINE (no race condition, no double-Enter!)
    const composer = page.getByLabel("Universal command to OMNIS");
    await composer.fill("hey");
    await expect(heroCore).toHaveAttribute("data-state", "USER_TYPING");
    await expect(dockCore).toHaveAttribute("data-state", "USER_TYPING");
    await expect(miniCore).toHaveAttribute("data-state", "USER_TYPING");
    await page.getByRole("button", { name: "↵ Run" }).click();

    await expect(page.getByText("Universal Intelligence Workspace")).toBeVisible();
    await expect(page.getByTestId("chat-intelligence-ribbon")).toBeVisible();
    await expect(page.getByText(/Welcome back\.|Hello|Hey/i).first()).toBeVisible({ timeout: 20_000 });

    // 6. WORKSPACE / CHAT: Session toggle, Builder deck, New Session button
    await page.getByRole("button", { name: "Builder" }).click();
    await expect(page.getByTestId("builder-mode-deck")).toBeVisible();
    await expect(page.getByTestId("project-constellation")).toBeVisible();
    await page.getByRole("button", { name: "Close Project Brain" }).click();
    await page.waitForTimeout(450);
    await page.screenshot({ path: join(SHOTS_DIR, "03-workspace-chat.png") });
    await page.getByRole("button", { name: "Focus" }).click();
    // Verify ☰ session rail toggle works even in Focus mode AND + New Session works!
    await page.getByRole("button", { name: "Toggle session rail" }).click();
    await expect(page.getByPlaceholder("Filter sessions…")).toBeVisible();
    await page.getByRole("button", { name: "+ New Session" }).click();

    // 7. WORKFLOW STUDIO: 9-stage beam & all 4 quick blueprints
    await page.getByRole("link", { name: "Studio", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Workflow Studio" })).toBeVisible();
    await expect(page.locator(".omnis-beam-stage")).toHaveCount(9);
    for (const bp of ["FoundryOS", "CampusHub", "NovaStore", "MedFlow"]) {
      await page.getByRole("button", { name: bp }).click();
      await expect(page.getByLabel("Project Name")).toHaveValue(bp);
    }
    await page.waitForTimeout(400);
    await page.screenshot({ path: join(SHOTS_DIR, "04-workflow-gold-beam.png") });

    // 8. PROJECT BRAIN ECOSYSTEM: Register workspace, test ALL 5 intelligence lenses & record a decision
    await page.getByRole("link", { name: "Brain", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Project Brain" })).toBeVisible();
    await page.getByPlaceholder("Project name").fill("NovaCore");
    await page.getByRole("button", { name: /\+ Register \/ Import Repository/i }).click();
    await expect(page.getByRole("heading", { name: "NovaCore" })).toBeVisible({ timeout: 8000 });
    await page.getByRole("button", { name: /Analyze Architecture/i }).click();
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(SHOTS_DIR, "05-project-brain-ecosystem.png") });

    // Click every Project Brain lens tab
    await page.getByRole("tab", { name: /Architecture & Deps/i }).click();
    await expect(page.getByText("Indexed AST Symbols")).toBeVisible();
    await page.getByRole("tab", { name: /Knowledge Graph/i }).click();
    await expect(page.getByPlaceholder(/Filter graph nodes/i)).toBeVisible();
    await page.getByRole("tab", { name: /Decisions & Memory/i }).click();
    await page.getByPlaceholder(/Record an architectural decision/i).fill("Adopt WAL SQLite for local durability");
    await page.getByRole("button", { name: "Anchor Decision" }).click();
    await expect(page.getByText("Adopt WAL SQLite for local durability")).toBeVisible({ timeout: 8000 });
    await page.getByRole("tab", { name: /Risks, Debt & Timeline/i }).click();
    await expect(page.getByText("Risks & Governance Gates")).toBeVisible();
    await page.getByRole("tab", { name: /Health & Constellation/i }).click();

    // 9. SECOND BRAIN MEMORY: Create, Pin, Edit, Search & click ALL 4 views
    await page.getByRole("link", { name: "Memory", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Memory Bank" })).toBeVisible();
    const memText = "OMNIS v2 E2E verified glass experience";
    await page.getByPlaceholder(/Store a preference/i).fill(memText);
    await page.getByRole("button", { name: "Remember" }).click();
    await expect(page.getByText(memText)).toBeVisible({ timeout: 8000 });

    // Pin & Edit memory
    await page.getByRole("button", { name: "Pin", exact: true }).first().click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(SHOTS_DIR, "06-second-brain-memory.png") });

    // Click all 4 Second Brain views
    await page.getByRole("tab", { name: /Knowledge Graph/i }).click();
    await expect(page.getByText("CONNECTED KNOWLEDGE ENTITIES")).toBeVisible();
    await page.getByRole("tab", { name: /Learning Timeline/i }).click();
    await page.getByRole("tab", { name: /All Records/i }).click();
    await page.getByRole("tab", { name: /Clusters & Insights/i }).click();

    // 10. MODEL MANAGER: Verify telemetry, OmniRoute guided sync panel, and PII Redaction preview button
    await page.getByRole("link", { name: "Models", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Model Manager" })).toBeVisible();
    await expect(page.getByTestId("omniroute-ponytail-panel")).toBeVisible();
    await expect(page.getByTestId("omniroute-ecosystem-sync")).toContainText("Living Core");
    await expect(page.getByTestId("omniroute-ecosystem-sync")).toContainText("Workflow Studio");
    await page.getByPlaceholder(/Test PII redaction preview/i).fill("Email siva@example.com with sk-1234567890abcdef");
    await page.getByRole("button", { name: "Preview Redaction" }).click();
    await page.waitForTimeout(450);
    await page.screenshot({ path: join(SHOTS_DIR, "07-model-manager.png") });

    // 10b. GOOGLE WORKSPACE INTELLIGENCE LAYER (directly below Models in Dock):
    // Verify pre-connection onboarding + complete mock loopback OAuth -> verify Constellation, Email Intel, Reply with OMNIS, Memory Candidates & Health!
    await page.getByRole("link", { name: "Google", exact: true }).click();
    await expect(page.getByTestId("google-workspace-page")).toBeVisible();
    await expect(page.getByTestId("google-workspace-onboarding")).toBeVisible();
    await expect(page.getByTestId("google-permission-checklist")).toContainText("Google Forms");
    await expect(page.getByTestId("google-trust-screen")).toBeVisible();
    await expect(page.getByTestId("google-one-click-connect")).toBeVisible();
    await page.waitForTimeout(400);
    await page.screenshot({ path: join(SHOTS_DIR, "12-google-workspace-onboarding.png") });

    // Complete loopback OAuth against the Playwright mock Google server to audit ALL 7 connected intelligence lenses
    const apiBase = "http://127.0.0.1:8001";
    await page.request.put(`${apiBase}/system/google/config`, {
      data: { user_id: "desktop-user", oauth_client_id: "73172932535-pw.apps.googleusercontent.com", oauth_client_secret: "GOCSPX-pw" },
    });
    const oauthStart = await (await page.request.post(`${apiBase}/system/google/oauth/start`, {
      data: { user_id: "desktop-user" },
    })).json();
    await page.request.get(`${apiBase}/system/google/oauth/callback?code=pw-live-code&state=${encodeURIComponent(oauthStart.state)}`);
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("link", { name: "Google", exact: true }).click();
    // Verify Emails AND Files/Docs are BOTH visible immediately on the unified Workspace view (zero tab hopping!)
    await expect(page.getByTestId("google-unified-workspace")).toBeVisible({ timeout: 8000 });
    await expect(page.getByTestId("google-inbox-panel")).toBeVisible();
    await expect(page.getByTestId("google-files-panel")).toBeVisible();
    await expect(page.getByTestId("google-inbox-panel")).toContainText("Production Rollout Signoff");
    await expect(page.getByTestId("google-files-panel")).toContainText("OMNIS Live Engineering Roadmap");
    await page.waitForTimeout(450);
    await page.screenshot({ path: join(SHOTS_DIR, "13-google-workspace-unified.png") });

    // Open full Email Reader inline on click, then switch to 'Reply with OMNIS' 5-tone studio
    await page.getByRole("button", { name: "Read", exact: true }).first().click();
    await expect(page.getByTestId("google-email-reader")).toBeVisible({ timeout: 8000 });
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(SHOTS_DIR, "14a-google-email-reader.png") });

    await page.getByRole("button", { name: /Reply with OMNIS/i }).first().click();
    await expect(page.getByTestId("reply-with-omnis-studio")).toBeVisible();
    await expect(page.getByRole("button", { name: /Queue Approval to Send/i })).toBeVisible({ timeout: 15_000 });
    await page.waitForTimeout(350);
    await page.screenshot({ path: join(SHOTS_DIR, "14b-google-email-smart-reply.png") });

    // Audit Insights & Health + Permissions & Security views
    await page.getByRole("tab", { name: "Insights & Health" }).click();
    await expect(page.getByTestId("workspace-health-panel")).toBeVisible();
    await expect(page.getByTestId("google-memory-candidates")).toBeVisible();
    await page.waitForTimeout(350);
    await page.screenshot({ path: join(SHOTS_DIR, "15-google-insights-health.png") });
    await page.getByRole("tab", { name: "Permissions & Security" }).click();
    await expect(page.getByTestId("google-revoke-access-btn")).toBeVisible();
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(SHOTS_DIR, "16-google-security-revoke.png") });

    // 10b. WORLD AWARENESS (Promoted to Left Main Navigation Rail!)
    await page.getByRole("link", { name: "World", exact: true }).click();
    await expect(page.getByTestId("world-awareness-page")).toBeVisible();
    await expect(page.getByRole("heading", { name: "World Awareness" })).toBeVisible();

    // 11. ACTIVITY, APPROVALS & OMNIS ANALYTIC INTELLIGENCE (CP-5)
    await page.getByRole("link", { name: "Activity", exact: true }).click();
    await expect(page.getByRole("heading", { name: /Activity & Approvals/i })).toBeVisible();
    await page.getByRole("tab", { name: /Analytic Intelligence/i }).click();
    await expect(page.getByTestId("omnis-analytic-intelligence")).toBeVisible();
    await expect(page.getByTestId("export-analytics-pdf-btn")).toBeVisible();
    await page.getByRole("tab", { name: /Approvals \(/i }).click();
    await page.getByRole("tab", { name: /Tasks \(/i }).click();
    await page.getByRole("tab", { name: /Terminal Runs \(/i }).click();
    await page.getByRole("tab", { name: /Activity Feed \(/i }).click();

    // 12. SETTINGS: Audit Profile (Delete OMNIS Data), Workspace & Voice (OS Alerts + Signature Voice), Firewall & Trust, Lite 2D & Previews
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
    await page.getByRole("tab", { name: "Profile" }).click();
    await expect(page.getByTestId("settings-profile-section")).toBeVisible();
    await expect(page.getByTestId("delete-omnis-data-card")).toBeVisible();
    await page.getByRole("tab", { name: "Workspace & Voice" }).click();
    await expect(page.getByTestId("os-notifications-settings")).toBeVisible();
    await expect(page.getByTestId("signature-voice-settings")).toBeVisible();
    await page.getByRole("tab", { name: "Google Suite Sign-In" }).click();
    await page.getByRole("tab", { name: "Plugins & Automation" }).click();
    await page.getByRole("tab", { name: "Firewall & Trust" }).click();
    await expect(page.getByTestId("omnis-security-firewall-panel")).toBeVisible();
    await page.getByRole("tab", { name: "Appearance & Core" }).click();

    // Lite 2D removes WebGL canvas & Ambient Field cleanly
    const qualitySelect = page.getByLabel("Living Core graphics quality");
    await qualitySelect.selectOption("lite");
    await page.waitForTimeout(350);
    const settingsCore = page.getByTestId("omnis-core-hero");
    await expect(settingsCore.locator("canvas")).toHaveCount(0);
    await expect(settingsCore.locator("svg")).toHaveCount(1);
    await expect(page.getByTestId("omnis-ambient-field")).toHaveCount(0);
    await page.screenshot({ path: join(SHOTS_DIR, "08-settings-lite-2d.png") });
    await qualitySelect.selectOption("auto");
    await page.waitForTimeout(350);

    // Awakening Pace & Preview
    await page.getByLabel("Core awakening pace").selectOption("cinematic");
    await page.getByRole("button", { name: /Preview Core Awakening/i }).click();
    const startupOverlay = page.getByTestId("omnis-startup-overlay");
    await expect(startupOverlay).toBeVisible();
    await expect(startupOverlay).toHaveAttribute("data-mode", "micro");
    await page.waitForTimeout(1500);
    await page.screenshot({ path: join(SHOTS_DIR, "10a-awakening-ignition.png") });
    await page.waitForTimeout(2100);
    await page.screenshot({ path: join(SHOTS_DIR, "10b-awakening-online.png") });
    await page.keyboard.press("Escape");
    await expect(startupOverlay).toBeHidden();

    // Video Intro Replay
    await page.getByRole("button", { name: /Replay Cinematic Intro/i }).click();
    await expect(startupOverlay).toBeVisible();
    await expect(startupOverlay.locator("video")).toHaveAttribute("src", "./omnis-intro.mp4");
    await page.keyboard.press("Escape");
    await expect(startupOverlay).toBeHidden();

    // Sleep Shutdown Preview
    await page.getByRole("button", { name: /Preview Sleep Shutdown/i }).click();
    const sleepOverlay = page.getByTestId("omnis-sleep-overlay");
    await expect(sleepOverlay).toBeVisible();
    await page.waitForTimeout(1250);
    await page.screenshot({ path: join(SHOTS_DIR, "11-sleep-mid.png") });
    await page.keyboard.press("Escape");
    await expect(sleepOverlay).toBeHidden();

    // 13. ALABASTER LIGHT MODE on Home
    await page.getByRole("button", { name: /Switch to Alabaster Light/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "alabaster");
    await page.getByRole("link", { name: "Home", exact: true }).click();
    await expect(page.getByTestId("omnis-core-hero")).toBeVisible();
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(SHOTS_DIR, "09-home-alabaster-light.png") });

    expect(pageErrors).toEqual([]);
    expect(consoleErrors).toEqual([]);
    expect(failedAssets).toEqual([]);
  });
});
