# Autonomous Workflow Acceptance Report

**Generated:** 2026-11-06T19:54:56+05:30
**Target:** `C:\OMINS`
**Run started:** 2026-11-06T19:51:02.498469+05:30
**Pytest exit code:** 0

## Summary

| Measure | Result |
|---|---:|
| Scenarios | 8 |
| Stages passed | 64/64 |
| Failed stages | 0 |
| Overall | **PASS** |

The suite uses an isolated SQLite database and temporary project roots. Generated fixtures are deterministic and constrained to standard-library acceptance checks; no live-model output is executed. Build workflows are approved only inside this disposable test environment. Read-only scenarios mark file generation and approval as N/A (recorded as PASS with an explanation).

## Stage results

| Scenario | Stage | Result | Evidence |
|---|---|---|---|
| portfolio | Mission created | PASS | Mission 889415f5-3853-455b-8e7d-af79c2d8a2cd exists and is linked to the prepared project. |
| portfolio | Project created | PASS | Active isolated project 'personal portfolio website' exists. |
| portfolio | Context prepared | PASS | Runtime context and readiness context are persisted. |
| portfolio | Files generated | PASS | Two validated file proposals are staged and remain unwritten pending approval. |
| portfolio | Knowledge updated | PASS | Mission/project links and generated repository files are in the knowledge graph. |
| portfolio | Verification performed | PASS | Approved generated acceptance test completed with exit code 0. |
| portfolio | Approval requested | PASS | 4 plan/file/test approval records were queued. |
| portfolio | Failure recovery handled | PASS | Unauthenticated access was denied; one transient generator failure was returned as actionable guidance and the retry reached approval. |
| todo | Mission created | PASS | Mission 52c7ee0f-5cb0-4386-b699-0557d5629453 exists and is linked to the prepared project. |
| todo | Project created | PASS | Active isolated project 'todo app' exists. |
| todo | Context prepared | PASS | Runtime context and readiness context are persisted. |
| todo | Files generated | PASS | Two validated file proposals are staged and remain unwritten pending approval. |
| todo | Knowledge updated | PASS | Mission/project links and generated repository files are in the knowledge graph. |
| todo | Verification performed | PASS | Approved generated acceptance test completed with exit code 0. |
| todo | Approval requested | PASS | 4 plan/file/test approval records were queued. |
| todo | Failure recovery handled | PASS | Unauthenticated access was denied; one transient generator failure was returned as actionable guidance and the retry reached approval. |
| blog | Mission created | PASS | Mission d666cf53-e117-459f-a9ae-ed60c0755fbc exists and is linked to the prepared project. |
| blog | Project created | PASS | Active isolated project 'blog site' exists. |
| blog | Context prepared | PASS | Runtime context and readiness context are persisted. |
| blog | Files generated | PASS | Two validated file proposals are staged and remain unwritten pending approval. |
| blog | Knowledge updated | PASS | Mission/project links and generated repository files are in the knowledge graph. |
| blog | Verification performed | PASS | Approved generated acceptance test completed with exit code 0. |
| blog | Approval requested | PASS | 4 plan/file/test approval records were queued. |
| blog | Failure recovery handled | PASS | Unauthenticated access was denied; one transient generator failure was returned as actionable guidance and the retry reached approval. |
| dashboard | Mission created | PASS | Mission 2420f21d-7278-4a91-b268-be603ca4e895 exists and is linked to the prepared project. |
| dashboard | Project created | PASS | Active isolated project 'dashboard' exists. |
| dashboard | Context prepared | PASS | Runtime context and readiness context are persisted. |
| dashboard | Files generated | PASS | Two validated file proposals are staged and remain unwritten pending approval. |
| dashboard | Knowledge updated | PASS | Mission/project links and generated repository files are in the knowledge graph. |
| dashboard | Verification performed | PASS | Approved generated acceptance test completed with exit code 0. |
| dashboard | Approval requested | PASS | 4 plan/file/test approval records were queued. |
| dashboard | Failure recovery handled | PASS | Unauthenticated access was denied; one transient generator failure was returned as actionable guidance and the retry reached approval. |
| rest-api | Mission created | PASS | Mission a07c89a4-7ab9-456a-ae57-e3c4e228e0cf exists and is linked to the prepared project. |
| rest-api | Project created | PASS | Active isolated project 'REST API' exists. |
| rest-api | Context prepared | PASS | Runtime context and readiness context are persisted. |
| rest-api | Files generated | PASS | Two validated file proposals are staged and remain unwritten pending approval. |
| rest-api | Knowledge updated | PASS | Mission/project links and generated repository files are in the knowledge graph. |
| rest-api | Verification performed | PASS | Approved generated acceptance test completed with exit code 0. |
| rest-api | Approval requested | PASS | 4 plan/file/test approval records were queued. |
| rest-api | Failure recovery handled | PASS | Unauthenticated access was denied; one transient generator failure was returned as actionable guidance and the retry reached approval. |
| repository-analysis | Mission created | PASS | Mission, repository goal, and project relationship were persisted. |
| repository-analysis | Project created | PASS | Registered repository is active; unauthenticated creation was denied. |
| repository-analysis | Context prepared | PASS | Request context assembly resolves the selected repository. |
| repository-analysis | Files generated | PASS (N/A) | N/A: repository analysis is read-only and must not generate code. |
| repository-analysis | Knowledge updated | PASS | Indexed repository file appears in the refreshed knowledge graph. |
| repository-analysis | Verification performed | PASS | Analysis completed and its file evidence matches the repository. |
| repository-analysis | Approval requested | PASS (N/A) | N/A: read-only repository analysis does not request mutation approval. |
| repository-analysis | Failure recovery handled | PASS | Authentication was enforced; an injected analyzer error returned a safe failure, and retry completed successfully. |
| mission-creation | Mission created | PASS | Mission API returned HTTP 201. |
| mission-creation | Project created | PASS (N/A) | N/A: mission creation does not require a repository project. |
| mission-creation | Context prepared | PASS | Mission purpose and goal are available in the persisted snapshot. |
| mission-creation | Files generated | PASS (N/A) | N/A: mission creation is a structured-data operation. |
| mission-creation | Knowledge updated | PASS | Mission and goal entities with their containment edge appear in the graph. |
| mission-creation | Verification performed | PASS | Mission read-back matches the created persistent record. |
| mission-creation | Approval requested | PASS (N/A) | N/A: mission metadata creation has no code execution or system action. |
| mission-creation | Failure recovery handled | PASS | Unauthorized and invalid requests were rejected without side effects; a corrected mission request succeeded. |
| world-awareness | Mission created | PASS | Mission and goal were created and linked to the project. |
| world-awareness | Project created | PASS | Dedicated project is active for this query. |
| world-awareness | Context prepared | PASS | Mission goal and project relationship provide query context. |
| world-awareness | Files generated | PASS (N/A) | N/A: world-awareness queries are read-only and must not generate project code. |
| world-awareness | Knowledge updated | PASS | The verified event and its mission/project links are projected into the knowledge graph. |
| world-awareness | Verification performed | PASS | Query returned the persisted verified source record. |
| world-awareness | Approval requested | PASS (N/A) | N/A: a read-only world-awareness query does not request code or system-action approval. |
| world-awareness | Failure recovery handled | PASS | Unauthorized access was denied; an empty-evidence result stayed unavailable and a subsequent evidence-backed retry returned the verified event. |

## Validation boundaries

- Project/mission persistence, runtime preparation, approval queue records, generated files, execution results, and knowledge-graph projections are checked through the FastAPI test client and isolated SQLite data.
- Authentication is required in the test app; each user-facing workflow includes an unauthenticated request that must be rejected.
- Build workflows inject one transient generation failure, verify a non-sensitive failure response, then retry and complete through explicit approvals.
- The repository-analysis flow injects a transient analyzer failure and retries.
- World awareness uses a deterministic, pre-verified fixture event; this does not validate external feed ingestion or live source verification.
- Browser rendering, native screen-reader behavior, desktop performance, live Ollama generation quality, and real external world feeds are outside this run.

## Automatic failure logging

Failed stages are appended to [`OMNIS_FAILURE_LOG.md`](./OMNIS_FAILURE_LOG.md) with stable `AWA-*` IDs. 0 failures were found in this run.
