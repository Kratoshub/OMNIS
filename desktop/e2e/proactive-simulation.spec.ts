import { expect, test } from "@playwright/test";

const apiBase = "http://127.0.0.1:8001";

test("Persona 1 (Founder, Day 1 -> Day 12): Work Session Continuity ('What would you like to resume?'), Morning Briefing, 12-day inactive project nudge, and natural partner replies", async ({ page }) => {
  const userId = `proactive-founder-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // Day 1: Founder bootstraps core startup workflow in chat, then registers sibling InvestorDeck workspace
  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");
  await composer.fill("Help me build my startup");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.getByLabel("Unified Agentic Workflow")).toBeVisible({ timeout: 15_000 });

  const deckRes = await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "InvestorDeck" },
  });
  expect(deckRes.status()).toBe(201);
  const deckProj = (await deckRes.json()) as { id: string; name: string };

  // Fetch pending approvals from Attention Engine to backdate across synthetic 12-day span
  const attRes = await page.request.get(`${apiBase}/system/attention`, {
    params: { user_id: userId },
  });
  const attJson = (await attRes.json()) as {
    overdue_approvals: Array<{ id: string }>;
  };
  const approvalHours: Record<string, number> = {};
  for (const app of attJson.overdue_approvals ?? []) {
    approvalHours[app.id] = 28;
  }

  // Simulate Day 12: InvestorDeck untouched for 12 days, approval waiting 28h
  const simRes = await page.request.post(`${apiBase}/system/proactive/simulate-activity`, {
    data: {
      user_id: userId,
      project_days_ago: { [deckProj.id]: 12 },
      approval_hours_ago: approvalHours,
    },
  });
  expect(simRes.ok()).toBeTruthy();

  // Founder reopens OMNIS on Day 12
  await page.goto("/");

  // Phase 4: Work Session Continuity ("What would you like to resume?")
  const continuity = page.getByLabel("What would you like to resume?");
  await expect(continuity).toBeVisible();
  await expect(continuity).toContainText("LAST PROJECT");
  await expect(continuity).toContainText("Startup");
  await expect(continuity).toContainText("LAST MISSION");
  await expect(continuity).toContainText("Mission: Startup");
  await expect(continuity).toContainText("LAST CONVERSATION");
  await expect(continuity).toContainText("LAST EXECUTION (AWAITING_APPROVAL)");

  // Phase 3: Daily / Morning Briefing
  const briefing = page.getByLabel("Morning Briefing");
  await expect(briefing).toBeVisible();
  await expect(briefing).toContainText("Morning Briefing:");
  await expect(briefing).toContainText("InvestorDeck · Inactive for 12d");
  await expect(briefing).toContainText("Mission: Startup");

  // Phase 2: Contextual nudges surface blocked mission & 12-day inactive project
  const nudgeStrip = page.getByLabel("Proactive nudges");
  await expect(nudgeStrip).toBeVisible();
  await expect(nudgeStrip).toContainText("Mission 'Mission: Startup' is blocked by Approval");
  await expect(nudgeStrip).toContainText("You have not worked on InvestorDeck for 12 days.");

  // Natural executive-partner conversation in /chat
  await briefing.getByRole("link", { name: /Discuss briefing in chat/ }).click();
  await expect(page).toHaveURL(/\/chat\?ask=Give%20me%20my%20morning%20briefing/);
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Top priorities right now", {
    timeout: 15_000,
  });

  await page.getByLabel("Message OMNIS").fill("Why is my mission blocked?");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Live workspace & attention status", {
    timeout: 15_000,
  });
  await expect(page.locator(".message.assistant").last()).toContainText("Approval gate");
});

test("Persona 2 (Engineer, Multi-Day Overload): Attention Engine, strict priority ranking, zero notification spam (<= 3 nudges), and dismissible promotion", async ({ page }) => {
  const userId = `proactive-engineer-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // Create multiple projects, mission, tasks, approvals, habits, and repeated failures (10+ signals)
  const p1 = (await (await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "CoreBillingAPI" },
  })).json()) as { id: string };
  const p2 = (await (await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "LegacyAuthMigration" },
  })).json()) as { id: string };

  const mission = (await (await page.request.post(`${apiBase}/missions`, {
    data: { user_id: userId, title: "Zero-Downtime Billing v2", purpose: "Ship resilient Stripe webhooks" },
  })).json()) as { id: string };
  await page.request.post(`${apiBase}/missions/${mission.id}/goals`, {
    data: { user_id: userId, title: "Verify idempotency keys", description: "Prevent duplicate charges" },
  });

  // 2 pending terminal approvals
  const tPrev1 = (await (await page.request.post(`${apiBase}/terminal/preview`, {
    data: { user_id: userId, project_id: p1.id, command: ["python", "-m", "pytest"], timeout_seconds: 30 },
  })).json()) as { id: string };
  const tPrev2 = (await (await page.request.post(`${apiBase}/terminal/preview`, {
    data: { user_id: userId, project_id: p1.id, command: ["python", "--version"], timeout_seconds: 10 },
  })).json()) as { id: string };

  // 3 open tasks
  const taskIds: Record<string, number> = {};
  for (const [idx, title] of [
    "Audit webhook retry backoff",
    "Add dead-letter queue metrics",
    "Document rollback runbook",
  ].entries()) {
    const tRes = await page.request.post(`${apiBase}/tasks`, {
      data: { user_id: userId, title, description: title },
    });
    const tJson = (await tRes.json()) as { id: string };
    taskIds[tJson.id] = 4 + idx * 2;
  }

  // Personal workflow habit
  await page.request.put(`${apiBase}/system/profile/personal`, {
    data: {
      user_id: userId,
      key: "friday_bench",
      value: "run load benchmarks on Fridays",
      category: "workflow",
    },
  });

  // Backdate across 9 days + inject repeated execution failures
  await page.request.post(`${apiBase}/system/proactive/simulate-activity`, {
    data: {
      user_id: userId,
      project_days_ago: { [p2.id]: 9 },
      approval_hours_ago: { [tPrev1.id]: 18, [tPrev2.id]: 6 },
      task_days_ago: taskIds,
      repeated_failures: [
        { id: "fail-billing-1", command: "pytest tests/test_webhooks.py", state: "FAILED", exit_code: 1 },
        { id: "fail-billing-2", command: "pytest tests/test_webhooks.py", state: "FAILED", exit_code: 1 },
      ],
    },
  });

  await page.goto("/");

  // Verify NO notification spam: strictly capped at 3 nudges despite 9+ active signals
  const nudgeCards = page.locator(".nudge-strip .nudge-card");
  await expect(nudgeCards).toHaveCount(3);

  // Verify strict priority order: 2 critical blocking approvals first, then high-priority repeated failure
  await expect(nudgeCards.nth(0)).toContainText("Mission 'Zero-Downtime Billing v2' is blocked by Approval");
  await expect(nudgeCards.nth(1)).toContainText("Mission 'Zero-Downtime Billing v2' is blocked by Approval");
  await expect(nudgeCards.nth(2)).toContainText("Repeated failure detected in 'pytest tests/test_webhooks.py' (2 failed attempt(s)).");

  // Dismissing a top nudge cleanly removes it and promotes the next ranked item (9-day inactive project), keeping count == 3
  await nudgeCards.nth(0).getByRole("button", { name: /^Dismiss / }).click();
  await expect(nudgeCards).toHaveCount(3);
  await expect(page.getByLabel("Proactive nudges")).toContainText("You have not worked on LegacyAuthMigration for 9 days.");

  // Phase 5: Attention Engine surfaces all categorized diagnostics & recommendations
  const attention = page.getByLabel("Attention Engine");
  await expect(attention).toBeVisible();
  await expect(attention).toContainText("Unresolved approval");
  await expect(attention).toContainText("Repeated failure");
  await expect(attention).toContainText("Abandoned / Unfinished project");
  await expect(attention).toContainText("Stalled goal");
  await expect(attention).toContainText("Forgotten task");
});

