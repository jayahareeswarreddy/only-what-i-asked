"""Regenerate examples/demo.gif from a REAL run of examples/run_demo.py.

    pip install pillow
    python examples/make_gif.py
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from termgif import render  # noqa: E402

env = dict(os.environ, PYTHONIOENCODING="utf-8")
out = subprocess.run([sys.executable, str(HERE / "run_demo.py")], capture_output=True,
                     text=True, encoding="utf-8", env=env).stdout
start_out = out.split("$ owia.py check")[0].split("\n", 1)[1].strip()
check_out = out.split("$ owia.py check", 1)[1].split("(exit code")[0].strip()

script = [
    ("out", "# You asked: \"fix the discount bug\" - only cart.py should change"),
    ("pause", 0.8),
    ("type", 'owia.py start --task "fix: discount is applied as an amount, not a fraction" --allow cart.py', "cmd"),
    ("out", start_out),
    ("pause", 0.6),
    ("out", "\n# ...the agent fixes the bug - and also 'tidies' utils.py, deletes a comment,\n"
            "# skips the failing test, adds helpers/money.py and keeps the old code behind a flag\n"),
    ("pause", 1.6),
    ("type", "owia.py check", "cmd"),
    ("out", check_out),
    ("pause", 5),
]
n = render(script, str(HERE / "demo.gif"), "only-what-i-asked")
print("frames:", n, "->", HERE / "demo.gif")
