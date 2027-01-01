"""Catalogue accuracy regression tests (QA audit BH-01 to BH-07). Run: python3 -m unittest discover tests"""
import datetime, json, os, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import catalogue_lib, catalogue_lib as L, catalogue_rules as R  # noqa: E402
import build_catalogue as bc, price_match, update_prices  # noqa: E402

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
        # "Reprint": Konami lists WCPP-EN009 only as Rare, so the row is a confirmed duplicate of the Rare printing
        for no, name in (("WCPP-EN009", "Red-Eyes Darkness Dragon"), ("WCPP-EN010", "Vampire Genesis"), ("WCPP-EN011", "Infernal Flame Emperor")):
            self.assertEqual(sorted(r["rarity"] for r in find(self.rows, no, name=name)), ["Rare"], no)
        self.assertEqual(load("data/yugioh/aliases.json")["WCPP|WCPP-EN009|Reprint||0"], "WCPP|WCPP-EN009|Rare||0")
        # "New" in MAMO: Konami lists two Ultra Rare printings (artwork 1 and 2); the first keeps its key, the second is
        # the extended art. Old keys lead to the first: the site never showed which artwork a listing was for
        mamo = load("data/yugioh/aliases.json")["MAMO|MAMO-EN001|New||0"]
        self.assertEqual(mamo, "MAMO|MAMO-EN001|Ultra Rare||0")
        self.assertIn("MAMO|MAMO-EN001|Ultra Rare|Extended art|0", {r["key"] for r in self.rows})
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
        # the nightly update may add new rows nobody has checked yet: only the ones checked so far must say what Konami lists
        checked = set(R.load_overrides()["yugioh"]["pending"])
        self.assertTrue(all(x["official"]["source"].startswith("https://www.db.yugioh-card.com/") for x in q["quarantine"] if x["key"] in checked),
                        "each checked row still pending says what Konami lists")

    def test_konami_confirmations_have_sources(self):
        rows = R.load_overrides()["yugioh"]["rows"]
        k = [o for o in rows if "to_rarity" in o or "duplicate_of" in o]
        self.assertGreaterEqual(len(k), 219)
        self.assertTrue(all(o["source"][0].startswith("https://www.db.yugioh-card.com/yugiohdb/card_search.action?ope=2&cid=") for o in k))

    def test_aliases_are_safe(self):
        al = load("data/yugioh/aliases.json")
        live = {r["key"] for r in self.rows}
        self.assertFalse(live & {k for k, v in al.items() if not isinstance(v, dict)}, "an old key must never shadow a live printing")
        by = {r["key"]: r["name"] for r in self.rows}
        for old, new in al.items():
            if isinstance(new, dict):      # only what was saved under another card's name moves; the key is today's card's
                self.assertNotEqual(by[old], new["name"], old)
                new = new["to"]
            for k in (new if isinstance(new, list) else [new]):
                self.assertIn(k, live, f"{old} points at {k}, which does not exist")


