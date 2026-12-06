import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("project can be created, activated, read back, and deleted", async ({ page }) => {
  const name = `Playwright project ${Date.now()}`;
  const userId = `playwright-project-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/projects");

  await page.getByPlaceholder("New project name").fill(name);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Project created.")).toBeVisible();
  const card = page.getByRole("heading", { name, exact: true }).locator("xpath=..");
  await expect(card).toBeVisible();

  const response = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  expect(response.status()).toBe(200);
  const projects = await response.json() as Array<{ id: string; name: string }>;
  const project = projects.find((item) => item.name === name);
  expect(project).toBeDefined();

  await card.getByRole("button", { name: "Set active" }).click();
  await expect(card).toHaveClass(/active/);

  const retainedName = `Retained project ${Date.now()}`;
  await page.getByPlaceholder("New project name").fill(retainedName);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Project created.")).toBeVisible();
  const retainedCard = page.getByRole("heading", { name: retainedName, exact: true }).locator("xpath=..");
  await expect(retainedCard).toBeVisible();
  await retainedCard.getByRole("button", { name: "Set active" }).click();
  await expect(retainedCard).toHaveClass(/active/);

  await card.getByRole("button", { name: "Delete" }).click();
  await card.getByRole("button", { name: "Confirm delete" }).click();
  await expect(card).toHaveCount(0);
  const afterDelete = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  expect((await afterDelete.json() as Array<{ id: string }>).some((item) => item.id === project?.id)).toBe(false);

  const missingIdentity = await page.request.get(`${apiBase}/projects`);
  expect(missingIdentity.status()).toBe(422);
});

test("chat creates an unnamed project without starting a code-generation workflow", async ({ page }) => {
  const userId = `playwright-chat-project-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/chat");

  await page.getByPlaceholder("Ask OMNIS to do something...").fill("Create a new project");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText(
    "Project successfully created: New Project.",
  );

  const response = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  expect(response.status()).toBe(200);
  const projects = await response.json() as Array<{ id: string; name: string }>;
  expect(projects.map((project) => project.name)).toEqual(["New Project"]);

  await page.goto("/projects");
  await expect(page.getByRole("heading", { name: "New Project", exact: true })).toBeVisible();
});

test("chat creates a task that appears in the task queue", async ({ page }) => {
  const userId = `playwright-chat-task-${Date.now()}`;
  const title = `Chat task ${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/chat");

  await page.getByPlaceholder("Ask OMNIS to do something...").fill(`Create a task called ${title}`);
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Task successfully created.");

  const response = await page.request.get(`${apiBase}/tasks?user_id=${userId}`);
  expect(response.status()).toBe(200);
  const tasks = await response.json() as Array<{ title: string }>;
  expect(tasks.some((task) => task.title === title)).toBe(true);

  await page.goto("/tasks");
  await expect(page.locator(".task-row").filter({ hasText: title })).toBeVisible();
});
