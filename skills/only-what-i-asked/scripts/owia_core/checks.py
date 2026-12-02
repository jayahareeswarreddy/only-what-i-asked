"""Pattern checks over a diff. Patterns are numbered P1–P8 (see references/patterns.md)."""
import re
from dataclasses import dataclass
from typing import Dict, List, Optional

from .gitio import FileChange, Hunk
from .scope import Scope, matches

ERROR = "error"
WARN = "warn"


@dataclass
class Finding:
    level: str
    pattern: int
    path: str
    line: Optional[int]
    message: str


# ---------------------------------------------------------------- P1 / P7 (new files)

def check_scope(changes: List[FileChange], scope: Scope) -> List[Finding]:
    allow = scope.effective_allow()
    out = []
    for c in changes:
        if c.status == "A":
            if not (matches(c.path, allow) or matches(c.path, scope.allow_new)):
                out.append(Finding(ERROR, 7, c.path, None,
                                   "new file not in scope (allow it with --allow-new, or remove it)"))
        elif c.status == "R":
            if not matches(c.old_path, allow):
                out.append(Finding(ERROR, 1, c.path, None,
                                   "renamed from %s, which is not in scope" % c.old_path))
            elif not (matches(c.path, allow) or matches(c.path, scope.allow_new)):
                out.append(Finding(ERROR, 1, c.path, None,
                                   "renamed from %s to a path not in scope" % c.old_path))
        elif not matches(c.path, allow):
            verb = "deleted" if c.status == "D" else "changed"
            out.append(Finding(ERROR, 1, c.path, None, "%s but not in scope" % verb))
    return out


# ---------------------------------------------------------------- P6 test weakening

_TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|spec)/"
    r"|(^|/)test_[^/]*$"
    r"|_test\.[^/.]+$"
    r"|\.(test|spec)\.[^/.]+$"
    r"|Tests?\.(java|kt|cs)$"
    r"|_spec\.rb$"
)
_ASSERT = re.compile(r"\b(assert\w*|expect\(|should\b|require\.\w+\(|t\.(Error|Fatal)\w*\()")
_SKIP = re.compile(
    r"@pytest\.mark\.(skip|xfail)|@unittest\.(skip|expectedFailure)|pytest\.skip\(|\.skipTest\("
    r"|\b(it|test|describe|context)\.(skip|only|todo)\("
    r"|\bx(it|describe|test|context)\("
    r"|@(Disabled|Ignore)\b|\bt\.Skip(Now|f)?\("
)


def is_test_file(path: str) -> bool:
    return bool(_TEST_FILE.search(path))


def check_tests(changes: List[FileChange], hunks_by_path: Dict[str, List[Hunk]],
                scope: Scope) -> List[Finding]:
    if scope.allow_tests:
        return []
    out = []
    for c in changes:
        if not is_test_file(c.path) and not (c.old_path and is_test_file(c.old_path)):
            continue
        if c.status == "D":
            out.append(Finding(ERROR, 6, c.path, None, "test file deleted"))
            continue
        removed_asserts, added_asserts = [], 0
        for h in hunks_by_path.get(c.path, []):
            for no, text in h.added:
                if _SKIP.search(text):
                    out.append(Finding(ERROR, 6, c.path, no,
                                       "test skipped/focused: %s" % text.strip()))
                if _ASSERT.search(text):
                    added_asserts += 1
            removed_asserts += [(no, t) for no, t in h.removed if _ASSERT.search(t)]
        excess = len(removed_asserts) - added_asserts
        for no, text in removed_asserts[:max(excess, 0)]:
            out.append(Finding(ERROR, 6, c.path, no, "assertion removed: %s" % text.strip()))
    return out
