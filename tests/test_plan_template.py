from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "template" / ".cowork-flow" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from services.decision_anchor_schema import (  # noqa: E402
    spec_check_label,
    spec_check_placeholder,
    structural_lines,
)
from services.plan_schema import (  # noqa: E402
    PLAN_SECTION_HEADINGS,
    PLAN_TASK_PREFIXES,
    PLAN_TITLE_MARKERS,
)

BASE_TEMPLATE = (
    ROOT / "template" / ".cowork-flow" / "templates" / "plan-template.md"
)
EN_TEMPLATE = (
    ROOT
    / "template"
    / "locales"
    / "en-US"
    / ".cowork-flow"
    / "templates"
    / "plan-template.md"
)
BRAINSTORMING_SKILL = ROOT / "template" / "skills" / "brainstorming" / "SKILL.md"
TASK_PLANNING_SKILL = ROOT / "template" / "skills" / "task-planning" / "SKILL.md"
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

SECTION_MARKERS = {
    "goal": ("## 目标", "## Goal"),
    "acceptance": ("## 验收标准", "## Acceptance Criteria"),
    "constraints": ("## 全局约束", "## Global Constraints"),
    "files": ("## 文件边界", "## File Boundaries"),
    "tasks": ("## 任务", "## Tasks"),
    "verification": ("## 最终验证", "## Final Verification"),
}

HEADER_MARKERS = {
    "task_type": ("**任务类型**", "**Task Type**"),
    "strategy": ("**执行策略**", "**Strategy**"),
    "success": ("**成功标准**", "**Success Criteria**"),
    "final_verification": ("**最终验证**", "**Final Verification**"),
    "risk": ("**主要风险**", "**Primary Risk**"),
}

BRIEF_MARKERS = {
    "purpose": ("**目的**", "**Purpose**"),
    "sources": ("**代码事实来源**", "**Code Fact Sources**"),
    "files": ("**文件边界**", "**File Boundaries**"),
    "symbols": ("**关键符号**", "**Key Symbols**"),
    "hotspot": ("**热点与改动形状**", "**Hotspot and Change Shape**"),
    "dispatch": ("**派发决策**", "**Dispatch Decision**"),
    "notes": ("**实现说明**", "**Implementation Notes**"),
    "proof": ("**测试证明**", "**Test Proof**"),
    "verify": ("**验证命令**", "**Verification Command**"),
    "completion": ("**完成条件**", "**Completion Conditions**"),
    "drift": ("**禁止漂移**", "**Prohibited Drift**"),
    "deviation": ("**偏差条件**", "**Deviation Conditions**"),
}

GOAL_LINE_RE = re.compile(r"(?m)^\*\*(?:Goal|目标):\*\*\s+\S")


def _assert_ordered(case: unittest.TestCase, text: str, markers: tuple[str, ...]) -> None:
    positions = [text.index(marker) for marker in markers]
    case.assertEqual(positions, sorted(positions), f"out of order: {markers}")


