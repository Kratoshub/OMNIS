# OMNIS Failure Log

Audit started: 2026-11-05  
Scope: initial quality audit plus the chaos-test pass recorded below. This is not a full sign-off: open findings identify missing functionality or scenarios that still need end-to-end verification.

## OQ-001 — Generic artifact incorrectly verified an unsupported repository claim

- **ID:** OQ-001
- **Component:** Verification Agent
- **Category:** Truthfulness / Verification
- **Description:** A symbol reference was sufficient for the agent to label an unrelated behavioral claim as verified.
- **Severity:** High
- **Steps To Reproduce:** Call `validate_repository_claim("AuthService deletes every user record", [{"kind": "symbol", "name": "AuthService", "file_path": "auth.py"}])`.
- **Expected Behavior:** Return `insufficient_evidence` unless the evidence explicitly supports the exact claim.
- **Actual Behavior:** The report returned `verified` with low risk.
- **Root Cause:** The deterministic checks verified only that evidence existed and that a repository artifact was present; they did not associate evidence with the claim.
- **Fix:** Added a claim-support check requiring exact claim coverage (each non-empty claim line must be explicitly present in an evidence item's `claim` field). Missing coverage is high risk.
- **Verification:** Closed. Regression test added; focused verification tests pass.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-002 — Unrelated evidence authorized a factual answer

- **ID:** OQ-002
- **Component:** Truthfulness Service
- **Category:** Truthfulness
- **Description:** A high-confidence answer could pass the response gate when any unrelated memory made the evidence count nonzero.
- **Severity:** High
- **Steps To Reproduce:** Enforce the answer “You work for Acme” for “What company do I work for?” with a single memory saying “The weather was sunny yesterday” and confidence `0.95`.
- **Expected Behavior:** Return `INSUFFICIENT_EVIDENCE` unless claim verification passes.
- **Actual Behavior:** Before the fix, the response remained `ANSWERED`.
- **Root Cause:** The gate considered only evidence count and confidence; it did not require a successful claim verification result.
- **Fix:** Factual answers now require a low-risk `verified` result or a positive verification from the trusted identity registry. Greetings and non-claim requests remain allowed.
- **Verification:** Closed for the reproduced case. Regression test passes. Broader claim-to-source coverage remains tracked in OQ-005.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-003 — Verified identity answer lost its evidence during aggregation

- **ID:** OQ-003
- **Component:** Evidence Engine / Conversation Pipeline
- **Category:** Truthfulness / User Experience
- **Description:** The deterministic answer to “Who created you?” was changed to `INSUFFICIENT_EVIDENCE` by the coordinator.
- **Severity:** Medium
- **Steps To Reproduce:** Configure the identity registry and ask “Who created you?” through `OmnisAgent.handle`.
- **Expected Behavior:** Answer from the authoritative identity registry and retain that provenance in the response.
- **Actual Behavior:** The pipeline created the identity answer, but evidence aggregation counted zero records and the truthfulness gate replaced it.
- **Root Cause:** `EvidenceEngine` did not recognize the identity-registry response shape as evidence.
- **Fix:** Added an identity-registry evidence record when a response carries the trusted identity source marker.
- **Verification:** Closed. Integration regression test confirms the answer includes the creator and passes the gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-004 — Risk-bearing world item could be labeled verified

- **ID:** OQ-004
- **Component:** World Awareness
- **Category:** Verification / World Awareness
- **Description:** `_build_item` rejected only `insufficient_evidence`; a `verified_with_risk` report could still create an item with `verification_status="verified"`.
- **Severity:** High
- **Steps To Reproduce:** Build an item with a verification report whose result is `verified_with_risk` and risk is `medium`.
- **Expected Behavior:** Do not publish an item as verified unless verification is fully passed with low risk.
- **Actual Behavior:** The item was accepted and labeled verified.
- **Root Cause:** World-awareness ingestion checked one failure label instead of requiring a fully verified, low-risk report.
- **Fix:** World items now require `verification_result == "verified"` and `risk_level == "low"`. Each batch claim is attached to its corresponding source evidence for claim-level checking.
- **Verification:** Closed for the reproduced report shape. Regression test passes. The later OQ-007 fix additionally distinguishes a source assessment from independent corroboration.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-005 — Normal factual questions lacked claim-level verification evidence

- **ID:** OQ-005
- **Component:** Conversation Pipeline / Repository Intelligence
- **Category:** Truthfulness / Repository Intelligence / User Experience
- **Description:** The normal question-answer path does not call the Verification Agent for question responses and does not provide claim-linked evidence. After OQ-002's fail-closed change, non-identity factual answers without a verified claim result are blocked.
- **Severity:** High
- **Steps To Reproduce:** Ask a repository-specific factual question, such as “Where is AuthService?”, with an indexed repository and inspect the response verification metadata.
- **Expected Behavior:** Return a concise answer grounded in the matching symbol/file evidence, or return `INSUFFICIENT EVIDENCE` when that evidence is absent.
- **Actual Behavior:** The question path returns no claim-level verification result; the strict gate therefore returns `INSUFFICIENT_EVIDENCE`, even when relevant context may exist.
- **Root Cause:** Evidence retrieval, answer generation, verification, and response gating are not connected through a claim-to-source contract.
- **Fix:** Added ordered retrieval across the knowledge graph, memories, missions, repository index, and world awareness before answer generation. Retrieved records carry claim text and provenance into verification; responses retain retrieval telemetry. The existing fail-closed truthfulness gate remains enabled. Retrieval source errors are recorded separately from no-match results and do not prevent searching later sources.
- **Verification:** Closed for the normal question path: integration regression confirms retrieved memory evidence reaches generation and verification, and the supported factual answer passes the truthfulness gate. Retrieval and telemetry regressions cover source ordering, ranking, no-match versus error, and persisted metric aggregation. Coverage, recall, and precision are explicitly labeled ranking-based estimates using token overlap; they are not ground-truth accuracy measurements. OMNIS self-repository acceptance scenarios remain open under OQ-009.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-006 — Mission Center and Repairs lacked dedicated views

- **ID:** OQ-006
- **Component:** Desktop navigation and pages
- **Category:** User Experience / UI Coverage
- **Description:** “MISSION CENTER” is a navigation grouping, not a mission dashboard; its “Goals” link opens the generic task queue. The `/repairs` route renders the execution monitor, which only displays terminal runs.
- **Severity:** Medium
- **Steps To Reproduce:** Open Goals from the Mission Center, then open Repairs from Actions.
- **Expected Behavior:** Mission Center shows mission progress, goals, milestones, bottlenecks, recommendations and mission relationships; Repairs shows repair history, suggestions and verification outcomes.
- **Actual Behavior:** Before the fix, Goals opened `TasksPage`; Repairs opened `MonitorPage`.
- **Root Cause:** No dedicated mission-center or repair-history page is wired to the existing backend APIs.
- **Fix:** Added a dedicated Mission Center route with mission selection/creation, goal and milestone lifecycle controls, progress, bottleneck, and next-action summaries. Added a Repairs page backed by project-scoped repair history, with status/confidence display and explicit empty, loading, and error states. The Mission Center navigation now targets `/missions`.
- **Verification:** Closed. Mission milestone API and snapshot integration tests pass; desktop route/empty-state and API contract tests pass. Desktop test and production build are run in the current audit pass.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-007 — World-awareness source credibility and duplicate detection were not established

- **ID:** OQ-007
- **Component:** World Awareness
- **Category:** World Awareness / Data Quality
- **Description:** Ingestion used one verification report for a batch of RSS candidates, while duplicate detection was based on exact link equality. A source's own feed text could be mistaken for independent confirmation.
- **Severity:** High
- **Steps To Reproduce:** Feed equivalent stories with different URLs, or feed a candidate from a source whose article content is not present in the feed; inspect saved items and verification labels.
- **Expected Behavior:** Validate configured-source provenance and each item independently; detect duplicate stories beyond exact URL matches; explain confidence and verification basis without implying single-source claims are corroborated.
- **Actual Behavior:** Before the fix, candidates shared a batch report and same-story/different-URL items could be stored as verified.
- **Root Cause:** Feed metadata and a shared batch-level verifier were used as claim verification, and exact URL equality was the only duplicate check.
- **Fix:** Each candidate now gets an individual source assessment. Feed endpoints must be HTTPS, story links must be public HTTPS URLs, normalized story titles and canonicalized links are deduplicated, and stored items are explicitly `source_reported` with `independent_corroboration=false`. Single-source confidence is capped at 0.55. Existing saved “verified” world-insight rows are conservatively downgraded during database initialization; the UI no longer shows synthetic sync progress or labels source reports independently verified.
- **Verification:** Closed for configured RSS-source provenance, per-item assessment, normalized duplicate handling, and conservative labels. Deterministic fixtures confirm two differently linked copies produce one source-reported item, a second sync adds no duplicate, confidence remains capped, and HTTP story links are rejected. Live feeds and independent multi-source corroboration are not part of this fix.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-008 — Repair classifier missed requested error families

- **ID:** OQ-008
- **Component:** Self-Repair
- **Category:** Repair / Error Classification
- **Description:** Syntax errors, import errors, and invalid configuration errors were classified as `unknown` and produced no targeted suggestions.
- **Severity:** Medium
- **Steps To Reproduce:** Classify `SyntaxError: invalid syntax`, `ImportError: cannot import name AuthService`, and `invalid configuration value`.
- **Expected Behavior:** Identify the error family and return a bounded, relevant repair suggestion.
- **Actual Behavior:** All three were `unknown`.
- **Root Cause:** The classifier and suggestion table had no syntax, import, or configuration categories.
- **Fix:** Added those error categories and conservative, non-executing suggestions.
- **Verification:** Closed for these cases; regression tests assert category and suggestion availability. Runtime retry/rollback workflows still need end-to-end testing.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-009 — Requested relationship and repository acceptance scenarios lack full coverage

- **ID:** OQ-009
- **Component:** Memory / Mission Engine / Consciousness / Knowledge Graph / Repository Intelligence
- **Category:** Test Coverage
- **Description:** The audit initially lacked evidence for 100+ memory retrieval, graph relationship integrity, milestone handling, and repository caller/impact questions.
- **Severity:** Medium
- **Steps To Reproduce:** Review `tests/test_knowledge_graph.py`, `tests/test_missions.py`, and `tests/test_repository_intelligence.py`; compare the recorded acceptance assertions with the requested graph, milestone, and self-repository behaviors.
- **Expected Behavior:** Graph relationships connect valid, user-scoped entities; repository questions include semantic caller edges and return only labeled callers and related files.
- **Actual Behavior:** The repository-question context used file-dependency edges but omitted indexed semantic call/reference edges. Comprehensive graph projection had not exercised repository file entities and raised a keyword collision when it did.
- **Root Cause:** Semantic repository edges were not normalized into the question engine's context, and the graph file projection passed `kind` both positionally and as metadata.
- **Fix:** Added normalized semantic call/reference edges to repository question context, renamed file metadata to `file_kind`, and added deterministic cross-domain graph plus labeled caller fixtures. The graph fixture covers mission, goal, milestone, project, task, memory, insight, pattern, preference, world event/topic, repository file/symbol/test, dependency, and explicit knowledge relationships, and checks every edge endpoint exists.
- **Verification:** Closed. `tests/test_knowledge_graph.py` and `tests/test_repository_intelligence.py` pass (5 tests); the repository acceptance fixture asserts the exact caller files/symbols and excludes an unrelated file. These fixtures verify representative relationships and caller retrieval, not repository-wide accuracy; no accuracy score is claimed without a larger labeled corpus.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## OQ-010 — Companion actions remain unimplemented; native assistive-technology validation remains open

- **ID:** OQ-010
- **Component:** Desktop / Companion Preparation
- **Category:** Architecture / Accessibility / Performance
- **Description:** Companion actions (open file/folder, launch app, sleep, shutdown, voice, context-aware automation) are intentionally not implemented. Browser accessibility and motion checks have been performed, but native screen-reader announcements and low-end-device performance have not been validated.
- **Severity:** Medium
- **Steps To Reproduce:** Inspect desktop motion behavior with reduced motion enabled and disabled; trace each proposed companion action through authorization, approval, execution, audit and cancellation boundaries.
- **Expected Behavior:** Repository graph nodes are keyboard operable and named; reduced-motion mode removes spatial/blur movement; any future companion action has explicit least privilege, confirmation for destructive/system actions, auditability, and cancellation.
- **Actual Behavior:** The previous graph keyboard and reduced-motion defects are fixed. In this follow-up, the browser control-label scan found no unnamed controls on ten audited routes, reduced-motion page transitions exposed opacity-only animation, and the sampled animation interval stayed below 32 ms. No current control-label or motion defect was reproduced. Native screen-reader announcements, low-end-device performance, and companion actions remain unverified or unimplemented.
- **Root Cause:** The SVG graph exposed a button role without keyboard activation, and page transitions used decorative motion without a reduced-motion-specific audit.
- **Fix:** Companion implementation remains intentionally out of scope. Readiness constraints are documented: **Open File** needs user-scoped path authorization and sensitive-file confirmation; **Open Folder** needs a guarded path adapter; **Launch App** needs an executable allowlist and explicit confirmation; **Sleep** and **Shutdown** need explicit, immediately-before-dispatch confirmation and a cancellation window; **Voice** needs explicit microphone consent and visible capture state; **Context-aware automation** needs scoped, expiring consent, allowlisted actions, rate limits, and an audit trail. All actions require least-privilege capability checks, actor/target/consent/result/timestamp audit records, cancellation where possible, and mockable adapters for tests. Architecture graph nodes now activate on Enter/Space; page transitions no longer use blur; the animation-based fake sync progress was removed and actual source-report status is shown instead.
- **Verification:** Keyboard activation is covered by a desktop regression test. Browser checks across Mission Center, Consciousness, Intelligence, World Awareness, Memory, Projects, Chat, Approvals, Repairs, and the dashboard found zero unnamed controls. With `prefers-reduced-motion: reduce`, page transitions had opacity-only keyframes (no transform/filter); a 1.2-second sample recorded 73 frames, zero intervals over 32 ms, and a 17 ms maximum interval. This frontend-only browser pass had no connected API backend and is a single local-browser sample, not a device performance benchmark or native screen-reader test. The permission/confirmation/audit/cancellation readiness matrix is documented above. Remains OPEN pending native assistive-technology and representative-device validation. No Companion Layer was implemented.
- **Closed Date:** —
- **Status:** OPEN

## OQ-011 — Project activation and analysis omitted required query identity

- **ID:** OQ-011
- **Component:** Desktop Projects / API client
- **Category:** Reliability / User Experience
- **Description:** Activating or analyzing a project submitted `user_id` in a POST body, while the API routes require it as a query parameter. FastAPI returned a missing-query-field validation error that the Projects page displayed to the user.
- **Severity:** Medium
- **Steps To Reproduce:** Open Projects and click Set active or Analyze on a registered project.
- **Expected Behavior:** Both actions include the current user ID in the route query and complete without a request-validation error.
- **Actual Behavior:** The request failed with a missing `query.user_id` validation error.
- **Root Cause:** Desktop API client request placement did not match the backend route signatures.
- **Fix:** Added URL-encoded `user_id` query parameters to project activation and analysis requests.
- **Verification:** Closed. Desktop API boundary assertions pass; all 9 desktop tests pass, and the renderer/Electron production build succeeds.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## 2026-11-05 chaos-test pass

This pass exercised deterministic pytest suites, additional regression tests, readiness requests, a 100-memory dataset, and the repository analyzer against `C:\OMINS`. Tests did not connect to a live Ollama model or perform interactive visual/accessibility testing.

### OQ-012 — Generic project requests created poorly named workspaces

- **ID:** OQ-012
- **Category:** Workflow Readiness / User Experience
- **Severity:** Medium
- **Description:** Unquoted project requests such as “Build a dashboard app” and “Build Portfolio Site” created projects named only “app” and “Site”.
- **Steps To Reproduce:** Call `WorkflowReadinessService.prepare` with either request when no active project exists.
- **Expected Behavior:** Create an active project with a descriptive name derived from the requested work.
- **Actual Behavior:** The workspace name was reduced to the last generic target noun.
- **Root Cause:** Project-name extraction selected a generic matching word instead of the normalized request title; the explicit-name expression also required quoted names.
- **Fix:** Parse quoted or unquoted names after “project called/named”; otherwise use the normalized work title.
- **Verification:** Regression cases for “Create a project called Website”, “Create portfolio project”, “Build a dashboard app”, and “Build Portfolio Site” pass, including project ID, active state, and mission ID assignment.
- **Status:** CLOSED

### OQ-013 — World-awareness graph edges attached unrelated missions

- **ID:** OQ-013
- **Category:** Knowledge Graph / World Awareness Accuracy
- **Severity:** High
- **Description:** Every mission was linked to a world event whenever the event had nonzero relevance, even if the insight identified only one affected mission.
- **Steps To Reproduce:** Store two missions and one world event with an insight whose `affected_missions` contains only the first mission; rebuild the knowledge graph and inspect both mission subgraphs.
- **Expected Behavior:** Link the world insight only to explicitly affected, existing mission/project/goal records.
- **Actual Behavior:** The event appeared in the unrelated mission's graph.
- **Root Cause:** Graph rebuilding treated a positive relevance score as proof that all user missions were affected.
- **Fix:** Generate impact edges from the insight's recorded affected IDs, validating that each target belongs to the user's graph; removed the blanket event-to-all-missions edge.
- **Verification:** Regression confirms the affected mission sees the event and project link while the unrelated mission does not.
- **Status:** CLOSED

### OQ-014 — Repository questions returned misclassified and unrelated dependency edges

- **ID:** OQ-014
- **Category:** Repository Intelligence / Accuracy
- **Severity:** Medium
- **Description:** “What calls AuthService?” was classified as a generic repository question, and result edges could include outgoing dependencies internal to the matched file rather than callers of the symbol.
- **Steps To Reproduce:** Ask `RepositoryQuestionEngine.answer_context("What calls AuthService?", ...)` with one incoming call and one unrelated outgoing edge from the definition file.
- **Expected Behavior:** Classify the request as usage/caller lookup and report incoming references to the requested symbol, excluding unrelated internal edges.
- **Actual Behavior:** The query was misclassified and the result could include unrelated edges.
- **Root Cause:** Query classification omitted “call(s)” and edge selection included either direction of any edge touching a matched file.
- **Fix:** Recognize call/dependency wording and filter to incoming edges whose target symbol matches the requested symbol (or whose unresolved target path matches its definition file).
- **Verification:** The focused regression passes. An analyzer probe over OMNIS indexed 225 files, 2,555 symbols, and 433 dependency records; the three requested questions produced results, but no labeled expected-result set exists to calculate accuracy.
- **Status:** CLOSED

### OQ-015 — Mission milestones lacked service and API lifecycle

- **ID:** OQ-015
- **Category:** Mission Engine / Missing Functionality
- **Severity:** High
- **Description:** A milestones table and graph projection existed, but no mission service or HTTP route created, updated, listed, or completed milestones.
- **Steps To Reproduce:** Attempt to create a milestone under a mission goal; inspect the mission service and routes. The schema alone does not provide an operation to persist one.
- **Expected Behavior:** Create and track milestone completion, and reflect it in mission progress and knowledge-graph relationships.
- **Actual Behavior:** Before the fix, milestone lifecycle operations were absent; progress tests covered goal/task completion only.
- **Root Cause:** Milestone persistence was added to the schema/graph projection without a corresponding domain/API workflow.
- **Fix:** Added milestone service and SQLite lifecycle operations, mission-scoped create/update endpoints, snapshot listing, completed/total milestone metrics, and weighted mission progress. Knowledge-graph projection links milestones to their owning goals. The Mission Center exposes milestone creation and status updates.
- **Verification:** Closed. Service/SQLite test verifies persistence and progress changes; API test verifies create, complete, and snapshot behavior; graph test verifies the goal-to-milestone relationship.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### OQ-016 — Natural-language runtime did not generate or stage code proposals

- **ID:** OQ-016
- **Category:** Coding Workflow / End-to-End Validation
- **Severity:** High
- **Description:** Natural-language code-change requests previously prepared a coding plan without producing reviewable model-generated file proposals.
- **Steps To Reproduce:** Submit a natural-language build request and inspect the runtime approval queue for proposed files and an acceptance-test command.
- **Expected Behavior:** A complete approved workflow creates/activates project context, produces files, runs relevant checks, and records verification evidence.
- **Actual Behavior:** Runtime preparation generates proposed files and a standard-library acceptance test, stages each as a pending approval action, and exposes the test command for review. Files are not written and tests are not run until the user approves the plan, each file, the test command, and runtime execution.
- **Root Cause:** There is no model-to-file-proposal stage or user review/execution interaction connecting natural-language runtime requests to generated artifacts.
- **Fix:** Added a bounded model-to-file generator with strict JSON/path/size validation and a required Python unittest proposal. Runtime preparation stages generated files and the test command through the existing review/approval workflow; no code or command is run automatically. The approvals UI routes plan, file, test, and runtime-execution approvals to their owners.
- **Verification:** Closed. `tests/test_phase10_runtime.py` proves a generated proposal remains unwritten until approvals, then writes the approved files, runs the approved test, and records successful verification. A live `qwen2.5-coder:14b` request produced `index.html` and `tests/test_omnis_generated.py`; both file actions, the test command, and the plan appeared in the pending approval queue. The live-generated code was not approved, written, or executed during the audit. The temporary live project was created explicitly before submission, so that run does not verify automatic project creation.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## Initiative layer implementation (2026-11-05)

### OQ-017 — Actionable build requests lacked disclosed assumptions and readiness decisions

- **ID:** OQ-017
- **Category:** Initiative / User Experience
- **Severity:** Medium
- **Description:** Build and project requests had no structured assumption policy, confidence disclosure, or distinction between a vague-but-actionable request and one missing its core goal.
- **Steps To Reproduce:** Submit “Build me a portfolio”, “Create a dashboard”, or “Build a todo app”; compare the runtime brief and user-facing response. Submit “Build it” as a control with no prior context.
- **Expected Behavior:** For actionable requests, choose reasonable defaults, disclose assumptions and confidence, and prepare execution without unnecessary questions. Ask for clarification when the core goal is missing.
- **Actual Behavior:** No initiative assessment or standard assumption disclosure was attached to these requests.
- **Root Cause:** Request processing routed actions and checked workspace prerequisites but had no initiative interpretation layer.
- **Fix:** Added `InitiativeService` to generate request-specific defaults, a rule-based confidence estimate, blocker/readiness assessment, and an implementation brief. Wired disclosures into planning, coding runtime, and repository-analysis responses. Generic create/generate/build requests are classified as code work; an analysis request uses the active project or asks the user to select/register a repository.
- **Verification:** Focused initiative/integration/readiness suite: 32 passed. Full backend suite: 142 passed; source/test compile check passed. Regression cases cover portfolio, dashboard, todo, missing core goal, no repository, active-repository analysis, and preservation of the human-approval boundary.
- **Status:** CLOSED

The displayed confidence is a rule-based estimate and is explicitly not calibrated against observed outcomes. `execution_ready` means the request is sufficiently specific to proceed with defaults; workspace readiness and human approval remain separate gates. “Proceeding automatically” describes initiative preparation only: file execution still requires the existing explicit approval.

## Chaos-test readiness assessment (2026-11-05)

| Measure | Result | Evidence / limitation |
|---|---:|---|
| Open findings | 1 | OQ-010 remains open for native assistive-technology and representative-device validation; companion actions remain intentionally unimplemented. |
| Closed findings | 16 | OQ-001 through OQ-009, OQ-011 through OQ-017. |
| Critical findings | 0 | No critical-severity issue was reproduced in this pass. |
| Scripted hallucination rate | 0/4 (0%) | Four unsupported personal-fact prompts were blocked. This is not an Ollama/production hallucination rate. Identity registry cases pass separately. |
| Workflow success | Not scored | A deterministic approved generated-code flow passes and one live natural-language request staged reviewable proposals; the live proposal was intentionally not approved or executed, and this is not a representative denominator. |
| Repository accuracy | Not scored | OMNIS indexing and three queries ran, but no labeled gold answers exist; `MemoryService` also resolves to two distinct symbols. |
| Mission accuracy | Not scored | Progress/bottleneck, milestone lifecycle, and core graph links pass focused tests; no broad labeled mission set exists. |
| Verification accuracy | Not scored | Unsupported claim regressions fail closed; no representative labeled corpus exists for precision/recall. |
| Repair success | Not scored | Classification/suggestion/history tests pass; retry, rollback, and real repair-loop completion are not validated. |

### Coverage summary

- Backend baseline before audit additions: 119 passed.
- Desktop baseline before current fixes: 9 passed.
- New regressions added for personal factual questions, descriptive project names, 100-memory retrieval, exact repository callers, cross-domain graph consistency, keyboard-accessible graph nodes, and scoped world-to-mission/project graph links.
- Automated UI tests cover the shell and selected pages including Mission Center and Repairs empty states. Keyboard activation is tested. The follow-up browser pass found no unnamed controls on ten routes and sampled reduced-motion animation performance; native screen-reader and representative-device checks remain outstanding.
- Companion actions were not executed or implemented. A permission/confirmation/audit/cancellation readiness matrix is documented in OQ-010.
- Passing tests are not full readiness sign-off; open findings above block a complete acceptance claim.

## Audit execution notes

- Initial backend baseline: `102 passed`; two deprecation warnings.
- Initial desktop baseline: `8 passed`.
- Initial desktop production build and TypeScript checks: passed.
- Final backend suite: `107 passed`; two deprecation warnings.
- Final desktop suite: `8 passed`; production build and TypeScript checks passed.
- Focused post-change tests: truthfulness, identity, verification, evidence, world-ingestion guard and repair-classification regressions passed.
- There is no Git repository metadata in this workspace, so a change diff/status could not be used for audit provenance.
- Passing suites do not close the open end-to-end findings above.

- Final chaos-pass backend suite: `130 passed`; two deprecation warnings.
- Final desktop suite: `9 passed`; desktop production build and TypeScript checks passed.
- Backend source and test compile check: passed.
- Post-initiative backend suite: `142 passed`; two deprecation warnings. Initiative-focused suite: `32 passed`; compile check passed.

- Current backend suite: `149 passed`; two deprecation warnings.
- Current desktop suite: `13 passed`; production renderer/Electron build and TypeScript checks passed.
- Current backend source/test compile check passed.
- OQ-009 semantic-caller and graph-consistency fixtures pass. OQ-010 reduced-motion and keyboard checks pass; its browser review used the UI with the backend unavailable, so only static navigation/motion behavior was assessed. Manual screen-reader/performance checks remain outstanding.
- OQ-016 was open: runtime preparation only analyzed/planned and awaited approval; no model-to-file-proposal or generated-artifact review/execution stage existed.

### OQ-010 / OQ-016 follow-up (2026-11-05)

- Backend suite: `151 passed`; two deprecation warnings. Python source/test compile check passed.
- Desktop suite: `14 passed`; renderer/Electron production build and TypeScript checks passed.
- OQ-016 closed: deterministic approved generation/execution/verification passes, and one live local-model request staged two file proposals, a test command, and a plan for review without writing or executing them.
- OQ-010 remains open: frontend-only browser checks found no unnamed controls on ten audited routes, reduced-motion transitions used opacity only, and the animation sample recorded 73 frames / 0 intervals over 32 ms / 17 ms maximum. The API backend was unavailable to the browser. Native screen-reader and representative-device performance validation remain outstanding.

## Autonomous Workflow Acceptance Failures

Automatically recorded by `scripts/run_autonomous_workflow_acceptance.py` on 2026-11-05.

### AWA-691951EA28 — portfolio: Mission created failed

- **ID:** AWA-691951EA28
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## Chat and browser validation follow-up (2026-11-06)

### OQ-018 — Local Vite browser requests were blocked by the API CORS policy

- **ID:** OQ-018
- **Component:** FastAPI / Desktop development
- **Category:** Integration / Local development
- **Severity:** Medium
- **Description:** Browser requests from the local Vite UI could not reach the FastAPI service because no local development-origin policy was configured.
- **Steps To Reproduce:** Open the desktop renderer from `http://127.0.0.1:5173` and request a backend API endpoint.
- **Expected Behavior:** Configured localhost and loopback development/preview origins can call the API; unrelated origins remain denied.
- **Actual Behavior:** Browser API requests failed CORS checks.
- **Root Cause:** FastAPI did not install CORS middleware for the local renderer.
- **Fix:** Added a configurable, explicit localhost/127.0.0.1 allowlist and restricted middleware methods and headers.
- **Verification:** Closed. CORS tests pass; allowed Vite preflight returned HTTP 200 with the expected allow-origin header, while `https://untrusted.example` returned HTTP 400 without an allow-origin header.
- **Closed Date:** 2026-11-06
- **Status:** CLOSED

### OQ-019 — Animated chat paragraph reveal could render an undefined paragraph

- **ID:** OQ-019
- **Component:** Desktop chat response rendering
- **Category:** Reliability / User experience
- **Severity:** Medium
- **Description:** A delayed paragraph reveal read a mutable paragraph index inside a deferred state update, allowing the wrong paragraph or `undefined` to be rendered.
- **Steps To Reproduce:** Render a multi-paragraph assistant response and observe its progressive reveal.
- **Expected Behavior:** Paragraphs appear in order, and the complete answer remains intact.
- **Actual Behavior:** The asynchronous state updater could read the index after it had advanced.
- **Root Cause:** The reveal callback closed over a mutable index rather than the current paragraph value.
- **Fix:** Capture each paragraph before scheduling the state update; retain the complete response and expose response-model details on request.
- **Verification:** Closed. Desktop regression coverage checks progressive paragraph arrival and absence of `undefined`; all 19 desktop tests and the production build pass. A live browser turn produced one visible assistant answer.
- **Closed Date:** 2026-11-06
- **Status:** CLOSED

### OQ-020 — Question routing and reflection could misreport general-knowledge answers

- **ID:** OQ-020
- **Component:** Chat question routing / Truthfulness / Reflection
- **Category:** AI quality / Reliability
- **Severity:** High
- **Description:** Question requests bypassed specialist model routing; overlapping model specialties caused last-registration-wins routes; short answers could fail the truthfulness threshold despite a passing independent review; and missing repository evidence could be presented as high hallucination risk for general-knowledge questions.
- **Steps To Reproduce:** Ask a short Python-language question and inspect the response model, truthfulness result, and reflection details.
- **Expected Behavior:** Use the configured specialist for the question, apply the independent general-knowledge review, and do not treat absent repository evidence as missing domain evidence.
- **Actual Behavior:** Python questions could use the general or large coding model unexpectedly; concise verified answers could be rejected by a length-based confidence heuristic; reflection reported absent repository evidence as high risk.
- **Root Cause:** All question intents were forced to `GENERAL_CONVERSATION`; model specialties overlapped; generator confidence was combined with verifier confidence by taking the lower value; generic reflection rules were reused for general knowledge.
- **Fix:** Route direct questions using their classified task; assign unambiguous primary specialties to configured general, coding, and large coding models; use the independent review confidence when that review passes; derive general-knowledge reflection risk from that review.
- **Verification:** Closed. Backend suite: 198 passed. Workflow acceptance: 8 scenarios, 64/64 stages passed. A final isolated browser/Ollama run routed “In one concise sentence, are Python sets mutable?” to `qwen2.5-coder:7b` and returned “Yes, Python sets are mutable.” once, with verification passed, 75% confidence, low reflection risk, and no `undefined`. This is a focused sample, not a population-level accuracy claim.
- **Closed Date:** 2026-11-06
- **Status:** CLOSED

### OQ-010 follow-up (2026-11-06)

- Live local chat and browser-to-API checks now pass in an isolated test environment. Native screen-reader validation and representative-device performance validation remain outstanding; OQ-010 remains open for those items.
- The final local request took approximately 64 seconds end to end; the 14B independent verification call accounted for about 58 seconds. Response latency remains a limitation and requires a separate performance/quality evaluation before changing the verification policy.

### AWA-A46748B382 — portfolio: Project created failed

- **ID:** AWA-A46748B382
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-252B4BFA63 — portfolio: Context prepared failed

- **ID:** AWA-252B4BFA63
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-614FE17417 — portfolio: Files generated failed

- **ID:** AWA-614FE17417
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-F5F8C4BC48 — portfolio: Knowledge updated failed

- **ID:** AWA-F5F8C4BC48
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-BB891307FB — portfolio: Verification performed failed

- **ID:** AWA-BB891307FB
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-A4F7287B02 — portfolio: Approval requested failed

- **ID:** AWA-A4F7287B02
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-EAEE0BA882 — portfolio: Failure recovery handled failed

- **ID:** AWA-EAEE0BA882
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `portfolio`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `portfolio` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-71DA51FAD7 — todo: Mission created failed

- **ID:** AWA-71DA51FAD7
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-6E8AC7B58F — todo: Project created failed

- **ID:** AWA-6E8AC7B58F
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-349A174273 — todo: Context prepared failed

- **ID:** AWA-349A174273
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-5F49E09295 — todo: Files generated failed

- **ID:** AWA-5F49E09295
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-8309032EAE — todo: Knowledge updated failed

- **ID:** AWA-8309032EAE
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-0ACFBCDE7E — todo: Verification performed failed

- **ID:** AWA-0ACFBCDE7E
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-195FAB22CE — todo: Approval requested failed

- **ID:** AWA-195FAB22CE
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-4232DA6DB8 — todo: Failure recovery handled failed

- **ID:** AWA-4232DA6DB8
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `todo`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `todo` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-46C98544F2 — blog: Mission created failed

- **ID:** AWA-46C98544F2
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-96F2C128AA — blog: Project created failed

- **ID:** AWA-96F2C128AA
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-478138B7BE — blog: Context prepared failed

- **ID:** AWA-478138B7BE
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-563467A060 — blog: Files generated failed

- **ID:** AWA-563467A060
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-ABD85A6091 — blog: Knowledge updated failed

- **ID:** AWA-ABD85A6091
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-6AB2E2A1F8 — blog: Verification performed failed

- **ID:** AWA-6AB2E2A1F8
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-2198AB1572 — blog: Approval requested failed

- **ID:** AWA-2198AB1572
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-8ED8C4A29C — blog: Failure recovery handled failed

- **ID:** AWA-8ED8C4A29C
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `blog`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `blog` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-3EEDC15E87 — dashboard: Mission created failed

- **ID:** AWA-3EEDC15E87
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-7E01D066BC — dashboard: Project created failed

- **ID:** AWA-7E01D066BC
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-A177798988 — dashboard: Context prepared failed

- **ID:** AWA-A177798988
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-C1346494E1 — dashboard: Files generated failed

- **ID:** AWA-C1346494E1
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-8426ACC63A — dashboard: Knowledge updated failed

- **ID:** AWA-8426ACC63A
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-6E499F3AA1 — dashboard: Verification performed failed

- **ID:** AWA-6E499F3AA1
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-043201095D — dashboard: Approval requested failed

- **ID:** AWA-043201095D
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-DCAC136691 — dashboard: Failure recovery handled failed

- **ID:** AWA-DCAC136691
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `dashboard`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `dashboard` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-56CBE4B38F — rest-api: Mission created failed

- **ID:** AWA-56CBE4B38F
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-BAFA42C3CB — rest-api: Project created failed

- **ID:** AWA-BAFA42C3CB
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-A494943CB3 — rest-api: Context prepared failed

- **ID:** AWA-A494943CB3
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-6C1FD433CB — rest-api: Files generated failed

- **ID:** AWA-6C1FD433CB
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-B680DF94A4 — rest-api: Knowledge updated failed

- **ID:** AWA-B680DF94A4
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-0BAC7081B7 — rest-api: Verification performed failed

- **ID:** AWA-0BAC7081B7
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-733C250056 — rest-api: Approval requested failed

- **ID:** AWA-733C250056
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-F64111682A — rest-api: Failure recovery handled failed

- **ID:** AWA-F64111682A
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `rest-api`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `rest-api` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-E3AF0512FF — repository-analysis: Mission created failed

- **ID:** AWA-E3AF0512FF
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-FA0C7C6488 — repository-analysis: Project created failed

- **ID:** AWA-FA0C7C6488
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-A4E96DFB3C — repository-analysis: Context prepared failed

- **ID:** AWA-A4E96DFB3C
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-09122F7B4F — repository-analysis: Files generated failed

- **ID:** AWA-09122F7B4F
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-998C444C0D — repository-analysis: Knowledge updated failed

- **ID:** AWA-998C444C0D
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-C83CFD08C6 — repository-analysis: Verification performed failed

- **ID:** AWA-C83CFD08C6
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-943448F3A1 — repository-analysis: Approval requested failed

- **ID:** AWA-943448F3A1
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-231A61FB96 — repository-analysis: Failure recovery handled failed

- **ID:** AWA-231A61FB96
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `repository-analysis`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `repository-analysis` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

## Autonomous Workflow Acceptance Failures

Automatically recorded by `scripts/run_autonomous_workflow_acceptance.py` on 2026-11-05.

### AWA-646FF5A27E — world-awareness: Mission created failed

- **ID:** AWA-646FF5A27E
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Mission created` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Mission created` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-DF2B3E87E5 — world-awareness: Project created failed

- **ID:** AWA-DF2B3E87E5
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Project created` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Project created` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-BAEA4828DF — world-awareness: Context prepared failed

- **ID:** AWA-BAEA4828DF
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Context prepared` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Context prepared` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-E1667D49CE — world-awareness: Files generated failed

- **ID:** AWA-E1667D49CE
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Files generated` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Files generated` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-9831B0AF91 — world-awareness: Knowledge updated failed

- **ID:** AWA-9831B0AF91
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Knowledge updated` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Knowledge updated` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-985E2B3E78 — world-awareness: Verification performed failed

- **ID:** AWA-985E2B3E78
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Verification performed` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Verification performed` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-8AAC3493CA — world-awareness: Approval requested failed

- **ID:** AWA-8AAC3493CA
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Approval requested` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Approval requested` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED

### AWA-10A4786361 — world-awareness: Failure recovery handled failed

- **ID:** AWA-10A4786361
- **Component:** Autonomous Workflow Acceptance
- **Category:** Reliability / Workflow Completion
- **Description:** Acceptance gate `Failure recovery handled` failed for scenario `world-awareness`.
- **Severity:** High
- **Steps To Reproduce:** Run `python scripts/run_autonomous_workflow_acceptance.py`.
- **Expected Behavior:** The `Failure recovery handled` gate passes for the `world-awareness` workflow.
- **Actual Behavior:** Acceptance test did not report this stage.
- **Root Cause:** Not determined by the acceptance suite; investigate the recorded evidence.
- **Fix:** Pending investigation.
- **Verification:** Closed after a subsequent autonomous acceptance run passed this exact scenario/stage gate.
- **Closed Date:** 2026-11-05
- **Status:** CLOSED
