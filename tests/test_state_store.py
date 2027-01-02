from __future__ import annotations

import importlib
import os
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from threading import Event
from unittest import mock


SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "template"
    / ".cowork-flow"
    / "scripts"
)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


class StateStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        state_module = importlib.import_module(
            "infra.storage.state_store"
        )
        cls.state_module = state_module
        operation_module = importlib.import_module(
            "infra.storage.operation_log"
        )
        unit_module = importlib.import_module(
            "infra.storage.unit_of_work"
        )
        cls.StateStore = state_module.StateStore
        cls.StateStoreError = state_module.StateStoreError
        cls.OperationLog = operation_module.OperationLog
        cls.unit_module = unit_module
        cls.UnitOfWork = unit_module.UnitOfWork

    def test_replace_rejects_stale_revision_and_preserves_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()

            first = store.replace(
                path,
                {"value": "初始"},
                expected_revision=0,
                operation_id="op-1",
            )
            second = store.replace(
                path,
                {"value": "更新"},
                expected_revision=first.revision,
                operation_id="op-2",
            )

            with self.assertRaises(self.StateStoreError) as captured:
                store.replace(
                    path,
                    {"value": "陈旧"},
                    expected_revision=first.revision,
                    operation_id="op-stale",
                )

            persisted = store.load(path)
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("STATE-CONFLICT-001", captured.exception.code)
            self.assertEqual(2, second.revision)
            self.assertEqual("更新", persisted.data["value"])
            self.assertEqual(2, raw["_state"]["revision"])

    def test_first_runtime_write_creates_gitignore(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = (
                Path(temp_dir)
                / ".cowork-flow"
                / ".runtime"
                / "sessions"
                / "main.json"
            )
            self.StateStore().replace(
                path,
                {"value": "x"},
                expected_revision=0,
                operation_id="op-runtime-ignore",
            )

            ignore = path.parents[1] / ".gitignore"
            self.assertEqual(
                "*\n!.gitignore\n",
                ignore.read_text(encoding="utf-8"),
            )

    def test_existing_runtime_gitignore_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ignore = (
                Path(temp_dir) / ".cowork-flow" / ".runtime" / ".gitignore"
            )
            ignore.parent.mkdir(parents=True)
            ignore.write_text("custom\n", encoding="utf-8")
            path = ignore.parent / "sessions" / "main.json"

            self.StateStore().replace(
                path,
                {"value": "x"},
                expected_revision=0,
                operation_id="op-runtime-preserve",
            )

            self.assertEqual(
                "custom\n",
                ignore.read_text(encoding="utf-8"),
            )

    def test_non_runtime_write_creates_no_gitignore(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = (
                root
                / ".cowork-flow"
                / "tasks"
                / "05-19-demo"
                / "task.json"
            )
            self.StateStore().replace(
                path,
                {"value": "x"},
                expected_revision=0,
                operation_id="op-task-write",
            )

            self.assertFalse(
                (root / ".cowork-flow" / ".runtime" / ".gitignore").exists()
            )

    def test_runtime_state_files_are_ignored_by_git(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = (
                root
                / ".cowork-flow"
                / ".runtime"
                / "sessions"
                / "main.json"
            )
            self.StateStore().replace(
                path,
                {"value": "x"},
                expected_revision=0,
                operation_id="op-git-ignore",
            )
            subprocess.run(
                ["git", "init", "-q"],
                cwd=root,
                check=True,
                capture_output=True,
            )

            status = subprocess.run(
                ["git", "status", "--porcelain", "-uall"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            ).stdout

            self.assertIn("?? .cowork-flow/.runtime/.gitignore", status)
            self.assertNotIn("main.json", status)

    def test_gitignore_write_failure_does_not_break_state_write(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = (
                Path(temp_dir)
                / ".cowork-flow"
                / ".runtime"
                / "sessions"
                / "main.json"
            )
            real_open = Path.open

            def open_but_fail_ignore(
                self_path: Path, *args: object, **kwargs: object
            ):
                if self_path.name == ".gitignore":
                    raise OSError("denied")
                return real_open(self_path, *args, **kwargs)

            with mock.patch.object(
                Path, "open", new=open_but_fail_ignore
            ):
                snapshot = self.StateStore().replace(
                    path,
                    {"value": "x"},
                    expected_revision=0,
                    operation_id="op-gitignore-failure",
                )

            self.assertEqual(1, snapshot.revision)
            self.assertTrue(path.is_file())

    def test_corrupt_json_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            path.write_text("{not-json", encoding="utf-8")

            with self.assertRaises(self.StateStoreError) as captured:
                self.StateStore().load(path)

            self.assertEqual("STATE-LOAD-002", captured.exception.code)
            self.assertEqual(
                "{not-json",
                path.read_text(encoding="utf-8"),
            )

    def test_atomic_write_rejects_nonstandard_json_without_temp_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()

            for invalid in ({"value": float("nan")}, {"value": float("inf")}):
                with self.subTest(invalid=repr(invalid)):
                    with self.assertRaises(self.StateStoreError) as captured:
                        store.replace(
                            path,
                            invalid,
                            expected_revision=0,
                            operation_id="op-invalid-json",
                        )
                    self.assertEqual("STATE-SAVE-001", captured.exception.code)
                    self.assertFalse(path.exists())
                    self.assertEqual([], list(Path(temp_dir).rglob("*.tmp")))

    def test_atomic_write_rejects_lone_surrogate_without_temp_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()

            with self.assertRaises(self.StateStoreError) as captured:
                store.replace(
                    path,
                    {"value": "\ud800"},
                    expected_revision=0,
                    operation_id="op-invalid-unicode",
                )

            self.assertEqual("STATE-SAVE-001", captured.exception.code)
            self.assertFalse(path.exists())
            self.assertEqual([], list(Path(temp_dir).rglob("*.tmp")))

    def test_atomic_write_retries_transient_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()
            real_replace = self.state_module.os.replace
            attempts = 0

            def transient_replace(source: object, target: object) -> None:
                nonlocal attempts
                attempts += 1
                if attempts < 3:
                    raise PermissionError(13, "transient file lock")
                real_replace(source, target)

            with mock.patch.object(
                self.state_module.os,
                "replace",
                side_effect=transient_replace,
            ):
                snapshot = store.replace(
                    path,
                    {"value": "稳定"},
                    expected_revision=0,
                    operation_id="op-retry",
                )

            self.assertEqual(3, attempts)
            self.assertEqual(1, snapshot.revision)
            self.assertEqual("稳定", store.load(path).data["value"])

    def test_lock_file_records_owner_facts_for_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()

            with store.lock(path):
                lock_path = path.with_name(f"{path.name}.lock")
                payload = json.loads(lock_path.read_text(encoding="utf-8"))
                info = store.inspect_lock(path)

                self.assertEqual(os.getpid(), payload["pid"])
                self.assertEqual(str(path), payload["target"])
                self.assertIsInstance(payload["createdAt"], str)
                self.assertEqual("active", info.status)
                self.assertTrue(info.owner_available)
                self.assertEqual(path, info.target)

    def test_private_lock_compatibility_still_uses_public_lock(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            store = self.StateStore()

            with store._lock(path):
                self.assertTrue(store.lock_path_for(path).exists())

            self.assertFalse(store.lock_path_for(path).exists())

    def test_public_lock_times_out_while_another_holder_is_active(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            holder = self.StateStore()
            waiter = self.StateStore(lock_timeout_seconds=0.02, lock_poll_seconds=0.001)

            with holder.lock(path):
                with self.assertRaises(self.StateStoreError) as captured:
                    with waiter.lock(path):
                        pass

            self.assertEqual("STATE-LOCK-001", captured.exception.code)
            self.assertFalse(holder.lock_path_for(path).exists())

    def test_legacy_empty_lock_remains_valid_and_times_out(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            lock_path = path.with_name(f"{path.name}.lock")
            lock_path.touch()
            store = self.StateStore(
                lock_timeout_seconds=0.02,
                lock_poll_seconds=0.001,
            )

            info = store.inspect_lock(path, stale_after_seconds=0)
            with self.assertRaises(self.StateStoreError) as captured:
                store.replace(
                    path,
                    {"value": "blocked"},
                    expected_revision=0,
                    operation_id="op-blocked",
                )

            self.assertEqual("unknown", info.status)
            self.assertEqual("unknown", info.owner_availability)
            self.assertIsNotNone(info.age_seconds)
            self.assertEqual("STATE-LOCK-001", captured.exception.code)
            self.assertTrue(lock_path.exists())

    def test_hard_exit_during_lock_preparation_does_not_publish_empty_lock(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            script = """
import os
import sys
from pathlib import Path
from infra.storage.state_store import StateStore

StateStore._write_lock_payload = staticmethod(lambda *_: os._exit(23))
with StateStore().lock(Path(sys.argv[1])):
    raise AssertionError("unexpected acquisition")
"""
            environment = dict(os.environ, PYTHONPATH=str(SCRIPTS_DIR))
            result = subprocess.run(
                [sys.executable, "-B", "-c", script, str(path)],
                env=environment, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(23, result.returncode, result.stderr)
            store = self.StateStore(lock_timeout_seconds=0.1)
            self.assertFalse(store.lock_path_for(path).exists())
            with store.lock(path):
                self.assertEqual("active", store.inspect_lock(path).status)

    def test_remove_stale_lock_requires_missing_pid_and_age_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            lock_path = path.with_name(f"{path.name}.lock")
            store = self.StateStore()

            self.state_module.StateStore._write_lock_file(
                lock_path,
                path,
                pid=424242,
                created_at="2000-01-01T00:00:00Z",
            )
            with mock.patch.object(
                self.state_module.StateStore,
                "_pid_exists",
                return_value=True,
            ):
                self.assertFalse(
                    store.remove_stale_lock(path, stale_after_seconds=1)
                )
            self.assertTrue(lock_path.exists())

            self.state_module.StateStore._write_lock_file(
                lock_path,
                path,
                pid=424242,
                created_at="2999-01-01T00:00:00Z",
            )
            with mock.patch.object(
                self.state_module.StateStore,
                "_pid_exists",
                return_value=False,
            ):
                self.assertFalse(
                    store.remove_stale_lock(path, stale_after_seconds=1)
                )
            self.assertTrue(lock_path.exists())

            self.state_module.StateStore._write_lock_file(
                lock_path,
                path,
                pid=424242,
                created_at="2000-01-01T00:00:00Z",
            )
            with mock.patch.object(
                self.state_module.StateStore,
                "_pid_exists",
                return_value=False,
            ):
                self.assertTrue(
                    store.remove_stale_lock(path, stale_after_seconds=1)
                )
            self.assertFalse(lock_path.exists())

    def test_remove_stale_lock_rejects_negative_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "state.json"
            with self.assertRaisesRegex(ValueError, "stale_after_seconds"):
                self.StateStore().remove_stale_lock(
                    path,
                    stale_after_seconds=-1,
                )

    def test_unit_of_work_rejects_reused_operation_id_with_different_request(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "state.json"
            store = self.StateStore()

            first = self.UnitOfWork(
                root,
                operation_id="op-reused",
                kind="test",
                state_store=store,
            )
            first.replace(path, {"value": "first"})
            first.commit()

            second = self.UnitOfWork(
                root,
                operation_id="op-reused",
                kind="test",
                state_store=store,
            )
            second.replace(path, {"value": "second"})
            with self.assertRaises(self.unit_module.UnitOfWorkError) as captured:
                second.commit()

            self.assertEqual(
                "UOW-OPERATION-REUSE-001",
                captured.exception.code,
            )
            self.assertEqual("first", store.load(path).data["value"])

    def test_conflicted_unit_of_work_rolls_back_applied_participants(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_path = root / "first.json"
            second_path = root / "second.json"
            store = self.StateStore()
            store.replace(
                first_path,
                {"value": "first-before"},
                expected_revision=0,
                operation_id="seed-first-conflict",
            )
            second = store.replace(
                second_path,
                {"value": "second-before"},
                expected_revision=0,
                operation_id="seed-second-conflict",
            )
            unit = self.UnitOfWork(
                root,
                operation_id="op-conflict",
                kind="test",
                state_store=store,
            )
            unit.replace(first_path, {"value": "first-after"})
            unit.replace(second_path, {"value": "second-after"})
            store.replace(
                second_path,
                {"value": "concurrent"},
                expected_revision=second.revision,
                operation_id="external-update",
            )

            with self.assertRaises(self.unit_module.UnitOfWorkError):
                unit.commit()

            operation = self.OperationLog(root).load("op-conflict")
            self.assertEqual("conflicted", operation["phase"])
            self.assertEqual("first-before", store.load(first_path).data["value"])
            self.assertEqual("concurrent", store.load(second_path).data["value"])
            facts = self.OperationLog(root).pending_facts()
            self.assertEqual(1, len(facts))
            self.assertTrue(facts[0]["rolled_back"])
            self.assertIsNone(facts[0]["rollback_error"])

    def test_conflict_restores_a_deleted_empty_object_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            empty_path = root / "empty.json"
            other_path = root / "other.json"
            store = self.StateStore()
            store.replace(
                empty_path,
                {},
                expected_revision=0,
                operation_id="seed-empty-object",
            )
            unit = self.UnitOfWork(
                root,
                operation_id="op-delete-empty",
                kind="test",
                state_store=store,
            )
            unit.delete(empty_path)
            unit.replace(other_path, {"value": "after"}, expected_revision=99)

            with self.assertRaises(self.unit_module.UnitOfWorkError):
                unit.commit()

            restored = store.load(empty_path, missing_ok=True)
            self.assertTrue(restored.exists)
            self.assertEqual({}, restored.data)

    def test_conflict_rolls_back_a_replace_that_created_a_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            created_path = root / "created.json"
            other_path = root / "other.json"
            store = self.StateStore()
            store.replace(
                other_path,
                {"value": "before"},
                expected_revision=0,
                operation_id="seed-other",
            )
            unit = self.UnitOfWork(
                root,
                operation_id="op-replace-missing",
                kind="test",
                state_store=store,
            )
            unit.replace(created_path, {"value": "created"})
            unit.replace(other_path, {"value": "after"}, expected_revision=99)

            with self.assertRaises(self.unit_module.UnitOfWorkError):
                unit.commit()

            self.assertFalse(store.load(created_path, missing_ok=True).exists)
            self.assertEqual("before", store.load(other_path).data["value"])

    def test_recovery_rejects_same_content_recreated_state(self) -> None:
        for action in ("replace", "delete"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                path = root / "session.json"
                store = self.StateStore()
                store.replace(path, {"owner": "same"}, expected_revision=0, operation_id="seed")

                def interrupt(_index, _mutation):
                    raise RuntimeError("interrupted before target mutation")

                unit = self.UnitOfWork(root, operation_id="op-aba", kind="test", fault_injector=interrupt)
                unit.replace(root / "first.json", {"value": "first"})
                if action == "replace":
                    unit.replace(path, {"owner": "replacement"})
                else:
                    unit.delete(path)
                with self.assertRaises(RuntimeError):
                    unit.commit()
                store.delete(path, expected_revision=1)
                store.replace(path, {"owner": "same"}, expected_revision=0, operation_id="recreated")
                with self.assertRaises(self.unit_module.UnitOfWorkError):
                    self.UnitOfWork.recover_all(root)
                self.assertEqual("recreated", store.load(path).operation_id)
                self.assertEqual({"owner": "same"}, store.load(path).data)

    def test_recovery_rechecks_previously_applied_participants(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            store = self.StateStore()
            first, second, third = (root / f"{name}.json" for name in ("first", "second", "third"))

            def interrupt(index, _mutation):
                if index == 1:
                    raise RuntimeError("interrupted after first participant was recorded")

            unit = self.UnitOfWork(root, operation_id="op-recheck", kind="test", fault_injector=interrupt)
            for path in (first, second, third):
                unit.replace(path, {"value": "transaction"})
            with self.assertRaises(RuntimeError):
                unit.commit()
            store.replace(first, {"value": "other"}, expected_revision=1, operation_id="other")
            with self.assertRaises(self.unit_module.UnitOfWorkError):
                self.UnitOfWork.recover_all(root)
            self.assertEqual({"value": "other"}, store.load(first).data)
            self.assertFalse(store.load(second, missing_ok=True).exists)
            self.assertFalse(store.load(third, missing_ok=True).exists)

    def test_external_delete_is_not_compensated_as_our_own(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "session.json"
            store = self.StateStore()
            store.replace(path, {"owner": "original"}, expected_revision=0, operation_id="seed")
            unit = self.UnitOfWork(root, operation_id="op-external-delete", kind="test")
            unit.delete(path)
            unit.replace(root / "other.json", {"value": "after"}, expected_revision=99)
            store.delete(path, expected_revision=1)
            with self.assertRaises(self.unit_module.UnitOfWorkError):
                unit.commit()
            self.assertFalse(store.load(path, missing_ok=True).exists)

    def test_recovery_restores_its_unrecorded_delete_on_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first, deleted = root / "first.json", root / "deleted.json"
            store = self.StateStore()
            store.replace(deleted, {"owner": "original"}, expected_revision=0, operation_id="seed")

            def interrupt(index, _mutation):
                if index == 1:
                    raise RuntimeError("interrupted after deletion")

            unit = self.UnitOfWork(root, operation_id="op-delete-recover", kind="test", fault_injector=interrupt)
            unit.replace(first, {"value": "transaction"})
            unit.delete(deleted)
            with self.assertRaises(RuntimeError):
                unit.commit()
            store.replace(first, {"value": "external"}, expected_revision=1, operation_id="external")
            with self.assertRaises(self.unit_module.UnitOfWorkError):
                self.UnitOfWork.recover_all(root)
            self.assertEqual({"value": "external"}, store.load(first).data)
            self.assertEqual("seed", store.load(deleted).operation_id)
            record = self.OperationLog(root).load("op-delete-recover")
            self.assertTrue(record["rolled_back"])

    def test_recovery_finishes_committed_delete_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "session.json"
            store = self.StateStore()
            store.replace(path, {"owner": "original"}, expected_revision=0, operation_id="seed")
            unit = self.UnitOfWork(root, operation_id="op-cleanup", kind="test")
            unit.delete(path)
            with mock.patch.object(unit, "_finish_cleanup", side_effect=RuntimeError("interrupted")):
                with self.assertRaises(RuntimeError):
                    unit.commit()
            record = self.OperationLog(root).load("op-cleanup")
            self.assertEqual("committed", record["phase"])
            self.assertTrue(record["cleanup_pending"])
            self.assertEqual(1, len(list(root.glob(".cwf-delete-*.bak"))))
            self.assertEqual(("op-cleanup",), self.UnitOfWork.recover_all(root))
            self.assertFalse(self.OperationLog(root).load("op-cleanup")["cleanup_pending"])
            self.assertFalse(list(root.glob(".cwf-delete-*.bak")))
            self.assertFalse(store.load(path, missing_ok=True).exists)

    def test_recovery_cannot_replace_a_recreated_state_with_the_same_revision(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "session.json"
            store = self.StateStore()
            store.replace(path, {"owner": "old"}, expected_revision=0, operation_id="seed")

            def interrupt(_index, _mutation):
                raise RuntimeError("interrupted before session replacement")

            unit = self.UnitOfWork(root, operation_id="op-replace", kind="test", fault_injector=interrupt)
            unit.replace(root / "first.json", {"value": "first"})
            unit.replace(path, {"owner": "replacement"})
            with self.assertRaises(RuntimeError):
                unit.commit()
            store.delete(path, expected_revision=1)
            store.replace(path, {"owner": "new"}, expected_revision=0, operation_id="recreated")
            with self.assertRaises(self.unit_module.UnitOfWorkError):
                self.UnitOfWork.recover_all(root)
            self.assertEqual({"owner": "new"}, store.load(path).data)

    def test_recovery_cannot_delete_a_recreated_state_with_the_same_revision(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "session.json"
            store = self.StateStore()
            store.replace(path, {"owner": "old"}, expected_revision=0, operation_id="seed")

            def interrupt(_index, _mutation):
                raise RuntimeError("interrupted after delete")

            unit = self.UnitOfWork(root, operation_id="op-delete", kind="test", fault_injector=interrupt)
            unit.delete(path)
            with self.assertRaises(RuntimeError):
                unit.commit()
            store.replace(path, {"owner": "new"}, expected_revision=0, operation_id="recreated")
            with self.assertRaises(self.unit_module.UnitOfWorkError):
                self.UnitOfWork.recover_all(root)
            self.assertEqual({"owner": "new"}, store.load(path).data)

    def test_recovery_waits_for_an_active_commit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            applied = Event()
            release = Event()
            recovering = Event()

            def pause_after_first(index, _mutation):
                if index == 0:
                    applied.set()
                    if not release.wait(5):
                        raise AssertionError("commit was not released")

            unit = self.UnitOfWork(
                root, operation_id="op-active", kind="test", fault_injector=pause_after_first
            )
            unit.replace(root / "first.json", {"value": "first"})
            unit.replace(root / "second.json", {"value": "second"})

            def recover():
                recovering.set()
                return self.UnitOfWork.recover_all(root)

            with ThreadPoolExecutor(max_workers=2) as executor:
                commit = executor.submit(unit.commit)
                try:
                    self.assertTrue(applied.wait(5))
                    recovery = executor.submit(recover)
                    self.assertTrue(recovering.wait(5))
                    with self.assertRaises(TimeoutError):
                        recovery.result(timeout=0.2)
                finally:
                    release.set()
                self.assertEqual("committed", commit.result(timeout=5)["phase"])
                self.assertEqual((), recovery.result(timeout=5))
            self.assertEqual("second", self.StateStore().load(root / "second.json").data["value"])

    def test_unit_of_work_recovers_after_partial_apply(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_path = root / "first.json"
            second_path = root / "second.json"
            store = self.StateStore()
            store.replace(
                first_path,
                {"value": "first-before"},
                expected_revision=0,
                operation_id="seed-first",
            )
            store.replace(
                second_path,
                {"value": "second-before"},
                expected_revision=0,
                operation_id="seed-second",
            )

            def interrupt_after_first(index: int, _mutation: object) -> None:
                if index == 0:
                    raise RuntimeError("simulated crash")

            unit = self.UnitOfWork(
                root,
                operation_id="op-recover",
                kind="test",
                fault_injector=interrupt_after_first,
            )
            unit.replace(first_path, {"value": "first-after"})
            unit.replace(second_path, {"value": "second-after"})

            with self.assertRaises(RuntimeError):
                unit.commit()

            recovered = self.UnitOfWork.recover_all(root)
            operation = self.OperationLog(root).load("op-recover")
            self.assertEqual(("op-recover",), recovered)
            self.assertEqual(
                "first-after",
                store.load(first_path).data["value"],
            )
            self.assertEqual(
                "second-after",
                store.load(second_path).data["value"],
            )
            self.assertEqual("committed", operation["phase"])


if __name__ == "__main__":
    unittest.main()
