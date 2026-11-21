import { expect, test } from "@playwright/test";

test("long chat prompts surface backend failures without losing the conversation", async ({ page }) => {
  const prompt = `Summarize this request safely: ${"Include the existing context and constraints. ".repeat(120)}`;
  await page.addInitScript(() => localStorage.setItem("omnis.user_id", `playwright-chat-${Date.now()}`));
  await page.route("http://127.0.0.1:8001/**", (route) => route.abort());
  await page.goto("/chat");
  await expect(page.getByText("Backend offline")).toBeVisible();
  await page.getByPlaceholder("Ask OMNIS to do something...").fill(prompt);
  await page.getByRole("button", { name: /Send/ }).click();

  await expect(page.getByRole("region", { name: "Conversation" }).getByText(prompt)).toBeVisible();
  await expect(page.getByText(/backend is unavailable/i).first()).toBeVisible();
  await expect(page.getByPlaceholder("Ask OMNIS to do something...")).toBeEnabled();
});
