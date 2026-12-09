"""OMNIS RC2 First-Run Onboarding Service (Owner-first, local-first, zero fake progress)."""
from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

from app.domain.services import ConversationService
from app.hardware import (
    ONBOARDING_TIER_MODELS,
    HardwareCapabilityProfile,
    ModelTier,
    detect_hardware_profile,
    estimate_download_gb,
    is_valid_ollama_model_tag,
    models_to_pull,
    recommend_tier,
    resolve_onboarding_models,
)
from app.onboarding.installer import OllamaModelInstaller
from app.onboarding.models import HardwareScanEvent, ModelDownloadJob, OnboardingState, OwnerProfile

VALID_ROLES = {"engineer", "founder", "researcher", "student", "creator", "general"}
VALID_STYLES = {"concise", "balanced", "deep_technical"}
VALID_TIERS = {tier.value for tier in ModelTier}

_ROLE_PROMPTS: dict[str, list[str]] = {
    "engineer": [
        "Analyze my active repository and map its architecture",
        "Build a daily habit tracker web app",
        "Check my system health and open approvals",
    ],
    "founder": [
        "Help me build my startup",
        "Build a SaaS landing page",
        "Summarize my active missions and priorities",
    ],
    "researcher": [
        "Help me research local LLM reasoning",
        "Summarize an attached PDF or technical paper",
        "What is happening right now across OMNIS?",
    ],
    "student": [
        "Help me master distributed systems",
        "Build a Pomodoro study focus timer",
        "Analyze my study notes PDF",
    ],
    "creator": [
        "Build a personal developer portfolio",
        "Organize my active projects and tasks",
        "What should I focus on today?",
    ],
    "general": [
        "What is happening right now?",
        "Build a personal expense tracker dashboard",
        "Help me organize my goals into a mission",
    ],
}


