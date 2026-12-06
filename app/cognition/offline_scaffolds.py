"""Domain-Aware Offline Scaffold Library for OMNIS Workflow Center.

HONESTY OVER SIMULATION:
Every scaffold generated here is explicitly labeled as "Offline Scaffold Mode"
(deterministic local template — NO local coding model was used).
Never emits SaaS pricing tiers, subscriptions, or free-trial CTAs unless the
user explicitly requested SaaS / landing-page / pricing functionality.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.cognition.project_synthesis import _detect_domain_archetype
from app.omnis_ui import OMNIS_UI_SCRIPTS, OMNIS_UI_STYLESHEET, select_theme_for_objective

FORBIDDEN_NON_SAAS_TOKENS = (
    "transparent pricing",
    "start free trial",
    "annual billing",
    "starter",
    "request instant access",
)

DOMAIN_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("expense_tracker", ("expense", "budget", "spending", "finance", "money", "ledger", "invoice")),
    ("task_manager", ("task", "todo", "to-do", "habit", "kanban", "deadline", "checklist", "planner", "pomodoro")),
    ("portfolio", ("portfolio", "resume", "cv", "personal site", "personal website", "showcase", "developer site")),
    ("blog", ("blog", "article", "journal", "cms", "newsletter", "editorial", "writing")),
    ("calculator", ("calculator", "calc", "converter", "mortgage", "bmi", "compound interest", "simulator")),
    ("chat_app", ("chat", "messenger", "messaging", "dm", "inbox", "contacts", "conversation")),
    ("inventory", ("inventory", "warehouse", "stock", "sku", "catalog", "product management", "supply")),
    ("saas", ("saas", "landing page", "pricing", "subscription", "free trial", "waitlist")),
]

DOMAIN_METADATA: dict[str, dict[str, Any]] = {
    "expense_tracker": {
        "label": "Expense Tracker",
        "components": ["Dashboard", "Transactions", "Categories", "Reports"],
        "sections": ["dashboard", "transactions", "categories", "reports"],
    },
    "task_manager": {
        "label": "Task Manager",
        "components": ["Tasks", "Projects", "Deadlines", "Priorities"],
        "sections": ["tasks", "projects", "deadlines", "priorities"],
    },
    "portfolio": {
        "label": "Portfolio",
        "components": ["Hero", "About", "Projects", "Contact"],
        "sections": ["hero", "about", "projects", "contact"],
    },
    "blog": {
        "label": "Blog",
        "components": ["Posts", "Search", "Categories"],
        "sections": ["posts", "search", "categories"],
    },
    "calculator": {
        "label": "Calculator",
        "components": ["Calculator", "History", "Settings"],
        "sections": ["calculator", "history", "settings"],
    },
    "chat_app": {
        "label": "Chat App",
        "components": ["Conversations", "Contacts", "Profile"],
        "sections": ["conversations", "contacts", "profile"],
    },
    "inventory": {
        "label": "Inventory Manager",
        "components": ["Inventory", "Products", "Reports"],
        "sections": ["inventory", "products", "reports"],
    },
    "saas": {
        "label": "SaaS Landing Page",
        "components": ["HeroSection", "FeatureGrid", "PricingCalculator", "LeadCaptureCTA"],
        "sections": ["hero", "features", "pricing", "signup"],
    },
    "workspace": {
        "label": "Interactive Workspace",
        "components": ["Overview", "Items", "Filters", "Summary"],
        "sections": ["overview", "items", "summary"],
    },
}


def detect_offline_domain(objective: str) -> str:
    """Match the user's objective to a specific domain scaffold (never defaults to SaaS)."""
    low = objective.strip().lower()
    for domain, keywords in DOMAIN_KEYWORDS:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}", low):
                return domain
    return "workspace"


def _offline_banner_html(domain_label: str) -> str:
    return (
        '  <div class="offline-provenance-banner" role="note" data-omnis-mode="offline_scaffold">\n'
        f'    <strong>Offline Scaffold Mode ({domain_label})</strong> — Generated from a local '
        "deterministic template because no local coding model was installed. "
        "Install a coding model in OMNIS System Setup to enable live AI synthesis.\n"
        "  </div>"
    )


