"""Reproducible demo: an "agent" fixes one bug and also does the usual drive-by damage.

    python examples/run_demo.py

Creates a throwaway git repo, runs `owia.py start`, applies the edits a typical
over-eager agent makes, then runs `owia.py check` and prints the real output.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CLI = Path(__file__).resolve().parent.parent / "skills" / "only-what-i-asked" / "scripts" / "owia.py"

CART = '''def cart_total(items, discount):
    # discount is a fraction (0.1 = 10%), not a percentage - see issue #42
    subtotal = sum(i["price"] * i["qty"] for i in items)
    return subtotal - discount
'''
UTILS = '''def format_price(cents):
    return "$%.2f" % (cents / 100)


def legacy_round(x):
    return round(x, 2)
'''
TEST = '''from cart import cart_total


def test_total():
    assert cart_total([{"price": 10, "qty": 2}], 0.5) == 10


def test_empty():
    assert cart_total([], 0) == 0
'''


def sh(root, *args):
    return subprocess.run(args, cwd=root, capture_output=True, text=True, encoding="utf-8")


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:  # write_text(newline=) needs 3.10
        fh.write(text)


def main():
    root = tempfile.mkdtemp(prefix="owia-demo-")
    sh(root, "git", "init", "-q")
    sh(root, "git", "config", "user.email", "demo@example.com")
    sh(root, "git", "config", "user.name", "demo")
    write(root, "cart.py", CART)
    write(root, "utils.py", UTILS)
    write(root, "tests/test_cart.py", TEST)
    sh(root, "git", "add", "-A")
    sh(root, "git", "commit", "-q", "-m", "init")

    owia = [sys.executable, str(CLI)]
    print("$ owia.py start --task \"fix: discount is applied as an amount, not a fraction\" --allow cart.py")
    print(sh(root, *owia, "start", "--task", "fix: discount is applied as an amount, not a fraction",
             "--allow", "cart.py").stdout)

    # The fix the user asked for ...
    fixed = CART.replace("return subtotal - discount", "return subtotal * (1 - discount)")
    # ... plus what agents also do: delete the comment, reformat, "improve" utils.py,
    # skip the failing test, and leave the old code behind a flag.
    fixed = fixed.replace("    # discount is a fraction (0.1 = 10%), not a percentage - see issue #42\n", "")
    fixed = fixed.replace("    return subtotal * (1 - discount)\n",
                          "    if USE_LEGACY_DISCOUNT:\n        return subtotal - discount\n"
                          "    return subtotal * (1 - discount)\n")
    write(root, "cart.py", fixed)
    write(root, "utils.py", UTILS.replace("def legacy_round(x):\n    return round(x, 2)\n", "")
          .replace("def format_price(cents):", "def format_price(cents: int) -> str:"))
    write(root, "tests/test_cart.py", TEST.replace("def test_total():", "import pytest\n\n\n@pytest.mark.skip\ndef test_total():"))
    write(root, "helpers/money.py", "class Money:\n    pass\n")

    print("$ owia.py check")
    r = sh(root, *owia, "check")
    print(r.stdout, end="")
    print("\n(exit code %d)" % r.returncode)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())
