"""Hardware detection and model tiers: pick models that actually fit this laptop.

Model tags are *suggestions* sized for each tier; verify them with the benchmark harness
(`scripts/run_benchmark.py`) before changing a tier's profile.
"""
from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ModelTier(StrEnum):
    LITE = "lite"
    STANDARD = "standard"
    PLUS = "plus"
    WORKSTATION = "workstation"
    CUSTOM = "custom"


@dataclass(frozen=True)
class HardwareInfo:
    ram_gb: float
    vram_gb: float
    cpu_count: int


@dataclass(frozen=True)
class HardwareCapabilityProfile:
    ram_gb: float
    ram_available_gb: float
    vram_gb: float
    gpu_name: str
    cpu_count: int
    cpu_name: str
    disk_free_gb: float
    disk_total_gb: float
    os_name: str
    os_version: str

    def as_dict(self) -> dict[str, object]:
        return {
            "ram_gb": self.ram_gb,
            "ram_available_gb": self.ram_available_gb,
            "vram_gb": self.vram_gb,
            "gpu_name": self.gpu_name,
            "cpu_count": self.cpu_count,
            "cpu_name": self.cpu_name,
            "disk_free_gb": self.disk_free_gb,
            "disk_total_gb": self.disk_total_gb,
            "os_name": self.os_name,
            "os_version": self.os_version,
        }


@dataclass(frozen=True)
class TierRecommendation:
    recommended_tier: ModelTier
    compute_tier: ModelTier
    rationale: str
    warnings: tuple[str, ...]
    missing_models: tuple[str, ...]
    estimated_download_gb: float

    def as_dict(self) -> dict[str, object]:
        return {
            "recommended_tier": self.recommended_tier.value,
            "compute_tier": self.compute_tier.value,
            "rationale": self.rationale,
            "warnings": list(self.warnings),
            "missing_models": list(self.missing_models),
            "estimated_download_gb": self.estimated_download_gb,
        }


_MODEL_TAG_RE = re.compile(r"^[a-z0-9._/-]+(?::[a-z0-9._-]+)?$", re.IGNORECASE)

# Approximate Ollama download sizes in GB (used for honest disk-headroom safety checks).
MODEL_SIZE_GB: dict[str, float] = {
    "llama3.2:3b": 2.0,
    "qwen2.5-coder:1.5b": 1.0,
    "qwen2.5-coder:3b": 1.9,
    "llama3:8b": 4.7,
    "llama3.1:8b": 4.9,
    "mistral:7b": 4.4,
    "qwen2.5-coder:7b": 4.7,
    "qwen2.5:14b": 9.0,
    "qwen2.5-coder:14b": 9.0,
    "deepseek-r1:14b": 9.0,
    "mxbai-embed-large": 0.7,
}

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
    ModelTier.WORKSTATION: {
        "default_general_model": "qwen2.5:14b",
        "default_coding_model": "qwen2.5-coder:14b",
        "default_summary_model": "llama3.1:8b",
        "default_reasoning_model": "deepseek-r1:14b",
        "default_coding_model_large": "qwen2.5-coder:14b",
        "default_verification_model": "deepseek-r1:14b",
    },
    ModelTier.CUSTOM: {
        "default_general_model": "llama3.1:8b",
        "default_coding_model": "qwen2.5-coder:7b",
        "default_summary_model": "llama3.1:8b",
        "default_reasoning_model": "llama3.1:8b",
        "default_coding_model_large": "qwen2.5-coder:7b",
        "default_verification_model": "llama3.1:8b",
    },
}

# Onboarding preset recommendations (consolidated for fast VRAM-resident responsiveness).
ONBOARDING_TIER_MODELS: dict[ModelTier, dict[str, str]] = {
    ModelTier.LITE: {
        "general": "llama3.2:3b",
        "coding": "qwen2.5-coder:1.5b",
        "reasoning": "llama3.2:3b",
        "embeddings": "mxbai-embed-large",
    },
    ModelTier.STANDARD: {
        "general": "llama3.1:8b",
        "coding": "qwen2.5-coder:7b",
        "reasoning": "llama3.1:8b",
        "embeddings": "mxbai-embed-large",
    },
    ModelTier.PLUS: {
        "general": "llama3.1:8b",
        "coding": "qwen2.5-coder:14b",
        "reasoning": "llama3.1:8b",
        "embeddings": "mxbai-embed-large",
    },
    ModelTier.WORKSTATION: {
        "general": "qwen2.5:14b",
        "coding": "qwen2.5-coder:14b",
        "reasoning": "deepseek-r1:14b",
        "embeddings": "mxbai-embed-large",
    },
    ModelTier.CUSTOM: {
        "general": "llama3.1:8b",
        "coding": "qwen2.5-coder:7b",
        "reasoning": "llama3.1:8b",
        "embeddings": "mxbai-embed-large",
    },
}

# Role the cascade escalates *to* when a smaller model's answer looks weak.
ESCALATION_FIELD = "default_coding_model_large"

