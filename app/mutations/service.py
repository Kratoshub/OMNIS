import difflib
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.domain.services import AuthorizationService
from app.mutations.models import ApprovalState, ChangeSet, utc_now
from app.mutations.ports import ChangeSetRepository
from app.projects.service import ProjectService


class ChangeSetNotFoundError(LookupError):
    pass


class MutationValidationError(ValueError):
    pass


class FileMutationService:
    def __init__(self, repository: ChangeSetRepository, projects: ProjectService,
                 authorization: AuthorizationService, database):
        self._repository = repository
        self._projects = projects
        self._authorization = authorization
        self._database = database

    def create_file(self, project_id: str, user_id: str, path: str, content: str) -> ChangeSet:
        target = self._target(project_id, user_id, path)
        if target.exists():
            raise MutationValidationError("file already exists")
        return self._preview(project_id, user_id, "create_file", target, None, content)

    def preview_generated_file(
        self, project_id: str, user_id: str, path: str, content: str,
    ) -> ChangeSet:
        target = self._target(project_id, user_id, path)
        if target.is_dir():
            raise MutationValidationError("generated file path is an existing directory")
        if target.exists():
            old = self._existing_file(project_id, user_id, path)[1]
            return self._preview(project_id, user_id, "edit_file", target, old, content)
        return self._preview(project_id, user_id, "create_file", target, None, content)

    def create_folder(self, project_id: str, user_id: str, path: str) -> ChangeSet:
        target = self._target(project_id, user_id, path)
        if target.exists():
            raise MutationValidationError("folder already exists")
        return self._preview(project_id, user_id, "create_folder", target, None, None)

    def edit_file(self, project_id: str, user_id: str, path: str, content: str) -> ChangeSet:
        target, old = self._existing_file(project_id, user_id, path)
        return self._preview(project_id, user_id, "edit_file", target, old, content)

    def append_file(self, project_id: str, user_id: str, path: str, content: str) -> ChangeSet:
        target, old = self._existing_file(project_id, user_id, path)
        return self._preview(project_id, user_id, "append_file", target, old, old + content)

    def replace_text(self, project_id: str, user_id: str, path: str,
                     old_text: str, new_text: str, replace_all: bool = False) -> ChangeSet:
        target, old = self._existing_file(project_id, user_id, path)
        count = old.count(old_text)
        if count == 0:
            raise MutationValidationError("old_text was not found")
        if count > 1 and not replace_all:
            raise MutationValidationError("old_text occurs more than once; set replace_all")
        return self._preview(
            project_id, user_id, "replace_text", target, old,
            old.replace(old_text, new_text, -1 if replace_all else 1),
        )

    def update_structured_file(self, project_id: str, user_id: str, path: str,
                              updates: dict[str, Any]) -> ChangeSet:
        target, old = self._existing_file(project_id, user_id, path)
        try:
            document = json.loads(old)
        except json.JSONDecodeError as exc:
            raise MutationValidationError("structured file must contain valid JSON") from exc
        if not isinstance(document, dict):
            raise MutationValidationError("structured file root must be an object")
        self._deep_merge(document, updates)
        new = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        return self._preview(project_id, user_id, "update_structured_file", target, old, new)

    def approve(self, changeset_id: str, user_id: str) -> ChangeSet:
        changeset = self._get(changeset_id, user_id)
        if changeset.approval_state != ApprovalState.PENDING:
            raise MutationValidationError("only pending changesets can be approved")
        self._authorize(user_id)
        result = self._repository.set_state(
            changeset_id, user_id, ApprovalState.APPROVED, approved_at=utc_now().isoformat(),
        )
        self._audit(user_id, result, True, None)
        return result

    def reject(self, changeset_id: str, user_id: str) -> ChangeSet:
        changeset = self._get(changeset_id, user_id)
        if changeset.approval_state != ApprovalState.PENDING:
            raise MutationValidationError("only pending changesets can be rejected")
        result = self._repository.set_state(changeset_id, user_id, ApprovalState.REJECTED)
        self._audit(user_id, result, True, None)
        return result

    def execute(self, changeset_id: str, user_id: str) -> ChangeSet:
        changeset = self._get(changeset_id, user_id)
        if changeset.approval_state != ApprovalState.APPROVED:
            raise MutationValidationError("changeset must be approved before execution")
        target = self._target(changeset.project_id, user_id, changeset.path)
        current_hash = self._hash(target) if target.exists() else None
        if current_hash != changeset.baseline_hash:
            self._audit(user_id, changeset, False, "file changed since preview")
            raise MutationValidationError("file changed since preview; generate a new changeset")
        try:
            if changeset.operation == "create_folder":
                target.mkdir(parents=True, exist_ok=False)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                self._atomic_write(target, changeset.new_content or "")
        except OSError as exc:
            self._audit(user_id, changeset, False, str(exc))
            raise MutationValidationError(f"mutation failed: {exc}") from exc
        result = self._repository.set_state(
            changeset_id, user_id, ApprovalState.EXECUTED, executed_at=utc_now().isoformat(),
        )
        self._audit(user_id, changeset, True, None)
        return result

    def rollback(self, changeset_id: str, user_id: str) -> ChangeSet:
        changeset = self._get(changeset_id, user_id)
        if changeset.approval_state != ApprovalState.EXECUTED:
            raise MutationValidationError("only executed changesets can be rolled back")
        target = self._target(changeset.project_id, user_id, changeset.path)
        try:
            if changeset.operation == "create_folder":
                if any(target.iterdir()):
                    raise MutationValidationError("created folder is no longer empty")
                target.rmdir()
            else:
                if changeset.old_content is None:
                    if target.exists():
                        target.unlink()
                else:
                    self._atomic_write(target, changeset.old_content)
        except Exception as exc:
            self._audit(user_id, changeset, False, str(exc))
            raise
        result = self._repository.set_state(changeset_id, user_id, ApprovalState.ROLLED_BACK)
        self._audit(user_id, changeset, True, None)
        return result

    def versions(self, project_id: str, user_id: str, path: str) -> list[ChangeSet]:
        target = self._target(project_id, user_id, path)
        return self._repository.list_versions(project_id, str(target), user_id)

    def _preview(self, project_id: str, user_id: str, operation: str, target: Path,
                 old: str | None, new: str | None) -> ChangeSet:
        self._authorize(user_id)
        diff = "".join(difflib.unified_diff(
            (old or "").splitlines(keepends=True), (new or "").splitlines(keepends=True),
            fromfile=f"old:{target}", tofile=f"new:{target}",
        ))
        changeset = ChangeSet(
            id=str(uuid4()), project_id=project_id, user_id=user_id, operation=operation,
            path=str(target), risk_classification="write_project_file",
            old_content=old, new_content=new, diff=diff,
            baseline_hash=self._hash(target) if target.exists() else None,
            approval_state=ApprovalState.PENDING, created_at=utc_now(),
        )
        self._repository.create(changeset)
        self._audit(user_id, changeset, True, None)
        return changeset

    def _target(self, project_id: str, user_id: str, path: str) -> Path:
        project = self._projects.get(project_id, user_id)
        candidate = Path(path)
        target = (Path(project.root_path) / candidate if not candidate.is_absolute() else candidate).resolve()
        root = Path(project.root_path).resolve()
        if target != root and root not in target.parents:
            raise PermissionError("mutation path is outside the registered project root")
        return target

    def _existing_file(self, project_id: str, user_id: str, path: str) -> tuple[Path, str]:
        target = self._target(project_id, user_id, path)
        if not target.is_file():
            raise MutationValidationError("file does not exist")
        try:
            return target, target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise MutationValidationError("file is not valid UTF-8 text") from exc

    def _get(self, changeset_id: str, user_id: str) -> ChangeSet:
        changeset = self._repository.get(changeset_id, user_id)
        if changeset is None:
            raise ChangeSetNotFoundError(changeset_id)
        return changeset

    def _authorize(self, user_id: str) -> None:
        decision = self._authorization.authorize("project.write", user_id)
        if not decision.allowed:
            raise PermissionError(decision.reason)

    @staticmethod
    def _hash(path: Path) -> str | None:
        if not path.exists() or not path.is_file():
            return None
        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        fd, temporary = tempfile.mkstemp(prefix=".omnis-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @staticmethod
    def _deep_merge(target: dict[str, Any], updates: dict[str, Any]) -> None:
        for key, value in updates.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                FileMutationService._deep_merge(target[key], value)
            else:
                target[key] = value

    def _audit(self, user_id: str, changeset: ChangeSet, success: bool, error: str | None) -> None:
        self._database.audit_tool_execution(
            user_id, f"mutation.{changeset.operation}", changeset.approval_state.value,
            success, error, changeset.path,
        )
