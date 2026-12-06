"""Typed models for OMNIS RC2 first-run onboarding, owner profile, and model installs."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class OwnerProfile:
    user_id: str
    display_name: str
    primary_role: str
    communication_style: str
    preferred_title: str = ""
    primary_focus: str = ""
    timezone: str = ""
    created_at: str = ""
    updated_at: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "user_id": self.user_id,
            "display_name": self.display_name,
            "preferred_title": self.preferred_title,
            "primary_role": self.primary_role,
            "communication_style": self.communication_style,
            "primary_focus": self.primary_focus,
            "timezone": self.timezone,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class OnboardingState:
    user_id: str
    installation_id: str
    status: str = "not_started"
    current_step: str = "awakening"
    selected_tier: str | None = None
    custom_models: dict[str, str] = field(default_factory=dict)
    hardware_snapshot: dict[str, object] | None = None
    first_conversation_id: str | None = None
    started_at: str = ""
    updated_at: str = ""
    completed_at: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "user_id": self.user_id,
            "installation_id": self.installation_id,
            "status": self.status,
            "current_step": self.current_step,
            "selected_tier": self.selected_tier,
            "custom_models": dict(self.custom_models),
            "hardware_snapshot": self.hardware_snapshot,
            "first_conversation_id": self.first_conversation_id,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
        }


@dataclass(frozen=True)
class ModelDownloadJob:
    id: str
    user_id: str
    model_name: str
    role: str
    status: str
    digest: str = ""
    total_bytes: int = 0
    completed_bytes: int = 0
    status_detail: str = ""
    error_message: str = ""
    attempt_count: int = 0
    created_at: str = ""
    updated_at: str = ""
    completed_at: str | None = None

    def as_dict(self) -> dict[str, object]:
        percent = (
            round(min(100.0, (self.completed_bytes / self.total_bytes) * 100.0), 1)
            if self.total_bytes > 0
            else (100.0 if self.status == "completed" else 0.0)
        )
        return {
            "id": self.id,
            "user_id": self.user_id,
            "model_name": self.model_name,
            "role": self.role,
            "status": self.status,
            "digest": self.digest,
            "total_bytes": self.total_bytes,
            "completed_bytes": self.completed_bytes,
            "percent": percent,
            "status_detail": self.status_detail,
            "error_message": self.error_message,
            "attempt_count": self.attempt_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at,
        }


@dataclass(frozen=True)
class HardwareScanEvent:
    probe: str
    status: str
    label: str
    detail: str
    data: dict[str, object] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "event_type": "probe",
            "probe": self.probe,
            "status": self.status,
            "label": self.label,
            "detail": self.detail,
            "data": dict(self.data),
        }
