# OMNIS RC2 Model Recommendation Engine (`MODEL_RECOMMENDATION_ENGINE.md`)

**Module:** `app/hardware.py` (extended) + `app/onboarding/installer.py`  
**Principle:** Deterministic, hardware-grounded recommendations backed by real OS telemetry — zero cloud API calls, zero guesswork, and explicit storage/memory safety guards.

---

## 1. Real Hardware Telemetry Inputs

`detect_hardware()` in [app/hardware.py](file:///C:/OMINS/app/hardware.py) is extended from `{ram_gb, vram_gb, cpu_count}` to a full `HardwareCapabilityProfile` (preserving backward compatibility with existing `ram_gb`, `vram_gb`, `cpu_count` fields used by `tests/test_hardware_cascade.py`):

| Metric | Source (100% Local, `shell=False`) | Fallback if Unavailable |
|---|---|---|
| `ram_gb` (total) & `ram_available_gb` | Windows `GlobalMemoryStatusEx` (`ullTotalPhys`, `ullAvailPhys`); macOS `sysctl hw.memsize`; Linux `/proc/meminfo` | `8.0` / `4.0` |
| `vram_gb` & `gpu_name` | `nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits` (largest discrete GPU) | `0.0` / `"No dedicated NVIDIA GPU detected"` |
| `cpu_count` & `cpu_name` | `os.cpu_count()` + `platform.processor()` / Windows registry `ProcessorNameString` | `1` / `"Unknown CPU"` |
| `disk_free_gb` & `disk_total_gb` | `shutil.disk_usage(ollama_models_dir_or_home)` | `0.0` / `0.0` |
| `os_name` & `os_version` | `platform.system()`, `platform.release()`, `platform.machine()` | `"Unknown"` |
| `ollama_reachable` & `installed_models` | `GET http://127.0.0.1:11434/api/tags` (2.5s timeout) | `False` / `[]` |

---

## 2. Hardware Tier Matrix (4 Presets + Custom Tier)

To align with both lightweight laptops, high-VRAM workstations, and power users running custom local weights, the recommendation engine supports **4 hardware-matched presets plus a `custom` tier**:

| Tier | Hardware Eligibility Rule | General / Reasoning / Summary / Verification | Coding & App Synthesis | Escalation Coding | Embeddings | Total Download Footprint (approx.) |
|---|---|---|---|---|---|---|
| **`lite`** | Default (`< 16 GB RAM` and `< 6 GB VRAM`), **or** `< 12 GB` free disk | `llama3.2:3b` (~2.0 GB) | `qwen2.5-coder:1.5b` (~1.0 GB) | `qwen2.5-coder:3b` (~1.9 GB) | `mxbai-embed-large` (~0.7 GB) | ~5.6 GB |
| **`standard`** | `vram_gb >= 6` **or** `ram_gb >= 16` (and `disk_free_gb >= 14`) | `llama3.1:8b` (~4.9 GB) | `qwen2.5-coder:7b` (~4.7 GB) | `qwen2.5-coder:7b` (shared) | `mxbai-embed-large` (~0.7 GB) | ~10.3 GB |
| **`plus`** | `vram_gb >= 12` **or** `ram_gb >= 32` (and `disk_free_gb >= 22`) | `llama3.1:8b` (~4.9 GB) | `qwen2.5-coder:14b` (~9.0 GB) | `qwen2.5-coder:14b` (shared) | `mxbai-embed-large` (~0.7 GB) | ~14.6 GB |
| **`workstation`** | `vram_gb >= 24` **or** (`ram_gb >= 64` and `vram_gb >= 16`) (and `disk_free_gb >= 35`) | `qwen2.5:14b` (~9.0 GB) | `qwen2.5-coder:14b` (~9.0 GB) | `deepseek-r1:14b` (~9.0 GB) | `mxbai-embed-large` (~0.7 GB) | ~27.7 GB |
| **`custom`** | User-selected override | User-specified Ollama tag | User-specified Ollama tag | User-specified Ollama tag | User-specified (default `mxbai-embed-large`) | Computed dynamically from missing tags |

### Why `standard` & `plus` Consolidate General/Verification onto `llama3.1:8b`
- In RC2 testing on 8 GB VRAM GPUs, mapping `general`, `summary`, `reasoning`, and `verification` to **one** VRAM-resident 8B model (`llama3.1:8b`, 4.9 GB) eliminated 30–60s model-swap thrashing and `<think>` verification timeouts while keeping `qwen2.5-coder:7b` (4.7 GB) dedicated to code synthesis.
- Existing `StaticModelRegistry` specialty merging (committed in RC2 Step 2) cleanly supports multiple roles sharing one installed model tag.

---

## 3. Deterministic Selection & Safety Guardrails

```python
def recommend_tier(profile: HardwareCapabilityProfile) -> TierRecommendation:
    # 1. Compute base compute tier from VRAM and RAM
    if profile.vram_gb >= 24 or (profile.ram_gb >= 64 and profile.vram_gb >= 16):
        tier = ModelTier.WORKSTATION
    elif profile.vram_gb >= 12 or profile.ram_gb >= 32:
        tier = ModelTier.PLUS
    elif profile.vram_gb >= 6 or profile.ram_gb >= 16:
        tier = ModelTier.STANDARD
    else:
        tier = ModelTier.LITE

    # 2. Disk-headroom safety downgrade (only counts models NOT already installed)
    #    Ensures OMNIS never recommends a download that would fill the user's drive
    #    (requires missing_gb + 4.0 GB safety margin <= disk_free_gb).
```

### Explicit Warnings Surfaced to the User
- **Disk safety warning:** If `disk_free_gb < missing_download_gb + 4.0`, the engine downgrades the recommendation to the highest tier that fits safely and displays the exact free GB vs. required GB.
- **Manual override warning:** Users are always free to select a higher tier in Step 4, with a clear amber advisory (e.g., *"Requires ~14.6 GB disk and 12 GB+ VRAM; on 8 GB VRAM this tier will partially offload to CPU RAM"*).
- **Already-installed detection:** Exact tag matching (`name == tag` or `name == f"{tag}:latest"`) marks already-installed models as `Installed ✓` and excludes them from both download size estimates and the pull queue.

---

## 4. Automatic Ollama Installation & Download Recovery Protocol

### 4.1 Real Streaming Pull (`OllamaModelInstaller`)
1. Validates every requested model tag against `^[a-z0-9._/-]+(?::[a-z0-9._-]+)?$`.
2. Persists a `model_download_jobs` row in SQLite (`status = 'queued'`) for each missing model in the selected tier.
3. Sequentially executes `POST {ollama_base_url}/api/pull` with `{"name": model_name, "stream": true}` using `httpx.AsyncClient(timeout=None)` (with a 60s per-chunk read timeout to detect stalled TCP sockets).
4. Parses each NDJSON line from Ollama:
   ```json
   {"status": "pulling 6a0746a1ec1a", "digest": "sha256:6a0746...", "total": 4920753328, "completed": 1572864000}
   ```
5. Computes real sliding-window throughput (`speed_bps`) and `eta_seconds = (total - completed) / speed_bps`, checkpoints SQLite every ~1.5s or on status transition, and forwards the NDJSON event directly to the desktop UI.
6. Verifies completion via `status == "success"` **plus** a follow-up `GET /api/tags` confirmation that the model is present in Ollama's registry before marking `status = 'completed'`.

### 4.2 Interruption & Crash Recovery
- **On Pause / Cancel:** Aborts the `httpx` stream, sets `status = 'paused'`, keeps `completed_bytes` & `total_bytes` in SQLite. Ollama keeps partial layer blobs in `~/.ollama/models/blobs/*-partial`.
- **On Network Drop / Socket Timeout:** Marks job `status = 'failed'` with exact diagnostic `error_message`, increments `attempt_count`, and exposes a single-click **"Resume Download"** action (`POST /system/onboarding/models/retry`).
- **On App Restart Mid-Download:** On startup, `SQLiteDatabase.recover_interrupted_work()` transitions any stale `status = 'pulling'` rows in `model_download_jobs` to `status = 'paused'` with `status_detail = 'Interrupted by restart — ready to resume'`. When the UI loads `GET /system/onboarding/status`, it jumps straight to Step 4 with a **"Resume Interrupted Downloads"** banner.
- **Re-issuing `POST /api/pull`:** Ollama natively checks partial blob sizes and resumes via HTTP Range requests from the last verified byte offset — zero wasted bandwidth and zero custom blob-management hacks.