class PlanTemplateTest(unittest.TestCase):
    def test_both_language_variants_exist(self) -> None:
        self.assertTrue(BASE_TEMPLATE.is_file())
        self.assertTrue(EN_TEMPLATE.is_file())

    def test_sections_keep_the_same_order_in_both_languages(self) -> None:
        base = BASE_TEMPLATE.read_text(encoding="utf-8")
        english = EN_TEMPLATE.read_text(encoding="utf-8")
        for markers in (SECTION_MARKERS, HEADER_MARKERS, BRIEF_MARKERS):
            _assert_ordered(
                self, base, tuple(pair[0] for pair in markers.values())
            )
            _assert_ordered(
                self, english, tuple(pair[1] for pair in markers.values())
            )

    def test_every_variant_carries_the_machine_readable_goal_line(self) -> None:
        for path in (BASE_TEMPLATE, EN_TEMPLATE):
            text = path.read_text(encoding="utf-8")
            self.assertRegex(text, GOAL_LINE_RE, str(path))

    def test_variants_use_the_configured_language_only(self) -> None:
        base = BASE_TEMPLATE.read_text(encoding="utf-8")
        english = EN_TEMPLATE.read_text(encoding="utf-8")
        self.assertTrue(CJK_RE.search(base))
        self.assertIsNone(CJK_RE.search(english))

    def test_both_variants_keep_the_execution_rules(self) -> None:
        for path in (BASE_TEMPLATE, EN_TEMPLATE):
            text = path.read_text(encoding="utf-8")
            self.assertIn(".cowork-flow/run subagent init", text)
            self.assertIn("cowork_runtime_context_id", text)
            self.assertIn("cowork-implement", text)
            self.assertIn("cowork-check", text)

        base = BASE_TEMPLATE.read_text(encoding="utf-8")
        english = EN_TEMPLATE.read_text(encoding="utf-8")
        for marker in (
            "按依赖顺序推进",
            "不要求逐项串行",
            "无依赖且可并发的任务同批执行",
            "依赖排序的 Serial / Parallel",
            "可同批成员",
            "汇合点",
            "为何可同批",
            "共享最终验证",
            "主会话合并",
            "不派发 / 派发研究 / 派发实现 / 派发研究与实现",
        ):
            self.assertIn(marker, base)
        self.assertNotIn("必须按任务顺序推进", base)

        for marker in (
            "Follow dependency order rather than forcing item-by-item serial work",
            "independent tasks that can run concurrently execute as one batch",
            "Dependency-ordered Serial / Parallel",
            "same-batch members",
            "join point",
            "why they can run in one batch",
            "shared final check",
            "main session merges",
            "No dispatch / Research dispatch / Implement dispatch / "
            "Research and implement dispatch",
        ):
            self.assertIn(marker, english)
        self.assertNotIn("must work through tasks in order", english)

    @staticmethod
    def _headings(path: Path, level: int) -> list[str]:
        prefix = "#" * level + " "
        headings: list[str] = []
        for raw in structural_lines(path.read_text(encoding="utf-8")):
            line = raw.strip()
            if line.startswith(prefix) and not line.startswith(prefix + "#"):
                headings.append(line[len(prefix):].strip())
        return headings

    def test_schema_constants_match_template_headings(self) -> None:
        self.assertEqual(
            list(PLAN_SECTION_HEADINGS["zh-CN"]),
            self._headings(BASE_TEMPLATE, 2),
        )
        self.assertEqual(
            list(PLAN_SECTION_HEADINGS["en-US"]),
            self._headings(EN_TEMPLATE, 2),
        )

    def test_template_titles_and_task_prefixes_match_schema(self) -> None:
        for language, path in (("zh-CN", BASE_TEMPLATE), ("en-US", EN_TEMPLATE)):
            with self.subTest(language=language):
                title = self._headings(path, 1)[0]
                self.assertIn(PLAN_TITLE_MARKERS[language], title)
                task_headings = [
                    heading
                    for heading in self._headings(path, 3)
                    if heading.startswith(("任务", "Task"))
                ]
                self.assertTrue(task_headings)
                self.assertTrue(
                    all(
                        heading.startswith(PLAN_TASK_PREFIXES[language])
                        for heading in task_headings
                    ),
                    task_headings,
                )

    def test_templates_carry_the_spec_check_placeholder(self) -> None:
        for language, path, result_placeholder in (
            ("zh-CN", BASE_TEMPLATE, "<pass / not_applicable + 理由>"),
            ("en-US", EN_TEMPLATE, "<pass / not_applicable + reason>"),
        ):
            with self.subTest(language=language):
                text = path.read_text(encoding="utf-8")
                self.assertIn(spec_check_label(language), text)
                self.assertIn(result_placeholder, text)
                self.assertIn(
                    spec_check_placeholder(language, "<dev_type>").split(
                        "`", 2
                    )[1],
                    text,
                )


def _section_between(text: str, start_marker: str, end_marker: str) -> str:
    return text[text.index(start_marker) : text.index(end_marker)]


