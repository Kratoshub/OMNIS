import { expect, test } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const apiBase = "http://127.0.0.1:8001";

test("Personal Intelligence Operating System Converse Brain: Phase 1–7 Real-Life Multi-Source Simulation", async ({
  page,
}) => {
  test.setTimeout(90_000);
  const userId = `converse-os-${Date.now()}`;

  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // 1. Authenticate user's Google Workspace (OAuth 2.0 PKCE against local mock Google Cloud server)
  await page.request.put(`${apiBase}/system/google/config`, {
    data: {
      user_id: userId,
      client_secret_json: JSON.stringify({
        installed: {
          client_id: "888222-converse-os.apps.googleusercontent.com",
          client_secret: "GOCSPX-converse-os-secret",
        },
      }),
      maps_api_key: "AIzaSyConverseLiveKey",
      home_address: "Marina District, San Francisco",
      work_address: "SoMa Tech Center, San Francisco",
    },
  });
  const oauthStartRes = await page.request.post(`${apiBase}/system/google/oauth/start`, {
    data: { user_id: userId },
  });
  expect(oauthStartRes.ok()).toBeTruthy();
  const oauthStart = (await oauthStartRes.json()) as { authorize_url: string; state: string };
  const cbRes = await page.request.get(
    `${apiBase}/system/google/oauth/callback?code=4/0AeanConverseLive&state=${encodeURIComponent(oauthStart.state)}`,
  );
  expect(cbRes.ok()).toBeTruthy();

  // Create a dedicated live Calendar event so parallel specs mutating default seed events cannot collide
  const startIso = new Date(Date.now() + 45 * 60_000).toISOString();
  await page.request.post(`${apiBase}/system/google/calendar/events`, {
    data: {
      user_id: userId,
      title: "Board Strategy Sync — Converse OS",
      start_iso: startIso,
      duration_minutes: 45,
      location: "SoMa Tech Center, San Francisco",
    },
  });

  // 2. Seed rich OS environment:
  //    - Stale Project Alpha (untouched for 10 days)
  //    - Active Project "Omnis Kernel" with external file change + architecture graph refresh
  //    - Active Mission "Personal Intelligence OS v2"
  //    - Open Task + Pending Plan Approval
  const alphaRes = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "Project Alpha" },
  });
  const projAlpha = (await alphaRes.json()) as { id: string; root_path: string };

  const kernelRes = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "Omnis Kernel" },
  });
  const projKernel = (await kernelRes.json()) as { id: string; root_path: string };

  // Baseline watcher scan, then external file edit + rescan to trigger external change & graph refresh observation
  writeFileSync(join(projKernel.root_path, "router.py"), "def route():\n    return 'v1'\n", "utf-8");
  await page.request.post(`${apiBase}/system/watcher/scan`, {
    data: { user_id: userId, project_id: projKernel.id },
  });
  writeFileSync(
    join(projKernel.root_path, "router.py"),
    "def route():\n    return 'v2'\n\ndef rank_sources():\n    return 16\n",
    "utf-8",
  );
  const scanRes = await page.request.post(`${apiBase}/system/watcher/scan`, {
    data: { user_id: userId, project_id: projKernel.id },
  });
  expect(((await scanRes.json()) as { changes_detected: number }).changes_detected).toBeGreaterThanOrEqual(1);

  // Backdate Project Alpha by 10 days
  await page.request.post(`${apiBase}/system/proactive/simulate-activity`, {
    data: { user_id: userId, project_days_ago: { [projAlpha.id]: 10 } },
  });

  // Active Mission + Goal + Milestone
  const missionRes = await page.request.post(`${apiBase}/missions`, {
    data: {
      user_id: userId,
      title: "Personal Intelligence OS v2",
      purpose: "Unify email, calendar, projects, missions, approvals, and memory inside Converse",
    },
  });
  const mission = (await missionRes.json()) as { id: string };
  const goalRes = await page.request.post(`${apiBase}/missions/${mission.id}/goals`, {
    data: { user_id: userId, title: "Ship 16-source Context Router" },
  });
  const goal = (await goalRes.json()) as { id: string };
  await page.request.post(`${apiBase}/missions/${mission.id}/goals/${goal.id}/milestones`, {
    data: { user_id: userId, title: "Verify real-time Gmail and Calendar pull in chat" },
  });

  // Open Task + Pending Plan Approval
  await page.request.post(`${apiBase}/tasks`, {
    data: { user_id: userId, title: "Finalize executive partner demo script" },
  });
  const planRes = await page.request.post(`${apiBase}/plans`, {
    data: {
      user_id: userId,
      project_id: projKernel.id,
      goal: "Approve Converse Production Cutover",
      steps: ["Run smoke checks", "Promote build"],
    },
  });
  const plan = (await planRes.json()) as { id: string };
  await page.request.post(`${apiBase}/plans/${plan.id}/submit`, { data: { user_id: userId } });

  // Set Omnis Kernel as active project in localStorage so Converse knows active workspace context
  await page.addInitScript((pid) => {
    localStorage.setItem("omnis.active_project_id", pid);
  }, projKernel.id);

  // 3. Open Converse (/chat) and verify Phase 6 Dismissible Proactive Assistant Observations
  await page.goto("/chat");
  const obsStrip = page.getByRole("region", { name: "Proactive observations" });
  await expect(obsStrip).toBeVisible({ timeout: 15_000 });
  await expect(obsStrip).toContainText(/pending approval/i);
  await expect(obsStrip).toContainText(/Project Alpha has not been updated in 10 days/i);
  await expect(obsStrip).toContainText(/changed externally/i);

  // Dismiss the pending-approval observation and verify persistence across reload
  const dismissResp = page.waitForResponse(
    (res) => res.url().includes("/system/conversation/observations/") && res.url().includes("/dismiss"),
  );
  await obsStrip.getByRole("button", { name: /Dismiss observation:.*pending approval/i }).click();
  await dismissResp;
  await expect(obsStrip).not.toContainText(/pending approval/i);
  await page.reload();
  await expect(page.getByRole("region", { name: "Proactive observations" })).not.toContainText(/pending approval/i);
  await expect(page.getByRole("region", { name: "Proactive observations" })).toContainText(
    /Project Alpha has not been updated in 10 days/i,
  );

  // Helper to ask a question in Converse and verify both content + source routing telemetry
  const askConverse = async (
    turnIndex: number,
    prompt: string,
    expectedReplySnippet: string | RegExp,
    expectedIntentLabel: string,
    expectedSourceLabel: string,
  ) => {
    const composer = page.getByLabel("Message OMNIS");
    await composer.fill(prompt);
    await page.getByRole("button", { name: /^Send/ }).click();

    const assistantTurn = page.locator(".message.assistant").nth(turnIndex);
    await expect(assistantTurn).toContainText(expectedReplySnippet, { timeout: 15_000 });

    const routingRow = assistantTurn.getByLabel("Conversational routing");
    await expect(routingRow).toBeVisible({ timeout: 10_000 });
    await expect(routingRow).toContainText(`Intent: ${expectedIntentLabel}`);
    await expect(routingRow).toContainText(expectedSourceLabel);
    return assistantTurn;
  };

  // Turn 0 — Email Question: "Do I have any new emails?" (live Gmail refresh!)
  const emailTurn = await askConverse(
    0,
    "Do I have any new emails?",
    "Action Required: Production Rollout Signoff",
    "Email",
    "Email",
  );
  await expect(emailTurn.getByLabel("Conversational routing")).toContainText("Live refreshed: email");

  // Turn 1 — Calendar Question: "What meetings do I have today?" (live Calendar refresh + Commute ETA!)
  const calTurn = await askConverse(
    1,
    "What meetings do I have today?",
    "Board Strategy Sync — Converse OS",
    "Calendar",
    "Calendar",
  );
  await expect(calTurn).toContainText("Commute ETA");
  await expect(calTurn.getByLabel("Conversational routing")).toContainText("Live refreshed: calendar");

  // Turn 2 — Task Question: "What tasks are open?"
  await askConverse(
    2,
    "What tasks are open?",
    "Finalize executive partner demo script",
    "Tasks",
    "Tasks",
  );

  // Turn 3 — Approval Question: "Any approvals waiting for me?"
  await askConverse(
    3,
    "Any approvals waiting for me?",
    "Approve Converse Production Cutover",
    "Approvals",
    "Approvals",
  );

  // Turn 4 — Project Question: "What project needs attention?"
  await askConverse(
    4,
    "What project needs attention?",
    /Project Alpha.*10d/s,
    "Projects",
    "Current Project",
  );

  // Turn 5 — OS State Question: "What is my active mission?"
  await askConverse(
    5,
    "What is my active mission?",
    "Personal Intelligence OS v2",
    "OS State",
    "Active Mission",
  );

  // Turn 6 — Self-Aware Conversation (Phase 5): "What is happening right now?"
  const nowTurn = await askConverse(
    6,
    "What is happening right now?",
    "Live OMNIS Operating State",
    "OS State",
    "OS State",
  );
  await expect(nowTurn).toContainText("Omnis Kernel");
  await expect(nowTurn).toContainText("Personal Intelligence OS v2");
  await expect(nowTurn).toContainText("Approve Converse Production Cutover");
  await expect(nowTurn).toContainText("changed externally");

  // Turn 7 — Temporal Recall Question: "What did I work on yesterday?"
  await askConverse(
    7,
    "What did I work on yesterday?",
    /Omnis Kernel|Finalize executive partner demo script/,
    "Memory Recall",
    "Memory",
  );

  // Turn 8 — Holistic Mixed Context Question: "What should I prioritize today?"
  const focusTurn = await askConverse(
    8,
    "What should I prioritize today?",
    "Personal Intelligence OS v2",
    "Mixed Query",
    "Active Mission",
  );
  await expect(focusTurn).toContainText("Approve Converse Production Cutover");

  // 4. Verify Context Engine Panel -> "OS Brain" tab displays live OmnisStateModel & Routing Decisions
  await page.getByRole("tab", { name: "OS Brain" }).click();
  const brainPanel = page.getByLabel("OMNIS OS Brain State");
  await expect(brainPanel).toBeVisible();
  await expect(brainPanel.getByLabel("Recent Files")).toContainText("router.py");
  await expect(brainPanel.getByLabel("Recent Routing Decisions")).toContainText("mixed_query");

  // 5. Verify SQLite conversation_routing_log persisted all 9 conversational routing decisions
  const logsRes = await page.request.get(`${apiBase}/system/conversation/routing`, {
    params: { user_id: userId, limit: "20" },
  });
  expect(logsRes.ok()).toBeTruthy();
  const logs = (await logsRes.json()) as Array<{ question_type: string; queried_sources: string[] }>;
  expect(logs.length).toBeGreaterThanOrEqual(9);
  const loggedTypes = new Set(logs.map((l) => l.question_type));
  for (const expected of ["email", "calendar", "tasks", "approvals", "projects", "os_state", "memory_recall", "mixed_query"]) {
    expect(loggedTypes.has(expected)).toBe(true);
  }
});

