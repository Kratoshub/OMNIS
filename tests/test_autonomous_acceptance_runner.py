import pytest

from scripts.run_autonomous_workflow_acceptance import (
    _append_failures,
    _close_resolved_failures,
)


@pytest.mark.parametrize("dash", ["—", "\ufffd"])
def test_acceptance_failures_are_logged_deduplicated_and_closed(tmp_path, dash):
    log_path = tmp_path / "OMNIS_FAILURE_LOG.md"
    log_path.write_text("# Failure Log\n", encoding="utf-8")
    failed_scenario = {
        "name": "portfolio",
        "stages": {
            "Files generated": {
                "status": "FAIL",
                "detail": "No files were staged.",
            },
        },
    }

    assert _append_failures(log_path, [failed_scenario]) == 1
    content = log_path.read_text(encoding="utf-8")
    assert "**Status:** OPEN" in content
    assert "No files were staged." in content
    assert _append_failures(log_path, [failed_scenario]) == 0

    content = content.replace(" — portfolio:", f" {dash} portfolio:")
    log_path.write_text(content, encoding="utf-8")
    passed_scenario = {
        "name": "portfolio",
        "stages": {"Files generated": {"status": "PASS"}},
    }

    assert _close_resolved_failures(log_path, [passed_scenario]) == 1
    content = log_path.read_text(encoding="utf-8")
    assert content.count("### AWA-") == 1
    assert "**Status:** CLOSED" in content
    assert "**Closed Date:** —" not in content
    assert _close_resolved_failures(log_path, [passed_scenario]) == 0
