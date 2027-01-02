#!/usr/bin/env python3
"""Recoverable Unit of Work for local JSON state."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from infra.storage.operation_log import OperationLog
from infra.storage.state_store import StateStore, StateStoreError


class UnitOfWorkError(RuntimeError):
    """Raised when a multi-file state operation cannot converge."""

    def __init__(
        self,
        operation_id: str,
        detail: str,
        *,
        code: str = "UOW-001",
    ) -> None:
        self.operation_id = operation_id
        self.detail = detail
        self.code = code
        super().__init__(f"{operation_id}: {detail}")


@dataclass(frozen=True)
class StateMutation:
    path: Path
    action: str
    expected_revision: int
    before: dict
    after: dict | None
    before_exists: bool
    before_operation_id: str | None = None


FaultInjector = Callable[[int, StateMutation], None]


class UnitOfWork:
    """Stage state mutations and recover interrupted commits."""

    def __init__(
        self,
        repo_root: Path,
        *,
        operation_id: str,
        kind: str,
        state_store: StateStore | None = None,
        operation_log: OperationLog | None = None,
        fault_injector: FaultInjector | None = None,
    ) -> None:
        self.repo_root = Path(repo_root)
        self.operation_id = operation_id
        self.kind = kind
        self.state_store = state_store or StateStore()
        self.operation_log = operation_log or OperationLog(
            self.repo_root,
            state_store=self.state_store,
        )
        self.fault_injector = fault_injector
        self.mutations: list[StateMutation] = []

    def replace(
        self,
        path: str | Path,
        data: dict,
        *,
        expected_revision: int | None = None,
    ) -> None:
        target = Path(path)
        snapshot = self.state_store.load(target, missing_ok=True)
        self.mutations.append(
            StateMutation(
                path=target,
                action="replace",
                expected_revision=(
                    snapshot.revision
                    if expected_revision is None
                    else expected_revision
                ),
                before=snapshot.data,
                after=dict(data),
                before_exists=snapshot.exists,
                before_operation_id=snapshot.operation_id,
            )
        )

    def delete(
        self,
        path: str | Path,
        *,
        expected_revision: int | None = None,
    ) -> None:
        target = Path(path)
        snapshot = self.state_store.load(target, missing_ok=True)
        self.mutations.append(
            StateMutation(
                path=target,
                action="delete",
                expected_revision=(
                    snapshot.revision
                    if expected_revision is None
                    else expected_revision
                ),
                before=snapshot.data,
                after=None,
                before_exists=snapshot.exists,
                before_operation_id=snapshot.operation_id,
            )
        )

    def commit(self) -> dict:
        with self.state_store.lock(self._transaction_path(self.operation_log, self.operation_id)):
            return self._commit_locked()

    def _commit_locked(self) -> dict:
        path = self.operation_log.path(self.operation_id)
        candidate = self._record()
        if path.is_file():
            record = self.operation_log.load(self.operation_id)
        else:
            record = self.operation_log.create(
                self.operation_id,
                candidate,
            )
        if not self._request_matches(record, candidate):
            raise UnitOfWorkError(
                self.operation_id,
                "operation id was already used with a different request",
                code="UOW-OPERATION-REUSE-001",
            )
        return self._apply(record)

    @classmethod
    def recover_all(
        cls,
        repo_root: Path,
        *,
        state_store: StateStore | None = None,
    ) -> tuple[str, ...]:
        root = Path(repo_root)
        store = state_store or StateStore()
        operation_log = OperationLog(root, state_store=store)
        recovered: list[str] = []
        for record in operation_log.pending():
            operation_id = str(record["operation_id"])
            with store.lock(cls._transaction_path(operation_log, operation_id)):
                current = operation_log.load(operation_id)
                if current.get("phase") == "conflicted" or (
                    current.get("phase") == "committed" and not current.get("cleanup_pending")
                ):
                    continue
                unit = cls(
                    root,
                    operation_id=operation_id,
                    kind=str(current.get("kind") or "recovery"),
                    state_store=store,
                    operation_log=operation_log,
                )
                unit._apply(current)
                recovered.append(operation_id)
        return tuple(recovered)

    @staticmethod
    def _transaction_path(operation_log: OperationLog, operation_id: str) -> Path:
        path = operation_log.path(operation_id)
        return path.with_name(f"{path.name}.transaction")

    def _record(self) -> dict:
        participants = [
            {
                "path": str(mutation.path),
                "action": mutation.action,
                "expected_revision": mutation.expected_revision,
                "before": mutation.before,
                "before_exists": mutation.before_exists,
                "before_operation_id": mutation.before_operation_id,
                "after": mutation.after,
            }
            for mutation in self.mutations
        ]
        return {
            "schema_version": 1,
            "operation_id": self.operation_id,
            "kind": self.kind,
            "request_fingerprint": self._participants_fingerprint(participants),
            "phase": "prepared",
            "applied": [],
            "participants": participants,
        }

    def _request_matches(self, record: dict, candidate: dict) -> bool:
        recorded_fingerprint = record.get("request_fingerprint")
        candidate_fingerprint = candidate.get("request_fingerprint")
        if isinstance(recorded_fingerprint, str) and recorded_fingerprint:
            return recorded_fingerprint == candidate_fingerprint
        recorded = record.get("participants")
        if not isinstance(recorded, list):
            return False
        return self._participants_fingerprint(recorded) == candidate_fingerprint

    @staticmethod
    def _participants_fingerprint(participants: list[dict]) -> str:
        normalized = [
            {
                "path": str(participant.get("path") or ""),
                "action": str(participant.get("action") or ""),
                "expected_revision": int(
                    participant.get("expected_revision") or 0
                ),
                "after": participant.get("after"),
            }
            for participant in participants
        ]
        encoded = json.dumps(
            normalized,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _apply(self, record: dict) -> dict:
        phase = record.get("phase")
        if phase == "committed":
            return self._finish_cleanup(record)
        if phase == "conflicted":
            error = record.get("error")
            detail = "operation is already conflicted"
            if isinstance(error, dict) and error.get("detail"):
                detail = f"{detail}: {error['detail']}"
            raise UnitOfWorkError(
                self.operation_id,
                detail,
                code="UOW-CONFLICT-001",
            )

        record["phase"] = "applying"
        self.operation_log.save(self.operation_id, record)
        applied = {
            int(index)
            for index in record.get("applied", [])
        }
        participants = list(record.get("participants") or [])
        if phase == "applying":
            for index, participant in enumerate(participants):
                if index in applied:
                    continue
                mutation = self._mutation(participant)
                if mutation.action == "delete":
                    if mutation.before_exists and self._delete_backup(index, mutation).is_file():
                        applied.add(index)
                    continue
                current = self.state_store.load(mutation.path, missing_ok=True)
                if (
                    current.exists
                    and current.operation_id == self.operation_id
                    and current.data == (mutation.after or {})
                ):
                    applied.add(index)
        for index, participant in enumerate(participants):
            mutation = self._mutation(participant)
            try:
                if index in applied:
                    current = self.state_store.load(mutation.path, missing_ok=True)
                    if mutation.action == "delete" and mutation.before_exists:
                        self._validate_delete_backup(self._delete_backup(index, mutation), mutation)
                    holds = (
                        not current.exists and (
                            not mutation.before_exists
                            or self._delete_backup(index, mutation).is_file()
                        )
                        if mutation.action == "delete"
                        else current.exists
                        and current.operation_id == self.operation_id
                        and current.data == (mutation.after or {})
                    )
                    if not holds:
                        raise StateStoreError(
                            "STATE-CONFLICT-001", mutation.path,
                            "previously applied state changed before recovery",
                        )
                    continue
                self._apply_mutation(mutation, index)
            except StateStoreError as error:
                rollback_error = self._rollback_applied(
                    applied,
                    participants,
                )
                record["phase"] = "conflicted"
                record["error"] = {
                    "code": error.code,
                    "path": str(error.path),
                    "detail": error.detail,
                }
                record["rolled_back"] = not bool(rollback_error)
                if rollback_error:
                    record["rollback_error"] = rollback_error
                self.operation_log.save(self.operation_id, record)
                raise UnitOfWorkError(
                    self.operation_id,
                    error.detail,
                    code="UOW-CONFLICT-001",
                ) from error

            if self.fault_injector is not None:
                self.fault_injector(index, mutation)

            applied.add(index)
            record["applied"] = sorted(applied)
            self.operation_log.save(self.operation_id, record)

        record["phase"] = "committed"
        record["cleanup_pending"] = any(
            item.get("action") == "delete" and item.get("before_exists")
            for item in participants
        )
        record.pop("error", None)
        self.operation_log.save(self.operation_id, record)
        return self._finish_cleanup(record)

    def _delete_backup(self, index: int, mutation: StateMutation) -> Path:
        identity = hashlib.sha256(f"{self.operation_id}:{index}".encode("utf-8")).hexdigest()
        return mutation.path.with_name(f".cwf-delete-{identity}.bak")

    def _finish_cleanup(self, record: dict) -> dict:
        if not record.get("cleanup_pending"):
            return record
        for index, participant in enumerate(record.get("participants") or []):
            mutation = self._mutation(participant)
            if mutation.action == "delete" and mutation.before_exists:
                backup = self._delete_backup(index, mutation)
                with self.state_store.lock(mutation.path):
                    if backup.exists():
                        self._validate_delete_backup(backup, mutation)
                        try:
                            backup.unlink()
                        except OSError as error:
                            raise StateStoreError(
                                "STATE-SAVE-001", backup, "deleted state backup could not be removed"
                            ) from error
        record["cleanup_pending"] = False
        self.operation_log.save(self.operation_id, record)
        return record

    def _validate_delete_backup(self, backup: Path, mutation: StateMutation) -> None:
        snapshot = self.state_store.load(backup)
        if (
            snapshot.revision != mutation.expected_revision
            or snapshot.data != mutation.before
            or snapshot.operation_id != mutation.before_operation_id
        ):
            raise StateStoreError("STATE-CONFLICT-001", backup, "deleted state backup changed")

    def _stage_delete(self, index: int, mutation: StateMutation) -> None:
        backup = self._delete_backup(index, mutation)
        with self.state_store.lock(mutation.path):
            current = self.state_store.load(mutation.path, missing_ok=True)
            if (
                backup.exists()
                or not current.exists
                or current.revision != mutation.expected_revision
                or current.data != mutation.before
                or current.operation_id != mutation.before_operation_id
            ):
                raise StateStoreError(
                    "STATE-CONFLICT-001", mutation.path, "state changed before deletion"
                )
            try:
                self.state_store._replace_with_retry(mutation.path, backup)
            except OSError as error:
                raise StateStoreError(
                    "STATE-SAVE-001", mutation.path, "state could not be staged for deletion"
                ) from error

    def _rollback_applied(
        self,
        applied: set[int],
        participants: list[dict],
    ) -> list[dict] | None:
        """Best-effort compensation without overwriting newer writers."""
        errors: list[dict] = []
        for index in sorted(applied, reverse=True):
            if index < 0 or index >= len(participants):
                continue
            mutation = self._mutation(participants[index])
            try:
                current = self.state_store.load(mutation.path, missing_ok=True)
                if mutation.action == "replace":
                    if (
                        not current.exists
                        or current.operation_id != self.operation_id
                        or current.data != (mutation.after or {})
                    ):
                        continue
                    if mutation.before_exists:
                        self.state_store.replace(
                            mutation.path,
                            mutation.before,
                            expected_revision=current.revision,
                            operation_id=f"{self.operation_id}:rollback:{index}",
                            expected_data=current.data,
                            expected_operation_id=self.operation_id,
                        )
                    else:
                        self.state_store.delete(
                            mutation.path,
                            expected_revision=current.revision,
                            expected_data=current.data,
                            expected_operation_id=self.operation_id,
                        )
                elif mutation.action == "delete":
                    if mutation.before_exists:
                        backup = self._delete_backup(index, mutation)
                        with self.state_store.lock(mutation.path):
                            if self.state_store.load(mutation.path, missing_ok=True).exists:
                                raise StateStoreError(
                                    "STATE-CONFLICT-001", mutation.path,
                                    "state was recreated before deletion could be restored",
                                )
                            self._validate_delete_backup(backup, mutation)
                            try:
                                self.state_store._replace_with_retry(backup, mutation.path)
                            except OSError as error:
                                raise StateStoreError(
                                    "STATE-SAVE-001", mutation.path, "deleted state could not be restored"
                                ) from error
            except StateStoreError as error:
                errors.append(
                    {
                        "index": index,
                        "code": error.code,
                        "path": str(error.path),
                        "detail": error.detail,
                    }
                )
        return errors or None

    def _apply_mutation(self, mutation: StateMutation, index: int) -> None:
        if mutation.action == "delete":
            if mutation.before_exists:
                self._stage_delete(index, mutation)
            return
        self.state_store.replace(
            mutation.path,
            mutation.after or {},
            expected_revision=mutation.expected_revision,
            operation_id=self.operation_id,
            expected_data=mutation.before,
            expected_operation_id=mutation.before_operation_id,
        )

    @staticmethod
    def _mutation(participant: dict) -> StateMutation:
        return StateMutation(
            path=Path(str(participant["path"])),
            action=str(participant["action"]),
            expected_revision=int(participant["expected_revision"]),
            before=dict(participant.get("before") or {}),
            after=(
                dict(participant["after"])
                if isinstance(participant.get("after"), dict)
                else None
            ),
            before_exists=(
                # Records without this field carry only the payload,
                # where an empty object is indistinguishable from
                # "nothing was there".
                bool(participant["before_exists"])
                if "before_exists" in participant
                else bool(participant.get("before"))
            ),
            before_operation_id=participant.get("before_operation_id"),
        )
