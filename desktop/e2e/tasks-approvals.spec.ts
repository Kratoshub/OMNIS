import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("approval expiry is announced accessibly and only to its owner", async ({ page }) => {
  const userId = `playwright-approval-expiry-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    const sources: Array<{ onmessage: ((event: MessageEvent) => void) | null }> = [];
    class TestEventSource {
      static OPEN = 1;
      readyState = 1;
      onmessage: ((event: MessageEvent) => void) | null = null;
      onerror: (() => void) | null = null;

      constructor() {
        sources.push(this);
      }

      close() {}
    }
    Object.defineProperty(window, "EventSource", { value: TestEventSource });
    Object.assign(window, {
      emitOmnisEvent: (event: unknown) => {
        for (const source of sources) {
          source.onmessage?.({ data: JSON.stringify(event) } as MessageEvent);
        }
      },
    });
  }, userId);

  await page.goto("/");
  const sendEvent = (owner: string) => page.evaluate((user) => {
    const target = window as Window & { emitOmnisEvent?: (event: unknown) => void };
    target.emitOmnisEvent?.({
      id: 1,
      type: "approval.expired",
      data: { id: "expired-terminal", kind: "terminal", user_id: user },
    });
  }, owner);
  await sendEvent("another-user");
  await expect(page.getByRole("status")).toHaveCount(0);
  await sendEvent(userId);
  await expect(page.getByRole("status")).toContainText(
    "Execution is blocked until a fresh approval is requested.",
  );
  await expect(page.getByRole("link", { name: "Review approval center" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Dismiss expired approval notice" })).toBeVisible();
});

test("task status and plan approval persist across UI and API reads", async ({ page }) => {
  const suffix = Date.now();
  const userId = `playwright-actions-${suffix}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  const projectResponse = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: `Approval project ${suffix}` },
  });
  expect(projectResponse.status()).toBe(201);
  const project = await projectResponse.json() as { id: string };

  const planResponse = await page.request.post(`${apiBase}/plans`, {
    data: { user_id: userId, project_id: project.id, goal: `Review plan ${suffix}` },
  });
  expect(planResponse.status()).toBe(201);
  const plan = await planResponse.json() as { id: string };
  const submitResponse = await page.request.post(`${apiBase}/plans/${plan.id}/submit`, {
    data: { user_id: userId },
  });
  expect(submitResponse.status()).toBe(200);

  const taskTitle = `Playwright task ${suffix}`;
  const taskResponse = await page.request.post(`${apiBase}/tasks`, {
    data: { user_id: userId, title: taskTitle },
  });
  expect(taskResponse.status()).toBe(201);
  const task = await taskResponse.json() as { id: string };

  await page.goto("/tasks");
  const taskRow = page.locator(".task-row").filter({ hasText: taskTitle });
  await expect(taskRow).toBeVisible();
  await taskRow.getByRole("combobox").selectOption("completed");
  await expect(taskRow).toContainText("completed");
  const persistedTask = await page.request.get(`${apiBase}/tasks/${task.id}?user_id=${userId}`);
  expect((await persistedTask.json() as { status: string }).status).toBe("completed");

  await page.goto("/approvals");
  const approval = page.locator(".approval-card").filter({ hasText: `Review plan ${suffix}` });
  await expect(approval).toBeVisible();
  await approval.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("status")).toContainText("Approval submitted.");
  const persistedPlan = await page.request.get(`${apiBase}/plans/${plan.id}?user_id=${userId}`);
  const planState = await persistedPlan.json() as { status?: string; state?: string };
  expect(planState.status ?? planState.state).toMatch(/approved/i);

  const missingIdentity = await page.request.get(`${apiBase}/tasks`);
  expect(missingIdentity.status()).toBe(422);
});