class ParallelPlanningSkillContractTest(unittest.TestCase):
    def test_brainstorming_skill_owns_clarification_gate(self) -> None:
        skill_text = BRAINSTORMING_SKILL.read_text(encoding="utf-8")
        required_markers = (
            "active clarification gate",
            "goal, non-goals, assumptions, scope boundary, success criteria",
            "Acceptance criteria",
            "Open questions, risks, or blockers",
            "Hand off to `task-planning`",
        )
        for marker in required_markers:
            self.assertIn(marker, skill_text, f"{marker} missing from {BRAINSTORMING_SKILL}")
        self.assertNotIn("workflow.md", skill_text)
        self.assertEqual(1, skill_text.count("active clarification gate"))
        self.assertGreater(
            skill_text.index("Hand off to `task-planning`"),
            skill_text.index("active clarification gate"),
        )
        for marker in (
            "split candidate read-only investigation questions by constraint and acceptance counterexample",
            "A shared acceptance bar does not make those questions sequential",
            "With no active task, only list the candidate questions",
            "after task creation, `task-planning` decides whether they run in one batch",
        ):
            self.assertIn(marker, skill_text)

    def test_brainstorming_skill_requires_clarification_output(self) -> None:
        text = BRAINSTORMING_SKILL.read_text(encoding="utf-8")
        required_markers = (
            "active clarification gate",
            "before decision-anchor, planning, fixed-agent dispatch, or code changes begin",
            "goal, non-goals, assumptions, scope boundary, success criteria",
            "recommended direction",
            "Do not write decision-anchor, planning, or fixed-agent dispatch input",
            "Key assumptions",
            "Scope boundary",
            "Recommended direction and rejected alternatives",
            "Acceptance criteria",
            "Candidate read-only investigation questions",
            "Open questions, risks, or blockers",
        )
        for marker in required_markers:
            self.assertIn(
                marker,
                text,
                f"{marker} missing from template/skills/brainstorming/SKILL.md",
            )
        output_fields = (
            "Key assumptions",
            "Scope boundary",
            "Recommended direction and rejected alternatives",
            "Acceptance criteria",
            "Candidate read-only investigation questions",
            "Open questions, risks, or blockers",
        )
        positions = [text.index(field) for field in output_fields]
        self.assertEqual(sorted(positions), positions)
        self.assertEqual(len(set(positions)), len(positions))
        self.assertIn(
            "with no active task, list them for handoff instead of dispatching",
            text,
        )

    def test_planning_and_brainstorming_use_guides_before_implementation(self) -> None:
        planning = TASK_PLANNING_SKILL.read_text(encoding="utf-8")
        brainstorming = BRAINSTORMING_SKILL.read_text(encoding="utf-8")

        planning_markers = (
            ".cowork-flow/spec/guides/index.md",
            "non-trivial, ambiguous, cross-layer, or reusable-work planning",
            "capture the selected conclusion in `decision-anchor.md`",
        )
        brainstorming_markers = (
            ".cowork-flow/spec/guides/index.md",
            "Use guide material to shape requirements, options, and implementation boundaries",
            "next planning handoff",
        )
        self.assertEqual([], [marker for marker in planning_markers if marker not in planning])
        self.assertEqual(
            [],
            [marker for marker in brainstorming_markers if marker not in brainstorming],
        )
        self.assertLess(
            planning.index(".cowork-flow/spec/guides/index.md"),
            planning.index("## Plan Shape"),
        )
        self.assertLess(
            brainstorming.index(".cowork-flow/spec/guides/index.md"),
            brainstorming.index(
                "Use guide material to shape requirements, options, and implementation boundaries"
            ),
        )
        self.assertLess(
            brainstorming.index(
                "Use guide material to shape requirements, options, and implementation boundaries"
            ),
            brainstorming.index(
                "Do not write decision-anchor, planning, or fixed-agent dispatch input"
            ),
        )

    def test_task_planning_routes_to_fixed_agents(self) -> None:
        text = TASK_PLANNING_SKILL.read_text(encoding="utf-8")
        self.assertIn("cowork-implement", text)
        self.assertIn("cowork-check", text)
        self.assertIn("Host Adapter", text)
        self.assertIn(".cowork-flow/run subagent init", text)
        self.assertIn("cowork_runtime_context_id", text)
        self.assertNotIn("spawn_agent", text)
        self.assertNotIn('fork_turns="none"', text)
        self.assertNotIn("subagent-driven-development", text)
        self.assertRegex(
            text,
            r"(?m)^> For formal fixed-agent work: create a runtime context with `\.cowork-flow/run subagent init`, "
            r"pass `cowork_runtime_context_id: <runtime_context_id>` through the active Host Adapter, "
            r"then dispatch `cowork-implement` or `cowork-check`\. Close the runtime context after verification\.$",
        )
        parallel_section = _section_between(text, "## Parallel Work", "## Self-Review")
        self.assertIn("`cowork-research`", parallel_section)
        self.assertIn("same batch before waiting for the first result", parallel_section)

    def test_task_planning_skill_documents_parallel_operations(self) -> None:
        text = TASK_PLANNING_SKILL.read_text(encoding="utf-8")
        parallel_section = _section_between(text, "## Parallel Work", "## Self-Review")
        required_markers = (
            "Execution strategy guide",
            "Do not require the user to predeclare parallel execution",
            "Every plan must state the execution strategy",
            "at least two independent research or planning questions",
            "host permissions and capability allow safe read-only dispatch",
            "default to sending 2-3 `cowork-research` children in the same batch before waiting for the first result",
            "main session alone merges",
            "dependency-ordered serial work or dependency-ordered parallel batches",
            "prerequisites",
            "same-batch members",
            "unique file ownership (`owned_paths` for implementation slices)",
            "expected outputs",
            "verification commands",
            "join point",
            "Shared read-only inputs, shared acceptance criteria, and one final integrated verification are not shared writes",
            "shared mutable files, helpers, generated outputs, or an unresolved behavior chain",
            "state the fallback reason",
            "same working tree only with disjoint owned paths",
            "do not auto-create branches or worktrees",
            "git worktree",
            "low-conflict slices",
            "Parallel work items",
            "final integrated verification",
        )
        for marker in required_markers:
            self.assertIn(marker, parallel_section, f"{marker} missing from Parallel Work")
        self.assertNotIn(
            "Use serial work when slices share files",
            parallel_section,
        )
        self.assertNotIn(
            "Use parallel low-conflict slices only when",
            parallel_section,
        )

        options = _section_between(
            text, "## Post-Approval Options", "## Parallel Work"
        )
        self.assertIn("Step-by-task progression", options)
        self.assertIn("Batch mode", options)
        self.assertIn("skills/batch-execution/SKILL.md", options)
        self.assertIn(
            "governs progression between tasks and human review gates",
            options,
        )
        self.assertIn(
            "does not require independent work inside one approved task to run serially",
            options,
        )

    def test_task_planning_skills_require_parallel_scope_fields(self) -> None:
        text = TASK_PLANNING_SKILL.read_text(encoding="utf-8")
        template = BASE_TEMPLATE.read_text(encoding="utf-8")
        english_template = EN_TEMPLATE.read_text(encoding="utf-8")
        for marker in (
            "executable scope",
            "acceptance criteria",
            "Task Briefs, Not Design Docs",
            "prevent implementation drift",
            "must not explain every possible option",
            "Tiny",
            "Normal",
            "High-risk",
            ".cowork-flow/templates/plan-template.md",
        ):
            self.assertIn(marker, text)
        for marker in (
            "**File Boundaries**",
            "**Key Symbols**",
            "**Implementation Notes**",
            "**Test Proof**",
            "**Completion Conditions**",
            "**Prohibited Drift**",
            "**Dispatch Decision**",
        ):
            self.assertIn(marker, english_template)
        for marker in (
            "**文件边界**",
            "**关键符号**",
            "**实现说明**",
            "**测试证明**",
            "**完成条件**",
            "**禁止漂移**",
            "**派发决策**",
        ):
            self.assertIn(marker, template)
        self.assertIn("must stop and report back", english_template)
        self.assertIn("停止并报告", template)

        parallel_section = _section_between(text, "## Parallel Work", "## Self-Review")
        for marker in (
            "dependency-ordered parallel batches",
            "file ownership",
            "`owned_paths`",
            "dependencies",
            "expected outputs",
            "verification commands",
            "join point",
            "shared mutable files",
            "not shared writes",
            "narrow the batch",
            "Use dependency-ordered parallel low-conflict slices when file ownership is clean",
            "Use worktree parallel when independent tasks may touch",
            "Parallel work items",
            "Do not require the user to predeclare parallel execution",
            "Every plan must state the execution strategy",
        ):
            self.assertIn(marker, parallel_section, f"{marker} missing from Parallel Work")
        self.assertNotIn("Use serial work when slices share files", text)
        self.assertNotRegex(text, r"[\u4e00-\u9fff]")
        self.assertEqual(
            [
                "File Boundaries",
                "Key Symbols",
                "Implementation Notes",
                "Test Proof",
                "Verification Command",
                "Completion Conditions",
                "Prohibited Drift",
            ],
            re.findall(
                r"\*\*(File Boundaries|Key Symbols|Implementation Notes|Test Proof|"
                r"Verification Command|Completion Conditions|Prohibited Drift)\*\*",
                english_template,
            ),
        )


if __name__ == "__main__":
    unittest.main()