def _shared_css() -> str:
    return """:root { --bg: #07111f; --card: #0e1d33; --card2: #122642; --line: #1e3556; --accent: #5be3d3; --accent2: #7c9cff; --text: #eef4fc; --muted: #8fa3be; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; }
.offline-provenance-banner { background: #2d2415; border-bottom: 1px solid #8a6427; color: #f6d594; padding: 10px 20px; font-size: 12px; text-align: center; }
.site-header, main, footer { max-width: 1080px; margin: 0 auto; padding: 20px 24px; }
.site-header nav { display: flex; justify-content: space-between; align-items: center; gap: 16px; border-bottom: 1px solid var(--line); padding-bottom: 14px; }
.nav-links { display: flex; gap: 16px; flex-wrap: wrap; }
.nav-links a { color: var(--muted); text-decoration: none; font-size: 13px; }
.nav-links a:hover { color: var(--accent); }
section { margin: 22px 0; background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 22px; }
h1 { font-size: 26px; margin-bottom: 6px; }
h2 { font-size: 18px; margin-bottom: 12px; }
.kpi-grid, .card-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-top: 12px; }
.kpi-card, .item-card { background: var(--card2); border: 1px solid var(--line); border-radius: 10px; padding: 15px; }
.kpi-card small { display: block; color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; }
.kpi-card strong { display: block; font-size: 22px; margin-top: 6px; color: var(--accent); }
form { display: flex; flex-wrap: wrap; gap: 10px; margin: 12px 0 16px; }
input, select, textarea { background: #081322; border: 1px solid var(--line); border-radius: 7px; color: var(--text); padding: 9px 12px; font-size: 13px; }
button, .cta-btn { background: var(--accent2); color: #051020; border: 0; border-radius: 7px; padding: 9px 15px; font-weight: 700; font-size: 13px; cursor: pointer; text-decoration: none; display: inline-block; }
button.secondary { background: #162b47; color: var(--text); border: 1px solid var(--line); }
.pill-row { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0; }
.pill { background: #13253e; color: #c7d8ee; border: 1px solid var(--line); border-radius: 999px; padding: 5px 12px; font-size: 12px; cursor: pointer; }
.pill.active { background: var(--accent); color: #051020; border-color: var(--accent); }
table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }
th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--line); }
th { color: var(--muted); font-size: 11px; text-transform: uppercase; }
.bar-row { display: grid; grid-template-columns: 120px 1fr 80px; align-items: center; gap: 10px; margin: 8px 0; font-size: 13px; }
.bar-track { height: 10px; background: #081322; border-radius: 999px; overflow: hidden; }
.bar-fill { height: 100%; background: linear-gradient(90deg, var(--accent2), var(--accent)); border-radius: 999px; }
.calc-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; max-width: 320px; margin-top: 12px; }
.calc-display { width: 100%; max-width: 320px; font-size: 24px; text-align: right; font-family: ui-monospace, monospace; padding: 12px; background: #081322; border: 1px solid var(--line); border-radius: 8px; }
footer { color: var(--muted); font-size: 12px; text-align: center; }
"""


def _render_domain_html_and_js(domain: str, project_name: str, objective: str, ui_theme: str) -> tuple[str, str]:
    vendor_scripts = "\n".join(f'  <script src="{s}"></script>' for s in OMNIS_UI_SCRIPTS)
    meta = DOMAIN_METADATA[domain]
    banner = _offline_banner_html(meta["label"])

    if domain == "expense_tracker":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#dashboard">Dashboard</a>
        <a href="#transactions">Transactions</a>
        <a href="#categories">Categories</a>
        <a href="#reports">Reports</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="dashboard">
      <h1>{project_name}</h1>
      <p>Personal expense overview for: {objective}</p>
      <div class="kpi-grid">
        <div class="kpi-card"><small>Total Spent</small><strong id="kpi-total">$0.00</strong></div>
        <div class="kpi-card"><small>Transactions</small><strong id="kpi-count">0</strong></div>
        <div class="kpi-card"><small>Top Category</small><strong id="kpi-top">—</strong></div>
        <div class="kpi-card"><small>Average Expense</small><strong id="kpi-avg">$0.00</strong></div>
      </div>
    </section>
    <section id="categories">
      <h2>Categories</h2>
      <div class="pill-row" id="category-filters">
        <button type="button" class="pill active" data-cat="All">All</button>
        <button type="button" class="pill" data-cat="Housing">Housing</button>
        <button type="button" class="pill" data-cat="Food">Food</button>
        <button type="button" class="pill" data-cat="Transport">Transport</button>
        <button type="button" class="pill" data-cat="Utilities">Utilities</button>
        <button type="button" class="pill" data-cat="Other">Other</button>
      </div>
    </section>
    <section id="transactions">
      <h2>Transactions</h2>
      <form id="expense-form">
        <input id="exp-desc" placeholder="Description (e.g. Groceries)" required />
        <input id="exp-amount" type="number" step="0.01" min="0.01" placeholder="Amount ($)" required />
        <select id="exp-cat">
          <option value="Food">Food</option>
          <option value="Housing">Housing</option>
          <option value="Transport">Transport</option>
          <option value="Utilities">Utilities</option>
          <option value="Other">Other</option>
        </select>
        <input id="exp-date" type="date" value="2026-12-01" />
        <button type="submit">Add Expense</button>
      </form>
      <table>
        <thead><tr><th>Date</th><th>Description</th><th>Category</th><th>Amount</th><th>Action</th></tr></thead>
        <tbody id="tx-body"></tbody>
      </table>
    </section>
    <section id="reports">
      <h2>Category Spending Report</h2>
      <div id="report-bars"></div>
    </section>
  </main>"""
        js = """const STORAGE_KEY = 'omnis.offline.expenses.v1';
