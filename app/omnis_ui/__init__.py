"""OMNIS Offline Vendor UI Pack (/omnis_ui).

Provides a zero-CDN, zero-npm, 100% offline design and animation runtime provisioned
automatically into every OMNIS-synthesized workspace:
  - omnis-ui.css        (7 WCAG 2.2 AA themes, glassmorphism, bento grids, modals, toasts)
  - gsap.min.js         (Vendored GSAP 3.12.5 UMD)
  - lucide.min.js       (Vendored Lucide 0.468.0 SVG icon runtime)
  - chart.umd.js        (Vendored Chart.js 4.4.7 UMD charting engine)
  - theme-engine.js     (7 themes + localStorage persistence + Chart.js palette sync)
  - animation-engine.js (Reduced-motion-safe GSAP reveals, pulses & KPI counters)
  - omnis-components.js (Global window.OmnisUI API + MutationObserver icon hydration + Cmd+K)
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from typing import Any

_LOCAL_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_FROZEN_ASSETS_DIR = (
    Path(getattr(sys, "_MEIPASS", "")) / "app" / "omnis_ui" / "assets"
    if getattr(sys, "_MEIPASS", None)
    else _LOCAL_ASSETS_DIR
)
ASSETS_DIR = _LOCAL_ASSETS_DIR if _LOCAL_ASSETS_DIR.is_dir() else _FROZEN_ASSETS_DIR

OMNIS_UI_STYLESHEET = "omnis_ui/omnis-ui.css"

OMNIS_UI_SCRIPTS: tuple[str, ...] = (
    "omnis_ui/gsap.min.js",
    "omnis_ui/lucide.min.js",
    "omnis_ui/chart.umd.js",
    "omnis_ui/theme-engine.js",
    "omnis_ui/animation-engine.js",
    "omnis_ui/omnis-components.js",
)

OMNIS_UI_ASSET_NAMES: tuple[str, ...] = (
    "omnis-ui.css",
    "gsap.min.js",
    "lucide.min.js",
    "chart.umd.js",
    "theme-engine.js",
    "animation-engine.js",
    "omnis-components.js",
)

SUPPORTED_THEMES: tuple[str, ...] = (
    "modern-dark",
    "modern-light",
    "cyber",
    "enterprise",
    "startup",
    "minimal",
    "executive",
)

THEME_BY_ARCHETYPE: dict[str, str] = {
    "browser_game": "cyber",
    "crud_system": "enterprise",
    "crm_inventory": "enterprise",
    "tracker_app": "modern-dark",
    "saas_platform": "startup",
    "portfolio_site": "minimal",
    "business_website": "minimal",
    "interactive_tool": "executive",
    "calculator_tool": "executive",
}

OMNIS_UI_PROMPT_CHEATSHEET = """OMNIS OFFLINE UI PACK (`/omnis_ui` — PRE-LOADED AUTOMATICALLY, ZERO CDN):
- Layout & Surfaces: `.ui-navbar` (sticky glass header), `.ui-container`, `.ui-stat-grid` (KPI bento row), `.ui-grid-2`, `.ui-grid-3`, `.ui-card` / `.ui-glass` (elevated glass cards), `.ui-stat` (`span.ui-stat-label` + `strong.ui-stat-value` + `small.ui-stat-delta`), `.ui-row`, `.ui-stack`, `.ui-table`, `.ui-empty`, `.ui-progress` > `.ui-progress-bar`.
- Controls & Badges: `.ui-btn .ui-btn-primary`, `.ui-btn .ui-btn-secondary`, `.ui-btn .ui-btn-danger`, `.ui-input`, `.ui-field`, `.ui-badge` (`.ui-badge-success`, `.ui-badge-warning`, `.ui-badge-info`, `.ui-badge-danger`).
- Lucide SVG Icons (auto-hydrated offline): `<i data-lucide="sparkles"></i>`, `<i data-lucide="play"></i>`, `<i data-lucide="pause"></i>`, `<i data-lucide="rotate-ccw"></i>`, `<i data-lucide="plus"></i>`, `<i data-lucide="check-circle-2"></i>`, `<i data-lucide="trending-up"></i>`, `<i data-lucide="trophy"></i>`.
- Global JS Helpers (`window.OmnisUI`, `window.gsap`, `window.Chart` are pre-loaded before your script):
  * `if (window.OmnisUI) OmnisUI.toast("Saved!", "success");`
  * `if (window.OmnisUI) OmnisUI.counter("#score-el", 120);`
  * `if (window.OmnisUI) OmnisUI.renderChart("#analytics-chart", { type: "bar", data: { labels: [...], datasets: [{ label: "Activity", data: [...] }] } });`"""


def select_theme_for_objective(objective: str, archetype: str) -> str:
    """Auto-select the optimal initial UI theme from prompt keywords and domain archetype."""
    low = objective.lower()
    if re.search(r"\b(neon|cyber|arcade|synthwave|sci-fi|space|retro)\b", low):
        return "cyber"
    if re.search(r"\b(light\s+mode|light\s+theme|bright|daylight)\b", low):
        return "modern-light"
    if re.search(r"\b(minimal|minimalist|clean\s+editorial|monochrome)\b", low):
        return "minimal"
    if re.search(r"\b(executive|luxury|finance|wealth|legal|boardroom)\b", low):
        return "executive"
    if re.search(r"\b(enterprise|erp|inventory|crm|logistics|operations)\b", low):
        return "enterprise"
    if re.search(r"\b(startup|launch|creator|ai\s+studio)\b", low):
        return "startup"
    return THEME_BY_ARCHETYPE.get(archetype, "modern-dark")


def provision_omnis_ui(workspace_root: Path) -> dict[str, Any]:
    """Copy all 7 offline UI runtime files into <workspace>/omnis_ui/ and <workspace>/dist/omnis_ui/."""
    ws = Path(workspace_root).resolve()
    targets = [ws / "omnis_ui", ws / "dist" / "omnis_ui"]
    for tdir in targets:
        tdir.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, dict[str, Any]] = {}
    total_bytes = 0
    for name in OMNIS_UI_ASSET_NAMES:
        src = ASSETS_DIR / name
        if not src.is_file():
            raise FileNotFoundError(f"Missing bundled OMNIS UI asset: {src}")
        raw = src.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:16]
        size = len(raw)
        total_bytes += size
        for tdir in targets:
            (tdir / name).write_bytes(raw)
        manifest[f"omnis_ui/{name}"] = {"bytes": size, "sha256": digest}

    return {
        "version": "1.0.0",
        "offline": True,
        "files_provisioned": len(manifest),
        "total_bytes": total_bytes,
        "themes": list(SUPPORTED_THEMES),
        "assets": manifest,
    }


def get_ui_pack_status() -> dict[str, Any]:
    """Inspect bundled /omnis_ui asset integrity and sizes for /system/ui-pack & /tools."""
    assets: list[dict[str, Any]] = []
    total_bytes = 0
    all_present = True
    for name in OMNIS_UI_ASSET_NAMES:
        p = ASSETS_DIR / name
        if p.is_file():
            raw = p.read_bytes()
            sz = len(raw)
            total_bytes += sz
            assets.append({
                "name": name,
                "path": f"omnis_ui/{name}",
                "bytes": sz,
                "size_kb": round(sz / 1024.0, 1),
                "sha256": hashlib.sha256(raw).hexdigest()[:16],
                "present": True,
            })
        else:
            all_present = False
            assets.append({"name": name, "path": f"omnis_ui/{name}", "bytes": 0, "size_kb": 0.0, "present": False})
    return {
        "name": "OMNIS Offline Vendor UI Pack",
        "version": "1.0.0",
        "healthy": all_present,
        "offline_only": True,
        "zero_cdn": True,
        "total_bytes": total_bytes,
        "total_size_kb": round(total_bytes / 1024.0, 1),
        "themes": list(SUPPORTED_THEMES),
        "libraries": ["omnis-ui.css", "GSAP 3.12.5", "Lucide 0.468.0", "Chart.js 4.4.7", "ThemeEngine", "AnimationEngine", "OmnisUI Components"],
        "assets": assets,
    }
