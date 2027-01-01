from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "template" / ".cowork-flow" / "scripts"
SERVER_PATH = SCRIPTS / "adapters" / "mcp" / "state_server.py"

BASE_SPEC_FILES = frozenset(
    {
        "AGENTS.md",
        ".cowork-flow/spec/guides/index.md",
        ".cowork-flow/spec/guides/pre-implementation-checklist.md",
        ".agents/skills/cowork-flow/SKILL.md",
        ".agents/skills/spec-sync/SKILL.md",
        ".agents/skills/test-first/SKILL.md",
    }
)


def _load_module():
    # Mirror the direct-script execution context: sys.path[0] is the
    # script's own directory, where _bootstrap.py lives.
    if str(SERVER_PATH.parent) not in sys.path:
        sys.path.insert(0, str(SERVER_PATH.parent))
    spec = importlib.util.spec_from_file_location(
        "mcp_state_server_under_test", SERVER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_project(root: Path) -> Path:
    task_dir = root / ".cowork-flow" / "tasks" / "08-29-demo"
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(
        json.dumps(
            {
                "status": "in_progress",
                "title": "Demo",
                "assignee": "zhangxiang",
                "executor": "ci-bot",
                "dev_type": "backend",
                "meta": {"planFile": ".cowork-flow/plans/demo.md"},
            }
        ),
        encoding="utf-8",
    )
    anchor = (
        "# Decision Anchor\n\n"
        "## 目标\n\n"
        "Serve facts over MCP.\n\n"
        "## 验收标准\n\n"
        "- [ ] AC-001: read-only tools work\n\n"
        "## 被拒方案\n\n"
        "- **方案B（写工具）**: 拒绝——只读立场\n"
    )
    (task_dir / "decision-anchor.md").write_text(anchor, encoding="utf-8")
    (task_dir / "implement.jsonl").write_text(
        "\n".join(
            (
                json.dumps({"file": "src/demo.py", "reason": "main change"}),
                json.dumps(
                    {
                        "file": "src/planned.py",
                        "reason": "new module",
                        "type": "planned-file",
                    }
                ),
                json.dumps({"file": "src/", "reason": "directory context", "type": "directory"}),
            )
        )
        + "\n",
        encoding="utf-8",
    )
    sessions = root / ".cowork-flow" / ".runtime" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "zcode_probe.json").write_text(
        json.dumps({"active_task_path": ".cowork-flow/tasks/08-29-demo"}),
        encoding="utf-8",
    )
    return task_dir


class HandleRequestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.module = _load_module()

    def test_initialize_echoes_client_protocol_version(self) -> None:
        response = self.module.handle_request(
            Path("/tmp"),
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "clientInfo": {"name": "probe"},
                },
            },
        )
        self.assertEqual(1, response["id"])
        self.assertEqual("2024-11-05", response["result"]["protocolVersion"])
        self.assertEqual(
            "cowork-flow-facts", response["result"]["serverInfo"]["name"]
        )
        self.assertIn("tools", response["result"]["capabilities"])

    def test_tools_list_declares_four_read_only_tools(self) -> None:
        response = self.module.handle_request(
            Path("/tmp"), {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
        )
        names = [tool["name"] for tool in response["result"]["tools"]]
        self.assertEqual(
            ["task_state", "task_list", "task_specs", "task_scope"], names
        )
        for tool in response["result"]["tools"]:
            self.assertIn("inputSchema", tool)

    def test_tools_call_task_scope_summary_excludes_directory_entries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            response = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "task_scope",
                        "arguments": {"task": "08-29-demo"},
                    },
                },
            )

        payload = json.loads(response["result"]["content"][0]["text"])
        # Directory entries are context, not authorization: they must not
        # appear in the file-scope whitelist.
        self.assertEqual(
            ["src/demo.py", "src/planned.py"],
            [entry["file"] for entry in payload["whitelist"]],
        )
        self.assertEqual(2, payload["count"])

    def test_tools_call_task_scope_verdict_per_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            inside = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {
                        "name": "task_scope",
                        "arguments": {"task": "08-29-demo", "path": "src/demo.py"},
                    },
                },
            )
            outside = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "task_scope",
                        "arguments": {
                            "task": "08-29-demo",
                            "path": "./src/other.py",
                        },
                    },
                },
            )

        inside_payload = json.loads(inside["result"]["content"][0]["text"])
        self.assertTrue(inside_payload["inScope"])
        self.assertEqual("file", inside_payload["matched"]["type"])
        outside_payload = json.loads(outside["result"]["content"][0]["text"])
        self.assertFalse(outside_payload["inScope"])
        self.assertIsNone(outside_payload["matched"])

    def test_tools_call_task_specs_dispatches_by_dev_type(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            response = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {
                        "name": "task_specs",
                        "arguments": {"task": "08-29-demo"},
                    },
                },
            )

        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual("backend", payload["devType"])
        spec_files = [entry["file"] for entry in payload["specs"]]
        self.assertIn("AGENTS.md", spec_files)
        self.assertIn(".cowork-flow/spec/backend/index.md", spec_files)
        self.assertNotIn(".cowork-flow/spec/frontend/index.md", spec_files)

    def test_tools_call_task_specs_degrades_without_dev_type(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)
            task_json = root / ".cowork-flow" / "tasks" / "08-29-demo" / "task.json"
            task = json.loads(task_json.read_text(encoding="utf-8"))
            task["dev_type"] = None
            task_json.write_text(json.dumps(task), encoding="utf-8")

            response = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {
                        "name": "task_specs",
                        "arguments": {"task": "08-29-demo"},
                    },
                },
            )

        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertIsNone(payload["devType"])
        spec_files = [entry["file"] for entry in payload["specs"]]
        self.assertIn("AGENTS.md", spec_files)
        self.assertNotIn(".cowork-flow/spec/backend/index.md", spec_files)
        self.assertEqual(BASE_SPEC_FILES, set(spec_files))

    def test_tools_call_task_specs_malformed_dev_type_degrades(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)
            task_json = root / ".cowork-flow" / "tasks" / "08-29-demo" / "task.json"
            task = json.loads(task_json.read_text(encoding="utf-8"))
            task["dev_type"] = 123
            task_json.write_text(json.dumps(task), encoding="utf-8")

            response = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "task_specs",
                        "arguments": {"task": "08-29-demo"},
                    },
                },
            )

        # Normal result: no isError member (rather than an error ride).
        self.assertNotIn("isError", response["result"])
        payload = json.loads(response["result"]["content"][0]["text"])
        spec_files = [entry["file"] for entry in payload["specs"]]
        self.assertIn("AGENTS.md", spec_files)
        self.assertNotIn(".cowork-flow/spec/backend/index.md", spec_files)
        self.assertEqual(BASE_SPEC_FILES, set(spec_files))

    def test_tools_call_task_scope_rejects_outside_repo(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)
            outside = root.parent / "elsewhere"
            outside.mkdir(exist_ok=True)
            target = outside / "task.json"
            target.write_text('{"status": "in_progress"}', encoding="utf-8")
            (outside / "implement.jsonl").write_text(
                '{"file": "secret.py", "reason": "leak"}\n', encoding="utf-8"
            )

            relative_escape = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "task_scope",
                        "arguments": {"task": "../elsewhere"},
                    },
                },
            )
            absolute_escape = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 12,
                    "method": "tools/call",
                    "params": {
                        "name": "task_scope",
                        "arguments": {"task": str(outside)},
                    },
                },
            )

        for response in (relative_escape, absolute_escape):
            self.assertTrue(response["result"]["isError"])
            self.assertIn(
                "task-outside-repo",
                response["result"]["content"][0]["text"],
            )
            self.assertEqual(
                "ValueError: task-outside-repo",
                response["result"]["content"][0]["text"],
            )

    def test_notification_without_id_not_answered(self) -> None:
        for method in ("initialize", "ping", "tools/list", "tools/call"):
            response = self.module.handle_request(
                Path("/tmp"),
                {"jsonrpc": "2.0", "method": method},
            )
            self.assertIsNone(response, f"{method} notification must not respond")

    def test_tools_call_task_state_returns_fact_view(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            response = self.module.handle_request(
                root,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "task_state",
                        "arguments": {"task": "08-29-demo"},
                    },
                },
            )

        self.assertNotIn("error", response)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual("in_progress", payload["task"]["status"])
        self.assertEqual("ci-bot", payload["task"]["executor"])
        self.assertTrue(payload["decisionAnchor"]["exists"])
        self.assertEqual(1, len(payload["decisionAnchor"]["acceptanceCriteria"]))
        self.assertEqual(["方案B（写工具）"], payload["decisionAnchor"]["rejectedOptions"])
        self.assertEqual([], payload["evidenceFreshness"])

    def test_tools_call_unknown_task_reports_is_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            response = self.module.handle_request(
                Path(temp_dir),
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "task_state",
                        "arguments": {"task": "08-29-missing"},
                    },
                },
            )
        self.assertTrue(response["result"]["isError"])
        self.assertIn("ValueError", response["result"]["content"][0]["text"])
        self.assertRegex(
            response["result"]["content"][0]["text"],
            r"^ValueError: task\.json not found under .*08-29-missing$",
        )

    def test_unknown_method_returns_rpc_error_and_notifications_stay_silent(self) -> None:
        error = self.module.handle_request(
            Path("/tmp"), {"jsonrpc": "2.0", "id": 5, "method": "resources/list"}
        )
        self.assertEqual(-32601, error["error"]["code"])

        notification = self.module.handle_request(
            Path("/tmp"),
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        self.assertIsNone(notification)


class IdentityGateTest(unittest.TestCase):
    """Implicit resolution (no explicit `task` argument) must never present a
    process-fallback or missing identity as "the current task" — the MCP
    caller's own trusted session identity is the only implicit authority."""

    def setUp(self) -> None:
        self.module = _load_module()

    def _call(self, root: Path, request_id: int, name: str, arguments: dict):
        return self.module.handle_request(
            root,
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )

    def test_task_state_implicit_untrusted_identity_returns_no_active_task(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            with patch.dict(
                os.environ, {"ZCODE_PROCESS_LABEL": "probe"}, clear=True
            ):
                response = self._call(root, 20, "task_state", {})

        self.assertNotIn("isError", response["result"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertIsNone(payload["task"])
        self.assertIn("no-active-task", payload["reason"])
        self.assertIn("identity-untrusted", payload["reason"])
        self.assertEqual(
            "no-active-task (identity-untrusted: process_fallback)",
            payload["reason"],
        )

    def test_task_state_implicit_trusted_identity_resolves_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            with patch.dict(
                os.environ, {"ZCODE_SESSION_ID": "probe"}, clear=True
            ):
                response = self._call(root, 21, "task_state", {})

        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual("in_progress", payload["task"]["status"])

    def test_task_state_explicit_task_ignores_untrusted_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            with patch.dict(
                os.environ, {"ZCODE_PROCESS_LABEL": "probe"}, clear=True
            ):
                response = self._call(
                    root, 22, "task_state", {"task": "08-29-demo"}
                )

        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual("in_progress", payload["task"]["status"])

    def test_task_scope_implicit_untrusted_identity_is_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            with patch.dict(
                os.environ, {"ZCODE_PROCESS_LABEL": "probe"}, clear=True
            ):
                response = self._call(root, 23, "task_scope", {})

        self.assertTrue(response["result"]["isError"])
        self.assertIn(
            "no-active-task", response["result"]["content"][0]["text"]
        )
        self.assertIn(
            "identity-untrusted", response["result"]["content"][0]["text"]
        )
        self.assertEqual(
            "ValueError: no-active-task (identity-untrusted: process_fallback)",
            response["result"]["content"][0]["text"],
        )

    def test_task_list_active_only_marked_for_trusted_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)

            with patch.dict(os.environ, {}, clear=True):
                anonymous = self._call(root, 24, "task_list", {})
            with patch.dict(
                os.environ, {"ZCODE_PROCESS_LABEL": "probe"}, clear=True
            ):
                fallback = self._call(root, 25, "task_list", {})
            with patch.dict(
                os.environ, {"ZCODE_SESSION_ID": "probe"}, clear=True
            ):
                trusted = self._call(root, 26, "task_list", {})

        for label, response in (
            ("anonymous", anonymous),
            ("process-fallback", fallback),
        ):
            payload = json.loads(response["result"]["content"][0]["text"])
            self.assertEqual(
                [],
                [
                    record
                    for record in payload["tasks"]
                    if record.get("active")
                ],
                f"{label} identity must not mark any record active",
            )
        payload = json.loads(trusted["result"]["content"][0]["text"])
        self.assertEqual(
            ["08-29-demo"],
            [
                record["name"]
                for record in payload["tasks"]
                if record.get("active")
            ],
        )


class StdioSessionTest(unittest.TestCase):
    def test_end_to_end_spawn_conversation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_project(root)
            env = {
                **os.environ,
                "PYTHONPATH": str(SCRIPTS),
            }
            requests = "\n".join(
                (
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "initialize",
                            "params": {"protocolVersion": "2025-06-18"},
                        }
                    ),
                    json.dumps(
                        {"jsonrpc": "2.0", "method": "notifications/initialized"}
                    ),
                    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "task_list", "arguments": {}},
                        }
                    ),
                    json.dumps({"jsonrpc": "2.0", "id": 4, "method": "ping"}),
                )
            )
            result = subprocess.run(
                [sys.executable, str(SERVER_PATH)],
                input=requests,
                text=True,
                encoding="utf-8",
                capture_output=True,
                cwd=root,
                env=env,
                timeout=30,
            )

        self.assertEqual(0, result.returncode, result.stderr)
        replies = [
            json.loads(line)
            for line in result.stdout.splitlines()
            if line.strip()
        ]
        # The notification must not produce a reply: 4 requests -> 4 replies.
        self.assertEqual(4, len(replies))
        self.assertEqual("2025-06-18", replies[0]["result"]["protocolVersion"])
        names = [tool["name"] for tool in replies[1]["result"]["tools"]]
        self.assertEqual(
            ["task_state", "task_list", "task_specs", "task_scope"], names
        )
        listing = json.loads(replies[2]["result"]["content"][0]["text"])
        self.assertEqual(1, listing["count"])
        self.assertEqual("08-29-demo", listing["tasks"][0]["name"])
        self.assertNotIn("evidenceFreshness", listing["tasks"][0])
        self.assertEqual({}, replies[3]["result"])


if __name__ == "__main__":
    unittest.main()
