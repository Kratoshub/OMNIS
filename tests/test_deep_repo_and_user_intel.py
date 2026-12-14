"""E2E tests for OMNIS V2 CP-2: Deep Repo Intelligence, Surgical Edits & User Intelligence."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from app.intelligence.deep_repo import DeepRepoManager, inspect_repository_deep
from app.intelligence.user_profile import UserIntelligenceService


def test_deep_repo_ast_blast_radius_and_subsystems(tmp_path: Path) -> None:
    repo = tmp_path / "sample_app"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "auth.ts").write_text(
        "export function verifyToken(t: string) { return Boolean(t); }\n",
        encoding="utf-8",
    )
    (repo / "src" / "App.tsx").write_text(
        "import { verifyToken } from './auth';\nexport function App() { return verifyToken('x'); }\n",
        encoding="utf-8",
    )
    (repo / "src" / "db.py").write_text(
        "# TODO: add index\nclass Database:\n    def connect(self): pass\n",
        encoding="utf-8",
    )

    report = inspect_repository_deep("proj-sample", "SampleApp", repo)
    assert report["project_id"] == "proj-sample"
    assert report["metrics"]["total_files"] == 3
    assert report["metrics"]["total_edges"] >= 1
    assert report["metrics"]["todo_count"] == 1

    # Reverse blast radius: editing src/auth.ts impacts src/App.tsx
    auth_rec = next(f for f in report["files"] if f["path"] == "src/auth.ts")
    assert "src/App.tsx" in auth_rec["imported_by"]
    assert auth_rec["blast_radius"] == 1

    # Subsystem localization finds Authentication & Database
    sub_names = {s["name"] for s in report["subsystems"]}
    assert "Authentication & Security" in sub_names
    assert "Database & Persistence" in sub_names


def test_surgical_edit_diff_approval_and_atomic_rollback(tmp_path: Path) -> None:
    repo = tmp_path / "editable_repo"
    repo.mkdir()
    target = repo / "app.ts"
    original = "export const VERSION = '1.0.0';\n"
    target.write_text(original, encoding="utf-8")

    mgr = DeepRepoManager(tmp_path / "state")

    # Path traversal must be blocked
    with pytest.raises(PermissionError):
        mgr.propose_surgical_edit("p1", repo, rel_path="../escape.txt", new_content="bad")

    # Propose creates diff WITHOUT touching disk
    prop = mgr.propose_surgical_edit(
        "p1", repo, rel_path="app.ts", new_content="export const VERSION = '2.0.0';\n", reason="Bump version"
    )
    assert prop["status"] == "pending_approval"
    assert prop["added_lines"] == 1 and prop["removed_lines"] == 1
    assert target.read_text(encoding="utf-8") == original  # untouched until approval!

    # Approve writes file + stores backup outside repo
    applied = mgr.approve_surgical_edit("p1", prop["proposal_id"])
    assert applied["status"] == "applied"
    assert target.read_text(encoding="utf-8") == "export const VERSION = '2.0.0';\n"
    assert not (repo / ".bak").exists()

    # Rollback restores exact original bytes
    rolled = mgr.rollback_surgical_edit("p1", prop["proposal_id"])
    assert rolled["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == original

    # Project-scoped decisions never leak across project IDs
    mgr.add_decision("p1", title="Use FastAPI", rationale="Async + typed Pydantic")
    mgr.add_decision("p2", title="Use Go", rationale="Low memory")
    assert [d["title"] for d in mgr.list_decisions("p1")] == ["Use FastAPI"]
    assert [d["title"] for d in mgr.list_decisions("p2")] == ["Use Go"]


def test_user_intelligence_transparent_editable_and_toggleable(tmp_path: Path) -> None:
    @dataclass
    class _Proj:
        languages: list[str]
        frameworks: list[str]

    class _ProjSvc:
        def list(self, user_id: str):
            return [_Proj(languages=["TypeScript", "Python"], frameworks=["React", "FastAPI"])]

    svc = UserIntelligenceService(tmp_path / "user_intel.json", project_service=_ProjSvc())
    prof = svc.get_profile("siva")
    assert "TypeScript" in prof["preferred_stack"]
    assert prof["learning_enabled"] is True

    # Add manual trait, pause learning, delete trait
    prof2 = svc.add_or_update_trait("siva", category="Design Preference", value="Obsidian Glass + Brushed Gold")
    manual = next(t for t in prof2["traits"] if t["source"] == "manual")
    assert manual["value"] == "Obsidian Glass + Brushed Gold"

    paused = svc.set_learning_enabled("siva", False)
    assert paused["learning_enabled"] is False

    cleaned = svc.delete_trait("siva", manual["id"])
    assert all(t["id"] != manual["id"] for t in cleaned["traits"])


def test_real_travelloop_deep_inspection_if_present() -> None:
    travelloop = Path(r"C:\Travelloop")
    if not (travelloop / "package.json").is_file():
        pytest.skip("C:\\Travelloop not present")
    res = inspect_repository_deep("travelloop", "Travelloop", travelloop)
    assert res["metrics"]["total_files"] >= 5
    assert res["metrics"]["total_edges"] >= 1
    assert any(f["path"] == "src/App.tsx" for f in res["files"])
