from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "template"
    / ".cowork-flow"
    / "scripts"
)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from services.project_board import build_project_board  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _init_git_repo(repo: Path, branch: str = "dev") -> None:
    _git(repo, "init", "-b", branch)
    _git(repo, "config", "user.name", "tester")
    _git(repo, "config", "user.email", "tester@example.com")
    (repo / "README.md").write_text("# demo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")


def _write_task(
    task_dir: Path,
    *,
    name: str,
    title: str,
    status: str,
    assignee: str = "alice",
    lease_branch: str | None = None,
    depends_on: list[str] | None = None,
    completed_at: str | None = None,
    created_at: str = "2026-12-01",
    ac_lines: list[str] | None = None,
    rejected: list[str] | None = None,
    evidence: list[dict] | None = None,
    reviews: list[dict] | None = None,
    scope_files: list[str] | None = None,
) -> None:
    task_dir.mkdir(parents=True, exist_ok=True)
    meta: dict = {"gateProfile": "strict"}
    if lease_branch:
        meta["lease"] = {
            "executor": "zcode_s1",
            "branch": lease_branch,
            "head": "abc1234",
            "at": "2026-12-02T01:00:00Z",
        }
    payload = {
        "id": name,
        "name": name,
        "title": title,
        "status": status,
        "dev_type": "backend",
        "priority": "P2",
        "assignee": assignee,
        "createdAt": created_at,
        "completedAt": completed_at,
        "executor": "zcode_s1" if status == "in_progress" else None,
        "dependsOn": depends_on or [],
        "children": [],
        "parent": None,
        "meta": meta,
    }
    (task_dir / "task.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    ac_block = "\n".join(ac_lines or ["- [ ] AC-001: 默认验收"])
    rej_block = "\n".join(f"- **{item}**：不采用" for item in (rejected or []))
    anchor = (
        f"## 目标\n\n目标：{title}\n\n"
        f"## 验收标准\n\n{ac_block}\n"
    )
    if rej_block:
        anchor += f"\n## 被拒方案\n\n{rej_block}\n"
    (task_dir / "decision-anchor.md").write_text(anchor, encoding="utf-8")

    if evidence:
        lines = [json.dumps(row, ensure_ascii=False) for row in evidence]
        (task_dir / "evidence.jsonl").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
    if reviews:
        lines = [json.dumps(row, ensure_ascii=False) for row in reviews]
        (task_dir / "review.jsonl").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )
    if scope_files:
        lines = [
            json.dumps({"type": "file", "file": f, "reason": "demo"}, ensure_ascii=False)
            for f in scope_files
        ]
        (task_dir / "implement.jsonl").write_text(
            "\n".join(lines) + "\n", encoding="utf-8"
        )


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class ProjectBoardServiceTests(unittest.TestCase):
    def test_hashes_only_visible_references_once_per_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            tasks = repo / ".cowork-flow" / "tasks"
            archive = tasks / "archive" / "2026-12"
            source = repo / "tests" / "shared.py"
            source.parent.mkdir()
            source.write_bytes(b"first\r\n")
            baseline = hashlib.sha256(source.read_bytes()).hexdigest()
            stale = hashlib.sha256(b"older revision").hexdigest()
            rows = {"ac": "AC-001", "kind": "test", "baselineFingerprint": baseline}
            for parent, name, status, assignee, completed, refs in (
                (tasks, "active", "in_progress", "alice", None, ["tests/shared.py::test_active", r".\tests\shared.py::test_alias"]),
                (tasks, "filtered-status", "planning", "alice", None, ["tests/hidden.py"]),
                (tasks, "filtered-owner", "in_progress", "bob", None, ["tests/hidden.py"]),
                (archive, "recent", "completed", "alice", "2026-12-03", ["tests/shared.py::test_archived"]),
                (archive, "old", "completed", "alice", "2026-12-02", ["tests/hidden.py"]),
                (archive, "other-owner", "completed", "bob", "2026-12-04", ["tests/hidden.py"]),
            ):
                _write_task(
                    parent / name,
                    name=name,
                    title=name,
                    status=status,
                    assignee=assignee,
                    completed_at=completed,
                    evidence=[
                        {**rows, "ref": ref, "baselineFingerprint": stale if ref.endswith("::test_alias") else baseline}
                        for ref in refs
                    ],
                )
            hidden = source.with_name("hidden.py")
            hidden.write_bytes(b"do not read")
            before = _snapshot_tree(tasks)
            opens = []
            original_open = Path.open

            def track_open(path, *args, **kwargs):
                self.assertNotEqual(hidden, path, "hidden task reference was read")
                if path.name == "evidence.jsonl":
                    self.assertIn(path.parent.name, ("active", "recent"))
                if path == source:
                    opens.append(path)
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", track_open):
                first = build_project_board(repo, archive_limit=1, status_filter="in_progress", assignee_filter="alice")
                self.assertEqual([source], opens)
                self.assertEqual(2, first["summary"]["archivedTotal"])
                self.assertEqual(["active"], [card["name"] for card in first["active"]])
                self.assertEqual(["recent"], [card["name"] for card in first["archived"]])
                active, = first["active"]
                archived, = first["archived"]
                self.assertEqual(["unchanged", "modified"], [row["status"] for row in active["evidence"]["freshness"]])
                self.assertEqual("unchanged", archived["evidence"]["freshness"][0]["status"])
                source.write_bytes(b"second\r\n")
                opens.clear()
                second = build_project_board(repo, archive_limit=0, status_filter="in_progress", assignee_filter="alice")
                self.assertEqual([source], opens)
                self.assertEqual([], second["archived"])
                self.assertEqual(["modified", "modified"], [row["status"] for row in second["active"][0]["evidence"]["freshness"]])
            self.assertEqual(before, _snapshot_tree(tasks))

    def test_aggregates_active_lease_conflict_evidence_review_and_archives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_git_repo(repo, branch="dev")
            tasks = repo / ".cowork-flow" / "tasks"

            _write_task(
                tasks / "12-01-alpha",
                name="12-01-alpha",
                title="核心功能 Alpha",
                status="in_progress",
                assignee="alice",
                lease_branch="feat/other",
                ac_lines=["- [x] AC-001: 完成接口", "- [ ] AC-002: 补测试"],
                rejected=["方案 X：引入外部数据库"],
                evidence=[
                    {
                        "ac": "AC-001",
                        "kind": "test",
                        "ref": "tests/test_alpha.py",
                        "note": "已过",
                    }
                ],
                reviews=[
                    {
                        "schemaVersion": 1,
                        "id": "rr-111",
                        "result": "fail",
                        "findings": [{"title": "缺边界"}],
                        "changedFingerprint": "fp1",
                        "submittedAt": "2026-12-02T01:00:00Z",
                    },
                    {
                        "schemaVersion": 1,
                        "id": "rr-222",
                        "result": "pass",
                        "findings": [],
                        "changedFingerprint": "fp2",
                        "submittedAt": "2026-12-02T02:00:00Z",
                    },
                ],
                scope_files=["src/alpha.py", "tests/test_alpha.py"],
            )
            _write_task(
                tasks / "12-02-beta",
                name="12-02-beta",
                title="依赖 Alpha 的 Beta",
                status="planning",
                assignee="bob",
                lease_branch="dev",
                depends_on=["12-01-alpha"],
            )
            _write_task(
                tasks / "archive" / "2026-11" / "11-20-old",
                name="11-20-old",
                title="旧归档任务",
                status="completed",
                assignee="alice",
                created_at="2026-11-20",
                completed_at="2026-11-21",
                rejected=["旧方案 Y"],
            )
            _write_task(
                tasks / "archive" / "2026-12" / "12-01-recent",
                name="12-01-recent",
                title="新归档任务",
                status="completed",
                assignee="alice",
                created_at="2026-12-01",
                completed_at="2026-12-02",
                ac_lines=["- [x] AC-001: 已交付"],
                evidence=[{"ac": "AC-001", "kind": "command", "ref": "pytest"}],
            )

            before = _snapshot_tree(repo / ".cowork-flow")
            board = build_project_board(repo, archive_limit=1)
            after = _snapshot_tree(repo / ".cowork-flow")

            self.assertEqual(before, after, "build_project_board must not mutate any files")
            self.assertEqual(board["schemaVersion"], 1)
            self.assertEqual(board["currentBranch"], "dev")
            self.assertEqual(board["summary"]["activeCount"], 2)
            self.assertEqual(board["summary"]["leaseConflicts"], 1)
            self.assertEqual(board["summary"]["blockedCount"], 1)
            self.assertEqual(board["summary"]["archivedTotal"], 2)
            self.assertEqual(board["summary"]["archivedShown"], 1)

            by_name = {item["name"]: item for item in board["active"]}
            alpha = by_name["12-01-alpha"]
            self.assertIn("feat/other", alpha["leaseConflict"])
            self.assertEqual(alpha["acceptance"]["checked"], 1)
            self.assertEqual(alpha["acceptance"]["total"], 2)
            self.assertEqual(alpha["evidence"]["coverage"]["withEvidence"], 1)
            self.assertEqual(alpha["evidence"]["coverage"]["missing"], ["AC-002"])
            self.assertEqual(alpha["review"]["count"], 2)
            self.assertEqual(alpha["review"]["latest"]["id"], "rr-222")
            self.assertEqual(alpha["review"]["latest"]["result"], "pass")
            self.assertEqual(alpha["rejectedOptions"], ["方案 X：引入外部数据库"])
            self.assertEqual(alpha["scopeFiles"], ["src/alpha.py", "tests/test_alpha.py"])

            beta = by_name["12-02-beta"]
            self.assertIsNone(beta["leaseConflict"])
            self.assertTrue(beta["blocked"])
            self.assertEqual(beta["blockedBy"], ["12-01-alpha"])

            # 归档按完成时间倒序并遵循 archive_limit=1
            self.assertEqual([a["name"] for a in board["archived"]], ["12-01-recent"])
            self.assertEqual(board["archived"][0]["archivedMonth"], "2026-12")
            self.assertTrue(board["archived"][0]["archived"])

            # 全量归档与关闭归档
            board_all = build_project_board(repo, archive_limit=None)
            self.assertEqual(
                [a["name"] for a in board_all["archived"]],
                ["12-01-recent", "11-20-old"],
            )
            board_zero = build_project_board(repo, archive_limit=0)
            self.assertEqual(board_zero["archived"], [])
            self.assertEqual(board_zero["summary"]["archivedShown"], 0)
            self.assertEqual(board_zero["summary"]["archivedTotal"], 2)

            # 按状态和负责人过滤
            filtered = build_project_board(repo, status_filter="planning", assignee_filter="bob")
            self.assertEqual([item["name"] for item in filtered["active"]], ["12-02-beta"])
            self.assertEqual(filtered["archived"], [])

    def test_empty_project_and_corrupt_archive_entry_degrade_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".cowork-flow" / "tasks" / "archive" / "2026-12" / "bad-task").mkdir(
                parents=True
            )
            (
                repo
                / ".cowork-flow"
                / "tasks"
                / "archive"
                / "2026-12"
                / "bad-task"
                / "task.json"
            ).write_text("{not-json", encoding="utf-8")

            board = build_project_board(repo)
            self.assertEqual(board["active"], [])
            self.assertEqual(board["archived"], [])
            self.assertEqual(board["summary"]["activeCount"], 0)
            self.assertEqual(board["summary"]["archivedTotal"], 0)


if __name__ == "__main__":
    unittest.main()