class PublishedFusionWorld(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows("dbsfw")

    def test_contingency_plan(self):
        cp = [r for r in self.rows if r["name"] == "Contingency Plan"]
        self.assertEqual([(r["number"], r["rarity"], r["img"]) for r in cp if r["set"] == "FB12"], [("FB12-120", "C", "FB12-120.webp")])
        self.assertEqual({r["number"] for r in cp}, {"FB12-120"}, "also in the release event set (FB12_PR)")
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


class PublishedNames(unittest.TestCase):
    """BH-04 to BH-07: names and numbers as the publishers list them; old keys and names still resolve."""

    def test_great_ape_is_part_of_the_name(self):
        rs = rows("dbsfw")
        ga = [r for r in rs if r["name"].endswith("(Great Ape)")]
        self.assertEqual(len(ga), 11)
        self.assertFalse([r["key"] for r in rs if "Great Ape" in r["version"]])
        self.assertEqual({r["version"] for r in ga}, {""})
        b = find(rs, "FB11-113", set="FB11")
        self.assertEqual([(r["name"], r["rarity"]) for r in b], [("Bardock (Great Ape)", "R")])
        al = load("data/dbsfw/aliases.json")
        self.assertEqual(al["FB11|FB11-100|C|Great Ape|0"], "FB11|FB11-100|C||0")
        live = {r["key"] for r in rs}
        self.assertTrue(all(v in live for v in al.values() if isinstance(v, str)))

    def test_pictures_confirmed_by_variant(self):
        # Bandai's detail pages: <no> is the booster card, <no>_p1 the release event (or WAVE2 promo) version
        rs = rows("dbsfw")
        img = {r["key"]: r["img"] for r in rs}
        for no in ("FB11-100", "FB11-107", "FB11-109", "FB11-117"):
            k = [r["key"] for r in rs if r["number"] == no and r["set"] == "FB11"][0]
            self.assertEqual(img[k], f"{no}.webp")
            k = [r["key"] for r in rs if r["number"] == no and r["set"] == "FB11_PR"][0]
            self.assertEqual(img[k], f"{no}_p1.webp")
        self.assertEqual(img["FB11|FB11-113|R||0"], "FB11-113.webp")
        self.assertEqual(img["FB10|FB10-050|UC||0"], "FB10-050.webp")
        self.assertEqual(img["FB10_PR|FB10-050|UC||0"], "FB10-050_p1.webp")
        self.assertEqual(img["DBSFW_TPR|FB10-067|R|Limited Pack 26-27 WAVE2|0"], "FB10-067_p1.webp")
        self.assertNotIn("review", load("data/dbsfw/quarantine.json"), "nothing left to check")

    def test_masters_numbers(self):
        rs = rows("dbsm")
        self.assertFalse([r["key"] for r in rs if r["number"] != r["number"].upper() or r["number"].startswith("BT0-")])
        self.assertEqual([r["set"] for r in find(rs, "BT24-043")], ["BT24", "BT24_PR"])
        self.assertEqual(find(rs, "BT26-016", set="BT26")[0]["name"], "Android 18, Deadly Combat Settled")
        al = load("data/dbsm/aliases.json")
        self.assertLessEqual({"BT24_PR|BT0-043|Uncommon||0": "BT24_PR|BT24-043|Uncommon||0", "BT24|BT0-043|Uncommon||0": "BT24|BT24-043|Uncommon||0",
                              "BT26|Bt26-016|Super Rare||0": "BT26|BT26-016|Super Rare||0"}.items(), al.items())

    def test_masters_names_keep_parallels(self):
        rs = rows("dbsm")
        names = {r["name"] for r in rs}
        for bad in ("Master Rashi", "San Goku", "Krillian", "Ginyo", "Confrentation", "Transfornation", "Begining", "Interplanitary", "Thist ", "Enegry"):
            self.assertFalse([n for n in names if bad in n], bad)
        self.assertEqual(len(find(rs, "BT31-047", name="SS4 Son Goku & SS4 Vegeta, Hopes Intertwined")), 2)
        # flagged for review only (R-publisher), not part of BH-06: left as the source has them
        self.assertTrue(find(rs, "BT30-082", name="Brianna De Chateau // The 2nd Universe's Witchy Warriors"))
        fn = load("data/dbsm/cat.json")["formerNames"]
        self.assertEqual(fn["Master Rashi, Backing Up Comrades"], "Master Roshi, Backing Up Comrades")

    def test_empire_of_endymion(self):
        d, rs = L.read("yugioh")
        r = find(rs, "BLGG-EN043")
        self.assertEqual([(x["name"], x["rarity"], x["key"]) for x in r], [("Empire of Endymion", "Secret Rare", "BLGG|BLGG-EN043|Secret Rare||0")])
        self.assertEqual(d["formerNames"], {"Endymion Empire": "Empire of Endymion"}, "the old name stays searchable")


class Rules(unittest.TestCase):
    """What a future import may bring: the rules must stop it reaching the site."""
    SETS = [["WCPP", "World Championship 2010 Card Pack", "2010-08-01", ""], ["XYZ", "Some Deck", "2026-01-01", ""]]

    def run_rules(self, cards, overrides=None):
        return R.validate("yugioh", self.SETS, cards, overrides=overrides or {})

    def test_metadata_next_to_a_real_rarity_is_kept_unconfirmed(self):
        out, rep = self.run_rules([["Vampire Genesis", 0, "WCPP-EN010", "Rare", "", 1, 0.5, "Effect Monster"],
                                   ["Vampire Genesis", 0, "WCPP-EN010", "Reprint", "", 1, None, "Effect Monster"]])
        self.assertEqual([c[3] for c in out], ["Rare", ""], "not dropped, not given the sibling's rarity")
        self.assertEqual(rep["aliases"], {"WCPP|WCPP-EN010|Reprint||0": "WCPP|WCPP-EN010|||0"})
        self.assertEqual(rep["quarantine"][0]["siblings"], ["Rare"])

    def test_confirmed_second_printing_takes_the_next_key(self):
        ov = {"yugioh": {"rows": [{"set": "XYZ", "number": "XYZ-EN001", "name": "Card", "rarity": "New", "to_rarity": "Ultra Rare"}]}}
        out, rep = self.run_rules([["Card", 1, "XYZ-EN001", "New", "", 1, None, "Spell"],
                                   ["Card", 1, "XYZ-EN001", "Ultra Rare", "", 1, 2.0, "Spell"]], ov)
        self.assertEqual([c[6] for c in out], [2.0, None], "the existing printing comes first and keeps ...|0")
        self.assertEqual(rep["aliases"], {"XYZ|XYZ-EN001|New||0": "XYZ|XYZ-EN001|Ultra Rare||1"})

    def test_confirmed_duplicate_is_dropped_onto_that_printing(self):
        ov = {"yugioh": {"rows": [{"set": "WCPP", "number": "WCPP-EN009", "name": "R", "rarity": "Reprint", "duplicate_of": "Rare"}]}}
        out, rep = self.run_rules([["R", 0, "WCPP-EN009", "Common", "", 1, None, "N"], ["R", 0, "WCPP-EN009", "Rare", "", 1, 1.0, "N"],
                                   ["R", 0, "WCPP-EN009", "Reprint", "", 1, None, "N"]], ov)
        self.assertEqual([c[3] for c in out], ["Common", "Rare"])
        self.assertEqual(rep["aliases"], {"WCPP|WCPP-EN009|Reprint||0": "WCPP|WCPP-EN009|Rare||0"})

    def test_key_the_source_corrected_itself_still_finds_the_card(self):
        # the source now prints the confirmed value: the key saved before it changed must still lead to the card
        ov = {"yugioh": {"rows": [{"set": "XYZ", "number": "XYZ-EN001", "name": "Card", "rarity": "New", "to_rarity": "Ultra Rare"}]}}
        out, rep = self.run_rules([["Card", 1, "XYZ-EN001", "Ultra Rare", "", 1, 2.0, "Spell"]], ov)
        self.assertEqual(rep["aliases"], {"XYZ|XYZ-EN001|New||0": "XYZ|XYZ-EN001|Ultra Rare||0"})
        self.assertEqual(rep["fixed"], [])
        # unless another printing has that key today: it stays that printing's
        out, rep = self.run_rules([["Card", 1, "XYZ-EN001", "Ultra Rare", "", 1, 2.0, "Spell"],
                                   ["Other Card", 1, "XYZ-EN001", "New", "", 2, None, "Spell"]], ov)
        self.assertEqual(rep["aliases"], {"XYZ|XYZ-EN001|New||0": "XYZ|XYZ-EN001|||0"}, "the other card's own key, not the corrected one")

    def test_spelling_duplicate_is_dropped(self):
        out, rep = self.run_rules([["Bitron", 1, "XYZ-EN001", "Starfoil Rare", "", 1, 1.4, "Normal Monster"],
                                   ["Bitron", 1, "XYZ-EN001", "Starfoil", "", 1, None, "Normal Monster"]])
        self.assertEqual([c[3] for c in out], ["Starfoil Rare"])
        self.assertEqual(rep["aliases"], {"XYZ|XYZ-EN001|Starfoil||0": "XYZ|XYZ-EN001|Starfoil Rare||0"})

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

    def test_publisher_name_parts_stay_in_the_name(self):
        sets = [["FB11", "Brightness of Hope", "2026-10-16", "Booster"]]
        out, rep = R.validate("dbsfw", sets, [["Fasha", 0, "FB11-100", "C", "Great Ape", "FB11-100_p1.webp", None, "Battle"],
                                              ["Tora", 0, "FB11-107", "UC", "Great Ape · Alternate Art", "1", None, "Battle"],
                                              ["Son Goku (Mini)", 0, "FB11-001", "SR", "", "1", None, "Battle"]], overrides={})
        self.assertEqual([(c[0], c[4]) for c in out], [("Fasha (Great Ape)", ""), ("Tora (Great Ape)", "Alternate Art"), ("Son Goku (Mini)", "")])
        self.assertEqual(out[0][5], "FB11-100_p1.webp", "the picture is not guessed; it is listed for review")
        self.assertTrue(any(x.get("img") == "FB11-100_p1.webp" for x in rep["review"]))
        self.assertEqual(rep["aliases"]["FB11|FB11-100|C|Great Ape|0"], "FB11|FB11-100|C||0")

    def test_masters_numbers_are_upper_case(self):
        out, rep = R.validate("dbsm", [["BT26", "Ultimate Advent", "", "Booster"]],
                              [["Android 18", 0, "Bt26-016", "Super Rare", "", "1", None, "Battle"]], overrides={})
        self.assertEqual(out[0][2], "BT26-016")
        self.assertEqual(rep["aliases"], {"BT26|Bt26-016|Super Rare||0": "BT26|BT26-016|Super Rare||0"})

    def test_renamed_card_keeps_its_old_name_searchable(self):
        ov = {"yugioh": {"rows": [{"set": "XYZ", "number": "XYZ-EN043", "name": "Endymion Empire", "to_name": "Empire of Endymion"}]}}
        for name in ("Endymion Empire", "Empire of Endymion"):        # before and after the source is corrected
            out, rep = self.run_rules([[name, 1, "XYZ-EN043", "Secret Rare", "", 1, None, "Spell"]], ov)
            self.assertEqual(out[0][0], "Empire of Endymion")
            self.assertEqual(rep["names"], {"Endymion Empire": "Empire of Endymion"})
            self.assertEqual(rep["aliases"], {}, "a name is not part of the key")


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
        # the whole build: the number was corrected above, the confirmed picture must still arrive (lost on 21 December)
        fixed, rep = R.validate("dbsfw", sets, out)
        promo = [c for c in fixed if sets[c[1]][0] == "DBSFW_TPR"][0]
        self.assertEqual(promo[5], "FB10-067_p1.webp")

    def test_official_site_down_keeps_published_pictures(self):
        # 21 December: one dropped connection replaced 9,727 official Masters pictures with TCGplayer's
        import contextlib, io, tempfile
        def product(i, no):
            return {"productId": i, "name": f"Card {i}", "extendedData": [{"name": "Number", "value": no}, {"name": "Rarity", "value": "Common"}]}
        products = [product(1, "BT1-001")]
        def down():
            raise OSError("IncompleteRead")
        old = (bc.tcgcsv, bc.masters_images, bc.OUT, bc.ROOT, R.load_overrides)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            bc.OUT, bc.ROOT, R.load_overrides = os.path.join(tmp, "data"), tmp, lambda path=None: {}
            bc.tcgcsv = lambda *a: iter([({"groupId": 1, "abbreviation": "BT1", "name": "Galactic Battle", "publishedOn": "2017-07-28"}, products, [])])
            try:
                bc.masters_images = lambda: {"BT1-001": "BT1-001.png"}
                bc.write("dbsm", "DB Masters", *bc.dragonball(None, True, 27, "masters"))
                bc.masters_images = down
                products.append(product(2, "BT1-002"))
                bc.write("dbsm", "DB Masters", *bc.dragonball(None, True, 27, "masters"))
                d, rs = L.read("dbsm", tmp)
            finally:
                bc.tcgcsv, bc.masters_images, bc.OUT, bc.ROOT, R.load_overrides = old
        self.assertEqual({r["number"]: r["img"] for r in rs}, {"BT1-001": "BT1-001.png", "BT1-002": "2"})
        self.assertNotIn("_keepPictures", d)

    def test_great_ape_is_read_as_a_name(self):
        groups = [({"groupId": 1, "abbreviation": "FB11", "name": "Brightness of Hope", "publishedOn": "2026-10-16"}, [
            {"productId": 31, "name": "Fasha (Great Ape)", "extendedData": [{"name": "Number", "value": "FB11-100"}, {"name": "Rarity", "value": "C"}]},
            {"productId": 32, "name": "Bardock (Great Ape) (Alternate Art)", "extendedData": [{"name": "Number", "value": "FB11-113"}, {"name": "Rarity", "value": "R"}]},
        ], [])]
        imgs = {"FB11-100": "FB11-100.webp", "FB11-100_p1": "FB11-100_p1.webp"}
        old = (bc.tcgcsv, bc.official)
        bc.tcgcsv, bc.official = (lambda *a: iter(groups)), (lambda finder, what: imgs)
        try:
            _, sets, out = bc.dragonball(None, True, 80, "fw")
        finally:
            bc.tcgcsv, bc.official = old
        self.assertEqual([(c[0], c[4], c[5]) for c in out], [("Fasha (Great Ape)", "", "FB11-100.webp"), ("Bardock (Great Ape)", "Alternate Art", "32")])


class DuplicatePrintings(unittest.TestCase):
    """The 41 look-alike pairs of 27 December 2026: 3 real duplicates (merged), 38 second artworks (told apart)."""
    PAIRS = load("tests/fixtures/duplicate_printings_2026-12-27.json")
    MAMO = ["Dark Magician, the Pharaoh's Servant", 1, "MAMO-EN001"]
    FIRST = "MAMO|MAMO-EN001|Ultra Rare||0"
    SECOND = "MAMO|MAMO-EN001|Ultra Rare|Extended art|0"
    SETS = [["ST-25", "Buggy", "", ""], ["MAMO", "Magnificent Monsters", "", ""], ["OP14-EB04", "Azure", "", ""]]

    def run_rules(self, game, cards, ov=None):
        """validate() with only the given corrections; checks that running it on its own result changes nothing."""
        ov = {game: {"rows": ov or []}}
        out, rep = R.validate(game, self.SETS, cards, ov)
        again, rep2 = R.validate(game, self.SETS, out, ov)
        self.assertEqual(out, again)
        self.assertTrue(all(rep["aliases"].get(k) == v for k, v in rep2["aliases"].items()))
        self.assertEqual([r for r in rep["review"] + rep2["review"] if "override" in r], [])
        return out, rep

    def confirmed(self, game, no):
        return [o for o in R.load_overrides()[game]["rows"] if o["number"] == no]

    def test_every_pair_of_the_list(self):
        self.assertEqual(len(self.PAIRS), 41)
        self.assertEqual(sum(p["became"] is None for p in self.PAIRS), 3)
        for game in ("yugioh", "onepiece"):
            by = {r["key"]: r for r in rows(game)}
            al = load(f"data/{game}/aliases.json")
            for p in (p for p in self.PAIRS if p["game"] == game):
                a = by[p["first"]]
                self.assertEqual(a["name"], p["name"])
                self.assertNotIn(p["second"], by)
                self.assertEqual(al[p["second"]], p["first"])
                base = p["first"].rsplit("|", 2)[0]
                if p["became"]:
                    b = by[f"{base}|{p['became']}|0"]
                    self.assertEqual((b["name"], b["rarity"]), (a["name"], a["rarity"]))
                    self.assertNotEqual(b["img"], a["img"], "its own picture")
                    self.assertIsNone(b["price"], "never the other artwork's price")
                else:
                    self.assertEqual([k for k in by if k.startswith(base + "|")], [p["first"]])

    def test_second_artworks_have_official_sources(self):
        for game, host in (("yugioh", "https://www.db.yugioh-card.com/yugiohdb/"), ("onepiece", "https://en.onepiece-cardgame.com/cardlist/")):
            two = [o for o in R.load_overrides()[game]["rows"] if "second_of" in o]
            self.assertEqual(len(two), 37 if game == "yugioh" else 1)
            for o in two:
                self.assertTrue(o["source"][0].startswith(host) and "tcgplayer.com/product/" in o["source"][1], o["number"])
                self.assertTrue(o["to_version"] and o["to_img"])

    def test_no_game_publishes_two_printings_that_look_the_same(self):
        for g in L.GAMES:
            seen = {}
            for r in rows(g):
                if r["rarity"]:
                    k = (r["set"], r["set_name"], r["number"], r["name"], r["rarity"], r["version"], str(r["img"]))
                    self.assertNotIn(k, seen, g)
                    seen[k] = 1

    def test_print_the_source_lists_twice_is_published_once(self):
        a = ["Alvida", 0, "ST25-001", "C", "", "ST25-001", 4.66, "Character"]
        out, rep = self.run_rules("onepiece", [a, list(a), ["Buggy", 0, "ST25-004", "SR", "", "ST25-004", 1.3, ""]])
        self.assertEqual([c[2] for c in out], ["ST25-001", "ST25-004"])
        self.assertEqual(rep["aliases"], {"ST-25|ST25-001|C||1": "ST-25|ST25-001|C||0"})
        self.assertEqual([d["duplicate_of"] for d in rep["dropped"]], ["ST-25|ST25-001|C||0"])

    def test_another_picture_name_or_version_is_not_a_duplicate(self):
        a = ["Jack", 0, "X-1", "SR", "", "X-1", 1, ""]
        cards = [a, ["Jack", 0, "X-1", "SR", "", "X-1_p1", 6, ""], ["Jack (SP)", 0, "X-1", "SR", "", "X-1", 9, ""], ["Jack", 0, "X-1", "SR", "Parallel", "X-1", 6, ""]]
        out, rep = self.run_rules("onepiece", cards)
        self.assertEqual((out, rep["aliases"], rep["dropped"]), (cards, {}, []))

    def test_games_with_an_id_per_product_never_merge(self):
        a = ["Son Goku", 0, "P-001", "PR", "", "P-001.webp", 1, ""]
        self.assertEqual(len(self.run_rules("dbsfw", [a, list(a)])[0]), 2)

    def test_rows_waiting_for_a_rarity_are_not_merged(self):
        a = self.MAMO
        out, rep = self.run_rules("yugioh", [a + ["New", "", 5, None, ""], a + ["2", "", 5, None, ""]])
        self.assertEqual((len(out), rep["dropped"]), (2, []))

    def test_second_artwork_whatever_the_source_writes(self):
        ov, a = self.confirmed("yugioh", "MAMO-EN001"), self.MAMO
        ur = a + ["Ultra Rare", "", 88570003, None, "Effect Monster"]
        ext = a + ["Ultra Rare", "Extended art", 88570003, None, "Effect Monster"]
        for other in (a + ["New", "", 88570003, None, "Effect Monster"], list(ur), ext):     # today, plainly twice, corrected
            for cards in ([ur, other], [other, ur]):
                out, rep = self.run_rules("yugioh", cards, ov)
                self.assertEqual(set(R.keys_of(self.SETS, out)), {self.FIRST, self.SECOND})
                pic = {c[4]: c[5] for c in out}
                self.assertEqual(pic[""], 88570003)
                self.assertIn("/product/714702_", pic["Extended art"])
                self.assertEqual(rep["aliases"], {"MAMO|MAMO-EN001|Ultra Rare||1": self.FIRST, "MAMO|MAMO-EN001|New||0": self.FIRST})

    def test_first_artwork_alone_is_never_taken_for_the_second(self):
        cards = [self.MAMO + ["Ultra Rare", "", 88570003, None, ""]]
        out, rep = R.validate("yugioh", self.SETS, cards, {"yugioh": {"rows": self.confirmed("yugioh", "MAMO-EN001")}})
        self.assertEqual(out, cards)
        self.assertEqual(len([r for r in rep["review"] if "override" in r]), 1, "the build stops and says so")

    def test_gecko_moria_alternate_art(self):
        a = ["Gecko Moria - OP14-080", 2, "OP14-080", "L", "", "OP14-080", 0.13, "Leader"]
        out, rep = self.run_rules("onepiece", [a, list(a)], self.confirmed("onepiece", "OP14-080"))
        self.assertEqual([(c[4], c[5], c[6]) for c in out], [("", "OP14-080", 0.13), ("Alternate Art", "OP14-080_p1", None)])
        self.assertEqual(rep["aliases"], {"OP14-EB04|OP14-080|L||1": "OP14-EB04|OP14-080|L||0"})
        # the source adds the printing itself: its own price stays
        out, _ = self.run_rules("onepiece", [a, a[:4] + ["Alternate Art", "OP14-080_p1", 10.82, "Leader"]], self.confirmed("onepiece", "OP14-080"))
        self.assertEqual([c[6] for c in out], [0.13, 10.82])

    def test_importer_with_the_source_answers(self):
        """onepiece() and yugioh() on the answers the two sources gave, then the rules: no look-alikes, nothing lost."""
        import tempfile
        op = lambda name, no, img, sfx: {"card_name": name, "set_id": "ST-25", "set_name": "Buggy", "card_set_id": no, "rarity": "C", "card_image_id": img,
                                         "market_price": 4.66, "card_type": "Character", "card_color": "Blue", "sub_types": "", "card_image": f"https://x/{no}{sfx}.jpg"}
        ygo = lambda r: {"set_name": "Magnificent Monsters", "set_code": "MAMO-EN001", "set_rarity": r, "set_price": "0"}
        files = {"op/sets.json": [], "op/setcards.json": [], "op/stcards.json": [op("Alvida", "ST25-001", "ST25-001", ""), op("Alvida", "ST25-001", "ST25-001", "_xelVoJm"),
                                                                                op("Alvida (Alternate Art)", "ST25-001", "ST25-001_p1", "")],
                 "ygo/sets.json": [{"set_name": "Magnificent Monsters", "set_code": "MAMO", "tcg_date": "2026-01-01"}], "ygo/staples.json": {"data": []},
                 "ygo/cards.json": {"data": [{"name": self.MAMO[0], "type": "Effect Monster", "card_images": [{"id": 88570003}],
                                              "card_sets": [ygo(r) for r in ("Grand Master Rare", "New", "Starlight Rare", "Ultra Rare")]}]}}
        with tempfile.TemporaryDirectory() as tmp:
            for p, v in files.items():
                os.makedirs(os.path.dirname(os.path.join(tmp, p)), exist_ok=True)
                with open(os.path.join(tmp, p), "w") as f:
                    json.dump(v, f)
            for fn, game, ov, want in ((bc.onepiece, "onepiece", [], {"ST-25|ST25-001|C||0", "ST-25|ST25-001|C|Alternate Art|0"}),
                                       (bc.yugioh, "yugioh", self.confirmed("yugioh", "MAMO-EN001"),
                                        {self.FIRST, self.SECOND, "MAMO|MAMO-EN001|Grand Master Rare||0", "MAMO|MAMO-EN001|Starlight Rare||0"})):
                _, sets, cards = fn(tmp, True)
                out, _ = R.validate(game, sets, cards, {game: {"rows": ov}})
                self.assertEqual(set(R.keys_of(sets, out)), want)
                self.assertEqual(R.same_looking(sets, out), [])

    def test_build_refuses_look_alikes(self):
        # a correction that makes a row look like another one must say whether it is a second artwork or a duplicate
        import unittest.mock as m
        a = ["Card", 0, "ST25-009", "C", "", "x", 1, ""]
        with m.patch.object(R, "validate", lambda g, s, c: (c, {})), m.patch.object(R, "publish_report") as pub:
            with self.assertRaisesRegex(SystemExit, "cannot be told apart.*ST25-009"):
                bc.write("onepiece", "One Piece", {}, [["ST-25", "Buggy", "", ""]], [a, list(a)])
        pub.assert_not_called()

    def test_price_history_follows(self):
        import gzip, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "history", "onepiece"))
            p = os.path.join(tmp, "history", "onepiece", "2026-12-14.json.gz")
            with gzip.open(p, "wt") as f:
                json.dump({"ST-25|ST25-001|C||0": 6.42, "ST-25|ST25-001|C||1": 6.4, "ST-25|ST25-003|SR||1": 7.19}, f)
            R.rekey_history("onepiece", load("data/onepiece/aliases.json"), tmp)
            with gzip.open(p, "rt") as f:
                self.assertEqual(json.load(f), {"ST-25|ST25-001|C||0": 6.42, "ST-25|ST25-003|SR||0": 7.19}, "the kept row's price wins, no price is lost")


