from app.terminal.models import ExecutionState, TerminalExecution


class SQLiteTerminalExecutionRepository:
    def __init__(self, database):
        self._database = database

    def create(self, execution: TerminalExecution) -> TerminalExecution:
        self._database.insert_terminal_execution(execution)
        return execution

    def get(self, execution_id: str, user_id: str) -> TerminalExecution | None:
        return self._database.get_terminal_execution(execution_id, user_id)

    def set_state(self, execution_id: str, user_id: str, state: ExecutionState,
                  stdout: str | None = None, stderr: str | None = None,
                  exit_code: int | None = None, started_at: str | None = None,
                  finished_at: str | None = None) -> TerminalExecution:
        return self._database.set_terminal_execution_state(
            execution_id, user_id, state.value, stdout, stderr, exit_code, started_at, finished_at,
        )

    def append_log(self, execution_id: str, stream: str, line: str) -> None:
        self._database.append_terminal_log(execution_id, stream, line)

    def logs(self, execution_id: str, user_id: str) -> list[dict[str, str]]:
        return self._database.list_terminal_logs(execution_id, user_id)

    def history(self, project_id: str, user_id: str) -> list[TerminalExecution]:
        return self._database.list_terminal_history(project_id, user_id)