_DISK_HEADROOM_GB = 4.0
_TIER_DOWNGRADE_ORDER: tuple[ModelTier, ...] = (
    ModelTier.WORKSTATION,
    ModelTier.PLUS,
    ModelTier.STANDARD,
    ModelTier.LITE,
)


def is_valid_ollama_model_tag(tag: str) -> bool:
    cleaned = tag.strip()
    return bool(cleaned and len(cleaned) <= 128 and _MODEL_TAG_RE.fullmatch(cleaned))


def estimate_model_size_gb(model_name: str) -> float:
    base = model_name.strip().removesuffix(":latest")
    if base in MODEL_SIZE_GB:
        return MODEL_SIZE_GB[base]
    lower = base.lower()
    if ":1.5b" in lower or ":1b" in lower:
        return 1.1
    if ":3b" in lower:
        return 2.0
    if ":7b" in lower or ":8b" in lower:
        return 4.8
    if ":14b" in lower or ":13b" in lower:
        return 9.0
    if ":32b" in lower or ":34b" in lower:
        return 19.0
    return 4.5


def estimate_download_gb(models: list[str] | tuple[str, ...]) -> float:
    return round(sum(estimate_model_size_gb(m) for m in dict.fromkeys(models)), 1)


def _windows_memory_gb() -> tuple[float, float]:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
    return status.ullTotalPhys / 1024**3, status.ullAvailPhys / 1024**3


def _memory_gb() -> tuple[float, float]:
    try:
        if sys.platform == "win32":
            return _windows_memory_gb()
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"],
                                 capture_output=True, text=True, timeout=3, check=True)
            total = int(out.stdout.strip()) / 1024**3
            return total, total * 0.5
        total_kb = 0.0
        avail_kb = 0.0
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    total_kb = float(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    avail_kb = float(line.split()[1])
        if total_kb > 0:
            return total_kb / 1024**2, (avail_kb or total_kb * 0.5) / 1024**2
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        pass
    return 8.0, 4.0  # conservative default when detection fails


def _ram_gb() -> float:
    return _memory_gb()[0]


def _gpu_info() -> tuple[float, str]:
    """Total memory (GB) and name of the largest GPU (NVIDIA or Apple Silicon Metal)."""
    if sys.platform == "darwin":
        if platform.machine().lower() in {"arm64", "aarch64"}:
            total_ram = _ram_gb()
            # macOS allocates up to ~75% of Unified Memory to Metal GPU workloads (Ollama / llama.cpp).
            metal_gb = round(total_ram * 0.75, 1)
            chip = _cpu_name()
            label = f"{chip} Unified Memory (Metal)" if chip and chip != "Unknown CPU" else "Apple Silicon Unified Memory (Metal)"
            return metal_gb, label
        return 0.0, "macOS Integrated / Discrete GPU (CPU/Metal)"
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0.0, "No dedicated NVIDIA GPU detected"
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, check=True,
        )
        best_vram = 0.0
        best_name = "NVIDIA GPU"
        for line in out.stdout.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                vram = float(parts[1]) / 1024.0
                if vram >= best_vram:
                    best_vram = vram
                    best_name = parts[0] or "NVIDIA GPU"
        if best_vram > 0:
            return best_vram, best_name
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return 0.0, "No dedicated NVIDIA GPU detected"


def _vram_gb() -> float:
    return _gpu_info()[0]


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(name, str) and name.strip():
                    return name.strip()
        except OSError:
            pass
    elif sys.platform == "darwin":
        try:
            out = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=3,
                check=True,
            )
            brand = out.stdout.strip()
            if brand:
                return brand
        except (OSError, subprocess.SubprocessError):
            pass
    proc = platform.processor().strip()
    return proc or platform.machine() or "Unknown CPU"


def _disk_gb() -> tuple[float, float]:
    target = Path(os.environ.get("OLLAMA_MODELS") or Path.home())
    if not target.exists():
        target = Path.home()
    try:
        usage = shutil.disk_usage(target)
        return usage.free / 1024**3, usage.total / 1024**3
    except OSError:
        return 0.0, 0.0


def detect_hardware() -> HardwareInfo:
    return HardwareInfo(ram_gb=round(_ram_gb(), 1), vram_gb=round(_vram_gb(), 1),
                        cpu_count=os.cpu_count() or 1)


def detect_hardware_profile() -> HardwareCapabilityProfile:
    ram_total, ram_avail = _memory_gb()
    vram, gpu = _gpu_info()
    disk_free, disk_total = _disk_gb()
    return HardwareCapabilityProfile(
        ram_gb=round(ram_total, 1),
        ram_available_gb=round(ram_avail, 1),
        vram_gb=round(vram, 1),
        gpu_name=gpu,
        cpu_count=os.cpu_count() or 1,
        cpu_name=_cpu_name(),
        disk_free_gb=round(disk_free, 1),
        disk_total_gb=round(disk_total, 1),
        os_name=platform.system() or "Unknown",
        os_version=f"{platform.release()} ({platform.machine()})".strip(),
    )


