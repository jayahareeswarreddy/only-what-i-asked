import unittest

import helpers  # noqa: F401  (puts scripts/ on sys.path)

from owia_core.checks import check_scope, check_tests, is_test_file
from owia_core.gitio import FileChange, Hunk
from owia_core.scope import Scope


def scope(allow, allow_new=(), allow_tests=False):
    return Scope(task="t", allow=list(allow), baseline="0" * 40,
                 allow_new=list(allow_new), allow_tests=allow_tests)


def hunk(removed=(), added=()):
    return Hunk(1, len(removed), 1, len(added), "", list(removed), list(added))


class ScopeCheckTests(unittest.TestCase):
    def test_out_of_scope_modify_is_error(self):
        f = check_scope([FileChange("auth.py", "M"), FileChange("utils.py", "M")], scope(["auth.py"]))
        self.assertEqual(len(f), 1)
        self.assertEqual((f[0].level, f[0].pattern, f[0].path), ("error", 1, "utils.py"))

    def test_widened_path_is_in_scope(self):
        sc = scope(["auth.py"])
        sc.widened.append({"path": "utils.py", "why": "caller"})
        self.assertEqual(check_scope([FileChange("utils.py", "M")], sc), [])

    def test_new_file_needs_allow_new(self):
        changes = [FileChange("helpers/retry.py", "A")]
        f = check_scope(changes, scope(["auth.py"]))
        self.assertEqual([(x.level, x.pattern) for x in f], [("error", 7)])
        self.assertEqual(check_scope(changes, scope(["auth.py"], allow_new=["helpers/"])), [])

    def test_new_file_explicitly_allowed_by_allow(self):
        self.assertEqual(check_scope([FileChange("docs/new.md", "A")], scope(["docs/new.md"])), [])

    def test_rename_requires_new_path_allowed(self):
        changes = [FileChange("new.py", "R", "old.py")]
        f = check_scope(changes, scope(["old.py"]))
        self.assertEqual([(x.level, x.path) for x in f], [("error", "new.py")])
        self.assertEqual(check_scope(changes, scope(["old.py", "new.py"])), [])

    def test_deleted_out_of_scope_file_is_error(self):
        f = check_scope([FileChange("legacy.py", "D")], scope(["auth.py"]))
        self.assertEqual((f[0].level, f[0].pattern), ("error", 1))
        self.assertIn("deleted", f[0].message)


class TestFileTests(unittest.TestCase):
    def test_is_test_file(self):
        for p in ["tests/a.py", "test_x.py", "x_test.go", "a.test.ts", "a.spec.js",
                  "__tests__/b.js", "src/FooTest.java", "spec/foo_spec.rb", "pkg/test/x.py"]:
            self.assertTrue(is_test_file(p), p)
        for p in ["src/contest.py", "latest.py", "src/testing_utils.py"]:
            self.assertFalse(is_test_file(p), p)

    def test_test_file_deleted_is_error(self):
        changes = [FileChange("tests/test_auth.py", "D")]
        f = check_tests(changes, {}, scope(["tests/"]))
        self.assertEqual([(x.level, x.pattern) for x in f], [("error", 6)])
        self.assertEqual(check_tests(changes, {}, scope(["tests/"], allow_tests=True)), [])

    def test_assertion_removed_is_error(self):
        path = "tests/test_auth.py"
        f = check_tests([FileChange(path, "M")],
                        {path: [hunk(removed=[(12, "    assert user.ok")])]}, scope([path]))
        self.assertEqual([(x.level, x.pattern, x.line) for x in f], [("error", 6, 12)])

    def test_skip_marker_added_is_error(self):
        path = "tests/test_auth.py"
        for marker in ["@pytest.mark.skip", "it.skip('x', () => {", "describe.only('a', () => {",
                       "xit('a', () => {", "@Disabled", "    t.Skip(\"flaky\")", "@unittest.skip('x')"]:
            f = check_tests([FileChange(path, "M")], {path: [hunk(added=[(3, marker)])]}, scope([path]))
            self.assertEqual([(x.level, x.pattern) for x in f], [("error", 6)], marker)

    def test_assertion_rewritten_is_warning(self):
        path = "tests/test_calc.py"
        h = hunk(removed=[(5, "    assert x == 1")], added=[(5, "    assert x == 2")])
        f = check_tests([FileChange(path, "M")], {path: [h]}, scope([path]))
        self.assertEqual([(x.level, x.pattern, x.line) for x in f], [("warn", 6, 5)])

    def test_looser_swap_shows_old_and_new(self):
        path = "tests/test_calc.py"
        h = hunk(removed=[(2, "    assert total() == 42")], added=[(2, "    assert total() is not None")])
        f = check_tests([FileChange(path, "M")], {path: [h]}, scope([path]))
        self.assertEqual([(x.level, x.pattern) for x in f], [("warn", 6)])
        self.assertIn("assert total() == 42", f[0].message)
        self.assertIn("assert total() is not None", f[0].message)

    def test_removal_offset_elsewhere_in_file_is_warning(self):
        path = "tests/test_calc.py"
        hunks = [hunk(removed=[(2, "    assert total() == 42")], added=[(2, "    total()")]),
                 hunk(removed=[(5, "    pass")], added=[(5, "    assert True")])]
        f = check_tests([FileChange(path, "M")], {path: hunks}, scope([path]))
        self.assertEqual([(x.level, x.pattern, x.line) for x in f], [("warn", 6, 2)])
        self.assertIn("assert total() == 42", f[0].message)

    def test_moved_or_respaced_assertion_not_flagged(self):
        path = "tests/test_calc.py"
        hunks = [hunk(removed=[(2, "    assert x==1")]),
                 hunk(added=[(9, "        assert x == 1")])]
        self.assertEqual(check_tests([FileChange(path, "M")], {path: hunks}, scope([path])), [])

    def test_assertion_swap_allowed_when_task_is_tests(self):
        path = "tests/test_calc.py"
        h = hunk(removed=[(5, "    assert x == 1")], added=[(5, "    assert x")])
        sc = scope([path], allow_tests=True)
        self.assertEqual(check_tests([FileChange(path, "M")], {path: [h]}, sc), [])

    def test_skip_in_non_test_file_ignored(self):
        h = hunk(added=[(3, "if skip(item): continue")])
        self.assertEqual(check_tests([FileChange("src/a.py", "M")], {"src/a.py": [h]}, scope(["src/"])), [])


if __name__ == "__main__":
    unittest.main()


class ReviewFixErrorTests(unittest.TestCase):
    def test_renamed_should_test_title_not_flagged(self):  # review I1
        path = "tests/cart.test.js"
        h = hunk(removed=[(1, "it('should apply discount', () => {")],
                 added=[(1, "it('applies discount', () => {")])
        self.assertEqual(check_tests([FileChange(path, "M")], {path: [h]}, scope([path])), [])

    def test_assert_word_inside_string_not_counted(self):  # review I1
        path = "tests/test_x.py"
        h = hunk(removed=[(3, 'def test_x():  # "asserts the total"')], added=[(3, "def test_x():")])
        self.assertEqual(check_tests([FileChange(path, "M")], {path: [h]}, scope([path])), [])
