from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO / "template" / ".cowork-flow" / "scripts"
RUN_PY = SCRIPTS_DIR / "run.py"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from adapters.cli import board as board_cli  # noqa: E402
from adapters.cli import board_server  # noqa: E402
from adapters.mcp.state_server import handle_request  # noqa: E402


MALICIOUS_TITLE = "</script><img onerror=alert(1)>测试标题"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _make_project(tmp: Path) -> Path:
    """A minimal cowork-flow project with one active + one archived task."""
    repo = tmp / "demo"
    tasks = repo / ".cowork-flow" / "tasks"
    (tasks / "archive" / "2026-11").mkdir(parents=True)
    _git(repo, "init")
    _git(repo, "config", "user.name", "tester")
    _git(repo, "config", "user.email", "tester@example.com")

    (tasks / "12-03-live").mkdir()
    (tasks / "12-03-live" / "task.json").write_text(
        json.dumps(
            {
                "id": "12-03-live",
                "name": "12-03-live",
                "title": MALICIOUS_TITLE,
                "status": "in_progress",
                "assignee": "alice",
                "createdAt": "2026-12-03",
                "completedAt": None,
                "meta": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tasks / "12-03-live" / "decision-anchor.md").write_text(
        "## 目标\n\n演示。\n\n## 验收标准\n\n- [ ] AC-001: 待完成\n",
        encoding="utf-8",
    )
    (tasks / "archive" / "2026-11" / "11-20-done").mkdir()
    (tasks / "archive" / "2026-11" / "11-20-done" / "task.json").write_text(
        json.dumps(
            {
                "id": "11-20-done",
                "name": "11-20-done",
                "title": "已完成任务",
                "status": "completed",
                "assignee": "alice",
                "createdAt": "2026-11-20",
                "completedAt": "2026-11-21",
                "meta": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "baseline")
    return repo


def _make_multi_project(tmp: Path) -> Path:
    """Two active tasks: one lease-conflicted, one blocked by it, plus a
    `.developer` file so `--mine` has a success path to exercise."""
    repo = Path(tmp) / "multi"
    tasks = repo / ".cowork-flow" / "tasks"
    (tasks / "12-03-alpha").mkdir(parents=True)
    (tasks / "12-03-alpha" / "task.json").write_text(
        json.dumps(
            {
                "id": "12-03-alpha",
                "name": "12-03-alpha",
                "title": "被依赖的 Alpha",
                "status": "in_progress",
                "assignee": "alice",
                "createdAt": "2026-12-03",
                "completedAt": None,
                "meta": {"lease": {"executor": "s1", "branch": "feat/other", "head": "abc", "at": "2026-12-03T00:00:00Z"}},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tasks / "12-03-alpha" / "decision-anchor.md").write_text(
        "## 目标\n\nAlpha。\n\n## 验收标准\n\n- [ ] AC-001: 待完成\n",
        encoding="utf-8",
    )
    (tasks / "12-03-beta").mkdir()
    (tasks / "12-03-beta" / "task.json").write_text(
        json.dumps(
            {
                "id": "12-03-beta",
                "name": "12-03-beta",
                "title": "被阻断的 Beta",
                "status": "planning",
                "assignee": "bob",
                "createdAt": "2026-12-03",
                "completedAt": None,
                "dependsOn": ["12-03-alpha"],
                "meta": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tasks / "12-03-beta" / "decision-anchor.md").write_text(
        "## 目标\n\nBeta。\n\n## 验收标准\n\n- [ ] AC-001: 待完成\n",
        encoding="utf-8",
    )
    (repo / ".cowork-flow" / ".developer").write_text("name=alice\n", encoding="utf-8")
    # A real git repo gives the lease check a current branch to differ from
    # the recorded "feat/other"; headless checkouts degrade to no-conflict.
    _git(repo, "init")
    _git(repo, "config", "user.name", "tester")
    _git(repo, "config", "user.email", "tester@example.com")
    (repo / "README.md").write_text("# demo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return repo


def _run_board(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(RUN_PY), "board", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def _tree(root: Path) -> set[str]:
    return {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and ".git" not in p.parts
    }


class BoardCliTests(unittest.TestCase):
    def test_state_mcp_json_board_and_terminal_agree_on_evidence_freshness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))
            target = repo / "test_demo.py"
            target.write_bytes(b"after verification")
            baseline = hashlib.sha256(b"at verification").hexdigest()
            records = [
                {"ac": "AC-001", "kind": "test", "ref": "test_demo.py::one", "baselineFingerprint": baseline},
                {"ac": "AC-001", "kind": "test", "ref": "test_demo.py::two", "baselineFingerprint": baseline},
                {"ac": "AC-001", "kind": "test", "ref": "test_demo.py::legacy"},
            ]
            tasks = repo / ".cowork-flow" / "tasks"
            archived = tasks / "archive" / "2026-11" / "11-20-done"
            (tasks / "12-03-live" / "evidence.jsonl").write_text(
                "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
            )
            (archived / "evidence.jsonl").write_text(
                json.dumps({**records[0], "ref": "missing.py::archived"}) + "\n", encoding="utf-8"
            )
            state_run = subprocess.run(
                [sys.executable, str(RUN_PY), "state", "12-03-live", "--json"],
                cwd=repo, capture_output=True, text=True, encoding="utf-8", timeout=120,
            )
            self.assertEqual(0, state_run.returncode, state_run.stderr)
            board_run = _run_board(repo, "--json")
            self.assertEqual(0, board_run.returncode, board_run.stderr)
            terminal = _run_board(repo)
            self.assertEqual(0, terminal.returncode, terminal.stderr)
            response = handle_request(repo, {
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "task_state", "arguments": {"task": "12-03-live"}},
            })

        state = json.loads(state_run.stdout)
        mcp = json.loads(response["result"]["content"][0]["text"])
        board = json.loads(board_run.stdout)
        freshness = state["evidenceFreshness"]
        self.assertEqual(["modified", "modified", "undetermined"], [entry["status"] for entry in freshness])
        self.assertEqual([record["ref"] for record in records], [entry["ref"] for entry in freshness])
        self.assertEqual(mcp["evidenceFreshness"], freshness)
        self.assertEqual(board["active"][0]["evidence"]["freshness"], freshness)
        self.assertEqual("missing", board["archived"][0]["evidence"]["freshness"][0]["status"])
        clean_terminal = re.sub(r"\x1b\[[0-9;]*m", "", terminal.stdout)
        self.assertRegex(clean_terminal, r"证据 1/1[^\n]*modified 2[^\n]*undetermined 1")
        self.assertRegex(clean_terminal, r"11-20-done[^\n]*missing 1")
        self.assertNotIn("unchanged 0", clean_terminal)

    def test_cli_json_and_terminal_render_across_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))

            json_run = _run_board(repo, "--json")
            self.assertEqual(json_run.returncode, 0, json_run.stderr)
            payload = json.loads(json_run.stdout)
            self.assertEqual(payload["schemaVersion"], 1)
            self.assertEqual(payload["summary"]["activeCount"], 1)
            self.assertEqual(payload["active"][0]["title"], MALICIOUS_TITLE)
            self.assertEqual(payload["archived"][0]["name"], "11-20-done")

            archive_zero = json.loads(_run_board(repo, "--json", "--archive", "0").stdout)
            self.assertEqual(archive_zero["archived"], [])
            archive_all = json.loads(_run_board(repo, "--json", "--archive", "all").stdout)
            self.assertEqual(len(archive_all["archived"]), 1)

            status_run = json.loads(
                _run_board(repo, "--json", "--status", "completed").stdout
            )
            self.assertEqual(status_run["active"], [])

            terminal = _run_board(repo)
            self.assertEqual(terminal.returncode, 0, terminal.stderr)
            self.assertIn("12-03-live", terminal.stdout)
            self.assertIn("AC 0/1", terminal.stdout)
            self.assertIn("11-20-done", terminal.stdout)
            self.assertIn("只读视图", terminal.stdout)

    def test_empty_project_renders_and_mine_without_developer_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "empty"
            (repo / ".cowork-flow" / "tasks").mkdir(parents=True)
            empty = _run_board(repo)
            self.assertEqual(empty.returncode, 0, empty.stderr)
            self.assertIn("没有活动任务", empty.stdout)
            empty_json = json.loads(_run_board(repo, "--json").stdout)
            self.assertEqual(empty_json["active"], [])

            mine = _run_board(repo, "--mine")
            self.assertNotEqual(mine.returncode, 0)
            self.assertIn("开发者", mine.stderr)

    def test_html_export_toolbar_git_hygiene_xss_and_open_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))
            before = _tree(repo / ".cowork-flow")

            export = _run_board(repo, "--html")
            self.assertEqual(export.returncode, 0, export.stderr)
            default_path = repo / ".cowork-flow" / ".runtime" / "board.html"
            self.assertTrue(default_path.is_file())

            # The runtime self-ignore keeps the working tree clean: per-file
            # status may only show the self-ignore file itself (doctor's
            # runtime-hygiene rule filters it the same way); board.html and
            # any future snapshot must stay ignored.
            status = subprocess.run(
                ["git", "status", "--porcelain", "-uall"],
                cwd=repo,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(
                status.stdout.strip().splitlines(),
                ["?? .cowork-flow/.runtime/.gitignore"],
                status.stdout,
            )

            html = default_path.read_text(encoding="utf-8")
            for control_id in (
                "btn-refresh", "btn-auto", "btn-copy-cmd", "btn-expand",
                "btn-collapse", "btn-reset", "btn-theme", "btn-copy-json",
                "btn-download-json", "filter-q", "filter-status",
                "filter-assignee", "filter-conflict",
            ):
                self.assertIn(f'id="{control_id}"', html)
            self.assertNotIn('data-live="1"', html)  # offline export is not live
            self.assertNotIn("http://", html.split("<style>")[1].split("</style>")[0])
            self.assertIn("api/board", html)
            self.assertIn("location.reload", html)

            match = re.search(
                r'<script id="board-data" type="application/json">\n(.*?)\n</script>',
                html,
                re.DOTALL,
            )
            self.assertIsNotNone(match, "board-data script element missing")
            data_text = match.group(1)
            # Both escapes are load-bearing individually: dropping either one
            # must turn this test red (review round 1 mutation finding).
            self.assertIn("\\u003c", data_text)
            self.assertIn("\\u003e", data_text)
            # The escaped payload never carries the raw closing-tag sequence.
            self.assertNotIn("</script>", data_text)
            restored = json.loads(data_text)
            self.assertEqual(restored["active"][0]["title"], MALICIOUS_TITLE)

            # --open reuses the default path and calls the opener with a file URI.
            opened: list[str] = []
            previous_cwd = Path.cwd()
            try:
                import os

                os.chdir(repo)
                rc = board_cli.main(["--html", "--open"], opener=opened.append)
            finally:
                os.chdir(previous_cwd)
            self.assertEqual(rc, 0)
            self.assertEqual(len(opened), 1)
            self.assertTrue(opened[0].startswith("file://"))
            self.assertIn("board.html", opened[0])

            self.assertEqual(
                _tree(repo / ".cowork-flow") - before,
                {".runtime/.gitignore", ".runtime/board.html"},
            )

    def test_serve_live_refresh_readonly_405_and_zero_residue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))
            before = _tree(repo / ".cowork-flow")

            server = board_server.create_board_server(repo)
            bound_host, bound_port = server.server_address[:2]
            self.assertEqual(bound_host, "127.0.0.1")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{bound_port}"

            try:
                page = urllib.request.urlopen(f"{base}/", timeout=10)
                self.assertEqual(page.status, 200)
                self.assertIn("text/html", page.headers["Content-Type"])
                page_html = page.read().decode("utf-8")
                self.assertIn('data-live="1"', page_html)
                self.assertIn("no-store", page.headers.get("Cache-Control", ""))

                def get_board() -> dict:
                    with urllib.request.urlopen(f"{base}/api/board", timeout=10) as resp:
                        self.assertEqual(resp.status, 200)
                        return json.loads(resp.read().decode("utf-8"))

                first = get_board()
                self.assertEqual(first["active"][0]["acceptance"]["checked"], 0)

                # A disk edit is picked up by the next request without a restart.
                anchor = repo / ".cowork-flow" / "tasks" / "12-03-live" / "decision-anchor.md"
                anchor.write_text(
                    anchor.read_text(encoding="utf-8").replace("- [ ] AC-001", "- [x] AC-001"),
                    encoding="utf-8",
                )
                second = get_board()
                self.assertEqual(second["active"][0]["acceptance"]["checked"], 1)

                for method in ("POST", "DELETE", "PUT", "PATCH"):
                    request = urllib.request.Request(
                        f"{base}/api/board", data=b"{}", method=method
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(request, timeout=10)
                    self.assertEqual(ctx.exception.code, 405)
                    self.assertEqual(ctx.exception.headers.get("Allow"), "GET")

                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base}/nope", timeout=10)
                self.assertEqual(ctx.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=10)

            # The port is immediately reusable: zero socket residue. The
            # probe opts into SO_REUSEADDR like serve_board's own listener:
            # on Linux the served HTTP connections linger in TIME_WAIT after
            # the close (server-side FIN), and a plain bind reports that as a
            # false residue. A leaked *listener* still blocks the bind even
            # with SO_REUSEADDR, so the guard keeps its teeth.
            import socket

            probe = socket.socket()
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((bound_host, bound_port))
            finally:
                probe.close()

            # Zero disk residue anywhere under .cowork-flow.
            self.assertEqual(_tree(repo / ".cowork-flow"), before)

            output: list[str] = []
            opened: list[str] = []
            rc = board_server.serve_board(
                repo,
                port=0,
                open_browser=True,
                opener=opened.append,
                stdout=_ListWriter(output),
                serve_forever=lambda _server: None,
            )
            self.assertEqual(rc, 0)
            self.assertTrue(any("http://127.0.0.1:" in line for line in output))
            self.assertEqual(len(opened), 1)

    def test_terminal_renders_lease_conflict_blocked_and_mine_success(self) -> None:
        """AC-002's conflict/blocked/mine surfaces are pinned by assertions the
        reviewer's mutation proved missing in round 1."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_multi_project(Path(tmp))

            terminal = _run_board(repo)
            self.assertEqual(terminal.returncode, 0, terminal.stderr)
            self.assertIn("租约冲突", terminal.stdout)
            self.assertIn("阻断于", terminal.stdout)
            self.assertIn("feat/other", terminal.stdout)
            self.assertIn("12-03-beta", terminal.stdout)

            mine = _run_board(repo, "--mine")
            self.assertEqual(mine.returncode, 0, mine.stderr)
            self.assertIn("12-03-alpha", mine.stdout)
            self.assertNotIn("12-03-beta", mine.stdout)

    def test_serve_board_releases_its_port_in_finally(self) -> None:
        """serve_board's own server_close() (not just the test-created server)
        must free the port: an explicit-port run must be rebindable after it
        returns (review round 1 finding 4)."""
        import socket

        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))
            prober = socket.socket()
            prober.bind(("127.0.0.1", 0))
            fixed_port = prober.getsockname()[1]
            prober.close()

            output: list[str] = []
            held: list[object] = []
            rc = board_server.serve_board(
                repo,
                port=fixed_port,
                open_browser=False,
                stdout=_ListWriter(output),
                # Hold the server reference past the return: without the
                # explicit server_close() in serve_board's finally, CPython's
                # GC would close the socket anyway and this test could not
                # tell the difference (review round 2 finding 4).
                serve_forever=held.append,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(len(held), 1)

            probe = socket.socket()
            try:
                probe.bind(("127.0.0.1", fixed_port))
            finally:
                probe.close()

    def test_invalid_args_fail_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_project(Path(tmp))
            bad_archive = _run_board(repo, "--json", "--archive=abc")
            self.assertNotEqual(bad_archive.returncode, 0)
            self.assertIn("--archive", bad_archive.stderr)

            bad_archive_negative = _run_board(repo, "--json", "--archive=-1")
            self.assertNotEqual(bad_archive_negative.returncode, 0)

            bad_port = _run_board(repo, "--serve", "--port=70000")
            self.assertNotEqual(bad_port.returncode, 0)
            self.assertIn("--port", bad_port.stderr)

            mode_conflict = _run_board(repo, "--serve", "--json")
            self.assertNotEqual(mode_conflict.returncode, 0)

            json_html = _run_board(repo, "--json", "--html")
            self.assertNotEqual(json_html.returncode, 0)

            outside = subprocess.run(
                [sys.executable, str(RUN_PY), "board"],
                cwd=Path(tmp),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=60,
            )
            self.assertNotEqual(outside.returncode, 0)
            self.assertIn("cowork-flow 项目", outside.stderr)


class _ListWriter:
    def __init__(self, sink: list[str]) -> None:
        self._sink = sink

    def write(self, text: str) -> int:
        self._sink.append(text)
        return len(text)

    def flush(self) -> None:
        return None


if __name__ == "__main__":
    unittest.main()
