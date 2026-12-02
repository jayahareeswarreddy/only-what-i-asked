import json
import subprocess
import sys
import unittest

from helpers import ROOT, make_repo, run_cli, write

HOOK = ROOT / "hooks" / "scope_hook.py"


def stop(cwd, active=False):
    p = subprocess.run([sys.executable, str(HOOK), "stop"], input=json.dumps({"cwd": str(cwd), "stop_hook_active": active}),
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else {})


class StopHookTests(unittest.TestCase):
    def test_blocks_when_scope_errors(self):
        root = make_repo({"a.py": "a = 1\n", "b.py": "b = 1\n"})
        run_cli(root, "start", "--task", "t", "--allow", "a.py")
        write(root, "b.py", "b = 2\n")
        code, out = stop(root)
        self.assertEqual(code, 0)
        self.assertEqual(out.get("decision"), "block")
        self.assertIn("b.py", out["reason"])

    def test_clean_or_no_scope_or_active_does_not_block(self):
        root = make_repo({"a.py": "a = 1\n", "b.py": "b = 1\n"})
        self.assertEqual(stop(root), (0, {}))  # no scope declared
        run_cli(root, "start", "--task", "t", "--allow", "a.py")
        write(root, "a.py", "a = 2\n")
        self.assertEqual(stop(root), (0, {}))  # clean
        write(root, "b.py", "b = 2\n")
        self.assertEqual(stop(root, active=True), (0, {}))  # already continuing: never loop


if __name__ == "__main__":
    unittest.main()
