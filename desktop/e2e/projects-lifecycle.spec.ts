import { expect, test, type Page } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

async function createProject(page: Page, name: string) {
  await page.getByPlaceholder("New project name").fill(name);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByText("Project created.")).toBeVisible();
  const project = page.locator(".project-card").filter({
    has: page.getByRole("heading", { name, exact: true }),
  });
  await expect(project).toBeVisible();
  return project;
}

test("active and inactive project deletion always selects a valid remaining project", async ({ page }) => {
  const suffix = Date.now();
  const userId = `project-lifecycle-${suffix}`;
  const alphaName = `Alpha ${suffix}`;
  const betaName = `Beta ${suffix}`;
  const gammaName = `Gamma ${suffix}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/projects");

  const alpha = await createProject(page, alphaName);
  await alpha.getByRole("button", { name: "Set active", exact: true }).click();
  await expect(alpha).toHaveClass(/active/);
  const beta = await createProject(page, betaName);
  await expect(alpha).toHaveClass(/active/);

  await beta.getByRole("button", { name: "Delete" }).click();
  await beta.getByRole("button", { name: "Confirm delete" }).click();
  await expect(beta).toHaveCount(0);
  await expect(alpha).toHaveClass(/active/);

  const betaProjectResponse = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  const remainingAfterInactiveDelete = await betaProjectResponse.json() as Array<{ name: string }>;
  expect(remainingAfterInactiveDelete.map((project) => project.name)).toEqual([alphaName]);

  const gamma = await createProject(page, gammaName);
  await alpha.getByRole("button", { name: "Set active", exact: true }).click();
  await expect(alpha).toHaveClass(/active/);
  await alpha.getByRole("button", { name: "Delete" }).click();
  await alpha.getByRole("button", { name: "Confirm delete" }).click();
  await expect(alpha).toHaveCount(0);
  await expect(gamma).toHaveClass(/active/);

  const gammaProjectResponse = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  const remainingAfterActiveDelete = await gammaProjectResponse.json() as Array<{
    id: string;
    name: string;
    is_active: boolean;
  }>;
  expect(remainingAfterActiveDelete).toHaveLength(1);
  expect(remainingAfterActiveDelete[0]).toMatchObject({ name: gammaName, is_active: true });

  await gamma.getByRole("button", { name: "Delete" }).click();
  await gamma.getByRole("button", { name: "Confirm delete" }).click();
  await expect(gamma).toHaveCount(0);
  await expect(page.getByText("A workspace gives OMNIS something to understand")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("omnis.active_project_id"))).toBeNull();
  const finalProjects = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  expect(await finalProjects.json()).toEqual([]);
});

test("deleting the only project leaves a null active selection", async ({ page }) => {
  const userId = `single-project-${Date.now()}`;
  const name = `Only project ${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/projects");

  const only = await createProject(page, name);
  await only.getByRole("button", { name: "Set active", exact: true }).click();
  await expect(only).toHaveClass(/active/);
  await only.getByRole("button", { name: "Delete" }).click();
  await only.getByRole("button", { name: "Confirm delete" }).click();

  await expect(only).toHaveCount(0);
  await expect(page.getByText("A workspace gives OMNIS something to understand")).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("omnis.active_project_id"))).toBeNull();
});

test("deleting the active project aborts its in-flight plan request", async ({ page }) => {
  const userId = `project-plan-race-${Date.now()}`;
  const name = `Plan race ${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/projects");
  const project = await createProject(page, name);
  const projectsResponse = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  const projects = await projectsResponse.json() as Array<{ id: string; name: string }>;
  const projectId = projects.find((item) => item.name === name)?.id;
  expect(projectId).toBeTruthy();

  let releasePlans!: () => void;
  let signalPlanRequest!: () => void;
  let planRequests = 0;
  let abortedPlanRequests = 0;
  let forwardedPlanRequests = 0;
  const plansBlocked = new Promise<void>((resolve) => { releasePlans = resolve; });
  const planRequestStarted = new Promise<void>((resolve) => { signalPlanRequest = resolve; });
  await page.route(/\/plans\?project_id=/, async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("project_id") === projectId) {
      planRequests += 1;
      signalPlanRequest();
      await plansBlocked;
      if (route.request().failure()) {
        abortedPlanRequests += 1;
        return;
      }
      forwardedPlanRequests += 1;
    }
    await route.continue();
  });

  try {
    await project.getByRole("button", { name: "Set active", exact: true }).click();
    await planRequestStarted;
    await project.getByRole("button", { name: "Delete" }).click();
    await project.getByRole("button", { name: "Confirm delete" }).click();
    await expect(project).toHaveCount(0);
    await expect(page.getByText("A workspace gives OMNIS something to understand")).toBeVisible();
  } finally {
    releasePlans();
  }

  await expect.poll(() => planRequests).toBeGreaterThan(0);
  await expect.poll(() => abortedPlanRequests).toBe(planRequests);
  expect(forwardedPlanRequests).toBe(0);
  const remainingResponse = await page.request.get(`${apiBase}/projects?user_id=${userId}`);
  expect(await remainingResponse.json()).toEqual([]);
  expect(await page.evaluate(() => localStorage.getItem("omnis.active_project_id"))).toBeNull();
});
