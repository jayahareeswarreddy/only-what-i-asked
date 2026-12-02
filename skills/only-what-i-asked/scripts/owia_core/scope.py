"""The declared scope of a task, stored in <repo>/.owia/scope.json."""
import json
from dataclasses import asdict, dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Dict, List, Optional

from .gitio import STATE_DIR, _git


@dataclass
class Scope:
    task: str
    allow: List[str]
    baseline: str
    allow_new: List[str] = field(default_factory=list)
    allow_tests: bool = False
    test_cmd: Optional[str] = None
    tests_passed_at_start: Optional[bool] = None
    widened: List[Dict[str, str]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    created: str = ""

    def effective_allow(self) -> List[str]:
        return list(self.allow) + [w["path"] for w in self.widened]


def _scope_file(root: Path) -> Path:
    return Path(root) / STATE_DIR / "scope.json"


def save(root: Path, scope: Scope) -> None:
    path = _scope_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(scope), indent=2, ensure_ascii=False), encoding="utf-8")


class ScopeError(Exception):
    pass


def load(root: Path) -> Scope:
    text = _scope_file(root).read_text(encoding="utf-8")  # FileNotFoundError = no scope yet
    try:
        return Scope(**json.loads(text))
    except (ValueError, TypeError):
        raise ScopeError("the scope file .owia/scope.json is unreadable - run: owia.py start --task ... --allow ...")


def ensure_excluded(root: Path) -> None:
    # Ask git: in worktrees and submodules .git is a file, not a directory.
    exclude = Path(root) / _git(root, "rev-parse", "--git-path", "info/exclude").strip()
    exclude.parent.mkdir(parents=True, exist_ok=True)
    text = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if STATE_DIR + "/" in text.splitlines():
        return
    if text and not text.endswith("\n"):
        text += "\n"
    exclude.write_text(text + STATE_DIR + "/\n", encoding="utf-8")


def normalise(pattern: str) -> str:
    p = pattern.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def matches(path: str, patterns: List[str]) -> bool:
    path = normalise(path)
    for raw in patterns:
        p = normalise(raw)
        if not p:
            continue
        if p.endswith("/"):
            if path.startswith(p):
                return True
            continue
        if path == p or path.startswith(p + "/") or fnmatchcase(path, p):
            return True
    return False
