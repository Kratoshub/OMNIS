import os
import shlex
import shutil
import subprocess
import sys
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.domain.services import AuthorizationService
from app.projects.service import ProjectService
from app.runtime.live_app_runner import terminate_process_tree
from app.terminal.models import ExecutionState, TerminalExecution
from app.terminal.ports import TerminalExecutionRepository


class TerminalValidationError(ValueError):
    pass


class TerminalExecutionNotFoundError(LookupError):
    pass


class TerminalExecutionService:
    _MAX_OUTPUT_BYTES = 1_000_000
    ALLOWED_EXECUTABLES = frozenset({
        "python", "python.exe", "python3", "python3.11", "python3.12", "python3.13", "python3.14",
        "py", "py.exe", "pip", "pip.exe", "pip3", "uv", "uv.exe",
        "npm", "npm.cmd", "npx", "npx.cmd", "git", "git.exe", "pytest", "pytest.exe",
        "ruff", "ruff.exe", "mypy", "mypy.exe",
    })
    _SHELL_TOKENS = frozenset({"&", "&&", "|", "||", ";", ">", ">>", "<", "$(", "`"})

    def __init__(self, repository: TerminalExecutionRepository, projects: ProjectService,
                 authorization: AuthorizationService, database):
        self._repository = repository
        self._projects = projects
        self._authorization = authorization
        self._database = database
        self._processes: dict[str, subprocess.Popen[str]] = {}
        self._process_lock = threading.Lock()

    def preview(self, project_id: str, user_id: str, command: list[str],
                working_directory: str | None = None, timeout_seconds: int = 60) -> TerminalExecution:
        project = self._projects.get(project_id, user_id)
        normalized = self._validate_command(command)
        cwd = self._validate_working_directory(project.root_path, working_directory)
        timeout = self._validate_timeout(timeout_seconds)
        self._authorize(user_id)
        preview = f"$ {shlex.join(normalized)}\nWorking directory: {cwd}\nTimeout: {timeout}s"
        execution = TerminalExecution(
            id=str(uuid4()), project_id=project_id, user_id=user_id, command=normalized,
            working_directory=str(cwd), risk_score=self._risk_score(normalized),
            risk_classification="approved_development_command", timeout_seconds=timeout,
            approval_required=True, state=ExecutionState.PENDING, preview=preview,
            created_at=datetime.now(UTC),
        )
        self._repository.create(execution)
        self._audit(user_id, execution, True, None)
        return execution

    def approve(self, execution_id: str, user_id: str) -> TerminalExecution:
        execution = self._get(execution_id, user_id)
        if execution.state != ExecutionState.PENDING:
            raise TerminalValidationError("only pending executions can be approved")
        self._authorize(user_id)
        result = self._repository.set_state(execution_id, user_id, ExecutionState.APPROVED)
        self._audit(user_id, result, True, None)
        return result

    def reject(self, execution_id: str, user_id: str) -> TerminalExecution:
        execution = self._get(execution_id, user_id)
        if execution.state != ExecutionState.PENDING:
            raise TerminalValidationError("only pending executions can be rejected")
        result = self._repository.set_state(execution_id, user_id, ExecutionState.CANCELLED)
        self._audit(user_id, result, True, None)
        return result

    def execute(self, execution_id: str, user_id: str) -> TerminalExecution:
        execution = self._get(execution_id, user_id)
        if execution.state != ExecutionState.APPROVED:
            raise TerminalValidationError("execution must be approved before running")
        project = self._projects.get(execution.project_id, user_id)
        cwd = self._validate_working_directory(project.root_path, execution.working_directory)
        started = datetime.now(UTC)
        self._repository.set_state(
            execution.id, user_id, ExecutionState.RUNNING, started_at=started.isoformat(),
        )
        stdout_lines: list[str] = []
        stderr_lines: list[str] = []
        process: subprocess.Popen[str] | None = None
        try:
            resolved_cmd = self._resolve_trusted_argv(execution.command)
            popen_kwargs: dict[str, object] = {
                "cwd": cwd,
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "shell": False,
                "env": self._filtered_environment(),
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = (
                    getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                )
            else:
                popen_kwargs["start_new_session"] = True
            process = subprocess.Popen(resolved_cmd, **popen_kwargs)
            with self._process_lock:
                self._processes[execution.id] = process
            threads = [
                threading.Thread(target=self._collect, args=(execution.id, "stdout", process.stdout, stdout_lines), daemon=True),
                threading.Thread(target=self._collect, args=(execution.id, "stderr", process.stderr, stderr_lines), daemon=True),
            ]
            for thread in threads:
                thread.start()
            try:
                exit_code = process.wait(timeout=execution.timeout_seconds)
            except subprocess.TimeoutExpired:
                terminate_process_tree(process, timeout=5.0)
                exit_code = -1
                stderr_lines.append("process tree terminated after timeout\n")
                self._repository.append_log(execution.id, "stderr", "process tree terminated after timeout")
            for thread in threads:
                thread.join(timeout=2)
            current = self._repository.get(execution.id, user_id)
            cancelled = current is not None and current.state == ExecutionState.CANCELLED
            state = (
                ExecutionState.CANCELLED if cancelled
                else ExecutionState.COMPLETED if exit_code == 0
                else ExecutionState.FAILED
            )
            result = self._repository.set_state(
                execution.id, user_id, state, "".join(stdout_lines), "".join(stderr_lines),
                exit_code, finished_at=datetime.now(UTC).isoformat(),
            )
            self._audit(user_id, result, state == ExecutionState.COMPLETED,
                        None if state == ExecutionState.COMPLETED else "command failed")
            return result
        except OSError as exc:
            result = self._repository.set_state(
                execution.id, user_id, ExecutionState.FAILED, stderr=str(exc),
                exit_code=-1, finished_at=datetime.now(UTC).isoformat(),
            )
            self._audit(user_id, result, False, str(exc))
            return result
        finally:
            with self._process_lock:
                self._processes.pop(execution.id, None)

    def cancel(self, execution_id: str, user_id: str) -> TerminalExecution:
        execution = self._get(execution_id, user_id)
        if execution.state not in {ExecutionState.APPROVED, ExecutionState.RUNNING}:
            raise TerminalValidationError("only approved or running executions can be cancelled")
        with self._process_lock:
            process = self._processes.get(execution_id)
        if process and process.poll() is None:
            terminate_process_tree(process, timeout=5.0)
        result = self._repository.set_state(
            execution_id, user_id, ExecutionState.CANCELLED,
            finished_at=datetime.now(UTC).isoformat(),
        )
        self._audit(user_id, result, True, None)
        return result

    def get(self, execution_id: str, user_id: str) -> TerminalExecution:
        return self._get(execution_id, user_id)

    def logs(self, execution_id: str, user_id: str) -> list[dict[str, str]]:
        self._get(execution_id, user_id)
        return self._repository.logs(execution_id, user_id)

    def history(self, project_id: str, user_id: str) -> list[TerminalExecution]:
        self._projects.get(project_id, user_id)
        return self._repository.history(project_id, user_id)

    def _get(self, execution_id: str, user_id: str) -> TerminalExecution:
        execution = self._repository.get(execution_id, user_id)
        if execution is None:
            raise TerminalExecutionNotFoundError(execution_id)
        return execution

    def _authorize(self, user_id: str) -> None:
        decision = self._authorization.authorize("project.write", user_id)
        if not decision.allowed:
            raise PermissionError(decision.reason)

    @classmethod
    def _trusted_bin_dirs(cls) -> set[Path]:
        trusted: set[Path] = {Path(sys.executable).resolve().parent}
        for entry in os.environ.get("PATH", "").split(os.pathsep):
            entry = entry.strip()
            if not entry:
                continue
            try:
                p = Path(entry).resolve()
                if p.is_dir():
                    trusted.add(p)
            except OSError:
                continue
        return trusted

    @classmethod
    def _resolve_trusted_argv(cls, command: list[str]) -> list[str]:
        raw_exe = command[0]
        if any(sep in raw_exe for sep in ("/", "\\")):
            resolved = Path(raw_exe).resolve()
            if not resolved.is_file() or resolved.parent not in cls._trusted_bin_dirs():
                raise TerminalValidationError(
                    f"executable path is outside trusted directories: {raw_exe}"
                )
            return [str(resolved), *command[1:]]
        found = shutil.which(raw_exe, path=os.environ.get("PATH", ""))
        if not found:
            return command
        return [str(Path(found).resolve()), *command[1:]]

    @classmethod
    def _validate_command(cls, command: list[str]) -> list[str]:
        if not command or not all(isinstance(part, str) and part for part in command):
            raise TerminalValidationError("command must be a non-empty argv list")
        if any(token in part for part in command for token in cls._SHELL_TOKENS):
            raise TerminalValidationError("shell operators are not allowed")
        raw_exe = command[0]
        executable = Path(raw_exe).name.lower()
        if executable not in cls.ALLOWED_EXECUTABLES:
            raise TerminalValidationError(f"executable is not allowlisted: {executable}")
        # Finding 01: Reject arbitrary paths outside trusted executable directories
        if any(sep in raw_exe for sep in ("/", "\\")):
            try:
                resolved = Path(raw_exe).resolve()
            except OSError as exc:
                raise TerminalValidationError(f"invalid executable path: {raw_exe}") from exc
            if resolved.parent not in cls._trusted_bin_dirs():
                raise TerminalValidationError(
                    f"executable path is outside trusted directories: {raw_exe}"
                )
        if executable.startswith(("python", "py")) and not executable.startswith("pytest") and "-c" in command:
            raise TerminalValidationError("inline Python execution is not allowed")
        return command

    @staticmethod
    def _validate_working_directory(root_path: str, requested: str | None) -> Path:
        root = Path(root_path).resolve()
        cwd = (root / requested if requested and not Path(requested).is_absolute() else Path(requested or root)).resolve()
        if not cwd.is_dir() or (cwd != root and root not in cwd.parents):
            raise PermissionError("working directory must be an existing directory inside the project root")
        return cwd

    @staticmethod
    def _validate_timeout(timeout_seconds: int) -> int:
        if timeout_seconds < 1 or timeout_seconds > 600:
            raise TerminalValidationError("timeout must be between 1 and 600 seconds")
        return timeout_seconds

    @staticmethod
    def _risk_score(command: list[str]) -> int:
        return 2 if command[0].lower().endswith(("pytest", "ruff", "mypy")) else 4

    @staticmethod
    def _filtered_environment() -> dict[str, str]:
        allowed = {"HOME", "PATH", "SystemRoot", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "VIRTUAL_ENV"}
        return {key: value for key, value in os.environ.items() if key.upper() in allowed}

    def _collect(self, execution_id: str, stream: str, pipe: Iterable[str] | None,
                 output: list[str]) -> None:
        if pipe is None:
            return
        for line in pipe:
            if sum(len(item.encode("utf-8", errors="ignore")) for item in output) >= self._MAX_OUTPUT_BYTES:
                self._repository.append_log(execution_id, stream, "output truncated by safety limit")
                return
            output.append(line)
            self._repository.append_log(execution_id, stream, line.rstrip("\r\n"))

    def _audit(self, user_id: str, execution: TerminalExecution, success: bool,
               error: str | None) -> None:
        self._database.audit_tool_execution(
            user_id, f"terminal.{execution.command[0]}", execution.state.value,
            success, error, execution.preview[:2000],
        )
