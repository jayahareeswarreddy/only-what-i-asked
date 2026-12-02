import json
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import make_repo, run_cli, write

CALC = "def add(a, b):\n    # sum two numbers\n    return a+b\n"
UTILS = "def helper():\n    return 1\n"


def started(files=None, *extra):
    root = make_repo(files or {"calc.py": CALC, "utils.py": UTILS})
    r = run_cli(root, "start", "--task", "fix add", "--allow", "calc.py", *extra)
    assert r.returncode == 0, r.stderr
    return root


class CheckTests(unittest.TestCase):
    def test_clean_run_exits_0(self):
        root = started()
        write(root, "calc.py", CALC.replace("return a+b", "return a + b + 0"))
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 errors, 0 warnings", r.stdout)

    def test_out_of_scope_exits_2_and_names_file(self):
        root = started()
        write(root, "calc.py", CALC.replace("return a+b", "return a + b + 0"))
        write(root, "utils.py", UTILS.replace("1", "2"))
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 2)
        self.assertRegex(r.stdout, r"ERROR\s+P1\s+utils\.py\s+changed but not in scope")

    def test_warn_only_exits_1(self):
        root = started()
        write(root, "calc.py", CALC.replace("    # sum two numbers\n", ""))
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("P4", r.stdout)

    def test_json_output(self):
        root = started()
        write(root, "utils.py", UTILS.replace("1", "2"))
        r = run_cli(root, "check", "--json")
        data = json.loads(r.stdout)
        self.assertEqual(data["findings"][0]["pattern"], 1)
        self.assertEqual(data["exit_code"], 2)
        self.assertEqual(r.returncode, 2)

    def test_preexisting_dirty_file_not_blamed(self):
        root = make_repo({"calc.py": CALC, "utils.py": UTILS})
        write(root, "utils.py", UTILS.replace("1", "3"))  # user's own uncommitted work
        run_cli(root, "start", "--task", "fix add", "--allow", "calc.py")
        write(root, "calc.py", CALC.replace("return a+b", "return a + b + 0"))
        self.assertEqual(run_cli(root, "check").returncode, 0)

    def test_test_regression_is_error(self):
        cmd = '"%s" -c "import sys; sys.exit(0 if open(\'flag\').read()==\'ok\' else 1)"' % sys.executable
        root = make_repo({"flag": "ok", "calc.py": CALC})
        r = run_cli(root, "start", "--task", "t", "--allow", "flag", "--test-cmd", cmd)
        self.assertEqual(r.returncode, 0, r.stderr)
        write(root, "flag", "bad")
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertRegex(r.stdout, r"ERROR\s+P3")

    def test_check_without_start(self):
        root = make_repo({"a.py": "a\n"})
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 3)
        self.assertIn("no scope declared", r.stderr)

    def test_not_a_git_repo(self):
        r = run_cli(Path(tempfile.mkdtemp()), "check")
        self.assertEqual(r.returncode, 3)
        self.assertIn("not a git repository", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_report_lists_widened_and_notes(self):
        root = started()
        run_cli(root, "allow", "utils.py", "--why", "helper signature changed")
        run_cli(root, "note", "add type hints to calc.py")
        write(root, "utils.py", UTILS.replace("1", "2"))
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Scope widened:", r.stdout)
        self.assertIn("helper signature changed", r.stdout)
        self.assertIn("Suggested follow-ups (not done):", r.stdout)
        self.assertIn("add type hints", r.stdout)


if __name__ == "__main__":
    unittest.main()


class RealWorldRegressionTests(unittest.TestCase):
    """Found by running Claude Code with the skill on a real repo (no .gitignore)."""

    def test_build_and_cache_artifacts_ignored(self):
        root = started()
        write(root, "calc.py", CALC.replace("return a+b", "return a + b + 0"))
        write(root, "__pycache__/calc.cpython-313.pyc", b"\x00\x01")
        write(root, "tests/__pycache__/t.cpython-313-pytest-8.0.0.pyc", b"\x00")
        write(root, ".pytest_cache/v/cache/lastfailed", "{}")
        write(root, "node_modules/left-pad/index.js", "module.exports = 1\n")
        write(root, ".DS_Store", b"\x00")
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("pycache", r.stdout)

    def test_output_is_utf8_when_piped(self):
        import os
        import subprocess
        from helpers import CLI
        root = make_repo({"calc.py": CALC})
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        task = "fix ünïcode — 修正"
        subprocess.run([sys.executable, str(CLI), "start", "--task", task, "--allow", "calc.py"],
                       cwd=str(root), capture_output=True, env=env, check=True)
        out = subprocess.run([sys.executable, str(CLI), "check"], cwd=str(root),
                             capture_output=True, env=env).stdout
        self.assertIn(task, out.decode("utf-8"))  # strict decode: must be valid UTF-8
