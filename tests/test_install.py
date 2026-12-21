import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

BASH = shutil.which("bash")
PWSH = shutil.which("pwsh") or shutil.which("powershell")


def fake_home(*agent_dirs):
    home = Path(tempfile.mkdtemp(prefix="owia-home-"))
    for d in agent_dirs:
        (home / d).mkdir(parents=True)
    return home


def run_sh(home, *args):
    env = dict(os.environ, HOME=str(home).replace("\\", "/"))
    return subprocess.run([BASH, str(ROOT / "install.sh"), *args], capture_output=True, text=True, env=env)


def run_ps(home, *args):
    return subprocess.run([PWSH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(ROOT / "install.ps1"), "-HomeDir", str(home), *args],
                          capture_output=True, text=True)


@unittest.skipUnless(BASH, "bash not available")
class InstallShTests(unittest.TestCase):
    def test_install_sh_dry_run(self):
        home = fake_home(".claude")
        r = run_sh(home, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(".claude/skills/only-what-i-asked", r.stdout)
        self.assertFalse((home / ".claude" / "skills").exists())

    def test_install_copies_to_each_agent_found(self):
        home = fake_home(".claude", ".codex", ".cursor", ".openclaw")
        r = run_sh(home)
        self.assertEqual(r.returncode, 0, r.stderr)
        for d in (".claude/skills", ".agents/skills", ".cursor/skills", ".openclaw/skills"):
            self.assertTrue((home / d / "only-what-i-asked" / "SKILL.md").exists(), d)
            self.assertTrue((home / d / "only-what-i-asked" / "scripts" / "owia.py").exists(), d)

    def test_install_defaults_to_agents_dir_when_nothing_found(self):
        home = fake_home()
        self.assertEqual(run_sh(home).returncode, 0)
        self.assertTrue((home / ".agents/skills/only-what-i-asked/SKILL.md").exists())

    def test_reinstall_updates_skill_preserves_unmanaged_files(self):
        home = fake_home(".claude")
        run_sh(home)
        stale = home / ".claude/skills/only-what-i-asked/stale.txt"
        stale.write_text("x")
        managed = stale.parent / "SKILL.md"
        managed.write_text("outdated")
        run_sh(home)
        self.assertEqual(stale.read_text(), "x")
        self.assertNotEqual(managed.read_text(), "outdated")


@unittest.skipUnless(PWSH and os.name == "nt", "PowerShell not available")
class InstallPs1Tests(unittest.TestCase):
    def test_install_ps1_dry_run_and_copy(self):
        home = fake_home(".claude")
        r = run_ps(home, "-DryRun")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("only-what-i-asked", r.stdout)
        self.assertFalse((home / ".claude" / "skills").exists())
        r = run_ps(home)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((home / ".claude/skills/only-what-i-asked/SKILL.md").exists())


class PluginManifestTests(unittest.TestCase):
    def test_plugin_manifests(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "only-what-i-asked")
        self.assertEqual(market["plugins"][0]["name"], "only-what-i-asked")
        self.assertEqual(market["plugins"][0]["source"], "./")


if __name__ == "__main__":
    unittest.main()


class ExecutableBitTests(unittest.TestCase):
    def test_install_sh_is_executable_in_git(self):  # review I8
        out = subprocess.run(["git", "ls-files", "-s", "install.sh"], cwd=str(ROOT),
                             capture_output=True, text=True).stdout
        self.assertTrue(out.startswith("100755"), out)
