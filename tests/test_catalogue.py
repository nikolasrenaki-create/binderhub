"""Catalogue accuracy regression tests (QA audit BH-01, BH-02, BH-03). Run: python3 -m unittest discover tests"""
import json, os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import catalogue_lib as L, catalogue_rules as R  # noqa: E402
import build_catalogue as bc  # noqa: E402

BAD_YGO = {"New", "2", "3", "Reprint", "New artwork", "European & Oceanian debut", "European debut", "Oceanian debut",
           "force-SMW", "PLatinum Secret Rare", "Cr", "Starfoil", "Extra Secret"}


def load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def rows(game):
    return L.read(game)[1]


def find(rs, number, **kw):
    return [r for r in rs if r["number"] == number and all(r[k] == v for k, v in kw.items())]


class PublishedYugioh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.rows = L.read("yugioh")

    def test_no_invalid_rarities(self):
        bad = [r["key"] for r in self.rows if r["rarity"] in BAD_YGO or (r["rarity"] and r["rarity"] not in R.CANON_YGO)]
        self.assertEqual(bad, [])

    def test_one_filter_option_per_rarity(self):
        low = [r.lower() for r in self.d["rars"] if r]
        self.assertEqual(len(low), len(set(low)), "two spellings of one rarity would show twice in the filter")

    def test_audited_examples(self):
        for no, name in (("WCPP-EN009", "Red-Eyes Darkness Dragon"), ("WCPP-EN010", "Vampire Genesis"), ("WCPP-EN011", "Infernal Flame Emperor")):
            self.assertEqual([r["rarity"] for r in find(self.rows, no, name=name)], ["Rare"], no)
        psy = find(self.rows, "RA05-EN002", name="PSY-Frame Driver")
        self.assertIn("Platinum Secret Rare", [r["rarity"] for r in psy])
        self.assertEqual(len(psy), 7, "the other six legitimate rarities of the printing stay")
        al = load("data/yugioh/aliases.json")
        plat = {k: v for k, v in al.items() if "|PLatinum Secret Rare|" in k}
        self.assertEqual(len(plat), 80)
        self.assertTrue(all(v == k.replace("PLatinum", "Platinum") for k, v in plat.items()))
        rabbit = find(self.rows, "RA05-EN136")
        self.assertEqual([r["rarity"] for r in rabbit], [""], "unknown rarity is quarantined, not guessed")

    def test_quarantine_lists_every_unconfirmed_row(self):
        q = load("data/yugioh/quarantine.json")
        keys = {x["key"] for x in q["quarantine"]}
        unconfirmed = [r for r in self.rows if not r["rarity"]]
        self.assertEqual(len(unconfirmed), len(q["quarantine"]))
        self.assertIn("RA05|RA05-EN136|force-SMW||0", keys)

    def test_aliases_are_safe(self):
        al = load("data/yugioh/aliases.json")
        live = {r["key"] for r in self.rows}
        self.assertFalse(live & set(al), "an old key must never shadow a live printing")
        for old, new in al.items():
            for k in (new if isinstance(new, list) else [new]):
                self.assertIn(k, live, f"{old} points at {k}, which does not exist")


class PublishedFusionWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows("dbsfw")

    def test_contingency_plan(self):
        cp = [r for r in self.rows if r["name"] == "Contingency Plan"]
        self.assertEqual([(r["set"], r["number"], r["rarity"], r["img"]) for r in cp], [("FB12", "FB12-120", "C", "FB12-120.webp")])
        self.assertEqual([r["name"] for r in find(self.rows, "FB12-112", set="FB12")], ["Frieza"])

    def test_piccolo_fb10_067(self):
        p = find(self.rows, "FB10-067", set="FB10")
        self.assertEqual([(r["name"], r["rarity"], r["img"]) for r in p], [("Piccolo", "R", "FB10-067.webp")])
        promo = find(self.rows, "FB10-067", set="DBSFW_TPR")
        self.assertEqual([(r["rarity"], r["version"]) for r in promo], [("R", "Limited Pack 26-27 WAVE2")])
        self.assertNotEqual(promo[0]["img"], "FB10-068_p1.webp", "not another card's parallel")

    def test_real_fb10_068_untouched(self):
        p = find(self.rows, "FB10-068", set="FB10")
        self.assertEqual([(r["name"], r["rarity"], r["img"]) for r in p], [("Piccolo", "UC", "FB10-068.webp")])
        self.assertEqual(len(find(self.rows, "FB10-068", set="FB10_PR")), 1)

    def test_no_number_conflicts_left(self):
        d, rs = L.read("dbsfw")
        sets = [s[:-1] for s in d["sets"]]
        si = {s[0] + "\0" + s[1]: i for i, s in enumerate(sets)}
        cards = [[r["name"], si[r["set"] + "\0" + r["set_name"]], r["number"], r["rarity"], r["version"], r["img"], r["price"], r["type"]] for r in rs]
        _, rep = R.validate("dbsfw", sets, cards, overrides={})
        self.assertEqual(rep["review"], [])


class Rules(unittest.TestCase):
    """What a future import may bring: the rules must stop it reaching the site."""
    SETS = [["WCPP", "World Championship 2010 Card Pack", "2010-08-01", ""], ["XYZ", "Some Deck", "2026-01-01", ""]]

    def run_rules(self, cards, overrides=None):
        return R.validate("yugioh", self.SETS, cards, overrides=overrides or {})

    def test_metadata_with_real_rarity_is_a_duplicate(self):
        out, rep = self.run_rules([["Vampire Genesis", 0, "WCPP-EN010", "Rare", "", 1, 0.5, "Effect Monster"],
                                   ["Vampire Genesis", 0, "WCPP-EN010", "Reprint", "", 1, None, "Effect Monster"]])
        self.assertEqual([c[3] for c in out], ["Rare"])
        self.assertEqual(rep["aliases"], {"WCPP|WCPP-EN010|Reprint||0": "WCPP|WCPP-EN010|Rare||0"})

    def test_metadata_alone_is_quarantined_not_guessed(self):
        for bad in ("New", "2", "3", "New artwork", "European debut", "Oceanian debut", "European & Oceanian debut", "force-SMW"):
            out, rep = self.run_rules([["Allure Dance", 1, "XYZ-EN060", bad, "", 1, None, "Trap"]])
            self.assertEqual(out[0][3], "", bad)
            self.assertEqual(rep["quarantine"][0]["source_rarity"], bad)

    def test_unknown_value_is_quarantined(self):
        out, rep = self.run_rules([["X", 1, "XYZ-EN001", "Hyper Mega Rare", "", 1, None, "Spell"]])
        self.assertEqual(out[0][3], "")
        self.assertEqual(rep["quarantine"][0]["why"], "unknown rarity")

    def test_capitalisation_is_canonical(self):
        out, rep = self.run_rules([["PSY-Frame Driver", 1, "XYZ-EN002", "PLatinum Secret Rare", "", 1, 1.0, "Normal Monster"],
                                   ["PSY-Frame Driver", 1, "XYZ-EN002", "ultra rare", "", 1, 1.0, "Normal Monster"]])
        self.assertEqual(sorted(c[3] for c in out), ["Platinum Secret Rare", "Ultra Rare"])

    def test_multiple_legitimate_rarities_kept(self):
        cards = [["Card", 1, "XYZ-EN003", r, "", 1, None, "Spell"] for r in ("Common", "Super Rare", "Starlight Rare")]
        out, rep = self.run_rules(cards)
        self.assertEqual([c[3] for c in out], ["Common", "Super Rare", "Starlight Rare"])
        self.assertEqual(rep["aliases"], {})

    def test_override_must_match_exactly_one_row(self):
        ov = {"yugioh": {"rows": [{"set": "XYZ", "number": "XYZ-EN009", "name": "Nobody", "to_rarity": "Rare"}]}}
        _, rep = self.run_rules([["Card", 1, "XYZ-EN003", "Common", "", 1, None, "Spell"]], ov)
        self.assertTrue(any("override" in x for x in rep["review"]))

    def test_dragon_ball_name_number_mismatch_is_reported(self):
        sets = [["FB10", "Cross Force", "2026-01-01", "Booster"]]
        _, rep = R.validate("dbsfw", sets, [["Piccolo - FB10-067", 0, "FB10-068", "R", "", "FB10-068.webp", None, "Battle"],
                                            ["Piccolo", 0, "FB10-068", "UC", "", "FB10-068.webp", None, "Battle"]], overrides={})
        self.assertTrue(any("FB10-067" in x.get("problem", "") for x in rep["review"]))


