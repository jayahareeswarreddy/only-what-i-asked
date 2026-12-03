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


class ReviewFixCliTests(unittest.TestCase):
    def test_allow_relative_to_subdir_and_absolute(self):  # review I4
        root = make_repo({"src/auth.py": "a = 1\n", "src/b.py": "b = 1\n"})
        r = run_cli(root / "src", "start", "--task", "t", "--allow", "auth.py",
                    str((root / "src" / "b.py").resolve()))
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((root / ".owia" / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(data["allow"], ["src/auth.py", "src/b.py"])
        write(root, "src/auth.py", "a = 2\n")
        self.assertEqual(run_cli(root, "check").returncode, 0)

    def test_worktree_state_dir_is_ignored(self):  # review I5
        from helpers import git
        root = make_repo({"a.py": "a = 1\n"})
        wt = Path(tempfile.mkdtemp()) / "wt"
        git(root, "worktree", "add", "-q", str(wt))
        self.assertEqual(run_cli(wt, "start", "--task", "t", "--allow", "a.py").returncode, 0)
        self.assertNotIn(".owia", git(wt, "status", "--porcelain"))

    def test_revert_restores_baseline_keeps_user_work(self):  # review I6
        from helpers import git
        root = make_repo({"calc.py": CALC, "utils.py": UTILS})
        write(root, "utils.py", UTILS + "# user's own edit\n")
        git(root, "add", "utils.py")
        run_cli(root, "start", "--task", "t", "--allow", "calc.py")
        write(root, "utils.py", "agent rewrote this\n")
        write(root, "extra.py", "x = 1\n")
        self.assertEqual(run_cli(root, "revert", "utils.py", "extra.py").returncode, 0)
        self.assertEqual((root / "utils.py").read_text(encoding="utf-8"), UTILS + "# user's own edit\n")
        self.assertFalse((root / "extra.py").exists())
        self.assertIn("A  utils.py", git(root, "status", "--porcelain").replace("M  ", "A  "))
        self.assertEqual(run_cli(root, "check").returncode, 0)

    def test_revert_never_deletes_outside_repo_ignored_or_folders(self):
        root = make_repo({"calc.py": CALC, ".gitignore": ".env\n"})
        outside = Path(tempfile.mkdtemp()) / "keep.txt"
        outside.write_text("user file\n", encoding="utf-8")
        write(root, ".env", "SECRET=1\n")
        run_cli(root, "start", "--task", "t", "--allow", "calc.py")
        (root / "newdir").mkdir()
        write(root, "newdir/a.py", "x = 1\n")
        r = run_cli(root, "revert", str(outside), "../" + outside.parent.name + "/keep.txt", ".env", "newdir")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(outside.exists())
        self.assertTrue((root / ".env").exists())
        self.assertTrue((root / "newdir" / "a.py").exists())
        self.assertEqual(r.stderr.count("refused"), 4, r.stderr)

    def test_line_ending_rewrite_with_one_real_change(self):  # review I7
        body = "".join("v%d = %d\r\n" % (i, i) for i in range(200))
        root = make_repo({"a.py": body})
        run_cli(root, "start", "--task", "t", "--allow", "a.py")
        write(root, "a.py", body.replace("\r\n", "\n").replace("v5 = 5", "v5 = 6"))
        r = run_cli(root, "check")
        self.assertIn("line endings", r.stdout)
        self.assertNotIn("lines removed", r.stdout)


class DeferredMinorTests(unittest.TestCase):
    def test_stale_scope_warns(self):
        root = started()
        p = root / ".owia" / "scope.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        data["created"] = "2020-01-01T00:00:00+00:00"
        p.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("hours ago", run_cli(root, "check").stdout)

    def test_corrupt_scope_exit_3(self):
        root = started()
        (root / ".owia" / "scope.json").write_text("{broken", encoding="utf-8")
        r = run_cli(root, "check")
        self.assertEqual(r.returncode, 3)
        self.assertNotIn("Traceback", r.stderr)

    def test_bracket_paths_are_literal(self):
        root = make_repo({"a[1].py": "x = 1\n", "a1.py": "# keep me\ny = 1\n"})
        run_cli(root, "start", "--task", "t", "--allow", "a[1].py")
        write(root, "a[1].py", "x = 2\n")
        write(root, "a1.py", "y = 1\n")
        self.assertNotIn("a[1].py:1  comment removed", run_cli(root, "check").stdout)

    def test_tracked_file_in_cache_dir_still_checked(self):
        root = make_repo({"calc.py": CALC, "node_modules/lib/x.js": "module.exports = 1\n"})
        run_cli(root, "start", "--task", "t", "--allow", "calc.py")
        write(root, "node_modules/lib/x.js", "module.exports = 2\n")
        self.assertIn("node_modules/lib/x.js", run_cli(root, "check").stdout)