class KeptPrintings(unittest.TestCase):
    """27 December 2026: YGOPRODeck left out 64 real cards for a day and the nightly update removed them."""
    SETS = [["RA01", "Rarity Collection", "2023-11-02", "", 3], ["LDS3", "Legendary Duelists", "2022-07-29", "", 1]]
    ROWS = [["Tour Guide", 0, "RA01-EN005", "Super Rare", "", 1, 2.5, "Effect Monster"], ["Tour Guide", 0, "RA01-EN005", "Ultra Rare", "", 1, None, "Effect Monster"],
            ["Eldlich", 0, "RA01-EN019", "Super Rare", "", 2, 1, "Effect Monster"], ["Dark Magician Girl", 1, "LDS3-EN082", "Ultra Rare", "", 3, 9, "Normal Monster"]]

    def build(self, tmp, rows, sets=None, ov=None, meta=None, restore=None):
        import contextlib, io, unittest.mock as m
        with m.patch.object(bc, "OUT", os.path.join(tmp, "data")), m.patch.object(bc, "ROOT", tmp), \
                m.patch.object(R, "load_overrides", lambda *a: {"yugioh": ov or {"rows": []}}), m.patch.object(R, "load_art", lambda g: {}), contextlib.redirect_stdout(io.StringIO()):
            bc.write("yugioh", "Yu-Gi-Oh!", {"source": "x", **(meta or {})}, [list(x[:4]) for x in sets or self.SETS], [list(r) for r in rows], restore=restore)
        q = os.path.join(tmp, "data", "yugioh", "quarantine.json")
        return L.read("yugioh", tmp)[1], (json.load(open(q)) if os.path.exists(q) else {}), json.load(open(os.path.join(tmp, "data", "yugioh", "aliases.json")))

    def run_in(self, fn):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            fn(tmp)

    strip = staticmethod(lambda rows: [{k: v for k, v in r.items() if k != "i"} for r in rows])

    def test_gap_changes_nothing_and_ends_by_itself(self):
        def go(tmp):
            full, q, _ = self.build(tmp, self.ROWS)
            self.assertNotIn("kept", q)
            for _ in range(2):       # two nights in a row, a whole set missing too
                got, q, al = self.build(tmp, self.ROWS[2:3], self.SETS[:1])
                self.assertEqual(self.strip(got), self.strip(full))
                self.assertEqual({x["key"] for x in q["kept"]}, {r["key"] for r in full} - {"RA01|RA01-EN019|Super Rare||0"})
                self.assertEqual(al, {})
            got, q, _ = self.build(tmp, self.ROWS)
            self.assertEqual((self.strip(got), q.get("kept")), (self.strip(full), None))
        self.run_in(go)

    def test_date_of_the_gap_is_remembered(self):
        import unittest.mock as m
        def go(tmp):
            self.build(tmp, self.ROWS)
            for day in ("2026-12-27", "2026-12-28"):
                with m.patch.object(bc, "TODAY", day):
                    _, q, _ = self.build(tmp, self.ROWS[1:])
                self.assertEqual([x["since"] for x in q["kept"]], ["2026-12-27"])
        self.run_in(go)

    def test_renamed_rarity_is_an_alias_not_a_second_card(self):
        def go(tmp):
            self.build(tmp, self.ROWS)
            got, q, al = self.build(tmp, [*self.ROWS[:3], [*self.ROWS[3][:3], "Secret Rare", *self.ROWS[3][4:]]])
            self.assertEqual((len(got), q.get("kept"), al), (4, None, {"LDS3|LDS3-EN082|Ultra Rare||0": "LDS3|LDS3-EN082|Secret Rare||0"}))
        self.run_in(go)

    def test_kept_when_only_the_name_is_new_under_another_number(self):
        def go(tmp):
            self.build(tmp, self.ROWS)
            got, q, al = self.build(tmp, [*self.ROWS[:3], ["Dark Magician Girl", 1, "LDS3-EN083", "Ultra Rare", "", 3, 9, "Normal Monster"]])
            self.assertEqual(([x["number"] for x in q["kept"]], len(got), al), (["LDS3-EN082"], 5, {}))
        self.run_in(go)

    def test_printings_sharing_a_key_keep_their_own(self):
        a, b = ["Lava Golem", 0, "SBCB-EN147", "Common", "", 7, 1, ""], ["Ra", 0, "SBCB-EN147", "Common", "", 8, 2, ""]
        def go(tmp):
            full = self.build(tmp, [a, b])[0]
            self.assertEqual(self.strip(self.build(tmp, [b])[0]), self.strip(full), "the first one missing: the other does not take its key")
            self.assertEqual(self.strip(self.build(tmp, [a])[0]), self.strip(full))
        self.run_in(go)

    def test_confirmed_removal(self):
        def go(tmp):
            self.build(tmp, self.ROWS)
            got, q, _ = self.build(tmp, self.ROWS[:3], ov={"rows": [], "removed": {"LDS3|LDS3-EN082|Ultra Rare||0": {"source": "x", "why": "x"}}})
            self.assertEqual((len(got), q.get("kept")), (3, None))
        self.run_in(go)

    def test_gap_in_a_corrected_card_does_not_stop_the_build(self):
        ov = {"rows": [{"set": "LDS3", "number": "LDS3-EN082", "name": "Dark Magician Girl", "rarity": "New", "to_rarity": "Ultra Rare", "source": ["x"], "why": "x"}]}
        raw = [*self.ROWS[:3], [*self.ROWS[3][:3], "New", *self.ROWS[3][4:]]]
        def go(tmp):
            full = self.build(tmp, raw, ov=ov)[0]
            got, q, _ = self.build(tmp, raw[:3], ov=ov)
            self.assertEqual((self.strip(got), len(q["kept"])), (self.strip(full), 1))
            with self.assertRaises(SystemExit):      # the source writes something new there: still stops
                self.build(tmp, [*raw[:3], [*raw[3][:3], "Mosaic Rare", *raw[3][4:]]], ov=ov)
        self.run_in(go)

    def test_row_waiting_for_a_rarity_stays_listed(self):
        raw = [*self.ROWS[:3], [*self.ROWS[3][:3], "New", *self.ROWS[3][4:]]]
        def go(tmp):
            self.build(tmp, raw)
            for _ in range(2):
                got, q, _ = self.build(tmp, raw[:3])
                self.assertEqual(([r["rarity"] for r in got if r["set"] == "LDS3"], [x["key"] for x in q["quarantine"]]), ([""], ["LDS3|LDS3-EN082|New||0"]))
        self.run_in(go)

    def test_card_details_stay(self):
        meta = lambda names: {"tags": {n: ["Magician"] for n in names}, "alts": {n: [0, 0] for n in names}, "staples": list(names)}
        def go(tmp):
            self.build(tmp, self.ROWS, meta=meta(["Dark Magician Girl", "Eldlich"]))
            self.build(tmp, self.ROWS[:3], meta=meta(["Eldlich"]))
            d = L.read("yugioh", tmp)[0]
            i = d["names"].index("Dark Magician Girl")
            self.assertEqual((d["alts"]["Dark Magician Girl"], [d["tags"][t] for t in d["nameTags"][i]], i in d["staples"]), (2, ["Magician"], True))
        self.run_in(go)

    def test_restore_from_an_earlier_copy(self):
        def go(tmp):
            old, new = os.path.join(tmp, "old"), os.path.join(tmp, "new")
            full = self.build(old, self.ROWS)[0]
            self.build(new, self.ROWS[2:])
            got, q, _ = self.build(new, self.ROWS[2:], restore=old)
            self.assertEqual((self.strip(got), len(q["kept"])), (self.strip(full), 2))
        self.run_in(go)

    def test_the_cards_of_27_december_are_back(self):
        keys = {r["key"] for r in rows("yugioh")}
        for r in ("Super Rare", "Ultra Rare", "Secret Rare", "Collector's Rare", "Ultimate Rare", "Platinum Secret Rare", "Quarter Century Secret Rare"):
            self.assertIn(f"RA01|RA01-EN005|{r}||0", keys)
            self.assertIn(f"RA01|RA01-EN019|{r}||0", keys)
        for k in ("LDS3|LDS3-EN082|Ultra Rare||0", "GFP2|GFP2-EN176|Ghost Rare||0", "MP22|MP22-EN267|Prismatic Secret Rare||0", "TN23|TN23-EN011|Quarter Century Secret Rare||0"):
            self.assertIn(k, keys)
        q = load("data/yugioh/quarantine.json")
        self.assertLessEqual({x["key"] for x in q.get("kept", [])}, keys)


