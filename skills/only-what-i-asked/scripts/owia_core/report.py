"""Human-readable and JSON reports."""
import json
from dataclasses import asdict
from typing import Dict, List, Tuple

from .checks import ERROR, Finding
from .gitio import FileChange
from .scope import Scope


def exit_code(findings: List[Finding]) -> int:
    if any(f.level == ERROR for f in findings):
        return 2
    return 1 if findings else 0


def _sorted(findings):
    return sorted(findings, key=lambda f: (f.level != ERROR, f.path, f.line or 0, f.pattern))


def render_text(findings: List[Finding], scope: Scope, changes: List[FileChange],
                stats: Dict[str, Tuple[int, int]]) -> str:
    added = sum(a for a, _ in stats.values())
    removed = sum(r for _, r in stats.values())
    lines = ["only-what-i-asked — %s" % scope.task,
             "Changed: %d file%s (+%d -%d)" % (len(changes), "" if len(changes) == 1 else "s", added, removed)]
    for c in changes:
        a, r = stats.get(c.path, (0, 0))
        lines.append("  %s %s (+%d -%d)" % (c.status, c.path, a, r))
    if findings:
        lines.append("")
    for f in _sorted(findings):
        where = f.path if f.line is None else "%s:%d" % (f.path, f.line)
        lines.append("%-5s  P%d  %s  %s" % (f.level.upper(), f.pattern, where, f.message))
    if scope.widened:
        lines += ["", "Scope widened:"] + ["  %s — %s" % (w["path"], w["why"]) for w in scope.widened]
    if scope.notes:
        lines += ["", "Suggested follow-ups (not done):"] + ["  - %s" % n for n in scope.notes]
    errors = sum(f.level == ERROR for f in findings)
    lines += ["", "%d error%s, %d warning%s" % (errors, "" if errors == 1 else "s",
                                                len(findings) - errors,
                                                "" if len(findings) - errors == 1 else "s")]
    return "\n".join(lines)


def render_json(findings: List[Finding], scope: Scope, changes: List[FileChange],
                stats: Dict[str, Tuple[int, int]]) -> str:
    return json.dumps({
        "task": scope.task,
        "files": [{"path": c.path, "status": c.status, "old_path": c.old_path,
                   "added": stats.get(c.path, (0, 0))[0], "removed": stats.get(c.path, (0, 0))[1]}
                  for c in changes],
        "findings": [asdict(f) for f in _sorted(findings)],
        "widened": scope.widened,
        "notes": scope.notes,
        "exit_code": exit_code(findings),
    }, indent=2, ensure_ascii=False)
