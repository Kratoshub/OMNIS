from typing import Any

IDENTITY_RECORD = {
    "project_name": "OMNIS",
    "creator": {
        "name": "Siva Balaji",
        "role": "Creator, Founder and Principal Architect",
    },
    "project_origin": (
        "OMNIS was created as a local-first intelligence operating system to combine "
        "awareness, intelligence, knowledge, mission execution and learning."
    ),
    "project_meaning": (
        "OMNIS stands for O - Om, M - Medha, N - Niyantraka, I - Icchashakti, "
        "S - Sarvajna."
    ),
    "project_vision": (
        "A calm, trustworthy local intelligence platform that understands its user, "
        "projects, knowledge and missions while remaining offline-first."
    ),
    "project_mission": (
        "To combine awareness, intelligence, knowledge, mission execution and learning "
        "into a single local intelligence platform."
    ),
}


class IdentityService:
    """Verified, immutable-at-runtime origin knowledge for OMNIS."""

    def __init__(self, database):
        self._database = database
        self._database.ensure_identity(IDENTITY_RECORD)

    def get(self) -> dict[str, Any]:
        return self._database.get_identity()

    def creator(self) -> dict[str, str]:
        return self.get()["creator"]

    def mission(self) -> str:
        return self.get()["project_mission"]

    def origin(self) -> str:
        return self.get()["project_origin"]

    def prompt_context(self) -> str:
        identity = self.get()
        creator = identity["creator"]
        return (
            "Verified OMNIS identity. This registry is authoritative; never invent or "
            "contradict creator, origin, meaning, vision, or mission facts:\n"
            f"- Project: {identity['project_name']}\n"
            f"- Creator: {creator['name']} ({creator['role']})\n"
            f"- Project origin: {identity['project_origin']}\n"
            f"- Meaning: {identity['project_meaning']}\n"
            f"- Vision: {identity['project_vision']}\n"
            f"- Mission: {identity['project_mission']}"
        )
