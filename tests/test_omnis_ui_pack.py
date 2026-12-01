from pathlib import Path

from fastapi.testclient import TestClient

from app.cognition.project_synthesis import OmnisProjectSynthesisEngine
from app.config import get_settings
from app.main import app
from app.omnis_ui import (
    ASSETS_DIR,
    OMNIS_UI_ASSET_NAMES,
    OMNIS_UI_SCRIPTS,
    OMNIS_UI_STYLESHEET,
    SUPPORTED_THEMES,
    get_ui_pack_status,
    provision_omnis_ui,
    select_theme_for_objective,
)


def test_offline_ui_pack_assets_are_present_self_contained_and_cdn_free():
    status = get_ui_pack_status()
    assert status["healthy"] is True
    assert status["offline_only"] is True
    assert status["zero_cdn"] is True
    assert set(status["themes"]) == set(SUPPORTED_THEMES)
    assert len(status["assets"]) == 7

    # Verify our authored CSS and runtime JS contain zero external CDN links
    for authored in ("omnis-ui.css", "theme-engine.js", "animation-engine.js", "omnis-components.js"):
        txt = (ASSETS_DIR / authored).read_text(encoding="utf-8")
        assert "https://cdn" not in txt
        assert "https://unpkg" not in txt
        assert "googleapis.com" not in txt

    for name in OMNIS_UI_ASSET_NAMES:
        p = ASSETS_DIR / name
        assert p.is_file() and p.stat().st_size > 500


def test_domain_to_theme_auto_selection_and_html_contract_injection():
    assert select_theme_for_objective("Build an arcade space shooter game", "browser_game") == "cyber"
    assert select_theme_for_objective("Build an inventory management system", "crud_system") == "enterprise"
    assert select_theme_for_objective("Create a daily habit tracker", "tracker_app") == "modern-dark"
    assert select_theme_for_objective("Create a habit tracker in light mode", "tracker_app") == "modern-light"
    assert select_theme_for_objective("Build a minimalist photography portfolio", "portfolio_site") == "minimal"
    assert select_theme_for_objective("Build a mortgage wealth calculator", "interactive_tool") == "executive"

    html = OmnisProjectSynthesisEngine._ensure_html_contract(
        "<!DOCTYPE html><html><head><link rel=\"stylesheet\" href=\"styles.css\" /></head>"
        "<body><header><h1>Demo</h1></header><main><button id=\"go-btn\">Go</button></main>"
        "<script src=\"app.js\"></script></body></html>",
        "Demo App",
        "styles.css",
        "app.js",
        ["go-btn"],
        False,
        ui_theme="startup",
    )
    assert 'data-omnis-theme="startup"' in html
    assert html.index(OMNIS_UI_STYLESHEET) < html.index("styles.css")
    for s in OMNIS_UI_SCRIPTS:
        assert s in html
        assert html.index(s) < html.index('src="app.js"')


def test_ui_pack_endpoint_provisioning_and_sandbox_preview_serving(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OMNIS_DATABASE_PATH", str(tmp_path / "uipack.db"))
    monkeypatch.setenv("OMNIS_PROJECTS_ROOT", str(tmp_path / "projects"))
    monkeypatch.setenv("OMNIS_MEMORY_VECTOR_BACKEND", "in_memory")
    monkeypatch.setenv("OMNIS_SYNTHESIS_MODE", "deterministic")
    get_settings.cache_clear()
    try:
        ws = tmp_path / "sample_ws"
        meta = provision_omnis_ui(ws)
        assert meta["files_provisioned"] == 7
        for name in OMNIS_UI_ASSET_NAMES:
            assert (ws / "omnis_ui" / name).is_file()
            assert (ws / "dist" / "omnis_ui" / name).is_file()

        with TestClient(app) as client:
            pack_resp = client.get("/system/ui-pack")
            assert pack_resp.status_code == 200
            assert pack_resp.json()["healthy"] is True

            wf = client.post(
                "/system/workflows/start",
                json={
                    "user_id": "ui-pack-tester",
                    "objective": "Build a SaaS landing page.",
                    "run_async": False,
                    "inject_self_healing_demo": False,
                },
            ).json()
            assert wf["state"] == "COMPLETED"
            assert wf["ui_pack"]["theme"] == "startup"
            pid = wf["project_id"]

            for asset in ("omnis-ui.css", "gsap.min.js", "lucide.min.js", "chart.umd.js", "omnis-components.js"):
                r = client.get(f"/system/projects/{pid}/preview/omnis_ui/{asset}?user_id=ui-pack-tester")
                assert r.status_code == 200
                assert "connect-src 'none'" in r.headers["content-security-policy"]
    finally:
        get_settings.cache_clear()
