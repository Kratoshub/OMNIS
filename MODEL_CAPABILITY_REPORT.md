# OMNIS Model Capability Detection Report (Phase 1)

**File:** `app/cognition/project_synthesis.py`  
**Endpoint:** `GET /system/workflows/capabilities`

---

## 1. Capability Methods Implemented

Replaced the naive `is_ollama_live()` check (which returned `True` for *any* Ollama model, including embedding-only models) with explicit capability classifiers on `OmnisProjectSynthesisEngine`:

- `has_coding_model()` — returns `True` only when a coding-capable model is installed (`qwen2.5-coder`, `deepseek-coder`, `codestral`, `starcoder`, `codegemma`, `codellama`, `codeqwen`, `granite-code`, `devstral`, `magicoder`, `wizardcoder`, `yi-coder`).
- `has_reasoning_model()` — returns `True` for coding or general reasoning/instruction models (`deepseek-r1`, `qwq`, `llama3`, `qwen2.5`, `qwen3`, `mistral`, `gemma2/3`, `phi3/4`, etc.).
- `has_embedding_model()` — detects `mxbai-embed-large`, `nomic-embed-text`, `bge-*`, `minilm`, `e5-*`, `gte-*`, `arctic-embed`.
- `has_vision_model()` — detects `llava`, `llama3.2-vision`, `moondream`, `bakllava`, `minicpm-v`, `qwen2-vl`, `qwen2.5-vl`, `pixtral`, `internvl`.

## 2. Embedding-Only Guard

- `mxbai-embed-large` and `nomic-embed-text` strictly evaluate to:
  - `has_embedding_model() = True`
  - `has_coding_model() = False`
  - `has_reasoning_model() = False`
- `select_live_model()` filters out all embedding models so an embedding model is never invoked for code synthesis.
- `is_ollama_live()` is preserved only as a deprecated compatibility wrapper delegating to `has_coding_model(force_refresh=True)`.
