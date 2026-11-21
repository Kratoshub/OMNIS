import { expect, test } from "@playwright/test";

const apiUrl = "http://127.0.0.1:8001";

test("chat history persists and supports search, rename, archive, and delete", async ({ page }) => {
  const userId = `playwright-chats-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
  }, userId);

  const createdResponse = await page.request.post(`${apiUrl}/conversations`, {
    data: { user_id: userId },
  });
  expect(createdResponse.status()).toBe(201);
  const conversation = await createdResponse.json() as { id: string };
  await page.request.post(`${apiUrl}/conversations/${conversation.id}/messages`, {
    data: { user_id: userId, role: "user", content: "My name is John" },
  });
  await page.request.post(`${apiUrl}/conversations/${conversation.id}/messages`, {
    data: {
      user_id: userId, role: "assistant",
      content: "I will keep that in mind during this conversation.",
    },
  });

  await page.goto("/chat");
  const chat = page.locator(".conversation-item").filter({ hasText: "My name is John" });
  await expect(chat).toBeVisible();
  await chat.locator(".conversation-select").click();
  await expect(page.getByRole("region", { name: "Conversation" })
    .getByText("My name is John", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Conversation" })
    .getByText(/keep that in mind during this conversation/)).toBeVisible();

  await page.reload();
  await expect(page.getByRole("region", { name: "Conversation" })
    .getByText("My name is John", { exact: true })).toBeVisible();

  const reopened = page.locator(".conversation-item").filter({ hasText: "My name is John" });
  await reopened.getByRole("button", { name: "Rename chat" }).click();
  await page.getByRole("textbox", { name: "Chat title" }).fill("Personal memory");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: /Personal memory/ })).toBeVisible();

  await page.getByRole("textbox", { name: "Search chats" }).fill("John");
  await expect(page.getByRole("button", { name: /Personal memory/ })).toBeVisible();
  await page.getByRole("button", { name: "Archive chat" }).click();
  await page.getByRole("button", { name: "Archived" }).click();
  await expect(page.getByRole("button", { name: /Personal memory/ })).toBeVisible();
  await page.getByRole("button", { name: "Unarchive chat" }).click();
  await page.getByRole("button", { name: "Active" }).click();

  const activeChat = page.locator(".conversation-item").filter({ hasText: "Personal memory" });
  await activeChat.getByRole("button", { name: "Delete chat" }).click();
  await activeChat.getByRole("button", { name: "Confirm delete chat" }).click();
  await expect(activeChat).toHaveCount(0);

  await page.getByRole("button", { name: /New chat/ }).click();
  await expect(page.locator(".conversation-item.selected")).toContainText("New chat");
  await expect(page.locator(".conversation-item")).toContainText("New chat");
});
