"""OMNIS V2.5 Core Panic Button & Intelligence Stabilization System.

Provides instant, non-destructive execution stabilization when runaway workflows,
latency spikes, looping reasoning, or model hangs occur:
  Phase 1: Freeze active autonomous workflows & background execution
  Phase 2: Snapshot full intelligence state (project, workflows, model, memory, apps)
  Phase 3: Broadcast STABILIZING state
  Phase 4: Generate structured Stabilization Report
  Phase 5: Execute user-chosen recovery (resume, safe_resume, terminate_workflow, reset_context)

Never deletes Project Brain, Second Brain Memory, Google Workspace, or user files.
"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

_ACTIVE_WORKFLOW_STATES: frozenset[str] = frozenset({
    "RUNNING",
    "PLANNING",
    "EXECUTING",
    "VERIFYING",
    "REPAIRING",
    "QUEUED",
    "STARTING",
    "IN_PROGRESS",
})

_ANOMALY_DIAGNOSES: dict[str, str] = {
    "manual_panic": "User-initiated stabilization. Active execution frozen cleanly before any data loss.",
    "reasoning_timeout": "Response was not generated within the 3-minute (180s) stability threshold. Active stream safely paused.",
    "latency_spike": "Abnormal inference latency spike detected. Execution paused to restore responsiveness.",
    "workflow_stall": "Autonomous workflow did not complete within the 20-minute stability threshold. Execution paused safely.",
    "loop_detected": "Repetitive reasoning loop detected. Safe Resume recommended with trimmed context.",
    "context_explosion": "Excessive context consumption detected. Safe Resume will retain only active project and goal.",
}


@dataclass
class StabilizationSnapshot:
    snapshot_id: str
    triggered_at: str
    anomaly_type: str
    trigger_reason: str
    diagnosis: str
    previous_core_state: str
    elapsed_ms: int
    active_model: str
    conversation_id: str | None
    active_project: dict[str, Any] | None
    paused_workflows: list[dict[str, Any]] = field(default_factory=list)
    running_apps_count: int = 0
    memory_nodes_preserved: int = 0
    resolved: bool = False
    resolution_action: str | None = None
    resolved_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "snapshot_id": self.snapshot_id,
            "triggered_at": self.triggered_at,
            "anomaly_type": self.anomaly_type,
            "trigger_reason": self.trigger_reason,
            "diagnosis": self.diagnosis,
            "previous_core_state": self.previous_core_state,
            "elapsed_ms": self.elapsed_ms,
            "active_model": self.active_model,
            "conversation_id": self.conversation_id,
            "active_project": self.active_project,
            "paused_workflows": list(self.paused_workflows),
            "running_apps_count": self.running_apps_count,
            "memory_nodes_preserved": self.memory_nodes_preserved,
            "preserved": {
                "project_brain": True,
                "second_brain_memory": True,
                "google_workspace": True,
                "workspace_state": True,
            },
            "resolved": self.resolved,
            "resolution_action": self.resolution_action,
            "resolved_at": self.resolved_at,
        }


class IntelligenceStabilizer:
    """Flight-control stabilization and graceful recovery coordinator for OMNIS."""

    def __init__(
        self,
        *,
        autonomous_engine: Any = None,
        project_service: Any = None,
        memory_service: Any = None,
        live_app_runner: Any = None,
        event_bus: Any = None,
    ) -> None:
        self._autonomous_engine = autonomous_engine
        self._project_service = project_service
        self._memory_service = memory_service
        self._live_app_runner = live_app_runner
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._active_snapshot: StabilizationSnapshot | None = None
        self._history: list[dict[str, Any]] = []

    def _publish(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._event_bus is None:
            return
        try:
            self._event_bus.publish(event_type, payload)
        except Exception:  # noqa: BLE001, S110
            pass

    def trigger_panic(
        self,
        user_id: str,
        *,
        reason: str = "Manual stabilization requested",
        anomaly_type: str = "manual_panic",
        active_project_id: str | None = None,
        conversation_id: str | None = None,
        active_model: str = "local",
        elapsed_ms: int = 0,
        previous_core_state: str = "AI_THINKING",
    ) -> dict[str, Any]:
        """Phase 1–4: Freeze active workflows, snapshot workspace state, and emit Stabilization Report."""
        paused_workflows: list[dict[str, Any]] = []

        # Phase 1: Freeze active autonomous workflows
        if self._autonomous_engine is not None:
            try:
                workflows = list(self._autonomous_engine.list_workflows(user_id, limit=25) or [])
                for wf in workflows:
                    state = str(wf.get("state") or "").upper()
                    wf_id = str(wf.get("id") or "")
                    if wf_id and state in _ACTIVE_WORKFLOW_STATES:
                        try:
                            self._autonomous_engine.pause_workflow(wf_id, user_id)
                        except Exception:  # noqa: BLE001
                            pass
                        paused_workflows.append({
                            "id": wf_id,
                            "project_name": str(wf.get("project_name") or wf.get("objective") or "Workflow"),
                            "current_stage": str(wf.get("current_stage") or state),
                            "progress_percent": int(wf.get("progress_percent") or 0),
                        })
            except Exception:  # noqa: BLE001
                pass

        # Phase 2: Snapshot active project, preserved memory count, and live apps
        active_project_info: dict[str, Any] | None = None
        if self._project_service is not None:
            try:
                projects = list(self._project_service.list(user_id) or [])
                proj = next((p for p in projects if active_project_id and p.id == active_project_id), None)
                if proj is None:
                    proj = next((p for p in projects if getattr(p, "is_active", False)), None)
                if proj is not None:
                    active_project_info = {
                        "id": str(proj.id),
                        "name": str(proj.name),
                        "root_path": str(getattr(proj, "root_path", "") or ""),
                    }
            except Exception:  # noqa: BLE001
                pass

        memory_count = 0
        if self._memory_service is not None:
            try:
                if hasattr(self._memory_service, "list_all"):
                    memory_count = len(list(self._memory_service.list_all(user_id) or []))
                elif hasattr(self._memory_service, "_repository") and hasattr(self._memory_service._repository, "list"):
                    memory_count = len(list(self._memory_service._repository.list(user_id) or []))
            except Exception:  # noqa: BLE001
                pass

        running_apps_count = 0
        if self._live_app_runner is not None:
            try:
                statuses = self._live_app_runner.list_statuses() or {}
                running_apps_count = sum(1 for s in statuses.values() if s.get("running"))
            except Exception:  # noqa: BLE001
                pass

        norm_anomaly = anomaly_type if anomaly_type in _ANOMALY_DIAGNOSES else "manual_panic"
        diagnosis = _ANOMALY_DIAGNOSES[norm_anomaly]
        if norm_anomaly == "manual_panic":
            if previous_core_state == "WORKFLOW_EXECUTION" and elapsed_ms >= 1_200_000:
                norm_anomaly = "workflow_stall"
                diagnosis = _ANOMALY_DIAGNOSES["workflow_stall"]
            elif previous_core_state != "WORKFLOW_EXECUTION" and elapsed_ms >= 180_000:
                norm_anomaly = "reasoning_timeout"
                diagnosis = _ANOMALY_DIAGNOSES["reasoning_timeout"]

        snap = StabilizationSnapshot(
            snapshot_id=str(uuid.uuid4()),
            triggered_at=datetime.now(UTC).isoformat(timespec="seconds"),
            anomaly_type=norm_anomaly,
            trigger_reason=reason.strip() or "Manual stabilization requested",
            diagnosis=diagnosis,
            previous_core_state=previous_core_state,
            elapsed_ms=max(0, int(elapsed_ms)),
            active_model=active_model or "local",
            conversation_id=conversation_id,
            active_project=active_project_info,
            paused_workflows=paused_workflows,
            running_apps_count=running_apps_count,
            memory_nodes_preserved=memory_count,
        )

        with self._lock:
            self._active_snapshot = snap
            report = snap.to_dict()
            self._history.insert(0, report)
            self._history = self._history[:20]

        self._publish("system.stabilization.triggered", report)
        return {
            "stabilizing": True,
            "core_state": "STABILIZING",
            "report": report,
            "recovery_options": [
                {"id": "resume", "label": "Resume", "description": "Unpause execution with full context intact."},
                {"id": "safe_resume", "label": "Safe Resume", "description": "Restore only active project & current goal, clearing noisy context."},
                {"id": "terminate_workflow", "label": "Terminate Workflow", "description": "Cancel paused workflows cleanly while preserving all project & memory data."},
                {"id": "reset_context", "label": "Reset Context", "description": "Start a fresh conversation anchored to the active project."},
            ],
        }

    def recover(
        self,
        user_id: str,
        *,
        action: str,
        snapshot_id: str | None = None,
    ) -> dict[str, Any]:
        """Phase 5: Execute the user's chosen recovery action cleanly."""
        clean_action = action.strip().lower()
        if clean_action not in {"resume", "safe_resume", "terminate_workflow", "reset_context"}:
            raise ValueError(
                f"Invalid recovery action '{action}'. Expected resume, safe_resume, terminate_workflow, or reset_context."
            )

        with self._lock:
            snap = self._active_snapshot
            if snap is not None and snapshot_id and snap.snapshot_id != snapshot_id:
                snap = None

        affected_workflows: list[str] = []
        if snap is not None and self._autonomous_engine is not None:
            for wf in snap.paused_workflows:
                wf_id = str(wf.get("id") or "")
                if not wf_id:
                    continue
                try:
                    if clean_action in {"resume", "safe_resume"}:
                        self._autonomous_engine.resume_workflow(wf_id, user_id)
                        affected_workflows.append(wf_id)
                    elif clean_action == "terminate_workflow":
                        self._autonomous_engine.cancel_workflow(wf_id, user_id)
                        affected_workflows.append(wf_id)
                except Exception:  # noqa: BLE001
                    pass

        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self._lock:
            if snap is not None:
                snap.resolved = True
                snap.resolution_action = clean_action
                snap.resolved_at = now_iso
                resolved_dict = snap.to_dict()
                if self._history and self._history[0].get("snapshot_id") == snap.snapshot_id:
                    self._history[0] = resolved_dict
            else:
                resolved_dict = None
            self._active_snapshot = None

        result = {
            "stabilizing": False,
            "core_state": "IDLE",
            "action": clean_action,
            "safe_mode": clean_action == "safe_resume",
            "reset_conversation": clean_action == "reset_context",
            "affected_workflows": affected_workflows,
            "snapshot": resolved_dict,
            "resolved_at": now_iso,
        }
        self._publish("system.stabilization.recovered", result)
        return result

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "stabilizing": self._active_snapshot is not None,
                "active_snapshot": self._active_snapshot.to_dict() if self._active_snapshot else None,
                "history_count": len(self._history),
                "recent": list(self._history[:5]),
            }