test("Persona 3 (Student) & Persona 4 (Researcher): multi-day study/research habits, 5-day forgotten task detection, and natural intelligent partner dialogue", async ({ page }) => {
  const userId = `proactive-student-researcher-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // Create research project + task backdated 5 days
  const labProj = (await (await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "CausalInferencePaper" },
  })).json()) as { id: string };
  const studyTask = (await (await page.request.post(`${apiBase}/tasks`, {
    data: { user_id: userId, title: "Synthesize ablation table for Section 4", description: "Compare baseline vs counterfactual" },
  })).json()) as { id: string };

  await page.request.post(`${apiBase}/system/proactive/simulate-activity`, {
    data: {
      user_id: userId,
      project_days_ago: { [labProj.id]: 5 },
      task_days_ago: { [studyTask.id]: 5 },
    },
  });

  await page.goto("/chat");
  const composer = page.getByLabel("Message OMNIS");

  // Student/Researcher shares habits & goals naturally
  await composer.fill("My goal is to defend my thesis on causal ML. Every Friday I review experiment notes.");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText(
    "anchored that in your Personal Intelligence profile",
    { timeout: 15_000 },
  );

  // Ask natural partner question: "What should I focus on today?"
  await composer.fill("What should I focus on today?");
  await page.getByRole("button", { name: /Send/ }).click();
  const focusBubble = page.locator(".message.assistant").last();
  await expect(focusBubble).toContainText("Morning Briefing:", { timeout: 15_000 });
  await expect(focusBubble).toContainText("Synthesize ablation table for Section 4");

  // Ask natural conversational follow-up: "Thanks!"
  await composer.fill("Thanks!");
  await page.getByRole("button", { name: /Send/ }).click();
  await expect(page.locator(".message.assistant").last()).toContainText("Glad to help.", {
    timeout: 15_000,
  });

  // Verify Dashboard reflects recurring behavior + 5-day forgotten task + 5-day inactive research repo
  await page.goto("/");
  const attention = page.getByLabel("Attention Engine");
  await expect(attention).toContainText("You have not worked on CausalInferencePaper for 5 days.");
  await expect(attention).toContainText("Forgotten task 'Synthesize ablation table for Section 4' has been open for 5 days.");
  await expect(attention).toContainText("review experiment notes");
});

test("OS Tray Morning Wakeup, 3-day Nudge Snoozing, Automated Watcher Activity Inference, and Next-Gen Animated World Awareness Multi-Tab Reader", async ({ page }) => {
  const userId = `proactive-nextgen-${Date.now()}`;
  await page.addInitScript((id) => {
    localStorage.setItem("omnis.user_id", id);
    localStorage.setItem("omnis.onboarding_dismissed", "1");
  }, userId);

  // Create a 7-day inactive project and verify Snooze 3d + Morning Wakeup preview
  const repo = (await (await page.request.post(`${apiBase}/projects`, {
    data: { user_id: userId, name: "QuantumCompiler" },
  })).json()) as { id: string; root_path: string };

  await page.request.post(`${apiBase}/system/proactive/simulate-activity`, {
    data: { user_id: userId, project_days_ago: { [repo.id]: 7 } },
  });

  await page.goto("/");
  const nudgeStrip = page.getByLabel("Proactive nudges");
  await expect(nudgeStrip).toContainText("You have not worked on QuantumCompiler for 7 days.");

  // Configure OS Morning Wakeup & preview tray digest
  const wakeupRegion = page.getByRole("region", { name: "Desktop Morning Wakeup" });
  await expect(wakeupRegion).toBeVisible();
  await wakeupRegion.getByLabel("Enable morning tray digest").check();
  await wakeupRegion.getByLabel("Morning wakeup time").fill("07:45");
  await wakeupRegion.getByRole("button", { name: "Preview tray digest" }).click();
  await expect(wakeupRegion).toContainText("Digest ready: Morning Briefing:");

  // Snooze nudge for 3 days and verify it disappears across reload
  await nudgeStrip.getByRole("button", { name: /Snooze .* for 3 days/ }).click();
  await expect(page.locator(".nudge-strip")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".nudge-strip")).toHaveCount(0);

  // Navigate to World Awareness and test the Next-Gen Animated Multi-Tab Reader
  await page.route("**/world-awareness?*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        status: "AVAILABLE",
        last_sync: "2026-11-27T08:00:00Z",
        topics: {
          ai: [
            {
              id: "sig-ai-1",
              topic: "ai",
              title: "Local Speculative Decoding Cuts Reasoning Latency by 2.8x",
              summary: "New draft-verifier scheduling reduces local token latency without accuracy loss on 8B–14B models.",
              source: "arXiv Systems",
              link: "https://example.org/speculative-decoding",
              timestamp: "2026-11-27T07:30:00Z",
              confidence: 0.88,
              relevance: 0.92,
              verification: { verification_result: "verified" },
              verification_status: "verified",
            },
            {
              id: "sig-ai-2",
              topic: "ai",
              title: "SQLite Vector Quantization Benchmarks Released",
              summary: "Compact binary quantization enables sub-5ms hybrid lexical-vector retrieval on desktop NVMe.",
              source: "Systems Weekly",
              link: "https://example.org/sqlite-quant",
              timestamp: "2026-11-27T06:15:00Z",
              confidence: 0.76,
              relevance: 0.81,
              verification: { verification_result: "source_reported" },
              verification_status: "source_reported",
            },
          ],
          technology: [],
          research: [],
          open_source: [],
          cybersecurity: [],
        },
        items: [
          {
            id: "sig-ai-1",
            topic: "ai",
            title: "Local Speculative Decoding Cuts Reasoning Latency by 2.8x",
            summary: "New draft-verifier scheduling reduces local token latency without accuracy loss on 8B–14B models.",
            source: "arXiv Systems",
            link: "https://example.org/speculative-decoding",
            timestamp: "2026-11-27T07:30:00Z",
            confidence: 0.88,
            relevance: 0.92,
            verification_status: "verified",
          },
          {
            id: "sig-ai-2",
            topic: "ai",
            title: "SQLite Vector Quantization Benchmarks Released",
            summary: "Compact binary quantization enables sub-5ms hybrid lexical-vector retrieval on desktop NVMe.",
            source: "Systems Weekly",
            link: "https://example.org/sqlite-quant",
            timestamp: "2026-11-27T06:15:00Z",
            confidence: 0.76,
            relevance: 0.81,
            verification_status: "source_reported",
          },
        ],
        insights: [
          {
            id: "ins-1",
            event_id: "sig-ai-1",
            topic: "ai",
            title: "Local Speculative Decoding Cuts Reasoning Latency by 2.8x",
            summary: "Draft-verifier scheduling reduces local latency.",
            source: "arXiv Systems",
            link: "https://example.org/speculative-decoding",
            timestamp: "2026-11-27T07:30:00Z",
            confidence: 0.88,
            relevance: 0.92,
            insight: "Directly accelerates OMNIS complexity-gated cascade inference on 14B reasoning tiers.",
            recommendation: "Benchmark speculative draft pairing on Ollama cascade",
            recommendation_reason: "Matches local inference architecture.",
            risk_assessment: "Minimal memory overhead (+1.1 GB VRAM).",
            opportunity_assessment: "Faster verification passes in local coding workflows.",
            personal_relevance: "Aligns with local AI systems performance.",
          },
        ],
        mission_relevant: [],
        recommendations: [],
        personal_relevance: [],
        project_impact: [],
      }),
    });
  });

  await page.goto("/world");
  await page.getByRole("button", { name: /Local Speculative Decoding Cuts Reasoning Latency/ }).first().click();

  // Verify Next-Gen Intelligence Reader opens with animated tabs and lenses
  const reader = page.getByRole("dialog", { name: "Next-Gen Intelligence Reader" });
  await expect(reader).toBeVisible();
  await expect(reader).toContainText("Epistemic Confidence");
  await expect(reader).toContainText("88%");
  await expect(reader).toContainText("Directly accelerates OMNIS complexity-gated cascade inference");

  // Switch between animated lenses: Mission & Code Impact -> Trust & Provenance
  await reader.getByRole("tab", { name: "Mission & Code Impact" }).click();
  await expect(reader).toContainText("Benchmark speculative draft pairing on Ollama cascade");
  await reader.getByRole("tab", { name: "Trust & Provenance" }).click();
  await expect(reader).toContainText("arXiv Systems");

  // Cycle to Next report -> opens second browser-style tab in the tab strip
  await reader.getByRole("button", { name: "Next signal" }).click();
  await expect(reader.getByRole("tablist", { name: "Open intelligence tabs" }).getByRole("tab")).toHaveCount(2);
  await expect(reader).toContainText("SQLite Vector Quantization Benchmarks Released");

  // Minimize to docked tab bar and reopen
  await reader.getByRole("button", { name: "Close intelligence reader" }).click();
  await expect(reader).toHaveCount(0);
  const dockedBar = page.getByLabel("Minimized intelligence tabs");
  await expect(dockedBar).toContainText("OPEN INTELLIGENCE TABS (2)");
  await dockedBar.getByRole("button", { name: /Local Speculative Decoding/ }).click();
  await expect(page.getByRole("dialog", { name: "Next-Gen Intelligence Reader" })).toBeVisible();
});
