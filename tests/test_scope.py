import json
import re
import unittest

from helpers import make_repo, run_cli

from owia_core.scope import matches


class MatchTests(unittest.TestCase):
    def test_matches(self):
        self.assertTrue(matches("src/a.py", ["src/"]))
        self.assertTrue(matches("src/x/a.py", ["src/*.py"]))
        self.assertFalse(matches("lib/a.py", ["src/"]))
        self.assertTrue(matches("README.md", ["README.md"]))
        self.assertFalse(matches("README.md.bak", ["README.md"]))

    def test_matches_normalises_windows_and_dot_slash(self):
        self.assertTrue(matches("src/a.py", ["./src/a.py"]))
        self.assertTrue(matches("src/a.py", ["src\\a.py"]))


class StartTests(unittest.TestCase):
    def test_start_writes_scope_and_exclude(self):
        root = make_repo({"auth.py": "x = 1\n"})
        for _ in range(2):
            r = run_cli(root, "start", "--task", "fix login", "--allow", "auth.py")
            self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((root / ".owia" / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(data["task"], "fix login")
        self.assertEqual(data["allow"], ["auth.py"])
        self.assertRegex(data["baseline"], r"^[0-9a-f]{40}$")
        exclude = (root / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^\.owia/$", exclude, re.M)), 1)

    def test_start_from_subdirectory(self):
        root = make_repo({"src/a.py": "a\n"})
        r = run_cli(root / "src", "start", "--task", "t", "--allow", "src/a.py")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads((root / ".owia" / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(data["allow"], ["src/a.py"])
        self.assertFalse((root / "src" / ".owia").exists())

    def test_allow_and_note_append(self):
        root = make_repo({"auth.py": "x\n", "b.py": "y\n"})
        run_cli(root, "start", "--task", "fix login", "--allow", "auth.py")
        self.assertEqual(run_cli(root, "allow", "b.py", "--why", "caller must change").returncode, 0)
        self.assertEqual(run_cli(root, "note", "rename helper later").returncode, 0)
        data = json.loads((root / ".owia" / "scope.json").read_text(encoding="utf-8"))
        self.assertEqual(data["widened"], [{"path": "b.py", "why": "caller must change"}])
        self.assertEqual(data["notes"], ["rename helper later"])
        out = run_cli(root, "status").stdout
        for text in ("fix login", "b.py", "rename helper later"):
            self.assertIn(text, out)


if __name__ == "__main__":
    unittest.main()
