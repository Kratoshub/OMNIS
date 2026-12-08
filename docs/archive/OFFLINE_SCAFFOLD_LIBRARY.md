# OMNIS Domain-Aware Offline Scaffold Library (Phase 4)

**Module:** `app/cognition/offline_scaffolds.py`

---

## Supported Domain Scaffolds

| Domain Key | Matched Keywords | Interactive Sections | Zero SaaS Leakage |
|---|---|---|---|
| `expense_tracker` | expense, budget, spending, finance, ledger, invoice | `dashboard`, `transactions`, `categories`, `reports` (live KPIs, add/delete, category filters, bar chart, `localStorage`) | Verified |
| `task_manager` | task, todo, habit, kanban, deadline, checklist, planner, pomodoro | `tasks`, `projects`, `deadlines`, `priorities` (add/toggle, priority filters, KPIs, `localStorage`) | Verified |
| `portfolio` | portfolio, resume, cv, personal site, showcase | `hero`, `about`, `projects`, `contact` (filterable project cards, local contact form) | Verified |
| `blog` | blog, article, journal, cms, newsletter, editorial | `posts`, `search`, `categories` (live search + category filtering) | Verified |
| `calculator` | calculator, calc, converter, mortgage, simulator | `calculator`, `history`, `settings` (interactive keypad, calculation history, decimal precision) | Verified |
| `chat_app` | chat, messenger, messaging, inbox, contacts | `conversations`, `contacts`, `profile` (live thread composer + contacts) | Verified |
| `inventory` | inventory, warehouse, stock, sku, catalog, supply | `inventory`, `products`, `reports` (SKU table, add product, +1 stock, low-stock report) | Verified |
| `saas` *(explicit-only)* | saas, landing page, pricing, subscription, free trial | `hero`, `features`, `pricing`, `signup` | Only when explicitly requested |
| `workspace` *(neutral default)* | Any other domain | `overview`, `items`, `summary` | Verified |

Every offline scaffold includes `scripts/validate_gates.py`, `tests/test_app.py`, and `domain_engine.py` (or `pricing_engine.py` for explicit SaaS) so lint, type check, build, unit test, and self-healing gates remain 100% real and verifiable.
