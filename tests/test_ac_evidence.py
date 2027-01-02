from __future__ import annotations

import hashlib
import importlib
import json
import os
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


ANCHOR_WITH_ACS = """# Decision Anchor

## 目标
消除静默失效面。

## 验收标准
- [ ] AC-001: 解析器捕获勾选状态
- [x] AC-002: 证据可追加读取
- [X] AC-003: 大写勾选同样识别

## 被拒方案
- **方案B**: 不做解析 — 拒绝原因: 机器无从校验

## 验证命令
- `python3 -m pytest -q` → exit 0
"""

ANCHOR_WITHOUT_ACS = """# Decision Anchor

## 目标
没有验收标准章节的锚点。
"""

ANCHOR_WITH_ENGLISH_ACS = """# Decision Anchor

## Goal
Keep the evidence chain readable.

## Acceptance Criteria
- [ ] AC-001: English anchor exposes check state
- [x] AC-002: Evidence rows still bind by id
"""


def ac_evidence():
    return importlib.import_module("services.ac_evidence")


class AcceptanceParsingTest(unittest.TestCase):
    """The anchor parser is the single AC source; it must expose check state."""

    def test_parse_captures_checked_state(self) -> None:
        fact_view = importlib.import_module("services.fact_view")
        parsed = fact_view.parse_decision_anchor(ANCHOR_WITH_ACS)
        criteria = parsed["acceptanceCriteria"]
        self.assertEqual(
            ["AC-001", "AC-002", "AC-003"],
            [item["id"] for item in criteria],
        )
        self.assertEqual(
            [False, True, True],
            [item["checked"] for item in criteria],
        )
        # id/text remain the contract keys for existing consumers
        self.assertEqual("AC-001", criteria[0]["id"])
        self.assertIn("勾选状态", criteria[0]["text"])

    def test_parse_captures_checked_state_from_english_heading(self) -> None:
        fact_view = importlib.import_module("services.fact_view")
        parsed = fact_view.parse_decision_anchor(ANCHOR_WITH_ENGLISH_ACS)
        criteria = parsed["acceptanceCriteria"]
        self.assertEqual(["AC-001", "AC-002"], [item["id"] for item in criteria])
        self.assertEqual([False, True], [item["checked"] for item in criteria])

    def test_parse_row_without_checkbox_is_unchecked(self) -> None:
        fact_view = importlib.import_module("services.fact_view")
        parsed = fact_view.parse_decision_anchor(
            "## 验收标准\n- AC-009: 无勾选框的旧格式行\n"
        )
        criteria = parsed["acceptanceCriteria"]
        self.assertEqual(1, len(criteria))
        self.assertEqual("AC-009", criteria[0]["id"])
        self.assertFalse(criteria[0]["checked"])

    def test_parse_section_without_rows_yields_empty(self) -> None:
        fact_view = importlib.import_module("services.fact_view")
        parsed = fact_view.parse_decision_anchor(ANCHOR_WITHOUT_ACS)
        self.assertEqual([], parsed["acceptanceCriteria"])