test("World-Class Converse Upgrades: Semantic Disambiguation, Cross-Source Entity Prep ('Maya'), and Inline Action Execution Cards inside Chat Bubbles", async ({
  page,
}) => {
  test.setTimeout(90_000);
  const userId = `converse-worldclass-${Date.now()}`;

  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // 1. Sign into Google OAuth PKCE against local mock Google Cloud server
  await page.request.put(`${apiBase}/system/google/config`, {
    data: {
      user_id: userId,
      client_secret_json: JSON.stringify({
        installed: {
          client_id: "999333-worldclass.apps.googleusercontent.com",
          client_secret: "GOCSPX-worldclass-secret",
        },
      }),
      maps_api_key: "AIzaSyWorldClassMapsKey",
      home_address: "Marina District, San Francisco",
      work_address: "SoMa Tech Center, San Francisco",
    },
  });
  const oauthStart = (await (
    await page.request.post(`${apiBase}/system/google/oauth/start`, { data: { user_id: userId } })
  ).json()) as { state: string };
  await page.request.get(
    `${apiBase}/system/google/oauth/callback?code=4/0AeanWorldClass&state=${encodeURIComponent(oauthStart.state)}`,
  );

  // Create a dedicated Calendar call with Maya + a dedicated Google Doc + Project + Mission + Task + Plan Approval
  const startIso = new Date(Date.now() + 50 * 60_000).toISOString();
  await page.request.post(`${apiBase}/system/google/calendar/events`, {
    data: {
      user_id: userId,
      title: "Friday Series A Call with Maya",
      start_iso: startIso,
      duration_minutes: 45,
      location: "SoMa Tech Center, San Francisco",
      attendees: ["maya@sequoia.example"],
    },
  });
  await page.request.post(`${apiBase}/system/google/drive/docs`, {
    data: {
      user_id: userId,
      title: "OMNIS Series A Partner Memo — Maya",
      content: "Key metrics and rollout milestones for Maya.",
    },
  });

  const proj = (await (
    await page.request.post(`${apiBase}/projects`, { data: { user_id: userId, name: "Omnis Series A" } })
  ).json()) as { id: string };
  await page.request.post(`${apiBase}/missions`, {
    data: {
      user_id: userId,
      title: "Close Series A with Maya",
      purpose: "Deliver production rollout signoff and architecture review",
    },
  });
  await page.request.post(`${apiBase}/tasks`, {
    data: {
      user_id: userId,
      title: "Send updated rollout metrics to Maya",
      description: "Include latency benchmarks",
    },
  });
  const plan = (await (
    await page.request.post(`${apiBase}/plans`, {
      data: {
        user_id: userId,
        project_id: proj.id,
        goal: "Approve Production Rollout Checklist",
        steps: ["Verify metrics", "Sign off"],
      },
    })
  ).json()) as { id: string };
  await page.request.post(`${apiBase}/plans/${plan.id}/submit`, { data: { user_id: userId } });

  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");

  // 2. Subtle Implicit Query (Semantic + Entity Disambiguation): "Did Maya get back to me about Friday?"
  await composer.fill("Did Maya get back to me about Friday?");
  await page.getByRole("button", { name: /^Send/ }).click();

  const turn0 = page.locator(".message.assistant").nth(0);
  await expect(turn0).toContainText("Action Required: Production Rollout Signoff", { timeout: 15_000 });
  const routing0 = turn0.getByLabel("Conversational routing");
  await expect(routing0).toContainText("Intent: Mixed Query");
  await expect(routing0).toContainText("Router: semantic entity hybrid");
  await expect(routing0).toContainText("Entity Graph: Maya");

  // Execute Inline Approval-Gated Gmail Reply directly inside the chat bubble!
  const deck0 = turn0.getByLabel("Inline OS actions");
  await expect(deck0).toBeVisible();
  await deck0.getByRole("button", { name: "Reply Inline" }).first().click();
  const replyTextarea = deck0.getByLabel(/Reply body to maya@sequoia\.example/i);
  await replyTextarea.fill("Hi Maya, production rollout checklist is signed off for our Friday call!");
  await deck0.getByRole("button", { name: "Stage Reply (Requires Approval)" }).click();

  // Verify strict human approval gate before real Gmail send
  await expect(deck0).toContainText("Awaiting Approval");
  await deck0.getByRole("button", { name: "Approve & Send" }).click();
  await expect(deck0).toContainText("Sent via Gmail", { timeout: 10_000 });

  // 3. Cross-Source Entity Graph Call Prep: "Prep me for my call with Maya"
  await composer.fill("Prep me for my call with Maya");
  await page.getByRole("button", { name: /^Send/ }).click();

  const turn1 = page.locator(".message.assistant").nth(1);
  await expect(turn1).toContainText("Cross-Source Briefing: Maya", { timeout: 15_000 });
  // Verify all 4+ linked domains pulled automatically: Gmail + Calendar + Drive Docs + OMNIS Missions + Tasks!
  await expect(turn1).toContainText("Action Required: Production Rollout Signoff");
  await expect(turn1).toContainText("Friday Series A Call with Maya");
  await expect(turn1).toContainText("OMNIS Series A Partner Memo — Maya");
  await expect(turn1).toContainText("Close Series A with Maya");
  await expect(turn1).toContainText("Send updated rollout metrics to Maya");

  // Execute Inline Plan Approval & Inline Task Completion directly inside Turn 1's chat bubble!
  const deck1 = turn1.getByLabel("Inline OS actions");
  await expect(deck1).toBeVisible();
  await deck1.getByRole("button", { name: "Approve" }).first().click();
  await expect(deck1).toContainText("Approved", { timeout: 10_000 });

  await deck1.getByRole("button", { name: "Complete Task" }).first().click();
  await expect(deck1).toContainText("Completed", { timeout: 10_000 });

  // 4. Verify Person & Project Graph in OS Brain Inspector tab
  await page.getByRole("tab", { name: "OS Brain" }).click();
  const entityBlock = page.getByLabel("OMNIS OS Brain State").getByLabel("Cross-Source Entity Graph");
  await expect(entityBlock).toBeVisible();
  await expect(entityBlock).toContainText("Maya");
});