class Artworks(unittest.TestCase):
    """Every Yu-Gi-Oh! printing shows its own artwork (tools/build_ygo_art.py; reported with Ash Blossom, December 2026)."""
    SITTING = "14558128"

    def test_ash_blossom(self):
        d, all_ = L.read("yugioh")
        ash = {r["key"]: r for r in all_ if r["name"] == "Ash Blossom & Joyous Spring"}
        sitting = {k for k, r in ash.items() if str(r["img"]) == self.SITTING}
        self.assertEqual({k.split("|")[1] for k in sitting}, {"DUDE-EN003", "MAGO-EN011", "RA04-EN025"})
        self.assertEqual(len([k for k in sitting if "RA04-EN025" in k]), 7)
        self.assertIsNone(ash["MAGO|MAGO-EN011|Premium Gold Rare|Alternate art|0"]["price"])
        self.assertEqual(str(ash["MAGO|MAGO-EN011|Premium Gold Rare||0"]["img"]), "14558127")
        self.assertTrue(str(ash["RA05|RA05-EN091|Ultra Rare||0"]["img"]).startswith("https://tcgplayer-cdn.tcgplayer.com/product/687213"))
        alt = set(d["artAlt"])
        self.assertTrue(all(ash[k]["i"] in alt for k in sitting if "MAGO" not in k))
        self.assertNotIn(ash["MACR|MACR-EN036|Secret Rare||0"]["i"], alt)

    def test_published_files_follow_the_art_file(self):
        art, d_rows = R.load_art("yugioh"), L.read("yugioh")
        d, by = d_rows[0], {r["key"]: r for r in d_rows[1]}
        self.assertEqual([k for k, v in art["pictures"].items() if k in by and str(by[k]["img"]) != str(v)], [])
        for part, field in (("alternate", "artAlt"), ("extended", "artExt")):
            self.assertEqual({r["i"] for r in d_rows[1] if r["key"] in set(art[part])}, set(d[field]))
        for x in art["add"]:
            a, b = by[x["after"]], by[x["after"].rsplit("|", 2)[0] + f"|{x['version']}|0"]
            self.assertEqual((a["name"], b["price"]), (b["name"], None))
            self.assertNotEqual(str(a["img"]), str(b["img"]))
            self.assertTrue(x["source"].startswith("https://www.tcgplayer.com/product/"))

    def test_one_artwork_is_labelled_everywhere_or_nowhere(self):
        art = R.load_art("yugioh")
        lab, by = set(art["alternate"]) | set(art["extended"]), {}
        self.assertFalse(set(art["alternate"]) & set(art["extended"]))
        for r in rows("yugioh"):
            if r["key"] in art["pictures"] and not str(r["img"]).startswith("http"):
                by.setdefault((r["name"], str(r["img"])), set()).add(r["key"] in lab or r["version"] != "")
        self.assertEqual([k for k, v in by.items() if len(v) > 1], [])
        for no, want in (("RA05-EN083", True), ("RA02-EN015", True), ("RA02-EN042", True), ("RA05-EN138", True), ("TDGS-EN040", False), ("NKRT-EN028", False)):
            self.assertEqual({r["key"] in lab for r in rows("yugioh") if r["number"] == no}, {want}, no)
        words = [r for r in rows("yugioh") if "RA05-EN083" <= r["number"] <= "RA05-EN140"]      # Rarity Collection 5: Japanese words drawn in
        self.assertEqual(len({r["number"] for r in words}), 58)
        self.assertEqual([r["key"] for r in words if r["key"] not in lab or not str(r["img"]).startswith("http")], [])
        for r in rows("yugioh"):       # the Starlight and Grand Master Rares of MAMO and MAMS have the frameless artwork
            if r["set"] in ("MAMO", "MAMS") and r["number"][7:] <= "018" and r["rarity"] in ("Starlight Rare", "Grand Master Rare"):
                self.assertIn(r["key"], art["extended"])
                self.assertTrue(str(r["img"]).startswith("http"), r["key"])

    def test_applying_twice_changes_nothing_and_no_key_changes(self):
        sets = [["MAGO", "Maximum Gold", "", ""]]
        cards = [["Ash", 0, "MAGO-EN011", "Premium Gold Rare", "", 1, 5, "Effect Monster"], ["Ogre", 0, "MAGO-EN009", "Rare", "", 3, 1, "Effect Monster"]]
        art = {"pictures": {"MAGO|MAGO-EN009|Rare||0": 4}, "add": [{"after": "MAGO|MAGO-EN011|Premium Gold Rare||0", "version": "Alternate art", "img": 2}]}
        once = R.apply_art(sets, cards, art)
        self.assertEqual(once, R.apply_art(sets, once, art))
        self.assertEqual([(c[0], c[4], c[5], c[6]) for c in once], [("Ash", "", 1, 5), ("Ash", "Alternate art", 2, None), ("Ogre", "", 4, 1)])
        self.assertTrue(set(R.keys_of(sets, cards)) <= set(R.keys_of(sets, once)))

    def test_decisions(self):
        import build_ygo_art as B
        self.assertEqual(B.verdict([(1, .99, 280), (2, .1, 3)]), 1)
        self.assertEqual(B.verdict([(1, .16, 2), (2, .78, 88)]), 2)
        self.assertEqual(B.verdict([(1, .16, 48), (2, .2, 3)]), "other")     # Ash Blossom, RA05: a third artwork
        self.assertIsNone(B.verdict([(1, .55, 10), (2, .5, 9)]))
        row = lambda i, no, rar, n="Ash Blossom": {"name": n, "number": no, "rarity": rar, "version": "", "set_name": no[:4], "i": i, "img": 1, "key": f"{no[:4]}|{no}|{rar}||0"}
        rows_ = [row(0, "MACR-EN036", "Secret Rare"), row(1, "LCKC-EN080", "Ultra Rare"), row(2, "DUDE-EN003", "Ultra Rare"), row(3, "MAGO-EN011", "Gold"), row(4, "XXXX-EN001", "Rare")]
        prods = [[10, "Ash Blossom", "MACR-EN036", "Secret Rare", ""], [11, "Ash Blossom", "LCKC-EN080", "Ultra Rare", ""], [12, "Ash Blossom", "DUDE-EN003", "Ultra Rare", ""],
                 [13, "Ash Blossom", "MAGO-EN011", "Gold", ""], [14, "Ash Blossom (Alternate Art)", "MAGO-EN011", "Gold", ""]]
        out = B.decide(rows_, {"Ash Blossom": [1, 2]}, prods, {10: 1, 11: 1, 12: 2, 13: 1, 14: 2}, {"MACR": "2017"})
        self.assertEqual(out["pictures"], {"MACR|MACR-EN036|Secret Rare||0": 1, "LCKC|LCKC-EN080|Ultra Rare||0": 1, "DUDE|DUDE-EN003|Ultra Rare||0": 2, "MAGO|MAGO-EN011|Gold||0": 1})
        self.assertEqual(out["alternate"], ["DUDE|DUDE-EN003|Ultra Rare||0"])
        self.assertEqual([(x["after"], x["img"], x["version"]) for x in out["add"]], [("MAGO|MAGO-EN011|Gold||0", 2, "Alternate art")])
        self.assertEqual(out["unknown"], ["XXXX|XXXX-EN001|Rare||0"])
        # a collection's seven rarities are one use of an artwork, and a foil nobody can read follows its number
        many = [row(0, "AAAA-EN001", "Rare"), row(1, "BBBB-EN001", "Rare"), *[row(2 + i, "RA09-EN001", f"R{i}") for i in range(7)]]
        prods = [[20 + i, "Ash Blossom", r["number"], r["rarity"], ""] for i, r in enumerate(many)]
        out = B.decide(many, {"Ash Blossom": [1, 2]}, prods, {20: 1, 21: 1, **{22 + i: 2 for i in range(6)}, 28: "other"}, {"AAAA": "2017"})
        self.assertEqual(len(out["alternate"]), 7)
        self.assertTrue(all("RA09" in k for k in out["alternate"]))


