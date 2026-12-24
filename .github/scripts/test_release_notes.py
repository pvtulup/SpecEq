import unittest

from release_notes import END, START, render


class ReleaseNotesTests(unittest.TestCase):
    readme = f"Before\n{START}\nOld release\n{END}\nAfter"
    changelog = """# Changelog

## Unreleased

Future work.

## 1.2.3

A short summary.

- Details for the announcement.
  A second line.

## 1.2.2

Earlier changes.
"""

    def test_selects_exact_version_and_preserves_surroundings(self):
        readme, notes = render("1.2.3", self.changelog, self.readme)
        self.assertIn("A short summary.", readme)
        self.assertIn("/releases/tag/v1.2.3", readme)
        self.assertNotIn("Details", readme)
        self.assertTrue(readme.startswith(f"Before\n{START}"))
        self.assertTrue(readme.endswith(f"{END}\nAfter"))
        self.assertIn("A second line.", notes)
        self.assertIn("speceq==1.2.3", notes)
        self.assertNotIn("Earlier", notes)
        self.assertNotIn("Future", notes)
        self.assertEqual(render("1.2.3", self.changelog, readme), (readme, notes))

    def test_bullet_only_changelog(self):
        text, notes = render("1.0.0", "## 1.0.0\n- One\n- Two", self.readme)
        self.assertIn("One", text)
        self.assertNotIn("Two", text)
        self.assertIn("- Two", notes)

    def test_rejects_missing_or_ambiguous_information(self):
        for log in ["## 1.2.30\nOther", "## 1.2.3\n", self.changelog * 2]:
            with self.assertRaises(ValueError):
                render("1.2.3", log, self.readme)
        for text in ["", END + START, self.readme * 2]:
            with self.assertRaises(ValueError):
                render("1.2.3", self.changelog, text)
