from app.intelligence.repository_questions import RepositoryQuestionEngine


def test_repository_question_engine_finds_symbol_impact():
    result = RepositoryQuestionEngine().answer_context(
        "What uses AuthService?",
        [{"path": "app/auth.py"}, {"path": "app/routes.py"}],
        [{"name": "AuthService", "kind": "class", "file_path": "app/auth.py", "line": 4}],
        [{"source_path": "app/routes.py", "target_path": "app/auth.py", "import_name": "AuthService"}],
    )
    assert result["category"] == "usages"
    assert result["matched_symbols"][0]["name"] == "AuthService"
    assert result["related_edges"][0]["source_path"] == "app/routes.py"


def test_repository_question_engine_reports_incoming_callers_without_internal_edges():
    result = RepositoryQuestionEngine().answer_context(
        "What calls AuthService?",
        [
            {"path": "app/auth.py"},
            {"path": "app/routes.py"},
            {"path": "app/common.py"},
        ],
        [{"name": "AuthService", "kind": "class", "file_path": "app/auth.py", "line": 4}],
        [
            {
                "source_path": "app/routes.py", "target_path": "app/auth.py",
                "source_symbol": "login", "target_symbol": "AuthService", "kind": "call",
            },
            {
                "source_path": "app/auth.py", "target_path": "app/common.py",
                "source_symbol": "AuthService", "target_symbol": "normalize", "kind": "call",
            },
            {
                "source_path": "app/routes.py", "target_path": "app/auth.py",
                "source_symbol": "login", "target_symbol": "OtherClass", "kind": "reference",
            },
        ],
    )

    assert result["category"] == "usages"
    assert result["related_edges"] == [
        {
            "source_path": "app/routes.py", "target_path": "app/auth.py",
            "source_symbol": "login", "target_symbol": "AuthService", "kind": "call",
        },
    ]
    assert {item["path"] for item in result["related_files"]} == {
        "app/auth.py", "app/routes.py",
    }
