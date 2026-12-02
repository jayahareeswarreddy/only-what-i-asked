import re
import unittest

from helpers import ROOT, run_cli

SKILL = ROOT / "skills" / "only-what-i-asked"


class SkillMdTests(unittest.TestCase):
    def test_frontmatter_and_commands(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front, body = text[4:].split("\n---\n", 1)
        self.assertIn("name: only-what-i-asked", front)
        desc = re.search(r"^description:\s*(.+)$", front, re.M).group(1)
        self.assertLessEqual(len(desc), 1024)
        self.assertIn("every", desc)
        self.assertIn("edit", desc)
        self.assertLessEqual(len(body.splitlines()), 150)

        help_text = run_cli(ROOT, "--help").stdout
        listed = set(re.search(r"\{([a-z,]+)\}", help_text).group(1).split(","))
        used = set(re.findall(r"owia\.py (\w+)", body))
        self.assertTrue(used, "SKILL.md must show the commands")
        self.assertLessEqual(used, listed)

    def test_patterns_reference(self):
        text = (SKILL / "references" / "patterns.md").read_text(encoding="utf-8")
        for n in range(1, 9):
            self.assertIn("P%d" % n, text)


if __name__ == "__main__":
    unittest.main()