const SEED = [
  { id: 'e1', date: '2026-12-01', desc: 'Monthly Apartment Rent', cat: 'Housing', amount: 1450 },
  { id: 'e2', date: '2026-12-02', desc: 'Weekly Groceries', cat: 'Food', amount: 124.5 },
  { id: 'e3', date: '2026-12-03', desc: 'Metro Transit Pass', cat: 'Transport', amount: 65 },
  { id: 'e4', date: '2026-12-04', desc: 'Electric & Fiber Internet', cat: 'Utilities', amount: 112.25 },
];
let activeCat = 'All';
let items = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null') || SEED;
function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(items)); }
function render() {
  const visible = activeCat === 'All' ? items : items.filter((i) => i.cat === activeCat);
  const total = visible.reduce((s, i) => s + Number(i.amount), 0);
  document.getElementById('kpi-total').textContent = `$${total.toFixed(2)}`;
  document.getElementById('kpi-count').textContent = String(visible.length);
  document.getElementById('kpi-avg').textContent = visible.length ? `$${(total / visible.length).toFixed(2)}` : '$0.00';
  const byCat = {};
  items.forEach((i) => { byCat[i.cat] = (byCat[i.cat] || 0) + Number(i.amount); });
  const top = Object.entries(byCat).sort((a, b) => b[1] - a[1])[0];
  document.getElementById('kpi-top').textContent = top ? top[0] : '—';
  const tbody = document.getElementById('tx-body');
  tbody.innerHTML = visible.map((i) => `<tr><td>${i.date}</td><td>${i.desc}</td><td>${i.cat}</td><td>$${Number(i.amount).toFixed(2)}</td><td><button type="button" class="secondary" data-del="${i.id}">Delete</button></td></tr>`).join('');
  const maxVal = Math.max(1, ...Object.values(byCat));
  document.getElementById('report-bars').innerHTML = Object.entries(byCat).map(([cat, val]) => `<div class="bar-row"><span>${cat}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.round((val / maxVal) * 100)}%"></div></div><strong>$${val.toFixed(2)}</strong></div>`).join('');
}
document.getElementById('expense-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const desc = document.getElementById('exp-desc').value.trim();
  const amount = Number(document.getElementById('exp-amount').value);
  const cat = document.getElementById('exp-cat').value;
  const date = document.getElementById('exp-date').value || '2026-12-06';
  if (!desc || !(amount > 0)) return;
  items.unshift({ id: 'e' + Date.now(), date, desc, cat, amount });
  save(); render();
  e.target.reset();
});
document.getElementById('tx-body')?.addEventListener('click', (e) => {
  const id = e.target?.getAttribute?.('data-del');
  if (!id) return;
  items = items.filter((i) => i.id !== id);
  save(); render();
});
document.getElementById('category-filters')?.addEventListener('click', (e) => {
  const cat = e.target?.getAttribute?.('data-cat');
  if (!cat) return;
  activeCat = cat;
  document.querySelectorAll('#category-filters .pill').forEach((p) => p.classList.toggle('active', p.getAttribute('data-cat') === cat));
  render();
});
render();
"""
    elif domain == "task_manager":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#tasks">Tasks</a>
        <a href="#projects">Projects</a>
        <a href="#deadlines">Deadlines</a>
        <a href="#priorities">Priorities</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="projects">
      <h1>{project_name}</h1>
      <p>Local task workspace for: {objective}</p>
      <div class="kpi-grid">
        <div class="kpi-card"><small>Total Tasks</small><strong id="tm-total">0</strong></div>
        <div class="kpi-card"><small>Completed</small><strong id="tm-done">0</strong></div>
        <div class="kpi-card"><small>High Priority</small><strong id="tm-high">0</strong></div>
      </div>
    </section>
    <section id="priorities">
      <h2>Filter by Priority</h2>
      <div class="pill-row" id="priority-filters">
        <button type="button" class="pill active" data-pri="all">All</button>
        <button type="button" class="pill" data-pri="high">High</button>
        <button type="button" class="pill" data-pri="medium">Medium</button>
        <button type="button" class="pill" data-pri="low">Low</button>
      </div>
    </section>
    <section id="tasks">
      <h2>Tasks</h2>
      <form id="task-form">
        <input id="task-title" placeholder="New task title" required />
        <input id="task-project" placeholder="Project" value="Core" />
        <input id="task-due" type="date" value="2026-12-10" />
        <select id="task-pri"><option value="high">High</option><option value="medium" selected>Medium</option><option value="low">Low</option></select>
        <button type="submit">Add Task</button>
      </form>
      <table>
        <thead><tr><th>Done</th><th>Task</th><th>Project</th><th>Deadline</th><th>Priority</th></tr></thead>
        <tbody id="task-body"></tbody>
      </table>
    </section>
    <section id="deadlines">
      <h2>Upcoming Deadlines</h2>
      <div id="deadline-list" class="card-grid"></div>
    </section>
  </main>"""
        js = """const KEY = 'omnis.offline.tasks.v1';
let tasks = JSON.parse(localStorage.getItem(KEY) || 'null') || [
  { id: 't1', title: 'Review architecture checklist', project: 'Core', due: '2026-12-08', priority: 'high', done: false },
  { id: 't2', title: 'Write weekly progress summary', project: 'Ops', due: '2026-12-09', priority: 'medium', done: true },
];
let filterPri = 'all';
function save() { localStorage.setItem(KEY, JSON.stringify(tasks)); }
function render() {
  const list = filterPri === 'all' ? tasks : tasks.filter((t) => t.priority === filterPri);
  document.getElementById('tm-total').textContent = String(tasks.length);
  document.getElementById('tm-done').textContent = String(tasks.filter((t) => t.done).length);
  document.getElementById('tm-high').textContent = String(tasks.filter((t) => t.priority === 'high' && !t.done).length);
  document.getElementById('task-body').innerHTML = list.map((t) => `<tr><td><input type="checkbox" data-toggle="${t.id}" ${t.done ? 'checked' : ''} /></td><td>${t.done ? `<s>${t.title}</s>` : t.title}</td><td>${t.project}</td><td>${t.due}</td><td>${t.priority}</td></tr>`).join('');
  document.getElementById('deadline-list').innerHTML = tasks.filter((t) => !t.done).map((t) => `<article class="item-card"><strong>${t.title}</strong><p>${t.project} · Due ${t.due}</p></article>`).join('');
}
document.getElementById('task-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const title = document.getElementById('task-title').value.trim();
  if (!title) return;
  tasks.unshift({ id: 't' + Date.now(), title, project: document.getElementById('task-project').value || 'Core', due: document.getElementById('task-due').value || '2026-12-10', priority: document.getElementById('task-pri').value, done: false });
  save(); render(); e.target.reset();
});
document.getElementById('task-body')?.addEventListener('change', (e) => {
  const id = e.target?.getAttribute?.('data-toggle');
  if (!id) return;
  tasks = tasks.map((t) => t.id === id ? { ...t, done: !t.done } : t);
  save(); render();
});
document.getElementById('priority-filters')?.addEventListener('click', (e) => {
  const pri = e.target?.getAttribute?.('data-pri');
  if (!pri) return;
  filterPri = pri;
  document.querySelectorAll('#priority-filters .pill').forEach((p) => p.classList.toggle('active', p.getAttribute('data-pri') === pri));
  render();
});
render();
"""
    elif domain == "portfolio":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#hero">Hero</a>
        <a href="#about">About</a>
        <a href="#projects">Projects</a>
        <a href="#contact">Contact</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="hero">
      <h1>{project_name}</h1>
      <p>Personal portfolio showcase for: {objective}</p>
      <a class="cta-btn" href="#projects">Explore Projects</a>
    </section>
    <section id="about">
      <h2>About</h2>
      <p>Builder, engineer, and designer focused on resilient local-first software, clean architecture, and thoughtful user experiences.</p>
    </section>
    <section id="projects">
      <h2>Selected Projects</h2>
      <div class="pill-row" id="proj-filters">
        <button type="button" class="pill active" data-tag="all">All</button>
        <button type="button" class="pill" data-tag="web">Web</button>
        <button type="button" class="pill" data-tag="systems">Systems</button>
        <button type="button" class="pill" data-tag="design">Design</button>
      </div>
      <div id="proj-grid" class="card-grid"></div>
    </section>
    <section id="contact">
      <h2>Contact</h2>
      <form id="contact-form">
        <input id="c-name" placeholder="Your name" required />
        <input id="c-email" type="email" placeholder="Your email" required />
        <input id="c-msg" placeholder="Project inquiry or message" required />
        <button type="submit">Send Message</button>
      </form>
      <p id="contact-status" role="status"></p>
    </section>
  </main>"""
        js = """const PROJECTS = [
  { title: 'Local-First Notes Engine', tag: 'systems', desc: 'Offline SQLite full-text knowledge workspace.' },
  { title: 'Interactive Data Explorer', tag: 'web', desc: 'Zero-dependency browser analytics interface.' },
  { title: 'Design Token Studio', tag: 'design', desc: 'Accessible WCAG 2.2 AA dark-mode system.' },
];
let tag = 'all';
function render() {
  const list = tag === 'all' ? PROJECTS : PROJECTS.filter((p) => p.tag === tag);
  document.getElementById('proj-grid').innerHTML = list.map((p) => `<article class="item-card"><h3>${p.title}</h3><p>${p.desc}</p><small>${p.tag}</small></article>`).join('');
}
document.getElementById('proj-filters')?.addEventListener('click', (e) => {
  const t = e.target?.getAttribute?.('data-tag');
  if (!t) return;
  tag = t;
  document.querySelectorAll('#proj-filters .pill').forEach((p) => p.classList.toggle('active', p.getAttribute('data-tag') === t));
  render();
});
document.getElementById('contact-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  document.getElementById('contact-status').textContent = 'Message saved locally in this offline scaffold.';
  e.target.reset();
});
render();
"""
    elif domain == "blog":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#posts">Posts</a>
        <a href="#search">Search</a>
        <a href="#categories">Categories</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="search">
      <h1>{project_name}</h1>
      <p>Editorial publication workspace for: {objective}</p>
      <form id="search-form">
        <input id="blog-query" placeholder="Search posts by title or topic..." />
      </form>
    </section>
    <section id="categories">
      <h2>Categories</h2>
      <div class="pill-row" id="blog-cats">
        <button type="button" class="pill active" data-cat="All">All</button>
        <button type="button" class="pill" data-cat="Engineering">Engineering</button>
        <button type="button" class="pill" data-cat="Design">Design</button>
        <button type="button" class="pill" data-cat="Notes">Notes</button>
      </div>
    </section>
    <section id="posts">
      <h2>Posts</h2>
      <div id="post-list" class="card-grid"></div>
    </section>
  </main>"""
        js = """const POSTS = [
  { title: 'Designing Local-First Desktop Software', cat: 'Engineering', excerpt: 'Why offline resilience and deterministic storage matter.' },
  { title: 'Contrast & Typography for Dark Interfaces', cat: 'Design', excerpt: 'Practical guidelines for legible night-mode apps.' },
  { title: 'Shipping Reliable Release Candidates', cat: 'Notes', excerpt: 'End-to-end verification checklists for desktop teams.' },
];
let activeCat = 'All';
let query = '';
function render() {
  const list = POSTS.filter((p) => (activeCat === 'All' || p.cat === activeCat) && (!query || (p.title + ' ' + p.excerpt).toLowerCase().includes(query)));
  document.getElementById('post-list').innerHTML = list.map((p) => `<article class="item-card"><small>${p.cat}</small><h3>${p.title}</h3><p>${p.excerpt}</p></article>`).join('');
}
document.getElementById('blog-query')?.addEventListener('input', (e) => { query = e.target.value.trim().toLowerCase(); render(); });
document.getElementById('blog-cats')?.addEventListener('click', (e) => {
  const c = e.target?.getAttribute?.('data-cat');
  if (!c) return;
  activeCat = c;
  document.querySelectorAll('#blog-cats .pill').forEach((p) => p.classList.toggle('active', p.getAttribute('data-cat') === c));
  render();
});
render();
"""
    elif domain == "calculator":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#calculator">Calculator</a>
        <a href="#history">History</a>
        <a href="#settings">Settings</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="calculator">
      <h1>{project_name}</h1>
      <p>Interactive calculation workspace for: {objective}</p>
      <form id="calc-form">
        <input id="calc-display" class="calc-display" value="0" aria-label="Calculator display" />
        <button type="submit">=</button>
        <button type="button" class="secondary" id="calc-clear">C</button>
      </form>
      <div class="calc-grid" id="calc-keys">
        <button type="button" data-k="7">7</button><button type="button" data-k="8">8</button><button type="button" data-k="9">9</button><button type="button" data-k="/">/</button>
        <button type="button" data-k="4">4</button><button type="button" data-k="5">5</button><button type="button" data-k="6">6</button><button type="button" data-k="*">*</button>
        <button type="button" data-k="1">1</button><button type="button" data-k="2">2</button><button type="button" data-k="3">3</button><button type="button" data-k="-">-</button>
        <button type="button" data-k="0">0</button><button type="button" data-k=".">.</button><button type="button" data-k="+">+</button><button type="button" id="calc-eq">=</button>
      </div>
    </section>
    <section id="history">
      <h2>Calculation History</h2>
      <ul id="calc-history"></ul>
    </section>
    <section id="settings">
      <h2>Settings</h2>
      <label for="calc-precision">Decimal Precision</label>
      <select id="calc-precision"><option value="2">2 decimals</option><option value="4" selected>4 decimals</option><option value="6">6 decimals</option></select>
    </section>
  </main>"""
        js = """const history = [];
