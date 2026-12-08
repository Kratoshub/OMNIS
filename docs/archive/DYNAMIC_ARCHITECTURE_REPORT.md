# OMNIS Dynamic Project Architecture Report (Phase 2)

**File:** `app/cognition/fullstack_synthesis.py`

Replaced the fixed single-page manifest with `build_dynamic_fullstack_plan()`, which inspects the objective and domain to determine:
- **Generation Type:** `Full Stack Application` (`Frontend + Backend + Database`) vs `Multi-Page Web Application` vs `Interactive Web Application`.
- **Dynamic Multi-Page Layouts:**
  - Expense Tracker → `frontend/pages/dashboard.html`, `transactions.html`, `reports.html` + `backend/{server,database,models}.py` + `data/app.db` + `tests/test_api.py`.
  - Task Manager → `dashboard.html`, `tasks.html`, `deadlines.html` + FastAPI + SQLite.
  - Portfolio → `home.html`, `projects.html`, `contact.html` + contact inquiry API + SQLite.
  - Blog → `posts.html`, `search.html`, `categories.html` + FastAPI + SQLite.
  - Chat App → `chat.html`, `contacts.html`, `profile.html` + FastAPI + SQLite.
  - Inventory → `inventory.html`, `products.html`, `reports.html` + FastAPI + SQLite.
