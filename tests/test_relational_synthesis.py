"""End-to-end tests for Domain-Aware SQLAlchemy 2.0 Relational Full-Stack Synthesis."""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from app.cognition.fullstack_synthesis import (
    run_fullstack_validation_suite,
    synthesize_fullstack_workspace,
)
from app.runtime.live_app_runner import LiveAppRunner


def test_university_study_app_relational_synthesis(tmp_path: Path) -> None:
    """'Build a University Study App' must produce 5 real relational SQLAlchemy tables + CASCADE tests."""
    root = tmp_path / "university-study-app"
    files, arch = synthesize_fullstack_workspace(
        root,
        "Build a University Study App",
        "University Study App",
        model_used="qwen2.5-coder:14b",
    )

    # Phase 1: Blueprint & entities
    assert (root / "DATABASE_BLUEPRINT.md").is_file()
    blueprint_md = (root / "DATABASE_BLUEPRINT.md").read_text(encoding="utf-8")
    for expected_table in ("students", "subjects", "materials", "assignments", "announcements"):
        assert f"`{expected_table}`" in blueprint_md

    # Phase 2: Real SQLAlchemy 2.0 ORM models with ForeignKey & ON DELETE CASCADE
    models_py = files["backend/models.py"]
    assert "from sqlalchemy.orm import DeclarativeBase" in models_py
    assert 'ForeignKey("subjects.id", ondelete="CASCADE")' in models_py
    for cls_name in ("class Student(Base):", "class Subject(Base):", "class Material(Base):", "class Assignment(Base):", "class Announcement(Base):"):
        assert cls_name in models_py

    # Phase 3: Domain-aware CRUD routes for every entity
    server_py = files["backend/server.py"]
    for table in ("students", "subjects", "materials", "assignments", "announcements"):
        assert f'@app.get("/api/{table}"' in server_py
        assert f'@app.post("/api/{table}"' in server_py
        assert f'@app.put("/api/{table}/{{item_id}}"' in server_py
        assert f'@app.delete("/api/{table}/{{item_id}}"' in server_py

    # Phase 4: Multi-entity pages & api.js
    api_js = files["frontend/api.js"]
    for table in ("students", "subjects", "materials", "assignments", "announcements"):
        assert f"{table}:" in api_js
        assert (root / "frontend" / "pages" / f"{table}.html").is_file()
    assert (root / "frontend" / "pages" / "dashboard.html").is_file()

    # Phase 5: Real FastAPI TestClient CRUD + FK integrity + ON DELETE CASCADE validation
    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]
    assert val["gates"]["tests"]["status"] == "PASS"

    # Phase 6: Transparency metadata in architecture.json
    saved_arch = json.loads((root / "architecture.json").read_text(encoding="utf-8"))
    assert saved_arch["database_strategy"] == "relational_sqlalchemy_sqlite"
    assert saved_arch["entity_count"] == 5
    assert saved_arch["relationship_count"] == 3
    assert arch["entity_count"] == 5


def test_ecommerce_store_relational_synthesis_and_live_runner(tmp_path: Path) -> None:
    """'Build an E-Commerce Store' must produce users/products/orders/order_items and run live."""
    root = tmp_path / "ecommerce-store"
    files, arch = synthesize_fullstack_workspace(
        root,
        "Build an E-Commerce Store",
        "E-Commerce Store",
        model_used="qwen2.5-coder:14b",
    )

    models_py = files["backend/models.py"]
    for expected in (
        '__tablename__ = "users"',
        '__tablename__ = "products"',
        '__tablename__ = "orders"',
        '__tablename__ = "order_items"',
        'ForeignKey("users.id", ondelete="CASCADE")',
        'ForeignKey("orders.id", ondelete="CASCADE")',
        'ForeignKey("products.id", ondelete="CASCADE")',
    ):
        assert expected in models_py

    assert arch["database_strategy"] == "relational_sqlalchemy_sqlite"
    assert arch["entity_count"] == 4
    assert arch["relationship_count"] == 3

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]

    # Launch via ManagedLiveAppRunner and verify live relational endpoints
    runner = LiveAppRunner()
    try:
        info = runner.start("ecom-1", root)
        assert info["status"] == "running"
        url = info["url"]

        health = httpx.get(f"{url}/health", timeout=5.0)
        assert health.status_code == 200
        assert health.json()["entity_count"] == 4

        products = httpx.get(f"{url}/api/products", timeout=5.0)
        assert products.status_code == 200
        assert len(products.json()) >= 2

        orders = httpx.get(f"{url}/api/orders", timeout=5.0)
        assert orders.status_code == 200
        assert len(orders.json()) >= 1
    finally:
        runner.stop("ecom-1")


