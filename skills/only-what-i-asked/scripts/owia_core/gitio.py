"""Read-only git plumbing: snapshot the working tree and diff two snapshots.

Nothing here touches the user's index, HEAD, stashes or files. Snapshots are
written through a temporary index file (GIT_INDEX_FILE), so the only side
effect is new loose objects in .git/objects, which git garbage-collects.
"""
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

STATE_DIR = ".owia"


class GitError(Exception):
    pass


def _git(root, *args, env=None, binary=False):
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
            cwd=str(root),
            capture_output=True,
            env=env,
        )
    except FileNotFoundError:
        raise GitError("git is not installed or not on PATH")
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        if "not a git repository" in msg:
            raise GitError("not a git repository")
        raise GitError(msg or "git %s failed" % args[0])
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def find_root(cwd: Path) -> Path:
    return Path(_git(cwd, "rev-parse", "--show-toplevel").strip())


def snapshot(root: Path) -> str:
    """Return the tree SHA of the working tree (tracked + untracked, minus ignored)."""
    real_index = Path(root) / _git(root, "rev-parse", "--git-path", "index").strip()
    fd, tmp = tempfile.mkstemp(prefix="owia-index-")
    os.close(fd)
    try:
        if real_index.exists():
            # Reuse the stat cache (fast on big repos). copy2 keeps the index's
            # mtime: git compares it with file mtimes to detect "racy" entries
            # (same-second, same-size edits); a fresh mtime would hide them.
            shutil.copy2(str(real_index), tmp)
        else:
            os.remove(tmp)
        env = dict(os.environ, GIT_INDEX_FILE=tmp)
        _git(root, "add", "-A", env=env)
        # .owia/ is normally ignored via .git/info/exclude; strip it anyway in
        # case it is not (e.g. a worktree, or the exclude file was edited).
        _git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", STATE_DIR, env=env)
        return _git(root, "write-tree", env=env).strip()
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@dataclass
class FileChange:
    path: str
    status: str  # A M D R T
    old_path: Optional[str] = None
    binary: bool = False


def changed_files(root: Path, base: str, head: str) -> List[FileChange]:
    raw = _git(root, "diff", "--name-status", "-z", "-M", base, head)
    parts = raw.split("\0")
    changes = []
    i = 0
    while i < len(parts) and parts[i]:
        status = parts[i][0]
        if status in "RC":
            old, new = parts[i + 1], parts[i + 2]
            changes.append(FileChange(new, "R" if status == "R" else "A", old))
            i += 3
        else:
            changes.append(FileChange(parts[i + 1], status))
            i += 2
    binaries = _binary_paths(root, base, head)
    for c in changes:
        c.binary = c.path in binaries
    return changes


def _binary_paths(root, base, head):
    raw = _git(root, "diff", "--numstat", "-z", "-M", base, head)
    parts = raw.split("\0")
    out = set()
    i = 0
    while i < len(parts) and parts[i]:
        added, removed, path = parts[i].split("\t", 2)
        if path == "":  # rename: next two fields are old and new path
            path = parts[i + 2]
            i += 3
        else:
            i += 1
        if added == "-" and removed == "-":
            out.add(path)
    return out


def numstat(root: Path, base: str, head: str, ignore_cr: bool = False) -> dict:
    """{path: (added, removed)}; binary files count as (0, 0)."""
    extra = ["--ignore-cr-at-eol"] if ignore_cr else []
    raw = _git(root, "diff", "--numstat", "-z", "-M", *extra, base, head)
    parts = raw.split("\0")
    out = {}
    i = 0
    while i < len(parts) and parts[i]:
        added, removed, path = parts[i].split("\t", 2)
        if path == "":
            path = parts[i + 2]
            i += 3
        else:
            i += 1
        out[path] = (0 if added == "-" else int(added), 0 if removed == "-" else int(removed))
    return out


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    context: str = ""
    removed: List[Tuple[int, str]] = field(default_factory=list)
    added: List[Tuple[int, str]] = field(default_factory=list)


_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


def hunks(root: Path, base: str, head: str, path: str, old_path: Optional[str] = None) -> List[Hunk]:
    if old_path and old_path != path:
        spec = ["%s:%s" % (base, old_path), "%s:%s" % (head, path)]
        raw = _git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--ignore-cr-at-eol", *spec)
    else:
        raw = _git(root, "diff", "-U0", "--no-color", "--no-ext-diff", "--ignore-cr-at-eol",
                   base, head, "--", ":(literal)%s" % path)
    out: List[Hunk] = []
    cur = None
    old_no = new_no = 0
    for line in raw.split("\n"):
        m = _HUNK_RE.match(line)
        if m:
            a, b, c, d, ctx = m.groups()
            cur = Hunk(int(a), int(b) if b is not None else 1,
                       int(c), int(d) if d is not None else 1, ctx.strip())
            out.append(cur)
            old_no, new_no = cur.old_start, cur.new_start
            continue
        if cur is None:  # file headers (diff --git, ---, +++) come before the first @@
            continue
        if line.startswith("-"):
            cur.removed.append((old_no, line[1:]))
            old_no += 1
        elif line.startswith("+"):
            cur.added.append((new_no, line[1:]))
            new_no += 1
    return out


def exists_in(root: Path, tree: str, path: str) -> bool:
    try:
        _git(root, "cat-file", "-e", "%s:%s" % (tree, path))
        return True
    except GitError:
        return False


def restore(root: Path, tree: str, path: str) -> None:
    """Put one file back to its content in `tree`; the index is left alone."""
    _git(root, "restore", "--source=%s" % tree, "--worktree", "--", ":(literal)%s" % path)


def is_ignored(root: Path, path: str) -> bool:
    try:
        _git(root, "check-ignore", "-q", "--", path)
        return True
    except GitError:  # exit 1: not ignored
        return False
