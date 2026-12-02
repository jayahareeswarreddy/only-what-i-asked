"""P3: did the edit break tests that passed before it?"""
import subprocess
from pathlib import Path
from typing import List, Optional

from .checks import ERROR, WARN, Finding


def run_tests(cmd: str, root: Path, timeout: int = 900) -> bool:
    try:
        proc = subprocess.run(cmd, cwd=str(root), shell=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False
    return proc.returncode == 0


def check_regression(passed_before: Optional[bool], passed_after: Optional[bool]) -> List[Finding]:
    if passed_before is None or passed_after is None:
        return []
    if passed_before and not passed_after:
        return [Finding(ERROR, 3, "(tests)", None, "tests passed before your edits and fail now")]
    if not passed_before and not passed_after:
        return [Finding(WARN, 3, "(tests)", None,
                        "tests were already failing at start — cannot tell whether the edit broke more")]
    return []
