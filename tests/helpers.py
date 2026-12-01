"""Shared test helpers: throwaway git repos and a CLI runner."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "only-what-i-asked" / "scripts"
CLI = SCRIPTS / "owia.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=str(root), capture_output=True, text=True, check=True
    ).stdout


def write(root, rel, content):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        # newline="" keeps exactly the line endings the test asked for
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)


def make_repo(files):
    """Create a temp git repo containing `files` in one commit."""
    root = Path(tempfile.mkdtemp(prefix="owia-test-"))
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "test")
    git(root, "config", "core.autocrlf", "false")
    for rel, content in files.items():
        write(root, rel, content)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "init", "--allow-empty")
    return root


def head_tree(root):
    return git(root, "rev-parse", "HEAD^{tree}").strip()


def run_cli(cwd, *args):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
