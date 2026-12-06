"""OMNIS RC2 First-Run Onboarding subsystem."""
from app.onboarding.installer import OllamaModelInstaller
from app.onboarding.models import (
    HardwareScanEvent,
    ModelDownloadJob,
    OnboardingState,
    OwnerProfile,
)
from app.onboarding.service import OnboardingService

__all__ = [
    "HardwareScanEvent",
    "ModelDownloadJob",
    "OllamaModelInstaller",
    "OnboardingService",
    "OnboardingState",
    "OwnerProfile",
]