def test_llm_discovered_arbitrary_relational_domain(tmp_path: Path) -> None:
    """Arbitrary prompt (Hospital Clinic) uses LLM entity discovery + bespoke pages + passing CRUD/CASCADE."""
    root = tmp_path / "clinic-app"

    def fake_ollama(*, model: str, prompt: str, json_mode: bool = False, **kwargs) -> str:
        if json_mode:
            return json.dumps({
                "domain": "Hospital Clinic",
                "entities": [
                    {
                        "name": "Doctor",
                        "table": "doctors",
                        "fields": [
                            {"name": "full_name", "type": "str", "required": True, "index": True},
                            {"name": "specialty", "type": "str", "required": True},
                        ],
                        "foreign_keys": [],
                        "seed": [{"full_name": "Dr. Maya Lin", "specialty": "Cardiology"}],
                    },
                    {
                        "name": "Patient",
                        "table": "patients",
                        "fields": [
                            {"name": "full_name", "type": "str", "required": True, "index": True},
                            {"name": "age", "type": "int", "required": True, "min": 0},
                        ],
                        "foreign_keys": [],
                        "seed": [{"full_name": "Sam Carter", "age": 34}],
                    },
                    {
                        "name": "Appointment",
                        "table": "appointments",
                        "fields": [
                            {"name": "scheduled_at", "type": "str", "required": True},
                            {"name": "reason", "type": "text", "required": True},
                        ],
                        "foreign_keys": [
                            {"column": "doctor_id", "references": "doctors", "on_delete": "CASCADE", "required": True},
                            {"column": "patient_id", "references": "patients", "on_delete": "CASCADE", "required": True},
                        ],
                        "seed": [{"scheduled_at": "2026-12-15 10:00", "reason": "Annual Checkup", "doctor_id": 1, "patient_id": 1}],
                    },
                ],
            })
        if "styles.css" in prompt:
            return "body { background: #0f172a; color: #f8fafc; }\n.clinic-card { border-radius: 12px; padding: 18px; }\n" * 6
        return (
            "<!DOCTYPE html><html><head><title>Clinic</title><link rel=\"stylesheet\" href=\"/styles.css\" /></head>"
            "<body><header><nav><a href=\"/pages/dashboard.html\">Dashboard</a></nav></header>"
            "<main><section class=\"clinic-card\"><h1>Hospital Clinic</h1><div id=\"list\"></div></section></main>"
            "<script src=\"/api.js\"></script><script>window.AppApi.doctors.list();</script></body></html>"
        )

    files, arch = synthesize_fullstack_workspace(
        root,
        "Build a Hospital Clinic Appointment System",
        "Clinic Manager",
        model_used="qwen2.5-coder:14b",
        ollama_caller=fake_ollama,
    )

    assert arch["entity_count"] == 3
    assert arch["relationship_count"] == 2
    assert 'class Appointment(Base):' in files["backend/models.py"]
    assert 'ForeignKey("doctors.id", ondelete="CASCADE")' in files["backend/models.py"]
    assert 'ForeignKey("patients.id", ondelete="CASCADE")' in files["backend/models.py"]

    val = run_fullstack_validation_suite(root)
    assert val["all_passed"] is True, val["failures"]
