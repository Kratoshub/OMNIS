# OMNIS Silent SaaS Fallback Removal Report (Phase 2)

**Files:** `app/cognition/autonomous_engine.py`, `app/cognition/offline_scaffolds.py`

---

## 1. Removed Deceptive Behavior

Previously, when `AutonomousExecutionEngine` could not reach a local Ollama model, `_write_project_artifacts()` silently emitted a hardcoded SaaS landing page (`Ship Faster with {project_name}`, `Transparent Pricing`, `Start Free Trial`, `Work Email`) regardless of what the user asked to build.

## 2. New Truthful Behavior

- `_should_use_live_synthesis()` now requires `self._synthesis.has_coding_model(force_refresh=True)`.
- When no coding model is installed, OMNIS never pretends AI synthesis occurred:
  1. Workflow state is stamped with `generation_mode = "offline_scaffold"`, `ai_synthesis_active = False`, `scaffold_domain = <detected domain>`, and `provenance_notice`.
  2. `architecture.json` records `"generation_mode": "offline_scaffold"` and `"ai_synthesis_active": false`.
  3. The generated HTML includes an explicit top provenance banner (`Offline Scaffold Mode`).
  4. SaaS templates are strictly gated to objectives that explicitly request SaaS / landing-page / pricing functionality.
