from app.mutations.models import ApprovalState, ChangeSet


class SQLiteChangeSetRepository:
    def __init__(self, database):
        self._database = database

    def create(self, changeset: ChangeSet) -> ChangeSet:
        self._database.insert_changeset(changeset)
        return changeset

    def get(self, changeset_id: str, user_id: str) -> ChangeSet | None:
        return self._database.get_changeset(changeset_id, user_id)

    def set_state(self, changeset_id: str, user_id: str, state: ApprovalState,
                  approved_at: str | None = None, executed_at: str | None = None) -> ChangeSet:
        return self._database.set_changeset_state(
            changeset_id, user_id, state.value, approved_at, executed_at,
        )

    def list_versions(self, project_id: str, path: str, user_id: str) -> list[ChangeSet]:
        return self._database.list_changeset_versions(project_id, path, user_id)
