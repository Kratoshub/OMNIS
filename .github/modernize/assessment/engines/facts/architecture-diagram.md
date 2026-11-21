# Architecture Diagram

OMNIS combines a FastAPI intelligence backend with an Electron desktop client. Repository analysis is persisted in SQLite and exposed through a bounded graph API for visual exploration.

## Application Architecture

<!-- mermaid-checked: no \n, no em-dash/en-dash, no {} in labels, subgraphs are id["label"], arrows are -->|"label"|, all subgraphs closed by end, ids unique -->
~~~mermaid
flowchart TD
    subgraph Client["Desktop Client"]
        Electron["Electron and React"]
        Graph["Architecture Explorer"]
    end
    subgraph App["Application Layer"]
        API["FastAPI API"]
        Projects["Project Intelligence Service"]
        GraphAPI["Graph Query API"]
    end
    subgraph Data["Data Layer"]
        SQLite[("SQLite")]
        RepoIndex["Repository Index"]
        Memory[("Project Memory")]
    end
    subgraph External["Analysis Sources"]
        Workspace["Local Workspace"]
    end
    Electron -->|"renders"| Graph
    Graph -->|"requests graph views"| API
    API --> GraphAPI
    GraphAPI --> Projects
    Projects -->|"reads"| RepoIndex
    RepoIndex -->|"persists"| SQLite
    Projects -->|"stores project knowledge"| Memory
    Projects -->|"scans"| Workspace
~~~

### Technology Stack Summary

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| Client | Electron, React, TypeScript | Current project versions | Interactive desktop exploration |
| API | FastAPI, Python | Python 3.11+ | Project graph and intelligence endpoints |
| Persistence | SQLite | Built-in | System of record for indexed repository data |
| Analysis | AST and filesystem analyzer | Internal | Files, symbols, routes and import edges |

### Data Storage & External Services

SQLite stores project files, symbols, dependencies, and dependency edges. The graph endpoint derives visual nodes and relationships from this persisted index; it does not expose database rows directly to the user. Repository scanning reads local workspaces and project memory remains available for broader intelligence features.

### Key Architectural Decisions

- The graph is derived from the existing repository intelligence index, avoiding a second source of truth.
- Graph views and natural-language focus queries are bounded server-side before reaching the desktop.
- The UI uses visual nodes, relationship lines, filters, and an inspector instead of raw JSON.

## Component Relationships

<!-- mermaid-checked: no \n, no em-dash/en-dash, no {} in labels, subgraphs are id["label"], arrows are -->|"label"|, all subgraphs closed by end, ids unique -->
~~~mermaid
flowchart LR
    subgraph PresentationLayer["Presentation"]
        cArchitecture["ArchitecturePage"]
        cClient["Desktop API Client"]
    end
    subgraph BusinessLayer["Business Logic"]
        cRoutes["Project Graph Route"]
        cService["ProjectService"]
        cBuilder["Graph Builder"]
    end
    subgraph DataAccessLayer["Data Access"]
        cRepository["SQLiteProjectRepository"]
        cDatabase["SQLiteDatabase"]
    end
    subgraph InfraLayer["Infrastructure"]
        cAnalyzer["FilesystemProjectAnalyzer"]
        cWorkspace["Local Workspace"]
    end
    cArchitecture -->|"requests views"| cClient
    cClient -->|"HTTP"| cRoutes
    cRoutes -->|"authorizes"| cService
    cService -->|"builds graph"| cBuilder
    cBuilder -->|"loads index"| cRepository
    cRepository -->|"queries"| cDatabase
    cAnalyzer -->|"indexes"| cDatabase
    cAnalyzer -->|"reads"| cWorkspace
~~~

### Component Inventory

| Component | Layer | Type | Responsibility |
|---|---|---|---|
| ArchitecturePage | Presentation | React page | Displays graph views, search, node selection and inspector |
| Desktop API Client | Presentation | HTTP adapter | Calls project graph endpoint |
| Project Graph Route | Business Logic | FastAPI route | Authenticates and validates graph requests |
| ProjectService | Business Logic | Application service | Enforces project ownership and view selection |
| Graph Builder | Business Logic | Query assembler | Produces bounded visual nodes, edges and matches |
| SQLiteProjectRepository | Data Access | Repository | Bridges project service to persistence |
| SQLiteDatabase | Data Access | Data store | Stores repository intelligence records |
| FilesystemProjectAnalyzer | Infrastructure | Analyzer | Extracts files, symbols, routes and import edges |
| Local Workspace | Infrastructure | Source system | Provides repository files for indexing |