class OtherGamesArtworks(unittest.TestCase):
    """Special versions of the other games show their own picture too (all pictures compared, 29 December 2026)."""

    def test_onepiece_and_pokemon_follow_their_art_files(self):
        art, by = R.load_art("onepiece"), {r["key"]: r for r in rows("onepiece")}
        self.assertGreaterEqual(len(art["pictures"]), 57)
        for k, url in art["pictures"].items():
            self.assertEqual((by[k]["img"], by[k]["name"]), (url, art["names"][k]), k)
        d, all_ = L.read("pokemon")
        alt = {all_[i]["key"] for i in d["artAlt"]}
        self.assertEqual(alt, set(R.load_art("pokemon")["alternate"]))
        self.assertTrue({r["key"] for r in all_ if (r["set"], r["number"]) in {("EVS", "215"), ("EVS", "218"), ("UNB", "197")}} <= alt)
        self.assertFalse({r["key"] for r in all_ if (r["set"], r["number"]) in {("EVS", "214"), ("EVS", "188"), ("UNB", "196")}} & alt)

    def test_onepiece_special_versions_do_not_share_the_plain_picture(self):
        by = {}
        for r in rows("onepiece"):
            by.setdefault(r["img"], []).append(r)
        same = [r["key"] for v in by.values() for r in v if r["version"] in ("SP", "Manga", "Alternate Art", "Super Alternate Art", "Super Rare Alternate Art")
                and any(x["version"] == "" and x["number"] == r["number"] for x in v)]
        self.assertEqual([k for k in same if k in R.load_art("onepiece")["pictures"]], [])

    def test_onepiece_corrected_rows(self):
        by, al = {r["key"]: r for r in rows("onepiece")}, load("data/onepiece/aliases.json")
        for old, new, name in (("OP-09|OP05-067|R|Manga|0", "OP-09|OP09-051|R|Manga|0", "Buggy"), ("OP-13|OP13-120|SEC|SP|0", "OP-13|OP13-120|SEC||0", "Sabo"),
                               ("OP-08|OP08-084|SR||1", "OP-08|OP08-084|SR|Parallel|0", "Jack")):
            self.assertEqual((al[old], by[new]["name"], old in by), (new, name, False))

    def test_a_picture_is_not_put_on_another_card(self):
        sets, art = [["OP-18", "x", "", "Booster"]], {"pictures": {"OP-18|OP18-093|R||1": "new"}, "names": {"OP-18|OP18-093|R||1": "B"}}
        card = lambda n: [n, 0, "OP18-093", "R", "", "old", None, "Event"]
        self.assertEqual([c[5] for c in R.apply_art(sets, [card("A"), card("B")], art)], ["old", "new"])
        self.assertEqual([c[5] for c in R.apply_art(sets, [card("B"), card("A")], art)], ["old", "old"])

    def test_dragon_ball_published(self):
        fw, m = rows("dbsfw"), rows("dbsm")
        for r in fw:       # the manga cards of SB01 and SB02 are not the colour cards they share a number with
            if r["set"] in ("SB01", "SB02") and not r["number"].startswith(r["set"]) and "leader" not in r["type"].lower():
                self.assertTrue(r["img"].isdigit(), r["key"])
        img = {r["key"]: r["img"] for r in fw}
        self.assertEqual((img["FB05|FB05-120|SCR|Alternate Art|0"], img["FB05|FB05-120|SCR|Super Alternate Art|0"]), ("FB05-120_p1.webp", "FB05-120_p2.webp"))
        self.assertTrue({r["key"]: r["img"] for r in m}["DBS-BE23|BT16-147|Secret Rare|Alternate Art|0"].isdigit())

    def build(self, groups, imgs, kind):
        old = (bc.tcgcsv, bc.official)
        bc.tcgcsv, bc.official = (lambda *a: iter(groups)), (lambda finder, what: imgs)
        try:
            return {(c[1], c[2], c[4]): c[5] for c in bc.dragonball(None, True, 80 if kind == "fw" else 27, kind)[2]}
        finally:
            bc.tcgcsv, bc.official = old

    def test_dragon_ball_rule(self):
        def p(i, name, no, typ="Battle", pictures=1):
            return {"productId": i, "name": name, "imageCount": pictures, "extendedData": [{"name": "Number", "value": no}, {"name": "CardType", "value": typ}]}
        def g(i, code, name):
            return {"groupId": i, "abbreviation": code, "name": name, "publishedOn": "2026-01-01"}
        groups = [(g(1, "FB05", "New Adventure"), [p(10, "Goku", "FB05-001"), p(11, "Vegeta", "FB05-002"), p(12, "Cell", "FB05-120"),
                                                   p(13, "Cell (Super Alternate Art)", "FB05-120"), p(14, "Cell (Alternate Art)", "FB05-120"), p(15, "Beerus", "FB05-003", "Leader")], []),
                  (g(2, "SB01", "Manga Booster"), [p(20, "Goku", "FB05-001"), p(21, "Vegeta", "FB05-002", pictures=0), p(22, "Beerus", "FB05-003", "Leader")], []),
                  (g(3, "FB05_PR", "New Adventure Release Event Cards"), [p(30, "Goku", "FB05-001")], [])]
        imgs = {n: n for n in ("FB05-001", "FB05-002", "FB05-003", "FB05-120", "FB05-120_p1", "FB05-120_p2")}
        got = self.build(groups, imgs, "fw")
        self.assertEqual(got[0, "FB05-001", ""], "FB05-001")                       # its own set: the official picture
        self.assertEqual((got[1, "FB05-001", ""], got[2, "FB05-001", ""]), ("20", "30"))      # another set or a promo: its own
        self.assertEqual((got[1, "FB05-002", ""], got[1, "FB05-003", ""]), ("FB05-002", "FB05-003"))      # no picture yet, or a leader
        self.assertEqual((got[0, "FB05-120", "Alternate Art"], got[0, "FB05-120", "Super Alternate Art"]), ("FB05-120_p1", "FB05-120_p2"))
        got = self.build([(g(1, "BT1", "Galactic Battle"), [p(1, "Goku", "BT1-001"), p(2, "Vegeta", "BT1-002")], []),
                          (g(2, "BE1", "Expansion"), [p(3, "Goku (Alternate Art)", "BT1-001")], [])], {"BT1-001": "a.png", "BT1-002": "b.png"}, "masters")
        self.assertEqual((got[0, "BT1-001", ""], got[1, "BT1-001", "Alternate Art"]), ("a.png", "3"))


