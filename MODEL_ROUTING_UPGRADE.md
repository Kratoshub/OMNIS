# OMNIS Model Routing Upgrade Report (Phase 1)

**File:** `app/cognition/project_synthesis.py`

- **Capability-Ranked Model Selection (`rank_coding_models`):**
  - Coder / Repair priority: `qwen2.5-coder:32b` → `qwen2.5-coder:14b` → `devstral` / `codestral` → `deepseek-r1:14b` → `qwen2.5-coder:7b` → `deepseek-coder`.
  - Architect priority: `deepseek-r1:14b` → `qwen2.5-coder:32b` → `qwen2.5-coder:14b` → `codestral` / `devstral` → `qwen2.5-coder:7b`.
  - Embedding-only models (`mxbai-embed-large`, `nomic-embed-text`) are strictly excluded.
- **Hardware-Aware Gating (`_hardware_allows_large_models`):** Automatically prefers 14B models on systems with `>= 15 GB RAM` or `>= 8 GB VRAM`, and demotes to 7B on constrained 8 GB laptops.
- **Upgraded Token Budgets (`get_synthesis_token_budget`):** Raised from `2400` tokens to **`6144` tokens** for 14B+/Codestral/Devstral coding models and **`4096` tokens** for 7B models.
