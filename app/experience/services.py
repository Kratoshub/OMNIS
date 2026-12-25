import re
from collections.abc import Iterator
from queue import Empty, Queue
from threading import Event, Thread
from uuid import uuid4

from app.domain.services import ConversationService
from app.experience.models import ConversationTurn, StreamEvent, StreamingResponseSystem
from app.integration.models import AgentResponse
from app.integration.services import IntegrationRequestError, OmnisAgent


class ConversationManager:
    def __init__(self, database, memory):
        self._database = database
        self._conversations = ConversationService(database)
        self._memory = memory

    def recent_attachments(self, conversation_id: str, user_id: str, limit: int = 4) -> list[dict[str, str]]:
        if not hasattr(self._database, "_db"):
            return []
        try:
            rows = self._database._db().execute(
                """SELECT name, kind, content_type, extracted_text, image_base64
                   FROM conversation_attachments
                   WHERE conversation_id = ? AND user_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (conversation_id, user_id, limit),
            ).fetchall()
        except Exception:  # noqa: BLE001
            return []
        out: list[dict[str, str]] = []
        seen: set[str] = set()
        for r in rows:
            nm = str(r["name"])
            if nm in seen:
                continue
            seen.add(nm)
            kind = str(r["kind"])
            if kind == "image" and r["image_base64"]:
                out.append({
                    "name": nm,
                    "kind": "image",
                    "content_type": str(r["content_type"] or "image/png"),
                    "image_base64": str(r["image_base64"]),
                })
            elif r["extracted_text"]:
                out.append({
                    "name": nm,
                    "kind": "text",
                    "text": str(r["extracted_text"]),
                })
        return out

    def append(self, conversation_id: str, user_id: str, role: str, content: str) -> int:
        return self._conversations.append(conversation_id, user_id, role, content)

    def persist_attachments(
        self, conversation_id: str, user_id: str, project_id: str | None,
        message_id: int, attachments: list[dict[str, str]],
    ) -> list[dict[str, object]]:
        return [
            self._conversations.store_attachment(
                str(uuid4()), user_id, project_id, conversation_id, message_id,
                attachment,
            )
            for attachment in attachments
        ]

    def messages(self, conversation_id: str, user_id: str) -> list[dict[str, str]]:
        return self._conversations.messages(conversation_id, user_id)

    def remember_turn(self, conversation_id: str, user_id: str,
                      project_id: str | None, content: str) -> None:
        from app.memory.lifecycle import is_low_value_memory

        if is_low_value_memory(content):
            return
        self._memory.store(
            content=content, user_id=user_id, type="conversation",
            source="agent_experience", confidence=1.0, importance=0.4,
            scope="conversation", conversation_id=conversation_id,
            project_id=project_id,
            provenance={"conversation_id": conversation_id},
        )

    def remember_user_facts(self, conversation_id: str, user_id: str,
                            content: str) -> None:
        facts: list[str] = []
        name_match = re.search(
            r"\bmy name is\s+([\w'-]+(?:\s+[\w'-]+){0,2})"
            r"(?=\s*(?:[,.!?;]|$|\b(?:and|but)\b))",
            content,
            re.IGNORECASE,
        )
        if name_match is not None:
            facts.append(f"My name is {name_match.group(1).strip()}.")
        for fact in facts:
            self._memory.store(
                content=fact,
                user_id=user_id,
                type="long_term",
                source="user_statement",
                confidence=1.0,
                importance=0.9,
                scope="user",
                provenance={"conversation_id": conversation_id, "role": "user"},
            )
        try:
            from app.cognition.proactive import PersonalProfileService

            PersonalProfileService(self._memory).extract_from_message(user_id, content)
        except Exception:  # noqa: BLE001
            pass

    def suggest_user_facts(
        self, conversation_id: str, user_id: str, content: str,
    ) -> None:
        patterns = (
            ("preference", r"\bi prefer\s+(.+?)[.!?]?$", "Prefers {}"),
            ("goal", r"\bmy goal is\s+(.+?)[.!?]?$", "Goal: {}"),
            ("workflow", r"\bi usually\s+(.+?)[.!?]?$", "Usually {}"),
            ("writing_style", r"\bi write in\s+(.+?)[.!?]?$", "Writing style: {}"),
            ("project_interest", r"\bi(?:'m| am) working on\s+(.+?)[.!?]?$", "Working on {}"),
        )
        for category, pattern, template in patterns:
            match = re.search(pattern, content.strip(), re.IGNORECASE)
            if match is None:
                continue
            detail = match.group(1).strip().rstrip(".!?")
            if not detail:
                continue
            self._conversations.suggest_memory(
                str(uuid4()), user_id, conversation_id, category,
                template.format(detail),
            )
            break


class ContextWindowManager:
    def __init__(self, max_turns: int = 20, max_chars: int = 12000):
        if max_turns < 1 or max_chars < 1:
            raise ValueError("context window limits must be positive")
        self.max_turns = max_turns
        self.max_chars = max_chars

    def fit(self, turns: list[dict[str, str]]) -> list[ConversationTurn]:
        selected = turns[-self.max_turns:]
        result: list[ConversationTurn] = []
        remaining = self.max_chars
        for item in reversed(selected):
            content = item["content"]
            if remaining <= 0:
                break
            prefix_cost = len(item["role"]) + 2
            if remaining <= prefix_cost:
                break
            clipped = content[:remaining - prefix_cost]
            result.append(ConversationTurn(item["role"], clipped))
            remaining -= prefix_cost + len(clipped)
        return list(reversed(result))

    def render(self, turns: list[dict[str, str]]) -> str:
        from app.memory.lifecycle import compact_long_conversation

        if len(turns) > 10:
            compacted = compact_long_conversation(
                turns,
                verbatim_tail=10,
                max_summary_chars=max(1200, min(2400, self.max_chars // 2)),
                max_verbatim_chars=max(2000, self.max_chars),
            )
            return str(compacted["rendered"])
        return "\n".join(f"{turn.role}: {turn.content}" for turn in self.fit(turns))


class RuntimeSessionController:
    def __init__(self, runtime, agent_loop=None):
        self._runtime = runtime
        self._agent_loop = agent_loop

    def approve(self, runtime_id: str, user_id: str):
        return self._runtime.approve(runtime_id, user_id)

    def execute(self, runtime_id: str, user_id: str):
        return self._runtime.execute(runtime_id, user_id)

    def tick(self, runtime_id: str, user_id: str):
        if self._agent_loop is None:
            raise IntegrationRequestError("agent loop is not configured")
        return self._agent_loop.tick(runtime_id, user_id)

    def status(self, runtime_id: str, user_id: str):
        return self._runtime.get(runtime_id, user_id)


class InteractiveApprovalConsole:
    def __init__(self, runtime_controller, coding_agent=None, planning=None):
        self._runtime = runtime_controller
        self._coding = coding_agent
        self._planning = planning

    def approve_runtime(self, runtime_id: str, user_id: str):
        return self._runtime.approve(runtime_id, user_id)

    def approve_action(self, action_id: str, user_id: str):
        if self._coding is None:
            raise IntegrationRequestError("coding approval is not configured")
        return self._coding.approve_action(action_id, user_id)

    def approve_plan(self, plan_id: str, user_id: str):
        if self._planning is None:
            raise IntegrationRequestError("plan approval is not configured")
        return self._planning.approve(plan_id, user_id)

    def choices(self, runtime_id: str, user_id: str) -> list[str]:
        state = self._runtime.status(runtime_id, user_id).state
        return ["approve", "reject"] if state.value == "AWAITING_APPROVAL" else ["status"]


class AgentExperienceService:
    def __init__(self, agent: OmnisAgent, conversations: ConversationManager,
                 context: ContextWindowManager, streaming: StreamingResponseSystem):
        self._agent = agent
        self._conversations = conversations
        self._context = context
        self._streaming = streaming

    def recent_attachments_for_turn(self, conversation_id: str, user_id: str) -> list[dict[str, str]]:
        if hasattr(self._conversations, "recent_attachments"):
            return self._conversations.recent_attachments(conversation_id, user_id)
        return []

    @staticmethod
    def _memory_project_id_for_response(project_id: str | None, response: AgentResponse) -> str | None:
        """Prevent casual general-chat / briefing / identity turns from polluting a project's memory."""
        if not project_id:
            return None
        data = response.data if isinstance(response.data, dict) else {}
        route = data.get("brain_route") if isinstance(data.get("brain_route"), dict) else {}
        primary = str(route.get("primary_domain") or "").lower()
        secondary = [str(d).lower() for d in (route.get("secondary_domains") or [])]
        if (
            primary in {"omnis_identity", "session_briefing", "general_intelligence", "second_brain_memory", "google_workspace"}
            and "project_brain" not in secondary
            and "workflow_studio" not in secondary
        ):
            return None
        if str(data.get("model") or "") in {"OMNIS System Clock", "OMNIS Identity Partition", "OMNIS Briefing Engine"}:
            return None
        return project_id

    def handle(self, user_id: str, message: str, project_id: str | None = None,
               conversation_id: str | None = None, tool_input: dict | None = None,
               runtime_id: str | None = None,
               attachments: list[dict[str, str]] | None = None,
               response_instruction: str | None = None,
               include_user_turn: bool = True) -> AgentResponse:
        conversation_id = conversation_id or str(uuid4())
        conversation_history = self._context.render(
            self._conversations.messages(conversation_id, user_id),
        )
        if include_user_turn:
            message_id = self._conversations.append(
                conversation_id, user_id, "user", message,
            )
            if attachments:
                self._conversations.persist_attachments(
                    conversation_id, user_id, project_id, message_id, attachments,
                )
            self._conversations.remember_user_facts(conversation_id, user_id, message)
            self._conversations.suggest_user_facts(
                conversation_id, user_id, message,
            )
        effective_attachments = list(attachments) if attachments else []
        if (
            not effective_attachments
            and re.search(
                r"\b(pdf|docx|doc|file|attachment|attached|document|sheet|spreadsheet|manual|report|page|section|chapter)\b",
                message,
                re.IGNORECASE,
            )
            and not re.search(r"\b(project|repo|repository|codebase|code\s+base)\b", message, re.IGNORECASE)
        ):
            effective_attachments = self.recent_attachments_for_turn(conversation_id, user_id)
        options = {}
        if effective_attachments:
            options["attachments"] = effective_attachments
        if response_instruction:
            options["response_instruction"] = response_instruction
        response = self._agent.handle(
            user_id, message, project_id, tool_input, runtime_id,
            conversation_history=conversation_history,
            conversation_id=conversation_id, **options,
        )
        self._conversations.append(conversation_id, user_id, "assistant", response.message)
        scoped_project_id = self._memory_project_id_for_response(project_id, response)
        self._conversations.remember_turn(
            conversation_id, user_id, scoped_project_id, response.message,
        )
        return response

    def stream(
        self,
        user_id: str,
        message: str,
        project_id: str | None = None,
        conversation_id: str | None = None,
        tool_input: dict | None = None,
        runtime_id: str | None = None,
        attachments: list[dict[str, str]] | None = None,
        response_instruction: str | None = None,
        include_user_turn: bool = True,
    ) -> Iterator[StreamEvent]:
        conversation_id = conversation_id or str(uuid4())
        conversation_history = self._context.render(
            self._conversations.messages(conversation_id, user_id),
        )
        if include_user_turn:
            message_id = self._conversations.append(
                conversation_id, user_id, "user", message,
            )
            if attachments:
                self._conversations.persist_attachments(
                    conversation_id, user_id, project_id, message_id, attachments,
                )
            self._conversations.remember_user_facts(conversation_id, user_id, message)
            self._conversations.suggest_user_facts(
                conversation_id, user_id, message,
            )
        events: Queue[StreamEvent | None] = Queue()
        cancelled = Event()

        def publish_token(token: str) -> None:
            if cancelled.is_set():
                raise InterruptedError("stream was cancelled")
            events.put(StreamEvent("token", token, {"delta": token}))

        def publish_progress(event_type: str, msg: str, payload: dict | None = None) -> None:
            if cancelled.is_set():
                return
            events.put(StreamEvent(event_type, msg, payload or {}))

        def run() -> None:
            try:
                effective_attachments = list(attachments) if attachments else []
                if (
                    not effective_attachments
                    and re.search(
                        r"\b(pdf|docx|doc|file|attachment|attached|document|sheet|spreadsheet|manual|report|page|section|chapter)\b",
                        message,
                        re.IGNORECASE,
                    )
                    and not re.search(r"\b(project|repo|repository|codebase|code\s+base)\b", message, re.IGNORECASE)
                ):
                    effective_attachments = self.recent_attachments_for_turn(conversation_id, user_id)
                options = {}
                if effective_attachments:
                    options["attachments"] = effective_attachments
                if response_instruction:
                    options["response_instruction"] = response_instruction
                response = self._agent.handle(
                    user_id, message, project_id, tool_input, runtime_id,
                    on_token=publish_token,
                    conversation_history=conversation_history,
                    conversation_id=conversation_id,
                    on_progress=publish_progress,
                    **options,
                )
                self._conversations.append(
                    conversation_id, user_id, "assistant", response.message,
                )
                scoped_project_id = self._memory_project_id_for_response(project_id, response)
                self._conversations.remember_turn(
                    conversation_id, user_id, scoped_project_id, response.message,
                )
                events.put(StreamEvent("intent", response.intent.value, {}))
                events.put(StreamEvent("status", response.status, {}))
                events.put(StreamEvent("response", response.message, response.data))
            except Exception as exc:  # noqa: BLE001 - send failures to the stream consumer
                events.put(StreamEvent("error", str(exc), {}))
            finally:
                events.put(None)

        Thread(target=run, daemon=True).start()
        try:
            while True:
                try:
                    event = events.get(timeout=10.0)
                except Empty:
                    # Keep long-running autonomous builds alive so idle HTTP
                    # connections are not dropped before the final response.
                    yield StreamEvent("heartbeat", "", {})
                    continue
                if event is None:
                    return
                yield event
        finally:
            cancelled.set()


class OmnisCLI:
    def __init__(self, experience: AgentExperienceService, approvals: InteractiveApprovalConsole):
        self._experience = experience
        self._approvals = approvals

    def run_once(self, user_id: str, command: str, project_id: str | None = None,
                 conversation_id: str | None = None) -> list[StreamEvent]:
        return list(self._experience.stream(
            user_id, command, project_id, conversation_id,
        ))

    def run_interactive(self, user_id: str, project_id: str | None = None,
                        input_fn=input, output_fn=print) -> None:
        conversation_id = str(uuid4())
        output_fn("OMNIS ready. Type 'exit' to quit.")
        while True:
            command = input_fn("omnis> ").strip()
            if command.lower() in {"exit", "quit"}:
                return
            if not command:
                continue
            try:
                for event in self._experience.stream(
                    user_id, command, project_id, conversation_id,
                ):
                    output_fn(f"[{event.event_type}] {event.message}")
            except Exception as exc:  # noqa: BLE001 - surface command failures in the CLI
                output_fn(f"[error] {exc}")