def select_tier(info: HardwareInfo | HardwareCapabilityProfile) -> ModelTier:
    """Choose the largest tier the machine can run comfortably."""
    if info.vram_gb >= 24 or (info.ram_gb >= 64 and info.vram_gb >= 16):
        return ModelTier.WORKSTATION
    if info.vram_gb >= 12 or info.ram_gb >= 32:
        return ModelTier.PLUS
    if info.vram_gb >= 6 or info.ram_gb >= 16:
        return ModelTier.STANDARD
    return ModelTier.LITE


def tier_overrides(tier: ModelTier, custom_models: dict[str, str] | None = None) -> dict[str, str]:
    base = dict(TIER_PROFILES[tier])
    if tier == ModelTier.CUSTOM and custom_models:
        general = str(custom_models.get("general") or "").strip()
        coding = str(custom_models.get("coding") or "").strip()
        reasoning = str(custom_models.get("reasoning") or "").strip()
        if general and is_valid_ollama_model_tag(general):
            base["default_general_model"] = general
            base["default_summary_model"] = general
            base["default_verification_model"] = general
        if coding and is_valid_ollama_model_tag(coding):
            base["default_coding_model"] = coding
            base["default_coding_model_large"] = coding
        if reasoning and is_valid_ollama_model_tag(reasoning):
            base["default_reasoning_model"] = reasoning
    return base


def resolve_onboarding_models(
    tier: ModelTier,
    custom_models: dict[str, str] | None = None,
    embedding_model: str = "mxbai-embed-large",
) -> dict[str, str]:
    """Return role -> Ollama model tag map for the onboarding installer."""
    resolved = dict(ONBOARDING_TIER_MODELS.get(tier, ONBOARDING_TIER_MODELS[ModelTier.STANDARD]))
    resolved["embeddings"] = embedding_model
    if tier == ModelTier.CUSTOM and custom_models:
        for role in ("general", "coding", "reasoning", "embeddings"):
            candidate = str(custom_models.get(role) or "").strip()
            if candidate and is_valid_ollama_model_tag(candidate):
                resolved[role] = candidate
    return resolved


def models_to_pull(
    tier: ModelTier,
    installed: set[str],
    embedding_model: str,
    *,
    custom_models: dict[str, str] | None = None,
    use_onboarding_profile: bool = False,
) -> list[str]:
    """Models a tier needs that are not yet installed (for the first-run wizard)."""
    if use_onboarding_profile or tier == ModelTier.CUSTOM:
        needed = set(resolve_onboarding_models(tier, custom_models, embedding_model).values())
    else:
        needed = {*TIER_PROFILES[tier].values(), embedding_model}
    have = {name.removesuffix(":latest") for name in installed} | installed
    return sorted(m for m in needed if m not in have and m.removesuffix(":latest") not in have)


def recommend_tier(
    profile: HardwareCapabilityProfile,
    installed: set[str],
    embedding_model: str = "mxbai-embed-large",
) -> TierRecommendation:
    """Compute hardware-matched tier with honest disk-headroom safety downgrades."""
    compute_tier = select_tier(profile)
    warnings: list[str] = []
    chosen = compute_tier

    start_idx = _TIER_DOWNGRADE_ORDER.index(compute_tier)
    missing_for_chosen: list[str] = []
    download_gb = 0.0

    for candidate in _TIER_DOWNGRADE_ORDER[start_idx:]:
        missing = models_to_pull(
            candidate, installed, embedding_model, use_onboarding_profile=True,
        )
        needed_gb = estimate_download_gb(missing)
        chosen = candidate
        missing_for_chosen = missing
        download_gb = needed_gb
        if profile.disk_free_gb <= 0 or needed_gb == 0 or (needed_gb + _DISK_HEADROOM_GB) <= profile.disk_free_gb:
            break

    if chosen != compute_tier:
        warnings.append(
            f"Downgraded recommendation from {compute_tier.value} to {chosen.value} "
            f"to preserve {_DISK_HEADROOM_GB:.0f} GB disk headroom "
            f"({profile.disk_free_gb:.1f} GB free).",
        )
    elif profile.disk_free_gb > 0 and download_gb > 0 and (download_gb + _DISK_HEADROOM_GB) > profile.disk_free_gb:
        warnings.append(
            f"Low disk space: {profile.disk_free_gb:.1f} GB free, "
            f"estimated download is {download_gb:.1f} GB.",
        )

    gpu_part = (
        f"{profile.vram_gb:.1f} GB VRAM ({profile.gpu_name})"
        if profile.vram_gb > 0
        else "no dedicated NVIDIA GPU (CPU inference mode)"
    )
    rationale = (
        f"Recommended '{chosen.value}' tier based on {profile.ram_gb:.1f} GB RAM, "
        f"{gpu_part}, {profile.cpu_count} CPU threads, and {profile.disk_free_gb:.1f} GB free disk."
    )
    return TierRecommendation(
        recommended_tier=chosen,
        compute_tier=compute_tier,
        rationale=rationale,
        warnings=tuple(warnings),
        missing_models=tuple(missing_for_chosen),
        estimated_download_gb=download_gb,
    )
