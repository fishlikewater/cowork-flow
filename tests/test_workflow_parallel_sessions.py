from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRESETS = ROOT / "presets"
LEGACY_DISPATCH = "COWORK_" + "DISPATCH_V1"
LEGACY_ACK = "COWORK_" + "ACK"
LEGACY_POST_ACK = "post" + "_ack_execution_grace_ms"
LEGACY_HARD = "DELEGATED_" + "HARD"
LEGACY_SOFT = "DELEGATED_" + "SOFT"
ENTRY_BOUNDARY = "entry" + "-boundary"


class WorkflowParallelSessionsTest(unittest.TestCase):
    def test_flow_authority_is_task_next_actions_skills_and_specs(self) -> None:
        self.assertFalse((ROOT / "template" / ".cowork-flow" / "workflow.md").exists())
        self.assertFalse((PRESETS / "zcode" / ".cowork-flow" / "workflow.md").exists())

        self.assertFalse((ROOT / "template" / ".cowork-flow" / "spec" / "runtime" / "skill-registry.json").exists())
        skill_ids = {
            path.parent.name
            for path in (ROOT / "template" / "skills").glob("*/SKILL.md")
        }
        for skill_id in ("brainstorming", "task-planning", "cowork-flow", "task-review", "batch-execution"):
            self.assertIn(skill_id, skill_ids)
        self.assertTrue((ROOT / "template" / "skills" / "party-mode" / "manifest.json").is_file())
        self.assertTrue((ROOT / "template" / "skills" / "runtime-health" / "manifest.json").is_file())
        self.assertEqual(
            [],
            [
                skill_id
                for skill_id in ("brainstorming", "task-planning", "cowork-flow", "task-review", "batch-execution")
                if not (ROOT / "template" / "skills" / skill_id / "manifest.json").is_file()
            ],
        )

        cowork_skill = (ROOT / "template" / "skills" / "cowork-flow" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("only public workflow router", cowork_skill)
        self.assertEqual(1, cowork_skill.count("only public workflow router"))
        self.assertIn("Skill command manifests", cowork_skill)
        self.assertIn("authoritative flow surfaces", cowork_skill)
        self.assertNotIn("Registry", cowork_skill)
        self.assertNotIn("spawn_agent", cowork_skill)
        self.assertNotIn("fork_turns=\"none\"", cowork_skill)

        dispatch = (ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md").read_text(encoding="utf-8")
        for marker in ("cowork-research", "cowork-implement", "cowork-check", "runtime context"):
            self.assertIn(marker, dispatch)
        self.assertNotIn(LEGACY_DISPATCH, dispatch)
        self.assertNotIn(LEGACY_ACK, dispatch)
        self.assertNotIn(LEGACY_POST_ACK, dispatch)

    def test_obsolete_cleanup_without_compatibility_period(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        host_assets = json.loads((ROOT / "template" / ".cowork-flow" / "spec" / "runtime" / "host-assets.json").read_text(encoding="utf-8"))

        self.assertIn("正式版旧资产清理", readme)
        self.assertIn("obsoleteFiles", json.dumps(host_assets, ensure_ascii=False))
        self.assertNotIn("兼容升级", readme)
        self.assertNotIn("兼容迁移", json.dumps(host_assets, ensure_ascii=False))

        obsolete_files = host_assets["syncPolicy"]["obsoleteFiles"]
        self.assertEqual(len(obsolete_files), len(set(obsolete_files)))
        self.assertEqual(
            [],
            [entry for entry in obsolete_files if (ROOT / "template" / entry).exists()],
        )


    def test_public_docs_do_not_teach_removed_task_subcommands(self) -> None:
        docs = [
            ROOT / "AGENTS.md",
            ROOT / "README.md",
            ROOT / "template" / "AGENTS.md",
        ]
        docs.extend((ROOT / "template" / "skills").glob("*/SKILL.md"))
        live_skills = ROOT / ".agents" / "skills"
        if live_skills.is_dir():
            docs.extend(live_skills.glob("*/SKILL.md"))

        removed_command_snippets = (
            "./.cowork-flow/run task create",
            "./.cowork-flow/run task start",
            "./.cowork-flow/run task review",
            "./.cowork-flow/run task complete",
            "./.cowork-flow/run task archive",
            "./.cowork-flow/run task init-context",
            "./.cowork-flow/run task add-context",
            "./.cowork-flow/run task add-planned-file",
            "./.cowork-flow/run task list",
            "./.cowork-flow/run task batch-",
        )
        for path in docs:
            with self.subTest(path=str(path.relative_to(ROOT))):
                text = path.read_text(encoding="utf-8")
                for snippet in removed_command_snippets:
                    self.assertNotIn(snippet, text)

        self.assertEqual(
            {"next"},
            {
                subcommand
                for path in docs
                for subcommand in re.findall(r"\./\.cowork-flow/run task ([a-z-]+)", path.read_text(encoding="utf-8"))
            },
        )

    def test_public_docs_describe_current_runtime_layout(self) -> None:
        # The runtime layering is internal implementation detail, so it lives in
        # docs/architecture.md rather than the README; the guard follows the
        # prose instead of pinning it to one file.
        docs = [
            ROOT / "README.md",
            ROOT / "docs" / "architecture.md",
        ]
        text = "".join(path.read_text(encoding="utf-8") for path in docs)
        required_markers = (
            "scripts/services/",
            "scripts/infra/storage/",
            "scripts/adapters/host/workflow_state_hook.py",
            "kernel 只解析状态事实和 action",
            "Skill 所有权由 manifest loader 注入",
        )
        stale_markers = (
            "scripts/application/",
            "scripts/common/storage/",
            "scripts/common/host/workflow_state_hook.py",
            "内核动作表推荐对应 Skill",
        )

        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in text],
        )
        self.assertEqual(
            [],
            [marker for marker in stale_markers if marker in text],
        )

    def test_workflow_state_templates_are_externalized(self) -> None:
        for path in (
            ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "workflow-state-templates.md",
        ):
            text = path.read_text(encoding="utf-8")
            self.assertIn("[workflow-state:no_task]", text)
            self.assertIn("[workflow-state:delegated_subtask]", text)
            self.assertIn("[workflow-state:planning]", text)
            self.assertIn("[workflow-state:in_progress]", text)
            self.assertIn("[workflow-state:review]", text)
            self.assertIn("[workflow-state:completed]", text)
            self.assertIn("runtime context", text)
            self.assertIn("UNKNOWN is not a delegated", text)
            self.assertNotIn(LEGACY_HARD, text)
            self.assertNotIn(LEGACY_SOFT, text)
            self.assertEqual(
                {"no_task", "delegated_subtask", "planning", "in_progress", "review", "completed"},
                set(re.findall(r"\[workflow-state:([a-z_]+)\]", text)),
            )

    def test_workflow_requires_runtime_context_dispatch_gate(self) -> None:
        required_markers = (
            "Runtime-context subagent dispatch",
            "cowork_runtime_context_id",
            ".cowork-flow/.runtime/subagents/<runtime_context_id>.json",
            ".cowork-flow/.runtime/sessions/subagent_<runtime_context_id>.json",
            "cowork_host_context_key",
            "subagent bind <runtime_context_id> <host_context_key>",
            "Verified binding is the formal dispatch acceptance event",
            "fail-closed subagent state",
        )
        for path in (
            ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md",
        ):
            text = path.read_text(encoding="utf-8")
            for marker in required_markers:
                self.assertIn(marker, text, f"{marker} missing from {path}")
            self.assertEqual(1, text.count("subagent bind <runtime_context_id> <host_context_key>"))
            self.assertGreater(
                text.index("Verified binding is the formal dispatch acceptance event"),
                text.index("subagent bind <runtime_context_id> <host_context_key>"),
            )

    def test_zcode_plugin_payload_does_not_vendor_project_assets(self) -> None:
        for relative_path in ("AGENTS.md", "CLAUDE.md", ".cowork-flow"):
            self.assertFalse((PRESETS / "zcode" / relative_path).exists(), relative_path)

    def test_zcode_plugin_payload_has_no_scaffold_directory(self) -> None:
        self.assertFalse((PRESETS / "zcode" / "scaffold").exists())

    def test_workflow_limits_generic_worker_to_advisory_work(self) -> None:
        required_markers = (
            "Formal dispatch uses `cowork-research`, `cowork-implement`, or `cowork-check`.",
            "Generic `worker`, `default`, or `explorer` dispatch is advisory only",
            "cannot satisfy formal Implement or Check completion",
        )
        for path in (
            ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md",
        ):
            text = path.read_text(encoding="utf-8")
            for marker in required_markers:
                self.assertIn(marker, text, f"{marker} missing from {path}")
            self.assertEqual(
                1,
                text.count("Formal dispatch uses `cowork-research`, `cowork-implement`, or `cowork-check`."),
            )
            self.assertGreater(
                text.index("cannot satisfy formal Implement or Check completion"),
                text.index("Generic `worker`, `default`, or `explorer` dispatch is advisory only"),
            )

    def test_party_mode_is_single_runtime_board_advisory_workflow(self) -> None:
        skill_text = (ROOT / "template" / "skills" / "party-mode" / "SKILL.md").read_text(encoding="utf-8")
        for marker in ("Party Mode", "runtime-controlled", "board APIs", "moderator"):
            self.assertIn(marker, skill_text)

        spec_markers = (
            "Party Mode discussion children are advisory leaf executors.",
            "communicate through the `party-v2` runtime board",
            "cannot mutate task status",
            "cannot satisfy formal Implement or Check completion",
            "The public `party-mode` skill delegates discussion state",
            "current-round board visibility",
            "schema validation",
            "drift warnings",
            "round limits",
            "final reports",
            "host-neutral next actions",
            "does not change the formal `cowork-*` dispatch protocol",
            "does not satisfy Implement or Check completion",
        )
        for path in (
            ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md",
        ):
            text = path.read_text(encoding="utf-8")
            for marker in spec_markers:
                self.assertIn(marker, text, f"{marker} missing from {path}")
            self.assertNotIn("party-mode-v2` entrypoint", text)
            self.assertNotIn("spawn_agent", text)
            self.assertNotIn("wait_agent", text)
            self.assertNotIn("close_agent", text)
            self.assertEqual(1, skill_text.count("runtime-controlled"))
            self.assertGreater(
                text.index("does not satisfy Implement or Check completion"),
                text.index("The public `party-mode` skill delegates discussion state"),
            )

    def test_workflow_requires_runtime_context_closeout(self) -> None:
        required_markers = (
            "Converge on the child result before acceptance",
            "the dispatch form (foreground or background)",
            "is host-determined.",
            "Confirm no stray running children with the adapter list primitive.",
            "Verify the child report by checking files, commands, and results",
            "close the child with the adapter cancel/close",
            ".cowork-flow/.runtime/sessions/<host_context_key>.json",
            ".cowork-flow/.runtime/sessions/subagent_<runtime_context_id>.json",
        )
        for path in (
            ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md",
        ):
            text = path.read_text(encoding="utf-8")
            for marker in required_markers:
                self.assertIn(marker, text, f"{marker} missing from {path}")
            self.assertGreater(
                text.index("Confirm no stray running children with the adapter list primitive."),
                text.index("Converge on the child result before acceptance"),
            )
            self.assertGreater(
                text.index("close the child with the adapter cancel/close"),
                text.index("Verify the child report by checking files, commands, and results"),
            )

        for path in (
            ROOT / "template" / ".cowork-flow" / "config.yaml",
        ):
            text = path.read_text(encoding="utf-8")
            self.assertIn("Formal subagent identity is runtime-context based", text)
            self.assertNotIn(LEGACY_POST_ACK, text)
            self.assertEqual(1, text.count("Formal subagent identity is runtime-context based"))

    def test_lifecycle_runtime_common_modules_exist_in_template(self) -> None:
        required_markers = {
            "services/lifecycle_checks.py": ("LifecycleCheckRunner", "Modified file not listed in implement.jsonl", "collect_changed_paths"),
            "infra/git_snapshot.py": ("collect_changed_files", "staged", "untracked"),
            "kernel/task_state.py": ("transition_blockers", "task next <task-dir> --run --intent review", "completed"),
            "adapters/review/test_intent.py": ("classify_test_content", "assert " + "True", "BLOCK_MARKERS"),
        }

        common_root = ROOT / "template" / ".cowork-flow" / "scripts"
        gates_dir = common_root / "common" / "gates"
        gate_sources = []
        if gates_dir.exists():
            gate_sources = [
                path
                for path in gates_dir.rglob("*")
                if path.is_file() and path.suffix in {".py", ".json"}
            ]
        self.assertEqual([], gate_sources)
        for file_name, markers in required_markers.items():
            template_text = (common_root / Path(file_name)).read_text(encoding="utf-8")

            for marker in markers:
                self.assertIn(marker, template_text)

    def test_closeout_contract_avoids_placeholder_commits(self) -> None:
        text = (ROOT / "template" / ".cowork-flow" / "spec" / "references" / "definition-of-done.md").read_text(encoding="utf-8")

        self.assertIn("git status --porcelain=v1 -uall", text)
        self.assertNotIn('commit "-"', text)
        self.assertNotIn('add-session --title "<title>" --commit "-"', text)
        self.assertNotIn("add_session", text)
        self.assertEqual(1, text.count("git status --porcelain=v1 -uall"))
        self.assertRegex(text, r"(?m)^\| G5 \| .*\| git status --porcelain=v1 -uall \|$")

    def test_add_session_and_workspace_journal_are_not_public_flow(self) -> None:
        docs = [
            ROOT / "README.md",
            ROOT / "template" / ".cowork-flow" / "scripts" / "run.py",
            ROOT / "src" / "commands" / "init.js",
            ROOT / "template" / ".cowork-flow" / "scripts" / "adapters" / "git" / "git_context.py",
        ]
        forbidden_markers = (
            "add-session",
            "add_session",
            "workspace journals",
            "Development Journal",
            "Workspace Index",
            "--mode record",
        )
        for path in docs:
            text = path.read_text(encoding="utf-8")
            self.assertEqual([], [marker for marker in forbidden_markers if marker in text], path)

        self.assertFalse((ROOT / "template" / ".cowork-flow" / "scripts" / "adapters" / "cli" / "add_session.py").exists())
        self.assertFalse((ROOT / "template" / ".cowork-flow" / "workspace" / "index.md").exists())

    def test_definition_of_done_uses_complete_git_status_snapshot(self) -> None:
        text = (
            ROOT
            / "template"
            / ".cowork-flow"
            / "spec"
            / "references"
            / "definition-of-done.md"
        ).read_text(encoding="utf-8")

        self.assertIn("git status --porcelain=v1 -uall", text)
        self.assertIn("staged, unstaged, and untracked", text)
        self.assertNotIn("git diff --name-only", text)
        self.assertRegex(
            text,
            r"(?m)^\| G5 \| Git status snapshot .*staged, unstaged, and untracked \| git status --porcelain=v1 -uall \|$",
        )
        self.assertGreater(
            text.index("git status --porcelain=v1 -uall"),
            text.index("staged, unstaged, and untracked"),
        )

    def test_local_bootstrap_files_match_template_when_present(self) -> None:
        local_root = ROOT / ".cowork-flow"
        mirrored_files = (
            Path("spec/runtime/contract-registry.json"),
            Path("spec/references/definition-of-done.md"),
            Path("spec/contracts/workflow-state-templates.md"),
        )
        missing_files = [
            str(relative_path)
            for relative_path in mirrored_files
            if not (local_root / relative_path).is_file()
        ]
        if missing_files:
            self.skipTest(
                "local bootstrap .cowork-flow files are absent: "
                + ", ".join(missing_files)
            )

        for relative_path in mirrored_files:
            local_text = (local_root / relative_path).read_text(encoding="utf-8")
            template_text = (
                ROOT / "template" / ".cowork-flow" / relative_path
            ).read_text(encoding="utf-8")
            self.assertEqual(template_text, local_text, str(relative_path))

    def test_runtime_rule_registry_assets_are_removed_from_template_spec(self) -> None:
        template_spec = ROOT / "template" / ".cowork-flow" / "spec"
        zcode_spec = (
            PRESETS
            / "zcode"
            / ".cowork-flow"
            / "spec"
        )
        self.assertFalse(zcode_spec.exists())
        for relative_path in (
            Path("runtime") / "rules.json",
            Path("schemas") / "rules.schema.json",
        ):
            self.assertFalse((template_spec / relative_path).exists(), str(relative_path))

    def test_public_tdd_skill_has_no_evidence_artifact_contract(self) -> None:
        tdd_text = (
            ROOT
            / "template"
            / "skills"
            / "test-first"
            / "SKILL.md"
        ).read_text(encoding="utf-8")

        self.assertIn("red-green-refactor", tdd_text)
        self.assertIn("Red test before implementation", tdd_text)
        self.assertIn("Do not modify production code before the red test", tdd_text)
        self.assertIn("Tests added after implementation are regression tests", tdd_text)
        self.assertIn("If red-first is skipped", tdd_text)
        self.assertIn("Do not write TDD evidence objects", tdd_text)

        manifest = json.loads((
            ROOT
            / "template"
            / "skills"
            / "test-first"
            / "manifest.json"
        ).read_text(encoding="utf-8"))
        self.assertNotIn("actions", manifest)
        self.assertNotIn("commands", manifest)
        self.assertEqual(["*"], manifest["context"][0]["devTypes"])
        self.assertNotIn("pathPatterns", manifest["context"][0])
        self.assertIn("context-only red-green guide", manifest["context"][0]["reason"])

        for forbidden in (
            "redExitCode",
            "greenExitCode",
            'type: "tdd"',
            "tdd_exemption",
            "TDD Evidence Runtime",
        ):
            self.assertNotIn(forbidden, tdd_text)

    def test_spec_maintenance_skill_preserves_update_checklist(self) -> None:
        required_markers = (
            "Choose Location",
            "`backend/` or `frontend/`",
            "`guides/`",
            "State the trigger and scope",
            "Show the contract or command shape",
            "Include good/bad cases when useful",
            "State tests or checks that protect the behavior",
            "Update the matching `index.md`",
            "duplicate guidance",
            "stale wording",
        )
        skill_text = (
            ROOT
            / "template"
            / "skills"
            / "spec-sync"
            / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in skill_text],
        )

    def test_cowork_flow_skill_routes_without_copying_agent_protocol(self) -> None:
        text = (
            ROOT / "template" / "skills" / "cowork-flow" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("only public workflow router", text)
        self.assertIn("./.cowork-flow/run task next --json", text)
        self.assertIn("allowedOperations", text)
        self.assertIn("recommendedSkill", text)
        self.assertIn("Runtime Gates carry hard enforcement", text)
        self.assertNotIn(".cowork-flow/run subagent init", text)
        self.assertNotIn("cowork_host_context_key", text)
        self.assertNotIn("adapter wait/list/cancel primitives", text)
        self.assertEqual(1, text.count("./.cowork-flow/run task next --json"))
        self.assertEqual(
            {"next"},
            set(re.findall(r"\./\.cowork-flow/run task ([a-z-]+)", text)),
        )

    def test_cowork_flow_skill_defaults_to_background_dispatch(self) -> None:
        skill_text = re.sub(
            r"\s+",
            " ",
            (ROOT / "template" / "skills" / "cowork-flow" / "SKILL.md").read_text(encoding="utf-8"),
        )
        self.assertIn("Default to background dispatch when the host supports it", skill_text)
        self.assertIn(
            "Fall back to foreground dispatch only when the host lacks background mode",
            skill_text,
        )
        self.assertNotIn("Use foreground dispatch for short work", skill_text)

        dispatch_text = re.sub(
            r"\s+",
            " ",
            (
                ROOT / "template" / ".cowork-flow" / "spec" / "contracts" / "subagent-dispatch.md"
            ).read_text(encoding="utf-8"),
        )
        self.assertIn(
            "`parallelizable=false` only means there is no concurrent sibling context",
            dispatch_text,
        )
        self.assertIn(
            "does not instruct the orchestrator to force foreground dispatch",
            dispatch_text,
        )

    def test_cowork_flow_skill_does_not_copy_parallel_session_model(self) -> None:
        text = (
            ROOT / "template" / "skills" / "cowork-flow" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertNotIn("parallel sessions", text)
        self.assertNotIn("separate `git worktree`", text)
        self.assertNotIn("low-conflict slices", text)
        self.assertNotIn("final integrated verification", text)
        self.assertEqual(
            ["task-planning"],
            sorted(
                path.parent.name
                for path in (ROOT / "template" / "skills").glob("*/SKILL.md")
                if "git worktree" in path.read_text(encoding="utf-8")
            ),
        )

    def test_entry_boundary_skill_is_removed(self) -> None:
        self.assertFalse((ROOT / "template" / "skills" / ENTRY_BOUNDARY / "SKILL.md").exists())

    def test_doctor_subagent_safety_matches_runtime_context_model(self) -> None:
        doctor = ROOT / "template" / "skills" / "runtime-health" / "scripts" / "doctor.py"
        text = doctor.read_text(encoding="utf-8")
        self.assertIn("check_distribution", text)
        self.assertIn("action_owners", text)
        self.assertIn("workflow-state-templates.md", text)
        self.assertEqual(
            [],
            [
                marker
                for marker in ("party_mode_v2", "common/gates", "skill-registry", "rules.json")
                if marker in text
            ],
        )
        self.assertGreater(text.index("action_owners(repo_root)"), text.index("def check_distribution"))

    def test_template_does_not_ship_standalone_workflow_authority(self) -> None:
        self.assertFalse((ROOT / "template" / ".cowork-flow" / "workflow.md").exists())
        self.assertFalse((PRESETS / "zcode" / ".cowork-flow" / "workflow.md").exists())


class WorkflowDelegationTextTest(unittest.TestCase):
    def _skill_text(self) -> str:
        text = (
            ROOT / "template" / "skills" / "cowork-flow" / "SKILL.md"
        ).read_text(encoding="utf-8")
        return " ".join(text.split())

    def test_delegation_names_slice_ownership_and_a_single_review_receipt(self) -> None:
        flat = self._skill_text()
        self.assertIn("including the slice's `owned_paths`", flat)
        self.assertIn("exactly one `cowork-check` records the review receipt", flat)
        self.assertIn("stay off every open child's ground", flat)
        self.assertIn("close every open implement context", flat)

    def test_delegation_dispatches_ready_implement_slices_before_waiting(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "approved plan has ready independent implement slices",
            "host background capability is `native` or `shim`",
            "dispatch one `cowork-implement` per slice in the same batch before waiting for the first child",
            "register each slice's disjoint `owned_paths` for the task before parallel execution",
            "Shared final verification is not a dependency",
            "`parallelizable=false` on the first child does not disable parallel dispatch",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_distinguishes_dispatch_hint_from_child_identity(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "`<codex-dispatch-mode>` is a workflow hint, not proof that this session is a child",
            "only a bound runtime context or `<workflow-state status=\"delegated_subtask\">` establishes child identity",
            "main session in `in_progress` or `review`",
            "a `sub-agent` hint is not permission to skip dispatch or implement the slices directly",
            "create each `cowork-implement` runtime context and dispatch the ready batch",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_requires_verified_convergence_and_reports_downgrades(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "`experimental` or unsupported host stays serial by default",
            "Do not treat slice conflicts, insufficient host capacity, exceeded authorization, failed binding, or incomplete child output as success",
            "keep conflicting or dependent work serial and report the downgrade reason",
            "Unlock dependent slices only after their prerequisites are verified",
            "verify each child's binding, owned files, commands, and results before accepting output",
            "Report actual assignments, downgrade reasons, and failed or unverified items",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_forbids_same_worktree_writes_while_children_run(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "never edit the same tracked worktree while an implement child is open",
            "main session may do only non-overlapping read-only work",
            "no current-tree git writes or lifecycle transitions",
            "do not start other tasks",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_assigns_unique_verification_owners_without_merging_required_commands(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "extract every required verification command from the approved plan",
            "existing trustworthy result from the same task, change version, and execution conditions",
            "Assign exactly one executor to each required command",
            "multiple acceptance criteria may share one result",
            "different commands, entrypoints, arguments, platforms, working directories, runtimes, or other material conditions stay distinct",
            "even when one suite includes the same files as another",
            "If no trustworthy result exists, designate its single executor before execution",
            "preferring the responsible specialist for read-only checks",
            "the main session is the executor for workspace-writing integration commands",
            "before freezing the review surface",
            "checking that the tracked version stays unchanged",
            "`task-review` for reuse, supplemental-run, and block decisions",
            "does not define an automatic command parser, cache, or scheduler",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_reuses_trustworthy_results_without_impersonating_execution(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "the executor or main session shares its original raw-output location and execution conditions with specialists and final review",
            "neither specialist review nor final review reruns that command without a `task-review` rerun reason",
            "Specialists and final review verify provenance from the raw output and relevant test assertions",
            "Citing a shared result never makes the citing context its executor",
            "responsible for execution, only verifies the source result, or independently seeks counterexamples",
            "If a specialist depends on an unfinished shared result, it inspects source and counterexamples first, then verifies the result after convergence",
            "rather than rerunning, waiting on another child, or dispatching another child",
            "Unverified gaps require supplemental evidence or an explicit block, never a silent skip",
            "Whenever two or more read-only slices run in the same batch, only the designated executor may run a required command",
            "every other assignment must explicitly say not to execute that command",
            "Non-executor slices must not rerun a command assigned to another context, even for corroboration or a second sample",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )

    def test_delegation_keeps_main_session_as_coordinator_and_single_signer(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "does not become a third full-suite runner duplicating specialist execution",
            "it verifies bindings, worktree state, coverage, and raw output, and owns closure",
            "exactly one `cowork-check` records the review receipt",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )
        self.assertEqual(
            1,
            flat.count("exactly one `cowork-check` records the review receipt"),
        )

    def test_delegation_requires_an_independently_dispatched_checker(self) -> None:
        flat = self._skill_text()
        required_markers = (
            "Independent checker dispatch",
            "dispatches an independent `cowork-check` subagent",
            "that child binds the context and alone runs `subagent check-review`",
            "must not bind itself as the checker or sign on its behalf",
            "Skipping specialist research on a single-dimension task never skips this independent checker dispatch",
            "it does not automatically prove dispatch origin",
        )
        self.assertEqual(
            [],
            [marker for marker in required_markers if marker not in flat],
        )
