#!/usr/bin/env python3
"""Applies tools/catalogue_rules.py to the catalogue files already in data/, without downloading anything or
touching prices: the same checks every build now runs (QA audit BH-01, BH-02, BH-03).

    python3 tools/repair_catalogue.py yugioh dbsfw     # rewrite those games' files
    python3 tools/repair_catalogue.py yugioh --from 9c11013   # also bring back printings that commit had and data/ lost
    python3 tools/repair_catalogue.py --check          # exit 1 if any game's files would change (used by the tests)

Writes data/<game>/cat.json, img.json, first.json, aliases.json (old key -> new key) and quarantine.json, and moves
the price history of renamed printings (history/<game>/)."""
import json, os, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_catalogue as bc, catalogue_rules
from catalogue_lib import read, refresh_manifest, sync_sprites, tiles, GAMES

STRUCT = {"game", "built", "sets", "names", "types", "rars", "vars", "nameType", "blocks", "stride", "c", "alts", "tags", "nameTags", "staples", "formerNames", "artAlt", "artExt"}


def decode(game):
    """The inputs build_catalogue.write() takes, rebuilt from the published files."""
    d, rows = read(game)
    sets = [list(s[:-1]) for s in d["sets"]]                # write() appends the card count to each set
    pos = {}
    for si, _ in d["blocks"]:
        pos.setdefault(si, si)
    cards, r = [], 0
    for si, n in d["blocks"]:
        for _ in range(n):
            x = rows[r]; r += 1
            cards.append([x["name"], si, x["number"], x["rarity"], x["version"], x["img"], x["price"], x["type"]])
    meta = {k: v for k, v in d.items() if k not in STRUCT}
    if "alts" in d:
        meta["alts"] = {n: [0] * k for n, k in d["alts"].items()}
    if "tags" in d:
        meta["tags"] = {n: [d["tags"][t] for t in ts] for n, ts in zip(d["names"], d["nameTags"]) if ts}
        meta["_tagOrder"] = d["tags"]
    if "staples" in d:
        meta["staples"] = [d["names"][i] for i in d["staples"]]
    return d, meta, sets, cards


def source_rarities(sets, cards, had, aliases):
    """A quarantined row is published with an empty rarity. Puts back what the source wrote, so a correction added since
    then finds its row and the rows still waiting are listed again."""
    wrote = {aliases.get(x["key"], x["key"]): x["source_rarity"] for x in had.get("quarantine", [])}
    for c, k in zip(cards, catalogue_rules.keys_of(sets, cards)):
        if not c[3] and k in wrote:
            c[3] = wrote[k]


def keep_findings(path, had):
    """What earlier builds dropped, fixed or listed for review no longer shows in the published rows, so it stays listed
    in quarantine.json; this run's findings are added. (Rows waiting for a rarity are found again: source_rarities.)"""
    now = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    out = {}
    for part in ("quarantine", "kept", "dropped", "fixed", "review"):
        new = now.get(part, [])
        keys = {x.get("key") for x in new if x.get("key")}
        rows = [x for x in (had.get(part, []) if part != "quarantine" else []) if x.get("key") not in keys and x not in new] + new
        if rows:
            out[part] = rows
    if out:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)


def repair(game, restore=None):
    d, meta, sets, cards = decode(game)
    built, before = tiles(game)
    qpath = os.path.join(bc.OUT, game, "quarantine.json")
    had = json.load(open(qpath, encoding="utf-8")) if os.path.exists(qpath) else {}
    apath = os.path.join(bc.OUT, game, "aliases.json")
    source_rarities(sets, cards, had, {k: v for k, v in json.load(open(apath, encoding="utf-8")).items() if isinstance(v, str)} if os.path.exists(apath) else {})
    info = bc.write(game, d["game"], meta, sets, cards, prices=False, built=d["built"], restore=restore)
    keep_findings(qpath, had)
    # picture sheets cut from the uncorrected catalogue (same build date, so the site still uses them)
    sp_path = os.path.join(bc.OUT, "img", game + ".json")
    if os.path.exists(sp_path):
        sheet = json.load(open(sp_path, encoding="utf-8"))
        if sheet.get("built") == built:
            moved = sync_sprites(sheet, before, tiles(game)[1])
            if moved:
                with open(sp_path, "w", encoding="utf-8") as f:
                    json.dump(sheet, f, separators=(",", ":"))
                what = ", ".join(f"{d['sets'][si][0]} {how}" for si, how in moved)
                print(f"  picture sheets: {len(moved)} sets adjusted ({what})")
    path = os.path.join(bc.OUT, "index.json")
    index = json.load(open(path, encoding="utf-8"))
    for g in index:
        if g["key"] == game:
            g["cards"], g["sets"] = info["cards"], info["sets"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    refresh_manifest()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rev = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else None
    if rev:
        args.remove(rev)
    if "--check" in sys.argv:
        bad = []
        for g in args or GAMES:
            d, meta, sets, cards = decode(g)
            new, rep = catalogue_rules.validate(g, sets, cards)
            ap = os.path.join(bc.OUT, g, "aliases.json")
            have = json.load(open(ap, encoding="utf-8")) if os.path.exists(ap) else {}
            # an alias already recorded is not a change (a key the source itself corrected is re-found on every run)
            if len(new) != len(cards) or any(have.get(k) != v for k, v in rep["aliases"].items()) or rep["fixed"] or rep["names"] != d.get("formerNames", {}) or any(a != b for a, b in zip(new, cards)):
                bad.append(g)
        if bad:
            sys.exit("catalogue rules would change: " + ", ".join(bad) + " (run python3 tools/repair_catalogue.py " + " ".join(bad) + ")")
        print("catalogue files follow the rules")
        return
    for g in args:
        print(g)
        if not rev:
            repair(g)
            continue
        with tempfile.TemporaryDirectory() as tmp:
            tar = subprocess.run(["git", "archive", rev, f"data/{g}"], cwd=bc.ROOT, capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
            repair(g, tmp)


if __name__ == "__main__":
    main()