class Repair(unittest.TestCase):
    def test_correction_finds_a_row_published_without_a_rarity(self):
        import repair_catalogue as rc
        sets = [["NKC1", "Nike collaboration cards", "", ""]]
        cards = [["Red-Eyes Black Dragon", 0, "NKC1-EN002", "", "", 5, None, ""], ["Other", 0, "NKC1-EN009", "", "", 6, None, ""]]
        had = {"quarantine": [{"key": "NKC1|NKC1-EN002|Reprint||0", "source_rarity": "Reprint"}]}
        rc.source_rarities(sets, cards, had, {"NKC1|NKC1-EN002|Reprint||0": "NKC1|NKC1-EN002|||0"})
        self.assertEqual([c[3] for c in cards], ["Reprint", ""])
        ov = [o for o in R.load_overrides()["yugioh"]["rows"] if o["number"] == "NKC1-EN002"]
        out, rep = R.validate("yugioh", sets, cards, {"yugioh": {"rows": ov}})
        self.assertEqual(out[0][3], "Prismatic Secret Rare")
        self.assertEqual(rep["aliases"], {"NKC1|NKC1-EN002|Reprint||0": "NKC1|NKC1-EN002|Prismatic Secret Rare||0"})

    def test_published_nike_red_eyes(self):
        al, key = load("data/yugioh/aliases.json"), "NKC1|NKC1-EN002|Prismatic Secret Rare||0"
        self.assertIn(key, {r["key"] for r in rows("yugioh")})
        self.assertEqual([al["NKC1|NKC1-EN002|Reprint||0"], al["NKC1|NKC1-EN002|||0"]], [key, key])