class Importer(unittest.TestCase):
    """build_catalogue.dragonball() with TCGplayer's audited mistakes, offline (no network)."""

    def test_pictures_follow_confirmed_numbers_and_skip_doubtful_ones(self):
        groups = [({"groupId": 1, "abbreviation": "FB12", "name": "Reach the God", "publishedOn": "2026-11-01"}, [
            {"productId": 11, "name": "Frieza", "extendedData": [{"name": "Number", "value": "FB12-112"}, {"name": "Rarity", "value": "UC"}]},
            {"productId": 12, "name": "Contingency Plan", "extendedData": [{"name": "Number", "value": "FB12-112"}, {"name": "Rarity", "value": "C"}]},
            {"productId": 13, "name": "Mystery Card", "extendedData": [{"name": "Number", "value": "FB12-050"}, {"name": "Rarity", "value": "C"}]},
            {"productId": 14, "name": "Other Card", "extendedData": [{"name": "Number", "value": "FB12-050"}, {"name": "Rarity", "value": "R"}]},
        ], []), ({"groupId": 2, "abbreviation": "DBSFW_TPR", "name": "Tournament and Championship Promos", "publishedOn": "2026-01-01"}, [
            {"productId": 21, "name": "Piccolo - FB10-067 (Limited Pack 26-27 WAVE2)", "extendedData": [{"name": "Number", "value": "FB10-068"}, {"name": "Rarity", "value": "R"}]},
        ], [])]
        imgs = {"FB12-112": "FB12-112.webp", "FB12-120": "FB12-120.webp", "FB12-050": "FB12-050.webp", "FB10-067": "FB10-067.webp",
                "FB10-067_p1": "FB10-067_p1.webp", "FB10-068_p1": "FB10-068_p1.webp"}
        old = (bc.tcgcsv, bc.official)
        bc.tcgcsv, bc.official = (lambda *a: iter(groups)), (lambda finder, what: imgs)
        try:
            _, sets, out = bc.dragonball(None, True, 80, "fw")
        finally:
            bc.tcgcsv, bc.official = old
        by = {(sets[c[1]][0], c[0], c[3]): c for c in out}
        cp = by[("FB12", "Contingency Plan", "C")]
        self.assertEqual((cp[2], cp[5]), ("FB12-120", "FB12-120.webp"), "confirmed number, its own official picture")
        self.assertEqual(by[("FB12", "Frieza", "UC")][5], "FB12-112.webp")
        self.assertEqual({by[("FB12", n, r)][5] for n, r in (("Mystery Card", "C"), ("Other Card", "R"))}, {"13", "14"},
                         "two cards on one number: TCGplayer's own pictures, not a guess")
        promo = [c for c in out if sets[c[1]][0] == "DBSFW_TPR"][0]
        self.assertEqual(promo[2], "FB10-067")
        self.assertEqual(promo[5], "21", "a promo version keeps its product picture, never another card's parallel")


class Generated(unittest.TestCase):
    def test_files_follow_the_rules(self):
        import subprocess
        for cmd in (["tools/repair_catalogue.py", "--check"], ["tools/build_setup.py", "--check"]):
            r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
