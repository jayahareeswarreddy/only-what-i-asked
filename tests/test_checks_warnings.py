import unittest

import helpers  # noqa: F401

from owia_core.checks import Limits, check_warnings
from owia_core.gitio import FileChange, Hunk


def h(removed=(), added=(), start=1, ctx=""):
    return Hunk(start, len(removed), start, len(added), ctx, list(removed), list(added))


def run(path, hunks, limits=None):
    return check_warnings([FileChange(path, "M")], {path: hunks}, limits or Limits())


def kinds(findings):
    return [(f.level, f.pattern) for f in findings]


class WarningTests(unittest.TestCase):
    def test_behavior_flip(self):
        for old, new in [("if x <= limit:", "if x < limit:"), ("return True", "return False"),
                         ("if (x === y)", "if (x !== y)")]:
            self.assertIn(("warn", 9), kinds(run("app.py", [h([(1, old)], [(1, new)])])))
        self.assertFalse(run("app.py", [h([(1, 'return "a==b"')], [(1, 'return "a!=b"')])]))

    def test_clean_small_edit_is_silent(self):
        self.assertEqual(run("calc.py", [h([(3, "    return a+b")], [(3, "    return a + b + c")])]), [])

    def test_many_hunks_warns_with_context(self):
        hunks = [h([(n, "x%d = 1" % n)], [(n, "x%d = 2" % n)], start=n, ctx="def f%d():" % n)
                 for n in (10, 40, 70, 100)]
        f = run("a.py", hunks)
        self.assertEqual(kinds(f), [("warn", 2)])
        for n in (10, 40, 70, 100):
            self.assertIn("%d" % n, f[0].message)
            self.assertIn("def f%d():" % n, f[0].message)

    def test_whitespace_only_hunk_warns(self):
        f = run("a.py", [h([(5, "x=1")], [(5, "x = 1")])])
        self.assertEqual(kinds(f), [("warn", 2)])
        self.assertIn("formatting-only", f[0].message)

    def test_line_ending_only_change(self):
        removed = [(i, "line %d\r" % i) for i in range(1, 31)]
        added = [(i, "line %d" % i) for i in range(1, 31)]
        lines = [(i, "# comment %d\r" % i) for i in range(31, 41)]
        f = run("a.py", [h(removed + lines, added + [(n, t[:-1]) for n, t in lines])])
        self.assertEqual(kinds(f), [("warn", 2)])
        self.assertIn("formatting-only", f[0].message)

    def test_removed_comment_warns(self):
        f = run("app.ts", [h([(7, "  // keep: workaround for #123")], [])])
        self.assertEqual(kinds(f), [("warn", 4)])
        self.assertEqual(f[0].line, 7)

    def test_moved_comment_not_flagged(self):
        f = run("app.ts", [h([(7, "  // keep: workaround for #123")], [], start=7),
                           h([], [(20, "// keep: workaround for #123")], start=20)])
        self.assertEqual(f, [])

    def test_removed_definition_warns(self):
        f = run("a.py", [h([(4, "def helper(x):"), (5, "    return x")], [])])
        self.assertIn(("warn", 5), kinds(f))
        self.assertTrue(any("helper" in x.message for x in f))

    def test_large_deletion_warns(self):
        def rem(n):
            return [h([(i, "v%d = %d" % (i, i)) for i in range(1, n + 1)], [])]
        self.assertIn(("warn", 5), kinds(run("a.py", rem(81))))
        self.assertNotIn(("warn", 5), kinds(run("a.py", rem(80))))

    def test_large_addition_warns(self):
        def add(n):
            return [h([], [(i, "v%d = %d" % (i, i)) for i in range(1, n + 1)])]
        self.assertIn(("warn", 7), kinds(run("a.py", add(151))))
        self.assertNotIn(("warn", 7), kinds(run("a.py", add(150))))

    def test_guard_wrapping_warns(self):
        for guard in ["if False:", "    if (false) {", "if 0:", "if USE_LEGACY_PATH:"]:
            self.assertEqual(kinds(run("a.py", [h([], [(3, guard)])])), [("warn", 8)], guard)

    def test_commented_out_code_warns(self):
        self.assertEqual(kinds(run("a.py", [h([], [(3, "# return compute(a, b)")])])), [("warn", 8)])
        self.assertEqual(kinds(run("a.ts", [h([], [(3, "// const x = foo();")])])), [("warn", 8)])
        self.assertEqual(run("a.py", [h([], [(3, "# explains the retry")])]), [])

    def test_new_deleted_and_binary_files_skipped(self):
        big = [h([], [(i, "x = %d" % i) for i in range(1, 300)])]
        self.assertEqual(check_warnings([FileChange("n.py", "A")], {"n.py": big}, Limits()), [])
        self.assertEqual(check_warnings([FileChange("b.png", "M", binary=True)], {"b.png": big}, Limits()), [])


if __name__ == "__main__":
    unittest.main()


class ReviewFixWarningTests(unittest.TestCase):
    def test_prose_comments_not_commented_out_code(self):  # review I2
        for c in ["# for backwards compatibility", "# Retry on timeout (see issue #42)",
                  "# if the cache is cold we refetch", "// from now on we use v2"]:
            self.assertEqual(run("a.py" if c.startswith("#") else "a.ts", [h([], [(3, c)])]), [], c)

    def test_nearby_hunks_count_as_one_edit(self):  # review I3
        hunks = [h([(n, "rate%d" % n)], [(n, "tax_rate%d" % n)], start=n) for n in (1, 3, 5, 7)]
        self.assertEqual(run("a.py", hunks), [])

    def test_eol_changed_files_warn_once(self):  # review I7
        f = check_warnings([FileChange("a.py", "M")], {"a.py": [h([(4, "x = 1")], [(4, "x = 2")])]},
                           Limits(), eol_changed={"a.py"})
        self.assertEqual(kinds(f), [("warn", 2)])
        self.assertIn("line endings", f[0].message)