class Continuity(unittest.TestCase):
    """Keys the source retires (a new version or rarity) keep leading to the card."""
    def test_source_changes_the_version(self):
        prev = [("SPG|159|Mythic||0", "SPG", "159", "Eye of Ugin"), ("SPG|1|Rare||0", "SPG", "1", "Other")]
        now = [("SPG|159|Mythic|Borderless|0", "SPG", "159", "Eye of Ugin"), ("SPG|1|Rare||0", "SPG", "1", "Other")]
        self.assertEqual(R.continuity(prev, now), ({"SPG|159|Mythic||0": "SPG|159|Mythic|Borderless|0"}, []))

    def test_plain_and_special_versions_stay_apart(self):
        prev = [("BT31|EM01|None|EM01|0", "BT31", "EM01", "Goku"), ("BT31|EM01|None|EM01 · Gold|0", "BT31", "EM01", "Goku")]
        now = [("BT31|EM01||EM01|0", "BT31", "EM01", "Goku"), ("BT31|EM01||EM01 · Gold|0", "BT31", "EM01", "Goku")]
        self.assertEqual(R.continuity(prev, now)[0], {"BT31|EM01|None|EM01|0": "BT31|EM01||EM01|0",
                                                      "BT31|EM01|None|EM01 · Gold|0": "BT31|EM01||EM01 · Gold|0"})

    def test_doubtful_successor_is_only_a_candidate(self):
        # same name in the set under another number: listed for review, never moved on its own
        prev = [("FB12|FB12-112|C||0", "FB12", "FB12-112", "Contingency Plan")]
        now = [("FB12|FB12-120|C||0", "FB12", "FB12-120", "Contingency Plan")]
        self.assertEqual(R.continuity(prev, now)[0], {"FB12|FB12-112|C||0": ["FB12|FB12-120|C||0"]})

    def test_card_that_left_the_source_is_reported(self):
        self.assertEqual(R.continuity([("X|1|C||0", "X", "1", "Gone")], []), ({}, ["X|1|C||0"]))

    def test_keys_already_mapped_are_left_alone(self):
        prev = [("A|1|C||0", "A", "1", "N")]
        now = [("A|1|R||0", "A", "1", "N")]
        self.assertEqual(R.continuity(prev, now, known={"A|1|C||0": "A|1|R||0"})[0], {})

    def test_published_magic_keys_retired_by_scryfall(self):
        a = json.load(open(os.path.join(ROOT, "data", "magic", "aliases.json"), encoding="utf-8"))
        self.assertEqual(a.get("SPG|159|Mythic||0"), "SPG|159|Mythic|Borderless|0")
        self.assertEqual(a.get("UNK|20240604|Special||0"), "UNK|20240604|Rare||0")

    def test_every_alias_leads_to_a_printing(self):
        for g in L.GAMES:
            p = os.path.join(ROOT, "data", g, "aliases.json")
            a = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
            live = {r["key"] for r in L.read(g)[1]}
            for k, v in a.items():
                if isinstance(v, dict):    # a key another card took over: it stays that card's, the old card's name moves
                    self.assertIn(k, live, f"{g}: {k}")
                    self.assertEqual(set(v), {"name", "to"})
                    v = v["to"]
                else:
                    self.assertNotIn(k, live, f"{g}: {k} is a live key")
                self.assertTrue(set([v] if isinstance(v, str) else v) <= live, f"{g}: {k} -> {v}")


class MisnumberedCopies(unittest.TestCase):
    """Duplicate check 2027-01-01: YGOPRODeck files 8 printings a second time under another card's number (BLCR-EN012/013,
    EN015/016, SGX3 ENA11, ENE10, ENI25). Konami lists each card under one number only."""
    SETS = [["BLCR", "Battles of Legend: Crystal Revenge", "", ""]]
    E, T = "Advanced Crystal Beast Emerald Tortoise", "Advanced Crystal Beast Topaz Tiger"
    OV = {"yugioh": {"rows": [
        {"set": "BLCR", "number": "BLCR-EN013", "name": E, "rarity": "Secret Rare", "copy_of": "BLCR|BLCR-EN012|Secret Rare||0"},
        {"set": "BLCR", "number": "BLCR-EN012", "name": T, "rarity": "Secret Rare", "copy_of": "BLCR|BLCR-EN013|Secret Rare||0"}]}}

    def source(self):
        return [[n, 0, no, "Secret Rare", "", img, None, "Effect Monster"] for no in ("BLCR-EN012", "BLCR-EN013")
                for n, img in ((self.E, 46358784), (self.T, 72843899))]

    def test_each_card_keeps_one_printing_and_every_saved_key_finds_it(self):
        out, rep = R.validate("yugioh", self.SETS, self.source(), self.OV)
        self.assertEqual([(c[0], c[2]) for c in out], [(self.E, "BLCR-EN012"), (self.T, "BLCR-EN013")])
        self.assertEqual(rep["aliases"], {
            "BLCR|BLCR-EN012|Secret Rare||1": "BLCR|BLCR-EN013|Secret Rare||0",       # Topaz under the wrong number
            "BLCR|BLCR-EN013|Secret Rare||1": "BLCR|BLCR-EN013|Secret Rare||0",       # the real Topaz, one place up
            # Topaz has this key now: only what was saved as Emerald Tortoise moves
            "BLCR|BLCR-EN013|Secret Rare||0": {"name": self.E, "to": "BLCR|BLCR-EN012|Secret Rare||0"}})
        self.assertEqual(len(rep["dropped"]), 2)
        again, rep2 = R.validate("yugioh", self.SETS, out, self.OV)
        self.assertEqual((again, rep2["review"]), (out, []), "a second run changes nothing")

    def test_two_cards_under_one_number_are_listed_never_dropped(self):
        out, rep = R.validate("yugioh", self.SETS, self.source(), {})
        self.assertEqual(len(out), 4)
        self.assertEqual([(r["number"], r["names"]) for r in rep["review"] if "names" in r],
                         [("BLCR-EN012", [self.E, self.T]), ("BLCR-EN013", [self.E, self.T])])

    def test_copy_of_an_unknown_printing_stops_the_build(self):
        ov = {"yugioh": {"rows": [dict(self.OV["yugioh"]["rows"][0], copy_of="BLCR|BLCR-EN099|Secret Rare||0")]}}
        self.assertTrue([r for r in R.validate("yugioh", self.SETS, self.source(), ov)[1]["review"] if "override" in r])

    def test_chains_never_run_into_a_name_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "aliases.json")
            json.dump({"A|1|C||0": "B|2|C||0", "B|2|C||0": "B|3|C||0"}, open(p, "w"))
            out = R.merge_aliases(p, {"X|9|C||0": "B|3|C||0", "B|3|C||0": {"name": "Old", "to": "B|2|C||0"}, "B|2|C||0": "Z|1|C||0"})
        self.assertEqual(out["X|9|C||0"], "B|3|C||0", "an unconditional alias is not turned into the old card's move")
        self.assertEqual(out["B|3|C||0"], {"name": "Old", "to": "Z|1|C||0"}, "the name alias follows its own chain")

    def test_published_yugioh(self):
        by = {}
        for r in rows("yugioh"):
            by.setdefault((r["set"], r["name"]), []).append(r["number"])
        for st, name, no in (("BLCR", self.E, "BLCR-EN012"), ("BLCR", self.T, "BLCR-EN013"), ("BLCR", "Advanced Crystal Beast Cobalt Eagle", "BLCR-EN015"),
                             ("BLCR", "Advanced Crystal Beast Sapphire Pegasus", "BLCR-EN016"), ("SGX3", "Dark Fusion", "SGX3-ENA13"),
                             ("SGX3", "D.D. Crow", "SGX3-ENF10"), ("SGX3", "Terrorking Salmon", "SGX3-ENI26")):
            self.assertEqual(set(by[(st, name)]), {no}, name)
        al = load("data/yugioh/aliases.json")
        self.assertEqual(al["SGX3|SGX3-ENA11|Common||0"], {"name": "Dark Fusion", "to": "SGX3|SGX3-ENA13|Common||0"})
        self.assertEqual(al["SGX3|SGX3-ENI25|Common||1"], "SGX3|SGX3-ENI26|Common||0")
        cf = [o for o in R.load_overrides()["yugioh"]["rows"] if "copy_of" in o]
        self.assertEqual(len(cf), 8)
        self.assertTrue(all(o["source"][0].startswith("https://www.db.yugioh-card.com/yugiohdb/card_search.action?ope=2&cid=") for o in cf))
        q = load("data/yugioh/quarantine.json")
        self.assertEqual(sorted(r["number"] for r in q["review"] if "names" in r), ["LDS3-EN063", "SBCB-ENS08"])

    def test_setup_moves_only_the_old_cards_name(self):
        import build_setup
        sql = build_setup.aliases_sql()
        self.assertIn("('yugioh', 'BLCR|BLCR-EN013|Secret Rare||0', 'Advanced Crystal Beast Emerald Tortoise', 'BLCR|BLCR-EN012|Secret Rare||0')", sql)
        self.assertNotIn("'BLCR|BLCR-EN013|Secret Rare||0', 'BLCR|BLCR-EN012", sql, "never an alias for everyone")