class OnboardingService:
    """Orchestrates first-run detection, owner profile, hardware scan, model install, and init."""

    def __init__(
        self,
        database,
        installer: OllamaModelInstaller,
        *,
        personal_profile=None,
        memory_service=None,
        embedding_model: str = "mxbai-embed-large",
    ) -> None:
        self._database = database
        self._installer = installer
        self._personal_profile = personal_profile
        self._memory = memory_service
        self._embedding_model = embedding_model
        self._conversations = ConversationService(database)

    def get_status(self, user_id: str) -> dict[str, object]:
        install_id = self._database.get_or_create_installation_id()
        state_row = self._database.get_onboarding_state(user_id)
        owner_row = self._database.get_owner_profile(user_id)
        jobs = [
            ModelDownloadJob(**row).as_dict()
            for row in self._database.list_model_download_jobs(user_id)
        ]

        if state_row is None:
            if self._database.user_has_existing_activity(user_id):
                now_iso = datetime.now(UTC).isoformat(timespec="seconds")
                state_row = self._database.upsert_onboarding_state(
                    user_id,
                    status="completed",
                    current_step="completed",
                    completed_at=now_iso,
                )
            else:
                state_row = self._database.upsert_onboarding_state(
                    user_id,
                    status="not_started",
                    current_step="awakening",
                )

        has_pending_downloads = any(
            j["status"] in {"paused", "failed", "queued", "pulling"} for j in jobs
        )
        is_completed = state_row["status"] in {"completed", "skipped"}
        is_first_run = not is_completed
        resumable = state_row["status"] == "in_progress" or has_pending_downloads

        reachable, installed_models = self._installer.probe_ollama()
        state = OnboardingState(
            user_id=state_row["user_id"],
            installation_id=state_row["installation_id"] or install_id,
            status=state_row["status"],
            current_step=state_row["current_step"],
            selected_tier=state_row["selected_tier"],
            custom_models=state_row["custom_models"] or {},
            hardware_snapshot=state_row["hardware_snapshot"],
            first_conversation_id=state_row["first_conversation_id"],
            started_at=state_row["started_at"],
            updated_at=state_row["updated_at"],
            completed_at=state_row["completed_at"],
        )
        owner = OwnerProfile(**owner_row).as_dict() if owner_row else None
        return {
            "installation_id": state.installation_id,
            "is_first_run": is_first_run,
            "resumable": resumable,
            "has_pending_downloads": has_pending_downloads,
            "state": state.as_dict(),
            "owner_profile": owner,
            "download_jobs": jobs,
            "ollama": {
                "reachable": reachable,
                "installed_models": installed_models,
            },
        }

    def save_owner_profile(
        self,
        user_id: str,
        *,
        display_name: str,
        primary_role: str = "engineer",
        communication_style: str = "balanced",
        preferred_title: str = "",
        primary_focus: str = "",
        timezone: str = "",
    ) -> dict[str, object]:
        clean_name = display_name.strip()
        if not clean_name:
            raise ValueError("Display name is required.")
        role = primary_role.strip().lower() or "general"
        if role not in VALID_ROLES:
            raise ValueError(f"Unsupported primary_role: {primary_role!r}")
        style = communication_style.strip().lower() or "balanced"
        if style not in VALID_STYLES:
            raise ValueError(f"Unsupported communication_style: {communication_style!r}")

        owner_row = self._database.upsert_owner_profile(
            user_id,
            display_name=clean_name,
            primary_role=role,
            communication_style=style,
            preferred_title=preferred_title,
            primary_focus=primary_focus,
            timezone=timezone,
        )

        # Sync first-party owner traits into Personal Profile so Chat & Presence know the owner
        if self._personal_profile is not None:
            traits = [
                ("owner_name", clean_name, "identity", "Saved during OMNIS first-run onboarding"),
                ("primary_role", role, "identity", "Saved during OMNIS first-run onboarding"),
                ("communication_style", style, "writing_style", "Saved during OMNIS first-run onboarding"),
            ]
            if primary_focus.strip():
                traits.append((
                    "primary_focus",
                    primary_focus.strip(),
                    "goals",
                    "Saved during OMNIS first-run onboarding",
                ))
            for key, value, category, why in traits:
                self._personal_profile.upsert_entry(
                    user_id=user_id,
                    key=key,
                    value=value,
                    why=why,
                    category=category,
                )

        # Owner Profile precedes Hardware Scan in the approved RC2 flow
        state_row = self._database.upsert_onboarding_state(
            user_id,
            status="in_progress",
            current_step="hardware_scan",
        )
        return {
            "installation_id": state_row["installation_id"],
            "owner_profile": OwnerProfile(**owner_row).as_dict(),
            "current_step": state_row["current_step"],
        }

    def stream_hardware_scan(self, user_id: str) -> Iterator[dict[str, object]]:
        """Execute real OS & Ollama probes and stream each verified result as NDJSON."""
        profile: HardwareCapabilityProfile = detect_hardware_profile()

        yield HardwareScanEvent(
            probe="os_cpu",
            status="verified",
            label="Operating System & Processor",
            detail=f"{profile.os_name} {profile.os_version} · {profile.cpu_count} threads · {profile.cpu_name}",
            data={
                "os_name": profile.os_name,
                "os_version": profile.os_version,
                "cpu_count": profile.cpu_count,
                "cpu_name": profile.cpu_name,
            },
        ).as_dict()

        yield HardwareScanEvent(
            probe="memory",
            status="verified",
            label="System Memory (RAM)",
            detail=f"{profile.ram_gb:.1f} GB total ({profile.ram_available_gb:.1f} GB available)",
            data={
                "ram_gb": profile.ram_gb,
                "ram_available_gb": profile.ram_available_gb,
            },
        ).as_dict()

        gpu_detail = (
            f"{profile.gpu_name} · {profile.vram_gb:.1f} GB VRAM"
            if profile.vram_gb > 0
            else f"{profile.gpu_name} (CPU inference mode)"
        )
        yield HardwareScanEvent(
            probe="gpu",
            status="verified",
            label="Graphics & Accelerator",
            detail=gpu_detail,
            data={
                "gpu_name": profile.gpu_name,
                "vram_gb": profile.vram_gb,
            },
        ).as_dict()

        yield HardwareScanEvent(
            probe="storage",
            status="verified",
            label="Local Storage (Model Volume)",
            detail=f"{profile.disk_free_gb:.1f} GB free of {profile.disk_total_gb:.1f} GB",
            data={
                "disk_free_gb": profile.disk_free_gb,
                "disk_total_gb": profile.disk_total_gb,
            },
        ).as_dict()

        reachable, installed_models = self._installer.probe_ollama()
        ollama_detail = (
            f"Ollama running · {len(installed_models)} local model(s) installed"
            if reachable
            else "Ollama not reachable at 127.0.0.1:11434 (can configure or install later)"
        )
        yield HardwareScanEvent(
            probe="ollama",
            status="verified" if reachable else "warning",
            label="Local AI Engine (Ollama)",
            detail=ollama_detail,
            data={
                "reachable": reachable,
                "installed_models": installed_models,
            },
        ).as_dict()

        installed_set = set(installed_models)
        rec = recommend_tier(profile, installed_set, self._embedding_model)
        tiers_payload: dict[str, dict[str, object]] = {}
        for tier in ModelTier:
            role_map = resolve_onboarding_models(tier, None, self._embedding_model)
            missing = models_to_pull(
                tier, installed_set, self._embedding_model, use_onboarding_profile=True,
            )
            tiers_payload[tier.value] = {
                "tier": tier.value,
                "models": role_map,
                "unique_models": sorted(set(role_map.values())),
                "missing": missing,
                "estimated_download_gb": estimate_download_gb(missing),
            }

        snapshot = profile.as_dict()
        state_row = self._database.upsert_onboarding_state(
            user_id,
            status="in_progress",
            current_step="models",
            selected_tier=rec.recommended_tier.value,
            hardware_snapshot=snapshot,
        )

        yield {
            "event_type": "recommendation",
            "installation_id": state_row["installation_id"],
            "hardware": snapshot,
            "ollama": {
                "reachable": reachable,
                "installed_models": installed_models,
            },
            "recommendation": rec.as_dict(),
            "tiers": tiers_payload,
        }

    def stream_install_ollama(self, user_id: str) -> Iterator[dict[str, object]]:
        """Auto-install/start local Ollama and emit a refreshed tier recommendation once ready."""
        final_reachable = False
        final_installed: list[str] = []
        for evt in self._installer.stream_install_ollama():
            if evt.get("stage") == "ready" and evt.get("reachable") is True:
                final_reachable = True
                raw_models = evt.get("installed_models")
                if isinstance(raw_models, list):
                    final_installed = [str(m) for m in raw_models]
            yield evt

        if final_reachable:
            profile = detect_hardware_profile()
            installed_set = set(final_installed)
            rec = recommend_tier(profile, installed_set, self._embedding_model)
            tiers_payload: dict[str, dict[str, object]] = {}
            for tier in ModelTier:
                role_map = resolve_onboarding_models(tier, None, self._embedding_model)
                missing = models_to_pull(
                    tier, installed_set, self._embedding_model, use_onboarding_profile=True,
                )
                tiers_payload[tier.value] = {
                    "tier": tier.value,
                    "models": role_map,
                    "unique_models": sorted(set(role_map.values())),
                    "missing": missing,
                    "estimated_download_gb": estimate_download_gb(missing),
                }
            yield {
                "event_type": "recommendation",
                "ollama": {
                    "reachable": True,
                    "installed_models": final_installed,
                },
                "recommendation": rec.as_dict(),
                "tiers": tiers_payload,
            }

    def stream_install_models(
        self,
        user_id: str,
        *,
        tier: str,
        custom_models: dict[str, str] | None = None,
    ) -> Iterator[dict[str, object]]:
        tier_key = tier.strip().lower()
        if tier_key not in VALID_TIERS:
            raise ValueError(f"Unsupported model tier: {tier!r}")
        tier_enum = ModelTier(tier_key)

        clean_custom: dict[str, str] = {}
        if tier_enum == ModelTier.CUSTOM:
            if not custom_models:
                raise ValueError("Custom tier requires at least one Ollama model tag.")
            for role in ("general", "coding", "reasoning", "embeddings"):
                raw_tag = str(custom_models.get(role) or "").strip()
                if raw_tag:
                    if not is_valid_ollama_model_tag(raw_tag):
                        raise ValueError(f"Invalid Ollama model tag for {role}: {raw_tag!r}")
                    clean_custom[role] = raw_tag
            if not clean_custom:
                raise ValueError("Custom tier requires at least one valid Ollama model tag.")

        resolved = resolve_onboarding_models(
            tier_enum, clean_custom or None, self._embedding_model,
        )
        self._database.upsert_onboarding_state(
            user_id,
            status="in_progress",
            current_step="models",
            selected_tier=tier_enum.value,
            custom_models=clean_custom if tier_enum == ModelTier.CUSTOM else {},
        )
        ordered_pairs = [
            (role, resolved[role])
            for role in ("general", "coding", "reasoning", "embeddings")
            if role in resolved
        ]
        yield from self._installer.stream_install(user_id, ordered_pairs)

    def cancel_model_install(
        self, user_id: str, model_name: str | None = None,
    ) -> dict[str, object]:
        paused = self._installer.cancel(user_id, model_name=model_name)
        return {"paused": paused}

    def stream_retry_models(
        self, user_id: str, model_name: str | None = None,
    ) -> Iterator[dict[str, object]]:
        yield from self._installer.stream_retry(user_id, model_name=model_name)

    def initialize_workspace(
        self,
        user_id: str,
        *,
        selected_tier: str | None = None,
        custom_models: dict[str, str] | None = None,
    ) -> dict[str, object]:
        state_row = self._database.get_onboarding_state(user_id)
        tier_str = (
            selected_tier
            or (state_row["selected_tier"] if state_row else None)
            or ModelTier.STANDARD.value
        ).strip().lower()
        if tier_str not in VALID_TIERS:
            raise ValueError(f"Unsupported model tier: {tier_str!r}")
        tier_enum = ModelTier(tier_str)

        clean_custom: dict[str, str] = {}
        if tier_enum == ModelTier.CUSTOM:
            source_map = custom_models or (state_row["custom_models"] if state_row else {}) or {}
            for role in ("general", "coding", "reasoning", "embeddings"):
                tag = str(source_map.get(role) or "").strip()
                if tag:
                    if not is_valid_ollama_model_tag(tag):
                        raise ValueError(f"Invalid Ollama model tag for {role}: {tag!r}")
                    clean_custom[role] = tag

        resolved_models = resolve_onboarding_models(
            tier_enum, clean_custom or None, self._embedding_model,
        )
        owner = self._database.get_owner_profile(user_id)
        owner_name = owner["display_name"] if owner else "there"
        owner_role = owner["primary_role"] if owner else "general"
        owner_style = owner["communication_style"] if owner else "balanced"
        owner_focus = owner["primary_focus"] if owner else ""

        # Seed grounded onboarding summary memory (idempotent / local-only)
        if self._memory is not None and owner is not None:
            summary_mem = (
                f"OMNIS owner is {owner_name} (role: {owner_role}, style: {owner_style})"
                + (f", focused on: {owner_focus}." if owner_focus else ".")
            )
            self._memory.store(
                content=summary_mem,
                user_id=user_id,
                type="long_term",
                source="owner_onboarding",
                confidence=1.0,
                importance=0.95,
                scope="user",
                provenance={"origin": "first_run_onboarding", "role": owner_role},
            )

        # Create the owner's first persistent conversation in Converse (/chat)
        reachable, installed_models = self._installer.probe_ollama()
        conv_id = str(uuid4())
        self._database.create_conversation(conv_id, user_id, title=f"Welcome, {owner_name}")
        suggestions = _ROLE_PROMPTS.get(owner_role, _ROLE_PROMPTS["general"])
        model_line = (
            f"Local Ollama is connected ({len(installed_models)} installed model(s); "
            f"active tier: `{tier_enum.value}` — general `{resolved_models['general']}`, "
            f"coding `{resolved_models['coding']}`)."
            if reachable
            else f"Active tier set to `{tier_enum.value}`. Start Ollama anytime in **System Setup** (`/setup`) to enable live local inference."
        )
        focus_line = f"\n- **Recorded Focus:** {owner_focus}" if owner_focus else ""
        welcome_msg = (
            f"Welcome to OMNIS, **{owner_name}**. Your local-first workspace is initialized.\n\n"
            f"- **Role & Style:** {owner_role.title()} · {owner_style.replace('_', ' ')} responses"
            f"{focus_line}\n"
            f"- **AI Runtime:** {model_line}\n\n"
            "**Suggested first commands:**\n"
            + "\n".join(f"- *{item}*" for item in suggestions)
        )
        self._conversations.append(conv_id, user_id, "assistant", welcome_msg)

        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        completed_state = self._database.upsert_onboarding_state(
            user_id,
            status="completed",
            current_step="completed",
            selected_tier=tier_enum.value,
            custom_models=clean_custom if tier_enum == ModelTier.CUSTOM else {},
            first_conversation_id=conv_id,
            completed_at=now_iso,
        )
        return {
            "installation_id": completed_state["installation_id"],
            "status": "completed",
            "selected_tier": tier_enum.value,
            "resolved_models": resolved_models,
            "conversation_id": conv_id,
            "redirect_url": "/chat",
            "preset_tiers": list(ONBOARDING_TIER_MODELS),
        }

    def skip(self, user_id: str) -> dict[str, object]:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        row = self._database.upsert_onboarding_state(
            user_id,
            status="skipped",
            current_step="completed",
            completed_at=now_iso,
        )
        return {
            "installation_id": row["installation_id"],
            "status": row["status"],
        }
