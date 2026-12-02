"""Claude Code hook for only-what-i-asked. Always exits 0.

  session - SessionStart: one-line reminder to declare the scope before editing
  stop    - Stop: if a recent scope exists and `owia.py check` reports errors, keep the agent working
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

OWIA = Path(__file__).resolve().parent.parent / "skills" / "only-what-i-asked" / "scripts" / "owia.py"
MAX_AGE = 12 * 3600  # older scopes belong to an earlier task


def stop(data):
    if data.get("stop_hook_active"):
        return
    cwd = data.get("cwd") or "."
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd, capture_output=True, text=True).stdout.strip()
    scope = Path(top or cwd) / ".owia" / "scope.json"
    if not top or not scope.exists() or time.time() - scope.stat().st_mtime > MAX_AGE:
        return
    p = subprocess.run([sys.executable, str(OWIA), "check"], cwd=top, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    if p.returncode == 2:
        print(json.dumps({"decision": "block", "reason":
              "only-what-i-asked: the scope check found errors. Revert each one (owia.py revert <path>) or ask "
              "the user before keeping it, then run the check again.\n\n" + p.stdout[-6000:]}))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    try:
        if mode == "session":
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext":
                  "only-what-i-asked is installed: before editing files, use the only-what-i-asked skill to "
                  "declare the scope, and run its check before you finish."}}))
        elif mode == "stop":
            stop(data)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
