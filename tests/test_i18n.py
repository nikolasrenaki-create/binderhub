"""Texts added by the QA audit fixes are translated in every language (QA audit follow-up). Run: python3 -m unittest discover tests"""
import json, os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANGS = ("de", "fr", "it", "es", "el")
NEW = ["Find a version", "No version matches", "{0} printings in all sets", "Rarity not confirmed yet",
       "The source gave no valid rarity for this printing; it is waiting for a check against the official card database",
       "Checking which cards are for sale…", "Could not check which cards are for sale", "Try again",
       "Lots and bundles are not available yet", "Could not load lots", "They start with the next site update.",
       "This feature starts with the next site update",
       "Your latest stock changes are not saved in this browser (storage is full or blocked). Export them so nothing is lost.", "Export"]


class Translations(unittest.TestCase):
    def test_new_texts_are_translated(self):
        for l in LANGS:
            with open(os.path.join(ROOT, "i18n", f"{l}.json"), encoding="utf-8") as f:
                d = json.load(f)
            missing = [k for k in NEW if not d.get(k) or d[k] == k]
            self.assertEqual(missing, [], l)
            for k in NEW:           # placeholders survive translation
                self.assertEqual(k.count("{0}"), d[k].count("{0}"), (l, k))

    def test_texts_are_in_the_page(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            page = f.read()
        with open(os.path.join(ROOT, "js", "backend.js"), encoding="utf-8") as f:
            page += f.read()
        for k in NEW:
            self.assertIn(k.replace("{0} ", ""), page, "a key for text the site no longer shows")


if __name__ == "__main__":
    unittest.main()
