import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const SHOTS_DIR =
  process.env.OMNIS_V2_SHOTS_DIR
  || join(process.cwd(), "test-results", "v2-visual-audit");

test.describe("OMNIS v2 Obsidian Glass — Full Live E2E & Visual Audit", () => {
  test.beforeAll(() => {
    mkdirSync(SHOTS_DIR, { recursive: true });
  });

  test("verifies Living Core, logos, animations, page transitions, Project Brain, Memory, Workflow Gold Beam, Light Mode, and Intro Replay", async ({ page }) => {
    const pageErrors: string[] = [];
    const failedAssets: string[] = [];

    page.on("pageerror", (err) => pageErrors.push(err.message));
    page.on("response", (res) => {
      if (res.status() >= 400 && !res.url().includes("/hybrid/") && !res.url().includes("/google/")) {
        failedAssets.push(`${res.status()} ${res.url()}`);
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/", { waitUntil: "networkidle" });

    // 1. Verify Home screen, Hero + Dock + Composer Mini Living Cores, and zero static logo PNGs
    const heroCore = page.getByTestId("omnis-core-hero");
    const dockCore = page.getByTestId("omnis-core-dock");
    const miniCore = page.getByTestId("omnis-core-mini");
    await expect(heroCore).toBeVisible();
    await expect(dockCore).toBeVisible();
    await expect(miniCore).toBeVisible();
    await expect(page.getByTestId("omnis-ambient-pulse")).toBeVisible();
    await expect(page.getByTestId("omnis-ambient-field")).toBeVisible();
    const coreBox = await heroCore.boundingBox();
    expect(coreBox && coreBox.width >= 200 && coreBox.height >= 200).toBeTruthy();

    // Confirm dock & composer use live SVG/WebGL Cores instead of static omnis-icon.png images
    const staticIconImgs = await page.locator('img[src*="omnis-icon.png"]').count();
    expect(staticIconImgs).toBe(0);

    // Verify zero horizontal overflow
    const hasOverflowHome = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(hasOverflowHome).toBe(false);

    // Wait for entrance motion & 3D WebGL crossfade to settle, capture Home Dark screenshot
    await page.waitForTimeout(700);
    await page.screenshot({ path: join(SHOTS_DIR, "01-home-obsidian.png") });

    // 2. Test Living Core keystroke reactivity across Hero, Dock, and Composer Mini
    const composer = page.getByLabel("Universal command to OMNIS");
    await composer.fill("Design a real-time analytics OS");
    await expect(heroCore).toHaveAttribute("data-state", "USER_TYPING");
    await expect(dockCore).toHaveAttribute("data-state", "USER_TYPING");
    await expect(miniCore).toHaveAttribute("data-state", "USER_TYPING");

    // 2b. Opening Project Brain on Home cleanly hides the mini card so composer is never overlapped
    await expect(page.getByTestId("home-project-brain-mini")).toBeVisible();
    await page.getByRole("button", { name: "◈ Project Brain", exact: true }).click();
    await expect(page.getByTestId("project-brain-drawer")).toBeVisible();
    await expect(page.getByTestId("home-project-brain-mini")).toBeHidden();
    await page.waitForTimeout(350);
    await page.screenshot({ path: join(SHOTS_DIR, "09-home-with-project-brain.png") });
    await page.getByRole("button", { name: "Close Project Brain" }).click();
    await expect(page.getByTestId("home-project-brain-mini")).toBeVisible();

    // 3. Test Core Click-to-Inspect Intelligence Status Popover
    await heroCore.click();
    const inspector = page.getByRole("dialog", { name: /OMNIS Intelligence Status/i });
    await expect(inspector).toBeVisible();
    await page.screenshot({ path: join(SHOTS_DIR, "02-core-inspector.png") });
    await page.getByRole("button", { name: /Close Intelligence Status/i }).click();
    await expect(inspector).toBeHidden();

    // 4. Test Ctrl+K Command Palette
    await page.keyboard.press("Control+k");
    await expect(page.getByTestId("omnis-command-palette")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("omnis-command-palette")).toBeHidden();

    // 5. Navigate to AI Workspace -> verify Shared-Element Core Morph & Builder Mode Multi-Pane Deck!
    await page.getByRole("link", { name: "Chat" }).click();
    await expect(page.getByText("Universal AI Workspace")).toBeVisible();
    await expect(page.getByTestId("omnis-core-dock")).toBeVisible();
    await page.getByRole("button", { name: "Builder" }).click();
    await expect(page.getByTestId("builder-mode-deck")).toBeVisible();
    await expect(page.getByTestId("project-constellation")).toBeVisible();
    await page.getByRole("button", { name: "Close Project Brain" }).click();
    await page.waitForTimeout(450);
    await page.screenshot({ path: join(SHOTS_DIR, "03-workspace-chat.png") });
    await page.getByRole("button", { name: "Focus" }).click();

    // 6. Navigate to Workflow Studio -> verify Luminous Gold 9-Stage Timeline Beam & Blueprints
    await page.getByRole("link", { name: "Studio", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Workflow Studio" })).toBeVisible();
    const beamStages = page.locator(".omnis-beam-stage");
    await expect(beamStages).toHaveCount(9);
    await page.getByRole("button", { name: "FoundryOS" }).click();
    await expect(page.getByLabel("Project Name")).toHaveValue("FoundryOS");
    await page.waitForTimeout(450);
    await page.screenshot({ path: join(SHOTS_DIR, "04-workflow-gold-beam.png") });

    // 7. Open Expandable Floating Project Brain Drawer
    await page.getByRole("button", { name: "◈ Project Brain", exact: true }).click();
    await expect(page.getByTestId("project-brain-drawer")).toBeVisible();
    await page.waitForTimeout(350);
    await page.screenshot({ path: join(SHOTS_DIR, "05-project-brain-drawer.png") });
    await page.getByRole("button", { name: "Close Project Brain" }).click();

    // 8. Navigate to Project Brain (first-class destination), Memory, Models, Activity, Settings
    await page.getByRole("link", { name: "Brain", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Project Brain" })).toBeVisible();
    await page.waitForTimeout(350);
    await page.screenshot({ path: join(SHOTS_DIR, "10-project-brain-page.png") });

    await page.getByRole("link", { name: "Memory" }).click();
    await expect(page.getByRole("heading", { name: "Memory Bank" })).toBeVisible();
    const memText = "OMNIS v2 E2E verified glass experience";
    await page.getByPlaceholder(/Store a preference/i).fill(memText);
    await page.getByRole("button", { name: "Remember" }).click();
    await expect(page.getByText(memText)).toBeVisible({ timeout: 8000 });

    await page.getByRole("link", { name: "Models" }).click();
    await expect(page.getByRole("heading", { name: "Model Manager" })).toBeVisible();
    await page.waitForTimeout(400);
    await page.screenshot({ path: join(SHOTS_DIR, "06-model-manager.png") });

    await page.getByRole("link", { name: "Activity" }).click();
    await expect(page.getByRole("heading", { name: /Activity & Approvals/i })).toBeVisible();

    await page.getByRole("link", { name: "Settings" }).click();
    await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
    await page.waitForTimeout(500);

    // 8b. Verify switching 3D -> Lite 2D cleanly removes WebGL canvas & disables Ambient Field (ZERO ghost double-core!)
    const qualitySelect = page.getByLabel("Living Core graphics quality");
    await qualitySelect.selectOption("lite");
    await page.waitForTimeout(350);
    const settingsCore = page.getByTestId("omnis-core-hero");
    await expect(settingsCore.locator("canvas")).toHaveCount(0);
    await expect(settingsCore.locator("svg")).toHaveCount(1);
    await expect(page.getByTestId("omnis-ambient-field")).toHaveCount(0);
    await page.screenshot({ path: join(SHOTS_DIR, "08-settings-lite-2d.png") });
    await qualitySelect.selectOption("auto");
    await page.waitForTimeout(450);

    // 9. Test Replay Cinematic Intro video & Escape dismiss
    await page.getByRole("button", { name: /Replay Cinematic Intro Now/i }).click();
    const startupOverlay = page.getByTestId("omnis-startup-overlay");
    await expect(startupOverlay).toBeVisible();
    await expect(startupOverlay.locator("video")).toHaveAttribute("src", "./omnis-intro.mp4");
    await page.keyboard.press("Escape");
    await expect(startupOverlay).toBeHidden();

    // 10. Test Alabaster Light Mode on Home screen
    await page.getByRole("button", { name: /Switch to Alabaster Light/i }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "alabaster");
    await page.getByRole("link", { name: "Home" }).click();
    await expect(page.getByTestId("omnis-core-hero")).toBeVisible();
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(SHOTS_DIR, "07-home-alabaster-light.png") });

    expect(pageErrors).toEqual([]);
    expect(failedAssets).toEqual([]);
  });
});
