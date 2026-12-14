"""E2E tests for OMNIS V2.5 Core Panic Button & Intelligence Stabilization System."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.runtime.stabilizer import IntelligenceStabilizer


@dataclass
class _FakeProject:
    id: str
    name: str
    root_path: str
    is_active: bool = True


class _FakeProjectService:
    def list(self, user_id: str):
        return [_FakeProject(id="proj-1", name="Travelloop", root_path=r"C:\Travelloop", is_active=True)]


class _FakeMemoryService:
    def list_all(self, user_id: str):
        return [{"id": "m1", "content": "Architecture note"}, {"id": "m2", "content": "Decision"}]


class _FakeAutonomousEngine:
    def __init__(self) -> None:
        self.workflows = [
            {
                "id": "wf-1",
                "project_name": "Travelloop",
                "state": "RUNNING",
                "current_stage": "Architecture",
                "progress_percent": 40,
            },
            {
                "id": "wf-2",
                "project_name": "DoneApp",
                "state": "COMPLETED",
                "current_stage": "Launch",
                "progress_percent": 100,
            },
        ]
        self.paused: list[str] = []
        self.resumed: list[str] = []
        self.cancelled: list[str] = []

    def list_workflows(self, user_id: str, limit: int = 25):
        return self.workflows

    def pause_workflow(self, wf_id: str, user_id: str):
        self.paused.append(wf_id)
        for wf in self.workflows:
            if wf["id"] == wf_id:
                wf["state"] = "PAUSED"

    def resume_workflow(self, wf_id: str, user_id: str):
        self.resumed.append(wf_id)
        for wf in self.workflows:
            if wf["id"] == wf_id:
                wf["state"] = "RUNNING"

    def cancel_workflow(self, wf_id: str, user_id: str):
        self.cancelled.append(wf_id)
        for wf in self.workflows:
            if wf["id"] == wf_id:
                wf["state"] = "CANCELLED"


class _FakeEventBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def publish(self, event_type: str, payload: dict) -> None:
        self.events.append((event_type, payload))


def test_panic_freezes_active_workflows_and_snapshots_state() -> None:
    engine = _FakeAutonomousEngine()
    bus = _FakeEventBus()
    stabilizer = IntelligenceStabilizer(
        autonomous_engine=engine,
        project_service=_FakeProjectService(),
        memory_service=_FakeMemoryService(),
        event_bus=bus,
    )

    res = stabilizer.trigger_panic(
        "desktop-user",
        reason="Loop detected in reasoning",
        anomaly_type="loop_detected",
        active_project_id="proj-1",
        active_model="llama3:8b",
        elapsed_ms=42_500,
    )

    assert res["stabilizing"] is True
    assert res["core_state"] == "STABILIZING"
    report = res["report"]
    assert report["anomaly_type"] == "loop_detected"
    assert report["active_project"]["name"] == "Travelloop"
    assert report["memory_nodes_preserved"] == 2
    assert report["preserved"]["project_brain"] is True
    assert report["preserved"]["second_brain_memory"] is True
    assert report["preserved"]["google_workspace"] is True
    # Only RUNNING workflow paused, never COMPLETED one
    assert engine.paused == ["wf-1"]
    assert len(report["paused_workflows"]) == 1
    assert bus.events[0][0] == "system.stabilization.triggered"

    # Safe Resume recovers cleanly and unpauses workflow
    rec = stabilizer.recover("desktop-user", action="safe_resume", snapshot_id=report["snapshot_id"])
    assert rec["stabilizing"] is False
    assert rec["core_state"] == "IDLE"
    assert rec["safe_mode"] is True
    assert engine.resumed == ["wf-1"]
    assert stabilizer.status()["stabilizing"] is False


def test_terminate_workflow_and_reset_context_recovery_modes() -> None:
    engine = _FakeAutonomousEngine()
    stabilizer = IntelligenceStabilizer(
        autonomous_engine=engine,
        project_service=_FakeProjectService(),
        memory_service=_FakeMemoryService(),
    )

    # Auto-detect 3-minute (180s) reasoning timeout
    res = stabilizer.trigger_panic("desktop-user", elapsed_ms=185_000, previous_core_state="AI_THINKING")
    assert res["report"]["anomaly_type"] == "reasoning_timeout"

    rec = stabilizer.recover("desktop-user", action="terminate_workflow")
    assert rec["action"] == "terminate_workflow"
    assert engine.cancelled == ["wf-1"]

    # Auto-detect 20-minute (1200s) workflow stall
    res_wf = stabilizer.trigger_panic("desktop-user", elapsed_ms=1_205_000, previous_core_state="WORKFLOW_EXECUTION")
    assert res_wf["report"]["anomaly_type"] == "workflow_stall"
    stabilizer.recover("desktop-user", action="resume", snapshot_id=res_wf["report"]["snapshot_id"])

    # Reset context mode
    res2 = stabilizer.trigger_panic("desktop-user", anomaly_type="context_explosion")
    rec2 = stabilizer.recover("desktop-user", action="reset_context", snapshot_id=res2["report"]["snapshot_id"])
    assert rec2["reset_conversation"] is True
    assert rec2["core_state"] == "IDLE"

    # Invalid action raises ValueError
    with pytest.raises(ValueError, match="Invalid recovery action"):
        stabilizer.recover("desktop-user", action="destroy_everything")
