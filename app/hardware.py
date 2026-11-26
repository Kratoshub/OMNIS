"""Hardware detection and model tiers: pick models that actually fit this laptop.

Model tags are *suggestions* sized for each tier; verify them with the benchmark harness
(`scripts/run_benchmark.py`) before changing a tier's profile.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum


class ModelTier(StrEnum):
    LITE = "lite"
    STANDARD = "standard"
    PLUS = "plus"


@dataclass(frozen=True)
class HardwareInfo:
    ram_gb: float
    vram_gb: float
    cpu_count: int


# Settings fields each tier overrides. "standard" mirrors the shipped defaults.
TIER_PROFILES: dict[ModelTier, dict[str, str]] = {
    ModelTier.LITE: {
        "default_general_model": "llama3.2:3b",
        "default_coding_model": "qwen2.5-coder:1.5b",
        "default_summary_model": "llama3.2:3b",
        "default_reasoning_model": "llama3.2:3b",
        "default_coding_model_large": "qwen2.5-coder:3b",
        "default_verification_model": "llama3.2:3b",
    },
    ModelTier.STANDARD: {
        "default_general_model": "llama3:8b",
        "default_coding_model": "qwen2.5-coder:7b",
        "default_summary_model": "mistral:7b",
        "default_reasoning_model": "llama3.1:8b",
        "default_coding_model_large": "qwen2.5-coder:14b",
        "default_verification_model": "deepseek-r1:14b",
    },
    ModelTier.PLUS: {
        "default_general_model": "qwen2.5:14b",
        "default_coding_model": "qwen2.5-coder:14b",
        "default_summary_model": "mistral:7b",
        "default_reasoning_model": "qwen2.5:14b",
        "default_coding_model_large": "qwen2.5-coder:14b",
        "default_verification_model": "deepseek-r1:14b",
    },
}

# Role the cascade escalates *to* when a smaller model's answer looks weak.
ESCALATION_FIELD = "default_coding_model_large"


def _windows_ram_gb() -> float:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [  # noqa: RUF012
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
    return status.ullTotalPhys / 1024**3


def _ram_gb() -> float:
    try:
        if sys.platform == "win32":
            return _windows_ram_gb()
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"],  # noqa: S607
                                 capture_output=True, text=True, timeout=3, check=True)
            return int(out.stdout.strip()) / 1024**3
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1024**2
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        pass
    return 8.0  # conservative default when detection fails


def _vram_gb() -> float:
    """Total memory of the largest NVIDIA GPU, or 0 when none/undetectable."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0.0
    try:
        out = subprocess.run(
            [exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        )
        return max((float(v) for v in out.stdout.split() if v.strip()), default=0.0) / 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def detect_hardware() -> HardwareInfo:
    return HardwareInfo(ram_gb=round(_ram_gb(), 1), vram_gb=round(_vram_gb(), 1),
                        cpu_count=os.cpu_count() or 1)


def select_tier(info: HardwareInfo) -> ModelTier:
    """Choose the largest tier the machine can run comfortably."""
    if info.vram_gb >= 12 or info.ram_gb >= 32:
        return ModelTier.PLUS
    if info.vram_gb >= 6 or info.ram_gb >= 16:
        return ModelTier.STANDARD
    return ModelTier.LITE


def tier_overrides(tier: ModelTier) -> dict[str, str]:
    return dict(TIER_PROFILES[tier])


def models_to_pull(tier: ModelTier, installed: set[str], embedding_model: str) -> list[str]:
    """Models a tier needs that are not yet installed (for the first-run wizard)."""
    needed = {*TIER_PROFILES[tier].values(), embedding_model}
    have = {name.removesuffix(":latest") for name in installed} | installed
    return sorted(m for m in needed if m not in have and m.removesuffix(":latest") not in have)
