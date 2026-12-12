from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.hardware import ModelTier, detect_hardware, select_tier, tier_overrides


class Settings(BaseSettings):
    app_name: str = "OMNIS"
    environment: str = "development"
    log_level: str = "INFO"
    database_path: Path = Path("data/omnis.db")
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_timeout_seconds: float = Field(default=60.0, gt=0.0)
    default_general_model: str = "llama3:8b"
    default_coding_model: str = "qwen2.5-coder:7b"
    legacy_coding_model: str = "deepseek-coder:latest"
    default_summary_model: str = "mistral:7b"
    default_reasoning_model: str = "llama3.1:8b"
    default_coding_model_large: str = "qwen2.5-coder:14b"
    default_verification_model: str = "deepseek-r1:14b"
    embedding_model: str = "mxbai-embed-large"
    # "standard" keeps the shipped defaults. "auto" detects RAM/VRAM and picks lite/standard/plus.
    # Explicitly configured OMNIS_DEFAULT_*_MODEL values always win over the tier profile.
    model_tier: Literal["auto", "lite", "standard", "plus", "workstation", "custom"] = "standard"
    # Escalate weak, complex answers from the small model to the larger coding/reasoning model.
    cascade_enabled: bool = True
    memory_vector_backend: Literal["semantic", "in_memory"] = "semantic"
    tool_allowed_roots: str = "."
    projects_root: Path = Path("projects")
    synthesis_mode: Literal["auto", "ollama", "deterministic"] = "auto"
    synthesis_timeout_seconds: float = Field(default=95.0, gt=0.0)
    api_token: str | None = None
    require_authentication: bool = False
    cors_allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    max_terminal_output_bytes: int = 1_000_000
    approval_timeout_seconds: int = Field(default=86_400, ge=1)

    model_config = SettingsConfigDict(env_prefix="OMNIS_", env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def apply_model_tier(self) -> "Settings":
        if self.model_tier == "standard":
            return self
        tier = (
            select_tier(detect_hardware()) if self.model_tier == "auto"
            else ModelTier(self.model_tier)
        )
        for field, model in tier_overrides(tier).items():
            if field not in self.model_fields_set:  # never override an explicit choice
                object.__setattr__(self, field, model)
        return self

    @model_validator(mode="after")
    def require_auth_for_production(self) -> "Settings":
        if (
            self.environment.lower() in {"production", "prod", "staging"}
            and (not self.require_authentication or not self.api_token)
        ):
            raise ValueError(
                "production and staging require authentication and a non-empty API token",
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