class PictureSheets(unittest.TestCase):
    """Corrections keep the build date, so sheets cut before them are still used: their tiles must not lie."""
    def sheet(self):
        return {"built": "x", "sets": {"0": {"n": 3, "s": ["a.webp"], "miss": [2]}, "1": {"n": 2, "s": ["b.webp"], "miss": []},
                                       "2": {"n": 2, "s": ["c.webp"], "miss": []}}}

    def test_changed_picture_falls_back_to_the_card_picture(self):
        sh = self.sheet()
        ch = L.sync_sprites(sh, {0: ["p", "q", None], 1: ["r", "s"], 2: ["t", "u"]}, {0: ["p", "Q", None], 1: ["r", "s"], 2: ["t", "u"]})
        self.assertEqual(sh["sets"]["0"]["miss"], [1, 2])
        self.assertEqual(ch, [(0, "tiles")])

    def test_set_with_rows_dropped_loses_its_sheets(self):
        sh = self.sheet()
        L.sync_sprites(sh, {0: ["p", "q", None], 1: ["r", "s"], 2: ["t", "u"]}, {0: ["p", "q", None], 1: ["s"], 2: ["t", "u"]})
        self.assertEqual(sorted(sh["sets"]), ["0", "2"])

    def test_published_sheets_follow_corrected_pictures(self):
        # a sheet is used by position, so it must hold exactly the set's printings. (Which picture a tile shows is not
        # recorded: sheets cut after a correction show the right one, older ones list the tile as missing.)
        built, t = L.tiles("dbsfw")
        sh = json.load(open(os.path.join(ROOT, "data", "img", "dbsfw.json"), encoding="utf-8"))
        if sh["built"] != built:
            self.skipTest("sheets from another build are not used by the site")
        for si, ent in sh["sets"].items():
            self.assertEqual(ent["n"], len(t[int(si)]), si)
            self.assertEqual(len(ent["s"]), -(-ent["n"] // sh["per"]), si)
            self.assertTrue(set(ent["miss"]) <= set(range(ent["n"])), si)


class Generated(unittest.TestCase):
    def test_asset_manifest_matches_files(self):
        # BH-10: the site asks only for the optional files data/index.json lists, so the list must match the disk
        for g in load("data/index.json"):
            self.assertEqual(g.get("assets"), L.manifest(g["key"]), g["key"])

    def test_files_follow_the_rules(self):
        import subprocess
        for cmd in (["tools/repair_catalogue.py", "--check"], ["tools/build_setup.py", "--check"]):
            r = subprocess.run([sys.executable] + cmd, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class ReferencePrices(unittest.TestCase):
    """TCGplayer prices in euros for every game (tools/price_match.py, tools/update_prices.py)."""
    @staticmethod
    def rows(*r):
        return [dict(zip(("key", "name", "set", "set_name", "number", "rarity", "version"), ("|".join([x[1], x[3], x[4], x[5], "0"]), *x))) for x in r]

    def test_yugioh_products(self):
        rows = self.rows(("Dark Magician", "ABC", "Set", "ABC-EN001", "Ultra Rare", ""), ("Dark Magician", "ABC", "Set", "ABC-EN001", "Ultra Rare", "Alternate art"),
                         ("Dark Magician", "ABC", "Set", "ABC-EN001", "Secret Rare", ""), ("Kuriboh", "ABC", "Set", "ABC-EN002", "Short Print", ""),
                         ("Other Card", "ABC", "Set", "ABC-EN003", "Common", ""))
        P = [[1, "Dark Magician (Alternate Art)", "ABC-EN001", "Ultra Rare", "ABC", "Set", 9], [2, "Dark Magician", "ABC-EN001", "Ultra Rare", "ABC", "Set", 9],
             [3, "Kuriboh", "ABC-EN002", "Common", "ABC", "Set", 9], [4, "Wrong Name", "ABC-EN003", "Common", "ABC", "Set", 9]]
        self.assertEqual(list(price_match.match("yugioh", rows, P).items()),
                         [(rows[0]["key"], 2), (rows[1]["key"], 1), (rows[3]["key"], 3)])     # no product: no price, never another card's

    def test_pokemon_products(self):
        rows = self.rows(*[("Pikachu", "BS", "Base", str(n), "Common", "") for n in range(1, 11)])
        P = [[n, "Pikachu", f"{n:03d}/102", "Common", "BS", "Base Set", 604] for n in range(1, 11)] + \
            [[100 + n, "Pikachu", f"{n:03d}/102", "Common", "BSS", "Base Set (Shadowless)", 1663] for n in range(1, 11)] + \
            [[200, "Pikachu (Cosmos Holo)", "001/102", "Common", "BS", "Base Set", 604]]
        self.assertEqual(sorted(price_match.match("pokemon", rows, P).values()), list(range(1, 11)))

    def test_ordinary_copy_and_no_sales(self):
        row = lambda m, low=None: {"marketPrice": m, "lowPrice": low, "midPrice": None}
        self.assertEqual(update_prices.price({"Foil": row(9), "Normal": row(1.25)}), 125)
        self.assertEqual(update_prices.price({"1st Edition": row(9), "Unlimited": row(None, 50)}), 900)     # a real sale before an asking price
        self.assertEqual(update_prices.price({"Normal": row(None, 3), "Reverse Holofoil": row(8)}), -300)      # an asking price
        self.assertEqual(update_prices.price({"Holofoil": row(None, 2.5)}), -250)
        self.assertIsNone(update_prices.price({"Normal": row(None)}))

    def test_asking_prices(self):
        self.assertEqual(update_prices.euros([None, -500, 200, -900], [1, 1, .5, 1]), ([None, None, 1, None], True))      # a sale beats what sellers ask
        self.assertEqual(update_prices.euros([-500, -20_000_000], [1, 1]), ([5, None], False))                            # 200,000 for a common

    def test_magic_foil_only(self):
        rows = self.rows(("Card", "7ED", "Seventh", "1", "Common", ""), ("Card", "7ED", "Seventh", "1★", "Common", ""), ("Etched", "7ED", "Seventh", "2", "Rare", ""))
        got = price_match.match("magic", rows, [["7ed", "1", 5, None, ["nonfoil"]], ["7ed", "1★", 5, None, ["foil"]], ["7ed", "2", None, 6, ["etched"]]])
        self.assertEqual(list(got.values()), [5, "5f", 6])

    def test_rates_and_days(self):
        R = {"2026-12-24": .9, "2026-12-28": .8}
        self.assertEqual([update_prices.rate(R, d) for d in ("2026-12-01", "2026-12-26", "2026-12-30")], [.9, .9, .8])
        W = update_prices.wanted(datetime.date(2026, 12, 30))
        self.assertEqual((W[-1], len(set(W)), W == sorted(W)), ("2026-12-30", len(W), True))
        self.assertTrue(all(datetime.date.fromisoformat(d).weekday() == 0 for d in W[:-36]))

    def test_served_files(self):
        """Euros by the rate of each day, a missed day bridged, other sources' prices never left behind, and the off switch."""
        U, old = update_prices, (update_prices.DATA, update_prices.HISTORY, update_prices.REFERENCE_PRICES)
        cat = {"game": "One Piece", "sets": [["S", "Set", "", ""]], "names": ["A", "B", "C"], "rars": ["C"], "vars": [""], "types": [""], "stride": 6,
               "currency": "USD", "priceNote": "x", "blocks": [[0, 3]], "c": [0, "1", 0, 0, 77, 0, 1, "2", 0, 0, 77, 0, 2, "3", 0, 0, 77, 0]}
        dates = [f"2026-12-{d}" for d in range(20, 31)]
        with tempfile.TemporaryDirectory() as tmp:
            try:
                U.DATA, U.HISTORY = os.path.join(tmp, "data"), os.path.join(tmp, "history")
                bc.dump(os.path.join(U.DATA, "onepiece", "cat.json"), cat)
                bc.dump(os.path.join(U.DATA, "onepiece", "first.json"), {"currency": "USD", "rows": [[0, "A", 0, "1", "C", "", "", 77, ""]]})
                U.save("rates.json", {"2026-12-20": .5, "2026-12-30": .8})
                U.save("onepiece.match.json.gz", {"on": "2026-12-30", "cards": "", "ids": {"S|1|C||0": 11, "S|2|C||0": 12}})
                U.save("onepiece.json.gz", {"dates": dates, "p": {"11": [1000] * 11, "12": [400] * 9 + [-9000, None]}})
                with mock.patch.object(catalogue_lib, "read", lambda g: (None, [{"key": f"S|{n}|C||0"} for n in (1, 2, 3)])):
                    U.apply("onepiece")
                    got = lambda n: json.load(open(os.path.join(U.DATA, "onepiece", n)))
                    c = got("cat.json")
                    self.assertEqual((c["c"][4::6], c["currency"]), ([8, 2, None], "EUR"))
                    self.assertEqual((got("first.json")["rows"][0][7], got("first.json")["currency"]), (8, "EUR"))
                    self.assertEqual(got("hist/s0.json")["p"], {"S|1|C||0": [5] * 10 + [8], "S|2|C||0": [2] * 9})
                    self.assertEqual((got("movers.json")["ready"], got("movers.json")["up"]), (True, [[0, 5, 8]]))
                    U.REFERENCE_PRICES = False
                    U.apply("onepiece")
                    self.assertEqual((got("cat.json")["c"][4::6], got("cat.json")["currency"], got("hist/s0.json")["p"]), ([None] * 3, None, {}))
            finally:
                U.DATA, U.HISTORY, U.REFERENCE_PRICES = old


if __name__ == "__main__":
    unittest.main()
