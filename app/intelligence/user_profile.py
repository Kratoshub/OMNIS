"""OMNIS V2 CP-2 — Transparent, Local, Editable User Intelligence Profile.

Learns coding style, favorite stack, architecture patterns, and design preferences
strictly locally from real registered projects & user-edited traits.
100% visible, editable, deletable, and toggleable (never a black box, zero fake traits).
"""
from __future__ import annotations

import json
import threading
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class UserIntelligenceService:
    def __init__(self, storage_path: Path, *, project_service: Any = None) -> None:
        self._storage_path = storage_path
        self._project_service = project_service
        self._lock = threading.RLock()
        self._profiles: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        try:
            if self._storage_path.is_file():
                raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._profiles = raw
        except Exception:  # noqa: BLE001
            self._profiles = {}

    def _save(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(json.dumps(self._profiles, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _default_profile(self, user_id: str) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "learning_enabled": True,
            "preferred_stack": [],
            "coding_style": [],
            "architecture_patterns": [],
            "design_preferences": [],
            "traits": [],
            "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }

    def get_profile(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            prof = self._profiles.get(user_id)
            if prof is None:
                prof = self._default_profile(user_id)
                self._profiles[user_id] = prof
                self._refresh_from_projects_unlocked(user_id, prof)
                self._save()
            return json.loads(json.dumps(prof))

    def _refresh_from_projects_unlocked(self, user_id: str, prof: dict[str, Any]) -> None:
        if not prof.get("learning_enabled", True) or self._project_service is None:
            return
        try:
            projects = list(self._project_service.list(user_id) or [])
        except Exception:  # noqa: BLE001
            return
        lang_counts: Counter[str] = Counter()
        fw_counts: Counter[str] = Counter()
        for p in projects:
            for lg in (getattr(p, "languages", None) or []):
                if str(lg).strip():
                    lang_counts[str(lg).strip()] += 1
            for fw in (getattr(p, "frameworks", None) or []):
                if str(fw).strip():
                    fw_counts[str(fw).strip()] += 1

        observed_stack = [item for item, _ in (lang_counts + fw_counts).most_common(8)]
        # Keep manual traits, refresh auto-observed traits cleanly
        manual_traits = [t for t in prof.get("traits", []) if t.get("source") == "manual"]
        auto_traits: list[dict[str, Any]] = []
        if observed_stack:
            auto_traits.append({
                "id": "auto-stack",
                "category": "Preferred Stack",
                "value": ", ".join(observed_stack[:6]),
                "source": "observed",
                "evidence": f"Observed across {len(projects)} registered workspace(s)",
            })
        if any(fw in fw_counts for fw in ("React", "Vite", "FastAPI", "TypeScript")):
            auto_traits.append({
                "id": "auto-arch",
                "category": "Architecture Pattern",
                "value": "Typed Frontend + Modular API Services",
                "source": "observed",
                "evidence": "Derived from indexed project stacks",
            })

        prof["preferred_stack"] = observed_stack
        prof["traits"] = manual_traits + auto_traits
        prof["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")

    def refresh_profile(self, user_id: str) -> dict[str, Any]:
        with self._lock:
            prof = self._profiles.setdefault(user_id, self._default_profile(user_id))
            self._refresh_from_projects_unlocked(user_id, prof)
            self._save()
            return json.loads(json.dumps(prof))

    def set_learning_enabled(self, user_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            prof = self._profiles.setdefault(user_id, self._default_profile(user_id))
            prof["learning_enabled"] = bool(enabled)
            prof["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            self._save()
            return json.loads(json.dumps(prof))

    def add_or_update_trait(
        self,
        user_id: str,
        *,
        category: str,
        value: str,
        trait_id: str | None = None,
    ) -> dict[str, Any]:
        clean_cat = category.strip() or "Coding Style"
        clean_val = value.strip()
        if not clean_val:
            raise ValueError("Trait value cannot be empty.")
        with self._lock:
            prof = self._profiles.setdefault(user_id, self._default_profile(user_id))
            traits = list(prof.get("traits", []))
            if trait_id:
                for t in traits:
                    if t.get("id") == trait_id:
                        t["category"] = clean_cat
                        t["value"] = clean_val
                        t["source"] = "manual"
                        break
                else:
                    traits.insert(0, {
                        "id": trait_id,
                        "category": clean_cat,
                        "value": clean_val,
                        "source": "manual",
                        "evidence": "Explicitly set by owner",
                    })
            else:
                traits.insert(0, {
                    "id": str(uuid.uuid4()),
                    "category": clean_cat,
                    "value": clean_val,
                    "source": "manual",
                    "evidence": "Explicitly set by owner",
                })
            prof["traits"] = traits
            prof["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            self._save()
            return json.loads(json.dumps(prof))

    def delete_trait(self, user_id: str, trait_id: str) -> dict[str, Any]:
        with self._lock:
            prof = self._profiles.setdefault(user_id, self._default_profile(user_id))
            prof["traits"] = [t for t in prof.get("traits", []) if t.get("id") != trait_id]
            prof["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            self._save()
            return json.loads(json.dumps(prof))
