import unittest

from helpers import git, head_tree, make_repo, write

from owia_core import gitio


class SnapshotTests(unittest.TestCase):
    def test_snapshot_includes_untracked_and_skips_ignored(self):
        root = make_repo({".gitignore": "build/\n", "a.txt": "a\n"})
        write(root, "new.txt", "hello\n")
        write(root, "build/x", "artifact\n")
        tree = gitio.snapshot(root)
        changes = gitio.changed_files(root, head_tree(root), tree)
        self.assertEqual([(c.path, c.status) for c in changes], [("new.txt", "A")])

    def test_snapshot_does_not_touch_index(self):
        root = make_repo({"a.txt": "a\n"})
        write(root, "a.txt", "changed\n")
        write(root, "untracked.txt", "u\n")
        before = git(root, "status", "--porcelain")
        gitio.snapshot(root)
        self.assertEqual(git(root, "status", "--porcelain"), before)

    def test_snapshot_sees_same_size_edit_made_immediately(self):
        # Racy-git: an edit in the same second as the index write, with the
        # same file size, must still be seen.
        for _ in range(15):
            root = make_repo({"f.txt": "a\n"})
            base = head_tree(root)
            write(root, "f.txt", "b\n")
            changes = gitio.changed_files(root, base, gitio.snapshot(root))
            self.assertEqual([c.path for c in changes], ["f.txt"])

    def test_snapshot_skips_owia_state_dir(self):
        root = make_repo({"a.txt": "a\n"})
        write(root, ".owia/scope.json", "{}")
        tree = gitio.snapshot(root)
        self.assertEqual(gitio.changed_files(root, head_tree(root), tree), [])


class DiffTests(unittest.TestCase):
    def test_changed_files_statuses(self):
        body = "".join("line %d\n" % i for i in range(20))
        root = make_repo({"a.py": "x = 1\n", "b.py": "y = 2\n", "old.py": body})
        base = head_tree(root)
        write(root, "a.py", "x = 2\n")
        (root / "b.py").unlink()
        (root / "old.py").unlink()
        write(root, "new.py", body)
        changes = {c.path: c for c in gitio.changed_files(root, base, gitio.snapshot(root))}
        self.assertEqual(changes["a.py"].status, "M")
        self.assertEqual(changes["b.py"].status, "D")
        self.assertEqual(changes["new.py"].status, "R")
        self.assertEqual(changes["new.py"].old_path, "old.py")

    def test_hunks_zero_context(self):
        lines = ["l%d\n" % i for i in range(1, 13)]
        lines[1] = "old\n"
        root = make_repo({"f.txt": "".join(lines)})
        base = head_tree(root)
        lines[1] = "new\n"
        lines[9] = "ten\n"
        write(root, "f.txt", "".join(lines))
        hunks = gitio.hunks(root, base, gitio.snapshot(root), "f.txt")
        self.assertEqual(len(hunks), 2)
        self.assertEqual(hunks[0].removed, [(2, "old")])
        self.assertEqual(hunks[0].added, [(2, "new")])
        self.assertEqual(hunks[1].added, [(10, "ten")])

    def test_paths_with_spaces_and_binary(self):
        root = make_repo({"dir with space/ünï.txt": "a\n", "img.bin": b"\x00\x01"})
        base = head_tree(root)
        write(root, "dir with space/ünï.txt", "b\n")
        write(root, "img.bin", b"\x00\x02\x03")
        changes = {c.path: c for c in gitio.changed_files(root, base, gitio.snapshot(root))}
        self.assertIn("dir with space/ünï.txt", changes)
        self.assertFalse(changes["dir with space/ünï.txt"].binary)
        self.assertTrue(changes["img.bin"].binary)
        hunks = gitio.hunks(root, base, gitio.snapshot(root), "dir with space/ünï.txt")
        self.assertEqual(hunks[0].added, [(1, "b")])

    def test_find_root_from_subdir_and_outside(self):
        root = make_repo({"src/a.py": "a\n"})
        self.assertEqual(gitio.find_root(root / "src").resolve(), root.resolve())
        import tempfile
        from pathlib import Path
        with self.assertRaises(gitio.GitError):
            gitio.find_root(Path(tempfile.mkdtemp()))


if __name__ == "__main__":
    unittest.main()
