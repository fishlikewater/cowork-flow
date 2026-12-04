from __future__ import annotations

import importlib
import os
import re
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "template" / ".cowork-flow" / "run"
WINDOWS_RUNNER = ROOT / "template" / ".cowork-flow" / "run.cmd"
PYTHON_RUNNER = ROOT / "template" / ".cowork-flow" / "scripts" / "run.py"
SCRIPTS = ROOT / "template" / ".cowork-flow" / "scripts"
POSIX_ONLY = unittest.skipIf(
    os.name == "nt",
    "POSIX shell runner execution is covered on POSIX hosts",
)


class PythonRunnerTest(unittest.TestCase):
    def make_fake_python(
        self,
        directory: Path,
        name: str,
        *,
        version_ok: bool = True,
    ) -> Path:
        path = directory / name
        path.write_text(
            textwrap.dedent(
                f"""\
                #!/bin/sh
                printf '%s\\n' "$0 $*" >> "$COWORK_FLOW_FAKE_LOG"
                if [ "${{1:-}}" = "-3" ] && [ "${{2:-}}" = "-c" ]; then
                  exit {0 if version_ok else 1}
                fi
                if [ "${{1:-}}" = "-c" ]; then
                  exit {0 if version_ok else 1}
                fi
                exit 0
                """
            ),
            encoding="utf-8",
        )
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def run_with_fake_path(
        self,
        temp_dir: Path,
        args: list[str],
        *,
        env_overrides: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        fake_bin = temp_dir / "bin"
        log_file = temp_dir / "python.log"
        env = {
            **os.environ,
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
            "COWORK_FLOW_FAKE_LOG": str(log_file),
        }
        if env_overrides:
            env.update(env_overrides)

        return subprocess.run(
            [str(RUNNER), *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def read_log(self, temp_dir: Path) -> list[str]:
        log_file = temp_dir / "python.log"
        if not log_file.exists():
            return []
        return log_file.read_text(encoding="utf-8").splitlines()

    @POSIX_ONLY
    def test_runner_is_executable_template_entrypoint(self) -> None:
        self.assertTrue(RUNNER.is_file())
        self.assertTrue(os.access(RUNNER, os.X_OK))

    def test_windows_runner_is_thin_python_bootstrap(self) -> None:
        self.assertTrue(WINDOWS_RUNNER.is_file())
        content = WINDOWS_RUNNER.read_text(encoding="utf-8")

        self.assertIn("COWORK_FLOW_PYTHON", content)
        self.assertIn("PYTHON", content)
        self.assertIn("python3", content)
        self.assertIn("python", content)
        self.assertIn("py -3", content)
        self.assertIn("Python 3.10+", content)
        self.assertIn(r"scripts\run.py", content)
        self.assertNotIn("task.py", content)
        self.assertNotIn(":run_task", content)
        self.assertNotIn("REST_ARGS", content)
        self.assertIn(
            'set "RUNNER_SCRIPT=%WORKFLOW_DIR%scripts\\run.py"',
            content.splitlines(),
        )
        label = re.search(r"MIN_PYTHON_LABEL=Python (\d+\.\d+)\+", content)
        guard = re.search(r"sys\.version_info >= \((\d+), (\d+)\)", content)
        self.assertEqual(
            (label and label.group(1), guard and ".".join(guard.groups())),
            ("3.10", "3.10"),
        )

    def test_shared_python_runner_maps_commands_to_workflow_scripts(self) -> None:
        self.assertTrue(PYTHON_RUNNER.is_file())
        content = PYTHON_RUNNER.read_text(encoding="utf-8")

        self.assertIn('"task": "adapters/cli/task.py"', content)
        self.assertNotIn('"agent' + '-team": "agent' + '_team.py"', content)
        self.assertIn('"get-context": "adapters/cli/get_context.py"', content)
        self.assertIn("skill_command_scripts(", content)
        self.assertIn("reserved_names=RESERVED_COMMAND_NAMES", content)
        self.assertNotIn("_load_manifest", content)
        self.assertNotIn("_resolve_manifest_script", content)
        self.assertNotIn("project-context", content)
        self.assertNotIn("project_context.py", content)
        mapping = dict(
            re.findall(r'^\s*"([\w-]+)": "([\w/.-]+\.py)",$', content, re.MULTILINE)
        )
        self.assertEqual(
            {
                "resume": "adapters/cli/resume.py",
                "task": "adapters/cli/task.py",
                "plan": "adapters/cli/plan.py",
                "board": "adapters/cli/board.py",
                "get-context": "adapters/cli/get_context.py",
                "get_context": "adapters/cli/get_context.py",
                "get-developer": "adapters/cli/get_developer.py",
                "get_developer": "adapters/cli/get_developer.py",
                "init-developer": "adapters/cli/init_developer.py",
                "init_developer": "adapters/cli/init_developer.py",
                "state": "adapters/cli/state.py",
                "mcp-state": "adapters/mcp/state_server.py",
                "subagent": "adapters/cli/subagent.py",
            },
            mapping,
        )
        self.assertEqual(
            [],
            [script for script in mapping.values() if not (SCRIPTS / script).is_file()],
        )

    def test_removed_project_context_command_is_rejected(self) -> None:
        result = subprocess.run(
            [sys.executable, str(PYTHON_RUNNER), "project-context"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

        self.assertEqual(2, result.returncode)
        self.assertIn("unknown cowork-flow command: project-context", result.stderr)

    @POSIX_ONLY
    def test_python3_is_preferred_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            temp_dir = Path(temp_name)
            fake_bin = temp_dir / "bin"
            fake_bin.mkdir()
            python3 = self.make_fake_python(fake_bin, "python3")
            self.make_fake_python(fake_bin, "python")

            result = self.run_with_fake_path(temp_dir, ["python", "-V"])

            self.assertEqual(0, result.returncode, result.stderr)
            expected_script = ROOT / "template" / ".cowork-flow" / "scripts" / "run.py"
            self.assertEqual(f"{python3} {expected_script} python -V", self.read_log(temp_dir)[-1])

    @POSIX_ONLY
    def test_runner_falls_back_to_python_when_python3_is_not_usable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            temp_dir = Path(temp_name)
            fake_bin = temp_dir / "bin"
            fake_bin.mkdir()
            self.make_fake_python(fake_bin, "python3", version_ok=False)
            python = self.make_fake_python(fake_bin, "python")

            result = self.run_with_fake_path(temp_dir, ["python", "-V"])

            self.assertEqual(0, result.returncode, result.stderr)
            expected_script = ROOT / "template" / ".cowork-flow" / "scripts" / "run.py"
            self.assertEqual(f"{python} {expected_script} python -V", self.read_log(temp_dir)[-1])

    @POSIX_ONLY
    def test_runner_respects_explicit_python_override(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            temp_dir = Path(temp_name)
            fake_bin = temp_dir / "bin"
            fake_bin.mkdir()
            custom_python = self.make_fake_python(fake_bin, "custom-python")
            self.make_fake_python(fake_bin, "python3")

            result = self.run_with_fake_path(
                temp_dir,
                ["python", "-V"],
                env_overrides={"COWORK_FLOW_PYTHON": str(custom_python)},
            )

            self.assertEqual(0, result.returncode, result.stderr)
            expected_script = ROOT / "template" / ".cowork-flow" / "scripts" / "run.py"
            self.assertEqual(f"{custom_python} {expected_script} python -V", self.read_log(temp_dir)[-1])

    @POSIX_ONLY
    def test_runner_rejects_candidates_below_minimum_python_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            temp_dir = Path(temp_name)
            fake_bin = temp_dir / "bin"
            fake_bin.mkdir()
            self.make_fake_python(fake_bin, "python3", version_ok=False)
            self.make_fake_python(fake_bin, "python", version_ok=False)

            result = self.run_with_fake_path(temp_dir, ["python", "-V"])

            self.assertEqual(127, result.returncode)
            self.assertIn("Python 3.10+", result.stderr)
            self.assertIn("COWORK_FLOW_PYTHON", result.stderr)

    @POSIX_ONLY
    def test_runner_maps_commands_to_workflow_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_name:
            temp_dir = Path(temp_name)
            fake_bin = temp_dir / "bin"
            fake_bin.mkdir()
            python3 = self.make_fake_python(fake_bin, "python3")

            result = self.run_with_fake_path(temp_dir, ["task", "next"])

            self.assertEqual(0, result.returncode, result.stderr)
            expected_script = ROOT / "template" / ".cowork-flow" / "scripts" / "run.py"
            self.assertEqual(f"{python3} {expected_script} task next", self.read_log(temp_dir)[-1])

    def test_runner_accepts_identical_host_skill_command_replicas(self) -> None:
        result = subprocess.run(
            [sys.executable, str(PYTHON_RUNNER), "batch-action", "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("batch-action", result.stdout)

    def test_runner_accepts_task_review_advisory_command(self) -> None:
        result = subprocess.run(
            [sys.executable, str(PYTHON_RUNNER), "review-check", "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("advisory review facts", result.stdout)


class RuntimePythonpathEnvTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.added_scripts_path = str(SCRIPTS) not in sys.path
        if cls.added_scripts_path:
            sys.path.insert(0, str(SCRIPTS))
        cls.process = importlib.import_module("infra.process")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.added_scripts_path and str(SCRIPTS) in sys.path:
            sys.path.remove(str(SCRIPTS))

    def test_prepends_scripts_dir_and_preserves_existing(self) -> None:
        with patch.dict(os.environ, {"PYTHONPATH": "pre-existing"}):
            env = self.process.runtime_pythonpath_env()

        self.assertEqual(
            f"{SCRIPTS}{os.pathsep}pre-existing",
            env["PYTHONPATH"],
        )

    def test_without_existing_pythonpath_writes_scripts_dir_only(self) -> None:
        with patch.dict(os.environ):
            os.environ.pop("PYTHONPATH", None)
            env = self.process.runtime_pythonpath_env()

        self.assertEqual(str(SCRIPTS), env["PYTHONPATH"])

    def test_extra_entries_override_after_merge(self) -> None:
        with patch.dict(os.environ):
            os.environ.pop("PYTHONPATH", None)
            env = self.process.runtime_pythonpath_env(extra={"EXTRA_KEY": "x"})

        self.assertEqual("x", env["EXTRA_KEY"])
        self.assertEqual(str(SCRIPTS), env["PYTHONPATH"])


if __name__ == "__main__":
    unittest.main()