test("multiple approvals survive reload and concurrent resolutions synchronize the UI", async ({ page }) => {
  const suffix = Date.now();
  const userId = `playwright-multiple-approvals-${suffix}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  const projectResponse = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: `Multiple approvals ${suffix}` },
  });
  expect(projectResponse.status()).toBe(201);
  const project = await projectResponse.json() as { id: string };
  const approvals: Array<{ id: string; goal: string }> = [];
  for (const label of ["first", "second"]) {
    const goal = `${label} approval ${suffix}`;
    const planResponse = await page.request.post(`${apiBase}/plans`, {
      data: { user_id: userId, project_id: project.id, goal },
    });
    expect(planResponse.status()).toBe(201);
    const plan = await planResponse.json() as { id: string };
    const submitResponse = await page.request.post(`${apiBase}/plans/${plan.id}/submit`, {
      data: { user_id: userId },
    });
    expect(submitResponse.status()).toBe(200);
    approvals.push({ id: plan.id, goal });
  }

  await page.goto("/approvals");
  const cards = approvals.map(({ goal }) =>
    page.locator(".approval-card").filter({ hasText: goal }),
  );
  await Promise.all(cards.map((card) => expect(card).toBeVisible()));
  await page.reload();
  await Promise.all(cards.map((card) => expect(card).toBeVisible()));

  const approvalResponses = await Promise.all(approvals.map(({ id }) =>
    page.request.post(`${apiBase}/approvals/${id}/approve`, { data: { user_id: userId } }),
  ));
  expect(approvalResponses.map((response) => response.status())).toEqual([200, 200]);
  const persisted = await Promise.all(approvals.map(async ({ id }) => {
    const response = await page.request.get(`${apiBase}/plans/${id}?user_id=${userId}`);
    expect(response.status()).toBe(200);
    return await response.json() as { status?: string; state?: string };
  }));
  expect(persisted.map((plan) => String(plan.status ?? plan.state).toLowerCase()))
    .toEqual(["approved", "approved"]);
  await Promise.all(cards.map((card) => expect(card).toHaveCount(0)));
});

test("approved terminal commands can be run and their output persists in the execution monitor", async ({ page }) => {
  const suffix = Date.now();
  const userId = `playwright-terminal-${suffix}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  const projectResponse = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: `Terminal project ${suffix}` },
  });
  expect(projectResponse.status()).toBe(201);
  const project = await projectResponse.json() as { id: string };
  const previewResponse = await page.request.post(`${apiBase}/terminal/preview`, {
    data: {
      user_id: userId, project_id: project.id, command: ["python", "--version"],
      timeout_seconds: 10,
    },
  });
  expect(previewResponse.status()).toBe(201);
  const execution = await previewResponse.json() as { id: string; state: string };
  expect(execution.state).toBe("PENDING");

  const rejectedPreviewResponse = await page.request.post(`${apiBase}/terminal/preview`, {
    data: {
      user_id: userId, project_id: project.id,
      command: ["npm", "--version"], timeout_seconds: 10,
    },
  });
  expect(rejectedPreviewResponse.status()).toBe(201);
  const rejectedExecution = await rejectedPreviewResponse.json() as { id: string };

  await page.goto("/approvals");
  const approval = page.locator(".approval-card").filter({
    has: page.getByRole("heading", { name: '["python", "--version"]', exact: true }),
  });
  await expect(approval).toBeVisible();
  await approval.getByRole("button", { name: "Approve" }).click();
  await expect(approval).toHaveCount(0);
  const rejectedApproval = page.locator(".approval-card").filter({
    has: page.getByRole("heading", { name: '["npm", "--version"]', exact: true }),
  });
  await expect(rejectedApproval).toBeVisible();
  await rejectedApproval.getByRole("button", { name: "Reject" }).click();
  await expect(rejectedApproval).toHaveCount(0);

  await page.goto("/monitor");
  const terminalRow = page.locator(".list-row").filter({ hasText: "python --version" });
  await expect(terminalRow).toContainText("APPROVED");
  await terminalRow.getByRole("button", { name: "Run approved command" }).click();
  await expect(terminalRow).toContainText("Succeeded", { timeout: 15_000 });
  await terminalRow.getByText("View command output").click();
  await expect(terminalRow).toContainText(/Python 3\./);

  const persisted = await page.request.get(
    `${apiBase}/terminal/${execution.id}?user_id=${userId}`,
  );
  expect(persisted.status()).toBe(200);
  const result = await persisted.json() as { state: string; exit_code: number; stdout: string };
  expect(result.state).toBe("COMPLETED");
  expect(result.exit_code).toBe(0);
  expect(result.stdout).toMatch(/Python 3\./);
  const rejected = await page.request.get(
    `${apiBase}/terminal/${rejectedExecution.id}?user_id=${userId}`,
  );
  expect((await rejected.json() as { state: string }).state).toBe("CANCELLED");
});
