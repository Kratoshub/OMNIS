from pathlib import Path

from app.experience.services import ConversationManager
from app.infrastructure.sqlite import SQLiteDatabase


def test_attachments_are_indexed_and_recalled_across_conversations(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("source-chat", "user-1", "Project brief")
    message_id = database.append_message(
        "source-chat", "user-1", "user", "Summarize this document",
    )
    database.store_conversation_attachment(
        "attachment-1", "user-1", None, "source-chat", message_id,
        {
            "name": "launch-plan.txt", "kind": "text",
            "text": "Aurora launch plan: announce the beta, collect feedback, "
                    "and publish the final release notes.",
        },
    )
    database.create_conversation("follow-up-chat", "user-1")

    recalled = database.search_conversation_attachments(
        "user-1", "What were the main points again?",
    )

    assert recalled[0]["id"] == "attachment-1"
    assert "collect feedback" in recalled[0]["content"]
    assert database.search_conversation_attachments(
        "user-2", "Aurora launch plan",
    ) == []
    assert database.list_conversation_messages("source-chat", "user-1")[0]["attachments"] == [
        {"id": "attachment-1", "name": "launch-plan.txt", "kind": "text"},
    ]
    database.close()


def test_conversation_fork_copies_messages_and_attachment_references(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("source-chat", "user-1", "Research")
    message_id = database.append_message(
        "source-chat", "user-1", "user", "Review the research notes",
    )
    database.store_conversation_attachment(
        "attachment-1", "user-1", None, "source-chat", message_id,
        {"name": "notes.md", "kind": "text", "text": "Research evidence"},
    )

    fork = database.fork_conversation("source-chat", "user-1", "fork-chat")

    assert fork is not None
    assert fork["title"] == "Research (fork)"
    fork_message = database.list_conversation_messages("fork-chat", "user-1")[0]
    assert fork_message["content"] == "Review the research notes"
    assert fork_message["attachments"][0]["name"] == "notes.md"
    assert database.search_conversation_attachments(
        "user-1", "Research evidence",
    )[0]["conversation_id"] == "fork-chat"
    database.close()


def test_editing_a_message_removes_later_turns_and_their_attachments(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("chat", "user-1")
    first_id = database.append_message("chat", "user-1", "user", "Original prompt")
    database.append_message("chat", "user-1", "assistant", "Old answer")
    later_id = database.append_message("chat", "user-1", "user", "Later prompt")
    database.store_conversation_attachment(
        "later-attachment", "user-1", None, "chat", later_id,
        {"name": "later.txt", "kind": "text", "text": "old context"},
    )

    assert database.update_user_message("chat", "user-1", first_id, "Edited prompt")
    messages = database.list_conversation_messages("chat", "user-1")

    assert [(item["role"], item["content"]) for item in messages] == [
        ("user", "Edited prompt"),
    ]
    assert database.search_conversation_attachments("user-1", "old context") == []
    database.close()


def test_memory_suggestions_require_review_and_are_user_scoped(tmp_path: Path):
    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("chat", "user-1")
    database.create_memory_suggestion(
        "suggestion-1", "user-1", "chat", "preference",
        "Prefers concise summaries",
    )

    assert database.list_memory_suggestions("user-1")[0]["status"] == "pending"
    assert database.list_memory_suggestions("user-2") == []
    assert database.review_memory_suggestion(
        "suggestion-1", "user-1", "accepted",
    )["status"] == "accepted"
    assert database.review_memory_suggestion(
        "suggestion-1", "user-1", "rejected",
    ) is None
    database.close()


def test_preference_detection_creates_a_reviewable_suggestion_not_a_memory(
    tmp_path: Path,
):
    class Memory:
        def __init__(self):
            self.records = []

        def store(self, **record):
            self.records.append(record)

    database = SQLiteDatabase(tmp_path / "omnis.db")
    database.initialize()
    database.create_conversation("chat", "user-1")
    memory = Memory()
    manager = ConversationManager(database, memory)

    manager.remember_user_facts("chat", "user-1", "I prefer examples in Python.")
    manager.suggest_user_facts("chat", "user-1", "I prefer examples in Python.")

    assert memory.records == []
    assert database.list_memory_suggestions("user-1")[0]["content"] == (
        "Prefers examples in Python"
    )
    database.close()