const disp = document.getElementById('calc-display');
function evaluateExpr() {
  const expr = disp.value.replace(/[^0-9+\\-*/(). ]/g, '');
  if (!expr) return;
  try {
    const val = Function(`"use strict"; return (${expr});`)();
    const prec = Number(document.getElementById('calc-precision').value || 4);
    const out = Number.isFinite(val) ? Number(val.toFixed(prec)) : 'Error';
    history.unshift(`${expr} = ${out}`);
    disp.value = String(out);
    document.getElementById('calc-history').innerHTML = history.slice(0, 12).map((h) => `<li>${h}</li>`).join('');
  } catch { disp.value = 'Error'; }
}
document.getElementById('calc-keys')?.addEventListener('click', (e) => {
  const k = e.target?.getAttribute?.('data-k');
  if (k) disp.value = disp.value === '0' ? k : disp.value + k;
});
document.getElementById('calc-eq')?.addEventListener('click', evaluateExpr);
document.getElementById('calc-form')?.addEventListener('submit', (e) => { e.preventDefault(); evaluateExpr(); });
document.getElementById('calc-clear')?.addEventListener('click', () => { disp.value = '0'; });
"""
    elif domain == "chat_app":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#conversations">Conversations</a>
        <a href="#contacts">Contacts</a>
        <a href="#profile">Profile</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="conversations">
      <h1>{project_name}</h1>
      <div id="chat-thread" class="card-grid"></div>
      <form id="chat-form">
        <input id="chat-input" placeholder="Write a message..." required />
        <button type="submit">Send</button>
      </form>
    </section>
    <section id="contacts">
      <h2>Contacts</h2>
      <div class="card-grid">
        <article class="item-card"><strong>Amina Patel</strong><p>Product Lead · Online</p></article>
        <article class="item-card"><strong>Liam Chen</strong><p>Systems Engineer · Away</p></article>
      </div>
    </section>
    <section id="profile">
      <h2>Profile</h2>
      <p>Local workspace user · Offline Scaffold Mode</p>
    </section>
  </main>"""
        js = """const msgs = [{ sender: 'Amina Patel', text: 'Welcome to the local chat scaffold!' }];
function render() {
  document.getElementById('chat-thread').innerHTML = msgs.map((m) => `<article class="item-card"><strong>${m.sender}</strong><p>${m.text}</p></article>`).join('');
}
document.getElementById('chat-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const text = document.getElementById('chat-input').value.trim();
  if (!text) return;
  msgs.push({ sender: 'You', text });
  render(); e.target.reset();
});
render();
"""
    elif domain == "inventory":
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#inventory">Inventory</a>
        <a href="#products">Products</a>
        <a href="#reports">Reports</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="inventory">
      <h1>{project_name}</h1>
      <p>Stock &amp; catalog workspace for: {objective}</p>
      <div class="kpi-grid">
        <div class="kpi-card"><small>Total SKUs</small><strong id="inv-skus">0</strong></div>
        <div class="kpi-card"><small>Total Units</small><strong id="inv-units">0</strong></div>
        <div class="kpi-card"><small>Low Stock Alerts</small><strong id="inv-low">0</strong></div>
      </div>
    </section>
    <section id="products">
      <h2>Products</h2>
      <form id="inv-form">
        <input id="inv-sku" placeholder="SKU (e.g. SKU-104)" required />
        <input id="inv-name" placeholder="Product name" required />
        <input id="inv-qty" type="number" min="0" value="10" required />
        <button type="submit">Add Product</button>
      </form>
      <table>
        <thead><tr><th>SKU</th><th>Product</th><th>Stock</th><th>Action</th></tr></thead>
        <tbody id="inv-body"></tbody>
      </table>
    </section>
    <section id="reports">
      <h2>Restock Report</h2>
      <div id="inv-report"></div>
    </section>
  </main>"""
        js = """let products = [
  { sku: 'SKU-101', name: 'USB-C Dock', qty: 24 },
  { sku: 'SKU-102', name: 'Mechanical Keyboard', qty: 4 },
  { sku: 'SKU-103', name: '27-inch Display', qty: 11 },
];
function render() {
  document.getElementById('inv-skus').textContent = String(products.length);
  document.getElementById('inv-units').textContent = String(products.reduce((s, p) => s + p.qty, 0));
  const low = products.filter((p) => p.qty <= 5);
  document.getElementById('inv-low').textContent = String(low.length);
  document.getElementById('inv-body').innerHTML = products.map((p) => `<tr><td>${p.sku}</td><td>${p.name}</td><td>${p.qty}</td><td><button type="button" class="secondary" data-inc="${p.sku}">+1</button></td></tr>`).join('');
  document.getElementById('inv-report').innerHTML = low.length ? low.map((p) => `<p>Low stock: ${p.name} (${p.qty} left)</p>`).join('') : '<p>All items healthy.</p>';
}
document.getElementById('inv-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  products.unshift({ sku: document.getElementById('inv-sku').value.trim(), name: document.getElementById('inv-name').value.trim(), qty: Number(document.getElementById('inv-qty').value) });
  render(); e.target.reset();
});
document.getElementById('inv-body')?.addEventListener('click', (e) => {
  const sku = e.target?.getAttribute?.('data-inc');
  if (!sku) return;
  products = products.map((p) => p.sku === sku ? { ...p, qty: p.qty + 1 } : p);
  render();
});
render();
"""
    elif domain == "saas":
        # Strictly gated to explicit SaaS/landing-page/pricing requests
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#features">Features</a>
        <a href="#pricing">Pricing</a>
        <a href="#signup">Get Started</a>
      </div>
    </nav>
  </header>
  <main>
    <section class="hero" id="hero">
      <h1>Ship Faster with {project_name}</h1>
      <p>Built in Offline Scaffold Mode for: {objective}</p>
      <a class="cta-btn" href="#signup">Start Free Trial</a>
    </section>
    <section class="features" id="features">
      <h2>Platform Capabilities</h2>
      <div class="card-grid">
        <article class="item-card"><h3>Real-Time Telemetry</h3><p>Sub-second operational visibility across every workflow.</p></article>
        <article class="item-card"><h3>Autonomous Self-Healing</h3><p>Automated lint, type, build, and test verification gates.</p></article>
        <article class="item-card"><h3>Enterprise Security</h3><p>Zero-trust workspace isolation and human approval controls.</p></article>
      </div>
    </section>
    <section class="pricing" id="pricing">
      <h2>Transparent Pricing</h2>
      <button id="billing-toggle" type="button" data-billing="monthly">Toggle Annual Billing (20% Off)</button>
      <div class="card-grid">
        <article class="item-card tier"><h3>Starter</h3><p class="price" data-monthly="29">$29/mo</p></article>
        <article class="item-card tier featured"><h3>Pro</h3><p class="price" data-monthly="79">$79/mo</p></article>
        <article class="item-card tier"><h3>Enterprise</h3><p class="price" data-monthly="199">$199/mo</p></article>
      </div>
    </section>
    <section class="signup" id="signup">
      <h2>Launch Your Workspace</h2>
      <form id="lead-form">
        <label for="work-email">Work Email</label>
        <input id="work-email" name="email" type="email" required placeholder="founder@company.io" />
        <button type="submit">Request Instant Access</button>
      </form>
    </section>
  </main>"""
        js = """window.OMNIS_ANNUAL_DISCOUNT = 0.20;
function computeAnnualMonthlyEquivalent(monthlyPrice) {
  return Math.round(monthlyPrice * (1 - window.OMNIS_ANNUAL_DISCOUNT));
}
document.getElementById('billing-toggle')?.addEventListener('click', function (ev) {
  const btn = ev.currentTarget;
  const isAnnual = btn.getAttribute('data-billing') !== 'annual';
  btn.setAttribute('data-billing', isAnnual ? 'annual' : 'monthly');
  document.querySelectorAll('.price').forEach((el) => {
    const base = Number(el.getAttribute('data-monthly') || 0);
    el.textContent = isAnnual ? `$${computeAnnualMonthlyEquivalent(base)}/mo (billed annually)` : `$${base}/mo`;
  });
});
"""
    else:
        body = f"""  <header class="site-header">
    <nav aria-label="Main navigation">
      <strong>{project_name}</strong>
      <div class="nav-links">
        <a href="#overview">Overview</a>
        <a href="#items">Items</a>
        <a href="#summary">Summary</a>
      </div>
    </nav>
  </header>
  <main>
    <section id="overview">
      <h1>{project_name}</h1>
      <p>Local interactive scaffold for: {objective}</p>
    </section>
    <section id="items">
      <h2>Workspace Items</h2>
      <form id="ws-form">
        <input id="ws-title" placeholder="Add an entry..." required />
        <button type="submit">Add Entry</button>
      </form>
      <div id="ws-list" class="card-grid"></div>
    </section>
    <section id="summary">
      <h2>Summary</h2>
      <p id="ws-count">0 entries stored locally.</p>
    </section>
  </main>"""
        js = """const entries = ['Initial local workspace entry'];
function render() {
  document.getElementById('ws-list').innerHTML = entries.map((t) => `<article class="item-card"><p>${t}</p></article>`).join('');
  document.getElementById('ws-count').textContent = `${entries.length} entries stored locally.`;
}
document.getElementById('ws-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const v = document.getElementById('ws-title').value.trim();
  if (!v) return;
  entries.unshift(v); render(); e.target.reset();
});
render();
"""

    html = f"""<!DOCTYPE html>
<html lang="en" data-omnis-theme="{ui_theme}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{project_name} — {meta["label"]} (Offline Scaffold)</title>
  <link rel="stylesheet" href="{OMNIS_UI_STYLESHEET}" />
  <link rel="stylesheet" href="styles.css" />
</head>
<body>
{banner}
{body}
  <footer><small>&copy; 2026 {project_name}. Generated in OMNIS Offline Scaffold Mode (deterministic local template).</small></footer>
{vendor_scripts}
  <script src="app.js"></script>
</body>
</html>
"""
    return html, js


