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


# ---------------------------------------------------------------- warnings: P2 P4 P5 P7 P8

@dataclass
class Limits:
    max_hunks: int = 3
    max_removed: int = 80
    max_added: int = 150


_HASH = ("#",)
_SLASH = ("//", "/*", "*")
_PREFIXES = {}
for _ext in "py sh bash zsh rb yml yaml toml r pl ps1 cfg ini conf mk dockerfile".split():
    _PREFIXES[_ext] = _HASH
for _ext in "js jsx mjs cjs ts tsx java c h cc cpp hpp cs go rs kt kts swift php scss less dart scala groovy".split():
    _PREFIXES[_ext] = _SLASH
for _ext in "html htm xml md vue svelte".split():
    _PREFIXES[_ext] = ("<!--",) + (_SLASH if _ext in ("vue", "svelte") else ())
for _ext in "sql lua hs elm".split():
    _PREFIXES[_ext] = ("--",)
_PREFIXES["css"] = ("/*", "*")


def comment_prefixes(path: str):
    name = path.rsplit("/", 1)[-1].lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else name
    return _PREFIXES.get(ext, ("#", "//"))


_DEF = re.compile(
    r"^\s*(?:async\s+)?(?:def|class|func|fn|function|sub)\s+\*?\s*(\w+)"
    r"|^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)"
    r"|^\s*(?:pub(?:\(\w+\))?\s+)?(?:async\s+)?fn\s+(\w+)"
    r"|^\s*(?:public|private|protected|static|internal)\s[\w<>\[\],\s]*?\s(\w+)\s*\("
)
_GUARD = re.compile(
    r"^\s*(?:if|elif|else\s+if)\s*\(?\s*(?:not\s+)?"
    r"(?:False|false|0|None|null|nil|USE_\w+|\w*[Ll]egacy\w*|\w*LEGACY\w*|\w*_OLD\w*|OLD_\w*)"
    r"\s*\)?\s*(?::|\{|then)?\s*$"
)
_CODE_LIKE = re.compile(
    r"[;{}]\s*$|\w+\s*\(.*\)\s*;?\s*$|^\s*(?:return|import|from|const|let|var|def|if|for|while)\b|\s=\s"
)


def _norm(text: str) -> str:
    return text.rstrip("\r")


def _squash(lines) -> str:
    return "".join("".join(_norm(t).split()) for _, t in lines)


def _is_formatting_only(h: Hunk) -> bool:
    return bool(h.removed or h.added) and _squash(h.removed) == _squash(h.added)


def _comment_body(text: str, prefixes) -> Optional[str]:
    s = _norm(text).strip()
    for p in prefixes:
        if s.startswith(p):
            body = s[len(p):].strip()
            return body if body and body not in ("*/", "-->") else None
    return None


def _def_name(text: str) -> Optional[str]:
    m = _DEF.match(_norm(text))
    if not m:
        return None
    return next(g for g in m.groups() if g)


def check_warnings(changes: List[FileChange], hunks_by_path: Dict[str, List[Hunk]],
                   limits: Limits) -> List[Finding]:
    out: List[Finding] = []
    for c in changes:
        if c.binary or c.status not in ("M", "R", "T"):
            continue
        all_hunks = hunks_by_path.get(c.path, [])
        if not all_hunks:
            continue
        fmt = [h for h in all_hunks if _is_formatting_only(h)]
        real = [h for h in all_hunks if not _is_formatting_only(h)]
        if fmt:
            where = ", ".join("line %d" % h.new_start for h in fmt[:10])
            out.append(Finding(WARN, 2, c.path, fmt[0].new_start,
                               "formatting-only change (whitespace/line endings) at %s — revert unless asked"
                               % where))
        if not real:
            continue

        # P2: edits scattered across the file
        if len(real) > limits.max_hunks:
            parts = ["line %d%s" % (h.new_start, " (%s)" % h.context if h.context else "") for h in real]
            out.append(Finding(WARN, 2, c.path, real[0].new_start,
                               "%d separate edits — justify each or revert: %s" % (len(real), "; ".join(parts))))

        removed = [(n, _norm(t)) for h in real for n, t in h.removed]
        added = [(n, _norm(t)) for h in real for n, t in h.added]
        added_stripped = {t.strip() for _, t in added}

        # P4: comments removed and not re-added anywhere in the file's edits
        prefixes = comment_prefixes(c.path)
        added_bodies = {b for _, t in added for b in [_comment_body(t, prefixes)] if b}
        for n, t in removed:
            body = _comment_body(t, prefixes)
            if body and t.strip() not in added_stripped and body not in added_bodies:
                out.append(Finding(WARN, 4, c.path, n, "comment removed: %s" % t.strip()[:80]))

        # P5: definitions removed / large deletions
        added_defs = {d for _, t in added for d in [_def_name(t)] if d}
        for n, t in removed:
            name = _def_name(t)
            if name and name not in added_defs:
                out.append(Finding(WARN, 5, c.path, n, "definition removed: %s" % name))
        if len(removed) > limits.max_removed:
            out.append(Finding(WARN, 5, c.path, None,
                               "%d lines removed — confirm the task needs this" % len(removed)))

        # P7: large net additions
        net = len(added) - len(removed)
        if net > limits.max_added:
            out.append(Finding(WARN, 7, c.path, None,
                               "%d net lines added — check for unrequested abstractions/fallbacks" % net))

        # P8: old code kept behind a guard, or commented out instead of removed
        for n, t in added:
            if _GUARD.match(t):
                out.append(Finding(WARN, 8, c.path, n, "dead-code guard added: %s" % t.strip()))
                continue
            body = _comment_body(t, prefixes)
            if body and _CODE_LIKE.search(body):
                out.append(Finding(WARN, 8, c.path, n, "commented-out code added: %s" % t.strip()[:80]))
    return out
