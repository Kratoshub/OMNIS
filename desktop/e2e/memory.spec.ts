import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("memory can be created, searched, persisted, and deleted", async ({ page }) => {
  const content = `Playwright memory ${Date.now()}`;
  const editedContent = `${content} edited`;
  const userId = `playwright-memory-${Date.now()}`;
  await page.addInitScript((id) => localStorage.setItem("omnis.user_id", id), userId);
  await page.goto("/memory");

  await page.getByPlaceholder("Store a memory...").fill(content);
  await page.getByRole("button", { name: "Remember" }).click();
  await expect(page.getByText("Memory stored.")).toBeVisible();
  await expect(page.locator(".memory-card").filter({ hasText: content })).toBeVisible();

  const stored = await page.request.get(`${apiBase}/memory?user_id=${userId}`);
  expect(stored.status()).toBe(200);
  const memories = await stored.json() as Array<{ id: string; content: string }>;
  const memory = memories.find((item) => item.content === content);
  expect(memory).toBeDefined();

  const memoryCard = page.locator(".memory-card").filter({ hasText: content });
  await memoryCard.getByText("Source and explanation").click();
  await expect(memoryCard.getByText(/Source: desktop/)).toBeVisible();
  await memoryCard.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("textbox", { name: "Edit memory" }).fill(editedContent);
  await memoryCard.getByRole("button", { name: "Save" }).click();
  await expect(page.locator(".memory-card").filter({ hasText: editedContent })).toBeVisible();
  await page.locator(".memory-card").filter({ hasText: editedContent })
    .getByRole("button", { name: "Pin" }).click();
  const pinned = await page.request.get(`${apiBase}/memory?user_id=${userId}`);
  const updatedMemories = await pinned.json() as Array<{
    id: string; content: string; provenance: Record<string, unknown>;
  }>;
  expect(updatedMemories.find((item) => item.id === memory?.id)).toMatchObject({
    content: editedContent,
    provenance: { pinned: true },
  });

  await page.getByPlaceholder("Search memories...").fill(editedContent);
  await page.getByPlaceholder("Search memories...").press("Enter");
  await expect(page.locator(".memory-card").filter({ hasText: editedContent })).toBeVisible();
  await page.reload();
  await expect(page.locator(".memory-card").filter({ hasText: editedContent })).toBeVisible();

  await page.getByPlaceholder("Search memories...").fill("");
  await page.getByPlaceholder("Search memories...").press("Enter");
  await page.locator(".memory-card").filter({ hasText: editedContent }).getByRole("button", { name: "Delete" }).click();
  await expect(page.locator(".memory-card").filter({ hasText: editedContent })).toHaveCount(0);
  const afterDelete = await page.request.get(`${apiBase}/memory?user_id=${userId}`);
  expect((await afterDelete.json() as Array<{ id: string }>).some((item) => item.id === memory?.id)).toBe(false);

  const missingIdentity = await page.request.get(`${apiBase}/memory`);
  expect(missingIdentity.status()).toBe(422);
});