class EvidenceReadingTest(unittest.TestCase):
    def test_read_evidence_missing_file_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual([], ac_evidence().read_evidence(Path(tmp)))

    def test_read_evidence_skips_bad_lines_and_malformed_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            (task_dir / "evidence.jsonl").write_text(
                "\n"
                "not json at all\n"
                + json.dumps({"ac": "AC-001"}) + "\n"  # no ref/kind
                + json.dumps({"ac": "AC-001", "ref": "x", "kind": "vibes"}) + "\n"  # bad kind
                + json.dumps(
                    {
                        "ac": "AC-001",
                        "kind": "test",
                        "ref": "tests/test_x.py::test_y",
                        "note": "核心断言一句话",
                        "recordedAt": "2026-10-06",
                        "by": "cwf-cli-1004",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            records = ac_evidence().read_evidence(task_dir)
        self.assertEqual(1, len(records))
        self.assertEqual("AC-001", records[0]["ac"])
        self.assertEqual("test", records[0]["kind"])

    def test_read_evidence_tolerates_invalid_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            (task_dir / "evidence.jsonl").write_bytes(b"\xff\xfe\x00bad")
            self.assertEqual([], ac_evidence().read_evidence(task_dir))


class EvidenceCoverageTest(unittest.TestCase):
    def test_coverage_counts_and_lists_missing(self) -> None:
        module = ac_evidence()
        acceptance = [
            {"id": "AC-001", "text": "a", "checked": True},
            {"id": "AC-002", "text": "b", "checked": True},
            {"id": "AC-003", "text": "c", "checked": False},
        ]
        evidence = [
            {"ac": "AC-001", "kind": "test", "ref": "t::x"},
            {"ac": "AC-999", "kind": "manual", "ref": "n/a"},
        ]
        coverage = module.evidence_coverage(acceptance, evidence)
        self.assertEqual(3, coverage["total"])
        self.assertEqual(1, coverage["withEvidence"])
        self.assertEqual(["AC-002", "AC-003"], coverage["missing"])

    def test_coverage_summary_none_without_acceptance_criteria(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            (task_dir / "decision-anchor.md").write_text(
                ANCHOR_WITHOUT_ACS, encoding="utf-8"
            )
            self.assertIsNone(ac_evidence().coverage_summary(task_dir))

    def test_coverage_summary_none_without_anchor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(ac_evidence().coverage_summary(Path(tmp)))

    def test_coverage_summary_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            task_dir = Path(tmp)
            (task_dir / "decision-anchor.md").write_text(
                ANCHOR_WITH_ACS, encoding="utf-8"
            )
            (task_dir / "evidence.jsonl").write_text(
                json.dumps({"ac": "AC-002", "kind": "test", "ref": "t::y"}) + "\n",
                encoding="utf-8",
            )
            coverage = ac_evidence().coverage_summary(task_dir)
        self.assertEqual(
            {"total": 3, "withEvidence": 1, "missing": ["AC-001", "AC-003"]},
            coverage,
        )


class EvidenceFreshnessTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "repo"
        self.root.mkdir()
        self.target = self.root / "test_demo.py"
        self.original = b"# original\r\n\xff"
        self.target.write_bytes(self.original)
        self.baseline = hashlib.sha256(self.original).hexdigest()
        self.module = ac_evidence()

    def _record(self, ref: str, **fields) -> dict:
        return {"ac": "AC-002", "kind": "test", "ref": ref, **fields}

    def _statuses(self, *records: dict) -> list[str]:
        return [row["status"] for row in self.module.evidence_freshness(self.root, list(records))]

    def test_exact_bytes_change_restore_and_delete_without_rewriting_evidence(self) -> None:
        ref = "./test_demo.py::TestDemo::test_one[hello world]"
        record = self._record(ref, baselineFingerprint=self.baseline.upper())
        task = self.root / "task"
        task.mkdir()
        (task / "decision-anchor.md").write_text(ANCHOR_WITH_ACS, encoding="utf-8")
        evidence = task / "evidence.jsonl"
        evidence.write_text("bad json\n" + json.dumps(record) + "\n", encoding="utf-8")
        persisted = evidence.read_bytes()
        records = self.module.read_evidence(task)
        first, = self.module.evidence_freshness(self.root, records)
        self.assertEqual({"ac", "ref", "status", "reason"}, set(first))
        self.assertEqual(("AC-002", ref, "unchanged"), (first["ac"], first["ref"], first["status"]))
        self.assertTrue(first["reason"])

        self.target.write_bytes(self.original.replace(b"\r\n", b"\n"))
        self.assertEqual(["modified"], self._statuses(*records))
        self.target.write_bytes(self.original)
        self.assertEqual(["unchanged"], self._statuses(*records))
        self.target.unlink()
        self.assertEqual(["missing"], self._statuses(*records))
        self.assertEqual(persisted, evidence.read_bytes())
        self.assertEqual(1, self.module.coverage_summary(task)["withEvidence"])

    def test_missing_and_invalid_baselines_precede_file_absence_and_never_read_bytes(self) -> None:
        records = [self._record("test_demo.py"), self._record("missing.py")]
        for invalid in (None, 42, "0" * 16, "g" * 64, self.baseline + "\n"):
            records.extend(
                self._record(ref, baselineFingerprint=invalid)
                for ref in ("test_demo.py", "missing.py")
            )
        with patch.object(Path, "open", side_effect=AssertionError("unexpected file read")):
            self.assertEqual(["undetermined"] * len(records), self._statuses(*records))
            self.assertEqual([], self.module.evidence_freshness(self.root, []))

    def test_commands_multi_target_unsafe_paths_and_non_regular_targets_are_unresolvable(self) -> None:
        (self.root / "directory.py").mkdir()
        refs = [
            "python -m pytest test_demo.py",
            "test_demo.py test_other.py",
            "test_demo.py::test_one test_other.py::test_two",
            "test_demo.py::",
            "test_demo.py;echo should-not-run",
            "test_demo.py,test_other.py",
            "tests/*.py",
            "test_demo.py\x00",
            str(self.target),
            r"C:\tests\test_demo.py",
            "C:relative.py",
            r"\\server\share\test_demo.py",
            "directory.py/../test_demo.py",
            r"..\test_demo.py",
            "directory.py",
        ]
        records = [self._record(ref, baselineFingerprint=self.baseline) for ref in refs]
        records.extend(self._record("test_demo.py", kind=kind) for kind in ("command", "manual"))
        with (
            patch.object(Path, "open", side_effect=AssertionError("unexpected file read")),
            patch("subprocess.Popen", side_effect=AssertionError("unexpected command execution")),
        ):
            self.assertEqual(["unresolvable"] * len(records), self._statuses(*records))

    def test_ref_does_not_trim_path_whitespace(self) -> None:
        records = [
            self._record(ref, baselineFingerprint=self.baseline)
            for ref in (" test_demo.py", "test_demo.py ", " test_demo.py::test_one")
        ]
        with patch.object(Path, "open", side_effect=AssertionError("unexpected file read")):
            self.assertEqual(["unresolvable"] * len(records), self._statuses(*records))

    def test_reserved_names_follow_the_platform(self) -> None:
        if os.name == "nt":
            expected = "unresolvable"
        else:
            (self.root / "aux.py").write_bytes(self.original)
            expected = "unchanged"
        self.assertEqual([expected], self._statuses(
            self._record("aux.py", baselineFingerprint=self.baseline),
        ))

    def test_absence_is_distinct_from_a_non_directory_ancestor(self) -> None:
        invalid = self._record("test_demo.py/nested/case.py", baselineFingerprint=self.baseline)
        absent = self._record("absent/nested/case.py", baselineFingerprint=self.baseline)
        self.assertEqual(["unresolvable", "missing"], self._statuses(invalid, absent))

    def test_rejects_outside_links_even_when_dangling_but_allows_inside_links(self) -> None:
        external = self.root.parent / "outside.py"
        external.write_bytes(self.original)
        outside_link = self.root / "outside-link.py"
        inside_link = self.root / "inside-link.py"
        try:
            outside_link.symlink_to(external)
            inside_link.symlink_to(self.target)
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        outside = self._record(outside_link.name, baselineFingerprint=self.baseline)
        inside = self._record(inside_link.name, baselineFingerprint=self.baseline)
        self.assertEqual(["unresolvable", "unchanged"], self._statuses(outside, inside))
        external.unlink()
        self.assertEqual(["unresolvable", "unresolvable"], self._statuses(outside, self._record(outside_link.name)))
        self.target.unlink()
        self.assertEqual(["missing"], self._statuses(inside))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO not supported")
    def test_does_not_open_a_fifo(self) -> None:
        fifo = self.root / "stream.py"
        os.mkfifo(fifo)
        with patch.object(Path, "open", side_effect=AssertionError("opened a FIFO")):
            self.assertEqual(["unresolvable"], self._statuses(self._record(fifo.name)))

    def test_read_permission_failure_is_undetermined_without_exposing_exception(self) -> None:
        record = self._record(self.target.name, baselineFingerprint=self.baseline)
        with patch.object(Path, "open", side_effect=PermissionError("private path and detail")):
            row, = self.module.evidence_freshness(self.root, [record])
        self.assertEqual("undetermined", row["status"])
        self.assertTrue(row["reason"])
        self.assertNotIn("private path and detail", row["reason"])


if __name__ == "__main__":
    unittest.main()