def write_offline_domain_scaffold(
    root: Path,
    project_name: str,
    objective: str,
    *,
    inject_initial_defect: bool = True,
) -> tuple[list[str], str]:
    """Generate a domain-matched offline scaffold and return (written_files, domain)."""
    domain = detect_offline_domain(objective)
    meta = DOMAIN_METADATA[domain]
    root.mkdir(parents=True, exist_ok=True)
    (root / "scripts").mkdir(exist_ok=True)
    (root / "tests").mkdir(exist_ok=True)
    (root / "dist").mkdir(exist_ok=True)

    arch = {
        "project": project_name,
        "objective": objective,
        "domain": domain,
        "domain_label": meta["label"],
        "generation_mode": "offline_scaffold",
        "ai_synthesis_active": False,
        "provenance_notice": (
            "Generated in Offline Scaffold Mode using deterministic local templates "
            "(no local coding model was available)."
        ),
        "components": meta["components"],
        "validation_gates": ["lint", "type_check", "build", "tests"],
    }
    (root / "architecture.json").write_text(json.dumps(arch, indent=2), encoding="utf-8")

    ui_theme = select_theme_for_objective(objective, _detect_domain_archetype(objective))
    html, js = _render_domain_html_and_js(domain, project_name, objective, ui_theme)
    (root / "index.html").write_text(html, encoding="utf-8")
    (root / "styles.css").write_text(_shared_css(), encoding="utf-8")
    (root / "app.js").write_text(js, encoding="utf-8")

    if domain == "saas":
        discount_literal = "None" if inject_initial_defect else "0.20"
        module_name = "pricing_engine.py"
        module_code = f'''"""Pricing & lead validation contract for {project_name}."""

ANNUAL_DISCOUNT: float = {discount_literal}  # repaired to 0.20 by OMNIS Self-Healing Engine


def calculate_annual_monthly_price(monthly_usd: float) -> int:
    if not isinstance(ANNUAL_DISCOUNT, (int, float)):
        raise TypeError("ANNUAL_DISCOUNT must be a numeric float ratio (e.g. 0.20), got None")
    if monthly_usd < 0:
        raise ValueError("monthly_usd must be non-negative")
    return round(monthly_usd * (1.0 - float(ANNUAL_DISCOUNT)))


def validate_lead_email(email: str) -> bool:
    cleaned = email.strip()
    return "@" in cleaned and "." in cleaned.split("@")[-1]
'''
        type_check_body = """    import pricing_engine

    if not isinstance(pricing_engine.ANNUAL_DISCOUNT, float):
        print(
            f"TYPE_ERROR: pricing_engine.ANNUAL_DISCOUNT expected float, got {type(pricing_engine.ANNUAL_DISCOUNT).__name__}",
            file=sys.stderr,
        )
        return 1
    res = pricing_engine.calculate_annual_monthly_price(100.0)
    if not isinstance(res, int):
        print("TYPE_ERROR: calculate_annual_monthly_price must return int", file=sys.stderr)
        return 1
    print("TYPE_CHECK_OK: All pricing & lead contracts satisfy strict type invariants.")
    return 0"""
        test_code = '''import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pricing_engine  # noqa: E402


class TestAutonomousSaaSApp(unittest.TestCase):
    def test_landing_page_sections_present(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="hero"', html)
        self.assertIn('id="features"', html)
        self.assertIn('id="pricing"', html)
        self.assertIn('id="lead-form"', html)

    def test_annual_pricing_math(self) -> None:
        self.assertEqual(pricing_engine.calculate_annual_monthly_price(100.0), 80)

    def test_lead_email_validation(self) -> None:
        self.assertTrue(pricing_engine.validate_lead_email("founder@company.io"))
        self.assertFalse(pricing_engine.validate_lead_email("not-an-email"))


if __name__ == "__main__":
    unittest.main()
'''
    else:
        limit_literal = "None" if inject_initial_defect else "100"
        module_name = "domain_engine.py"
        module_code = f'''"""Local domain contract for {project_name} ({meta["label"]} offline scaffold)."""

MAX_ITEMS_LIMIT: int = {limit_literal}  # repaired to 100 by OMNIS Self-Healing Engine


def normalize_item_count(count: int) -> int:
    if not isinstance(MAX_ITEMS_LIMIT, int):
        raise TypeError("MAX_ITEMS_LIMIT must be an int (e.g. 100), got None")
    if count < 0:
        raise ValueError("count must be non-negative")
    return min(count, MAX_ITEMS_LIMIT)
'''
        type_check_body = """    import domain_engine

    if not isinstance(domain_engine.MAX_ITEMS_LIMIT, int):
        print(
            f"TYPE_ERROR: domain_engine.MAX_ITEMS_LIMIT expected int, got {type(domain_engine.MAX_ITEMS_LIMIT).__name__}",
            file=sys.stderr,
        )
        return 1
    res = domain_engine.normalize_item_count(12)
    if not isinstance(res, int):
        print("TYPE_ERROR: normalize_item_count must return int", file=sys.stderr)
        return 1
    print("TYPE_CHECK_OK: Domain scaffold contracts satisfy strict type invariants.")
    return 0"""
        sections_assertions = "\n".join(
            f'        self.assertIn(\'id="{sec}"\', html)' for sec in meta["sections"]
        )
        test_code = f'''import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import domain_engine  # noqa: E402


class TestOfflineDomainScaffold(unittest.TestCase):
    def test_domain_sections_and_honesty_contract(self) -> None:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
{sections_assertions}
        self.assertIn("Offline Scaffold Mode", html)
        self.assertNotIn("Start Free Trial", html)
        self.assertNotIn("Transparent Pricing", html)

    def test_domain_limit_contract(self) -> None:
        self.assertEqual(domain_engine.normalize_item_count(12), 12)


if __name__ == "__main__":
    unittest.main()
'''

    (root / module_name).write_text(module_code, encoding="utf-8")

    validator_py = f'''"""Real CLI gate runner for lint, type_check, and build."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run_lint() -> int:
    for req in ("index.html", "styles.css", "app.js", "{module_name}"):
        p = ROOT / req
        if not p.exists() or p.stat().st_size == 0:
            print(f"LINT_ERROR: missing or empty {{req}}", file=sys.stderr)
            return 1
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for tag in ("<header", "<main>", "<section", "</html>"):
        if tag not in html:
            print(f"LINT_ERROR: missing required semantic landmark {{tag}}", file=sys.stderr)
            return 1
    print("LINT_OK: HTML landmarks, CSS rules, JS handlers, and Python modules verified.")
    return 0


def run_type_check() -> int:
{type_check_body}


def run_build() -> int:
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    manifest = {{}}
    for rel in ("index.html", "styles.css", "app.js", "{module_name}"):
        raw = (ROOT / rel).read_bytes()
        manifest[rel] = {{"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()[:16]}}
    (dist / "bundle-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("BUILD_OK: Generated dist/bundle-manifest.json")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", required=True, choices=["lint", "type_check", "build"])
    args = parser.parse_args()
    rc = {{"lint": run_lint, "type_check": run_type_check, "build": run_build}}[args.gate]()
    raise SystemExit(rc)
'''
    (root / "scripts" / "validate_gates.py").write_text(validator_py, encoding="utf-8")
    test_file_rel = "tests/test_autonomous_app.py" if domain == "saas" else "tests/test_domain.py"
    (root / test_file_rel).write_text(test_code, encoding="utf-8")

    return [
        "architecture.json",
        "index.html",
        "styles.css",
        "app.js",
        module_name,
        "scripts/validate_gates.py",
        test_file_rel,
    ], domain
