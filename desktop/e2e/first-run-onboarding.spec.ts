import { expect, test } from "@playwright/test";

test("first-run onboarding walks Owner Profile -> Hardware Scan -> Custom Tier -> /chat and stays dismissed on reload", async ({ page }) => {
  const userId = `e2e-owner-onboarding-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.enable_onboarding_e2e", "1");
    localStorage.removeItem("omnis.onboarding_dismissed");
  }, userId);

  // Mock Ollama install NDJSON route so E2E verifies real progress UI without downloading gigabytes
  await page.route("**/system/onboarding/models/install", async (route) => {
    const events = [
      {
        event_type: "model_progress",
        job: {
          id: "e2e-job-1",
          user_id: userId,
          model_name: "qwen2.5:7b",
          role: "general",
          status: "pulling",
          digest: "sha256:e2e",
          total_bytes: 2048000,
          completed_bytes: 1024000,
          percent: 50,
          status_detail: "downloading qwen2.5:7b",
          error_message: "",
          attempt_count: 1,
          started_at: null,
          updated_at: null,
          completed_at: null,
        },
        speed_bps: 12582912,
        eta_seconds: 8,
      },
      {
        event_type: "complete",
        all_succeeded: true,
        installed_models: ["qwen2.5:7b"],
        jobs: [
          {
            id: "e2e-job-1",
            user_id: userId,
            model_name: "qwen2.5:7b",
            role: "general",
            status: "completed",
            digest: "sha256:e2e",
            total_bytes: 2048000,
            completed_bytes: 2048000,
            percent: 100,
            status_detail: "Installed and verified in Ollama",
            error_message: "",
            attempt_count: 1,
            started_at: null,
            updated_at: null,
            completed_at: null,
          },
        ],
      },
    ];
    await route.fulfill({
      status: 200,
      contentType: "application/x-ndjson",
      body: events.map((e) => JSON.stringify(e)).join("\n") + "\n",
    });
  });

  await page.goto("/");

  // Step 1: Awakening dialog appears automatically with local Installation ID
  const dialog = page.getByTestId("first-run-onboarding");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/ID: omnis-/)).toBeVisible();
  const beginBtn = dialog.getByRole("button", { name: /Begin Setup/i });
  await expect(beginBtn).toBeEnabled();
  await beginBtn.click();

  // Step 2: Owner Profile (BEFORE Hardware Scan)
  await expect(dialog.getByText(/Who is OMNIS working for/i)).toBeVisible();
  await dialog.getByLabel(/Display Name/i).fill("Jordan Vance");
  await dialog.getByLabel(/Primary Role/i).selectOption("founder");
  await dialog.getByLabel(/Communication Style/i).selectOption("concise");
  await dialog.getByLabel(/Current Primary Focus/i).fill("Launch OMNIS RC2");
  await dialog.getByRole("button", { name: /Continue to Hardware Scan/i }).click();

  // Step 3: Live Hardware Scan runs real OS probes
  await expect(dialog.getByText(/Scanning local hardware/i)).toBeVisible();
  const reviewBtn = dialog.getByRole("button", { name: /Review AI Models/i });
  await expect(reviewBtn).toBeEnabled({ timeout: 15_000 });
  await expect(dialog.getByText(/Operating System & Processor/)).toBeVisible();
  await expect(dialog.getByText(/System Memory \(RAM\)/)).toBeVisible();
  await reviewBtn.click();

  // Step 4: Choose Custom tier, verify tag inputs, install if Ollama reachable or continue
  await dialog.getByRole("radio", { name: /Custom/i }).click();
  const generalInput = dialog.getByLabel(/general model/i);
  await expect(generalInput).toBeVisible();
  await generalInput.fill("qwen2.5:7b");

  const installBtn = dialog.getByRole("button", { name: /Install Selected Models/i });
  if (await installBtn.isVisible()) {
    await installBtn.click();
    await expect(dialog.getByText(/Installed and verified in Ollama/)).toBeVisible();
  }
  await dialog.getByRole("button", { name: /Continue/i }).click();

  // Step 5: Initialize Workspace & land directly in /chat with personalized greeting
  await dialog.getByRole("button", { name: /Launch First Conversation/i }).click();
  await expect(dialog).not.toBeVisible();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(
    page.getByRole("region", { name: "Conversation" }).getByText(/Welcome to OMNIS,.*Jordan Vance/),
  ).toBeVisible({ timeout: 10_000 });

  // Reload does NOT re-trigger onboarding
  await page.reload();
  await expect(page.getByTestId("first-run-onboarding")).not.toBeVisible();
});
