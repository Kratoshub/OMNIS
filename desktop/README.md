# OMNIS Desktop Client

Electron + React + TypeScript desktop interface for the existing OMNIS FastAPI application.

## Architecture

```text
Electron main process
  └── secure preload bridge (contextIsolation, no renderer Node access)
        └── typed API client
              └── Zustand application state
                    └── React pages/components
```

The client does not duplicate backend logic. It calls the existing APIs only:

- `/experience/requests` for chat and natural-language actions
- `/projects/*` for project awareness
- `/memories/*` for memory search
- `/plans/*`, `/tasks/*` for planning and task queue
- `/growth` for 30-day persisted knowledge, mission, awareness, and confidence trends.
  Repository understanding is a current inventory because historical repository
  snapshots are not stored.
- `/runtime/*`, `/executions/*`, `/terminal/*` for live execution data
- `/experience/*/approve` for human approval
- `/tools` for available capabilities
- `/identity`, `/identity/creator`, `/identity/mission`, and `/identity/origin`
  for verified OMNIS origin and mission records
- strategic assessments returned with world events, memories, repository facts,
  and mission records, including evidence, impacts, risk, opportunity, priority,
  confidence, and a grounded recommendation
- strategic awareness for verified world events, including explicit technology
  stack matches, mission/project/repository context, impact rationale, and an
  action recommendation; missing connections are identified rather than inferred

## Pages

| Route | Purpose |
| --- | --- |
| `/` | Agent status dashboard and workspace overview |
| `/chat` | Conversation interface |
| `/projects` | Registered projects and repository analysis |
| `/memory` | Searchable memory viewer |
| `/monitor` | Terminal/execution activity |
| `/tasks` | Persisted plan queue |
| `/growth` | Learning timeline and grounded growth metrics |
| `/approvals` | Human approval center |

Chat answers progressively reveal the response and then show the confidence,
evidence, verification, reflection, mission impact, knowledge updates, and
learning metadata actually returned by the API. The current request endpoint
is synchronous and does not stream internal agent stages, so the in-progress
view explicitly avoids presenting guessed agents, models, confidence, or
evidence as live telemetry. Missing post-response metadata is labeled as not
reported rather than inferred.

Chat accepts text, code, PDF, DOCX, and PNG/JPEG/WebP attachments. Text is
extracted locally by the backend; scanned PDFs require OCR and are rejected
with an explanation. Image understanding depends on the selected Ollama model
supporting vision. Completed responses provide copy, regenerate, continue,
longer, and shorter actions. The Memory page shows each memory's recorded
source, supports editing and deletion, and stores pin state in its provenance.

## Run

From `C:\OMINS\desktop`, start the complete development client with:

```powershell
npm install
$env:OMNIS_API_URL="http://127.0.0.1:8000"
npm run dev
```

`npm run dev` starts the existing FastAPI application automatically when the
health endpoint is unavailable. To start the backend manually instead:

```powershell
cd C:\OMINS
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Build and test:

```powershell
npm test
npm run build
```

`VITE_API_URL` is used by browser-only development. Electron uses `OMNIS_API_URL` in the main process. The default backend is `http://127.0.0.1:8000`.

Strategic assessments are derived from recorded source confidence, importance,
mission/project links, and explicit risk or opportunity signals. Missing links
are shown as not established rather than inferred; assessments include provenance
or repository/mission references so the rationale remains inspectable.

## Motion

Framer Motion uses a shared 280 ms ease for route changes, cards, knowledge and
agent updates, mission progress, world synchronization, and response reveals.
The interface follows the operating system's reduced-motion preference.
