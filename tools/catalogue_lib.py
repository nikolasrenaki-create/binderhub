"""Reads the built catalogue files (data/<game>/cat.json, img.json) back into plain rows, with the same card keys
the site, listings and wishlists use (tools/build_catalogue.py row_keys). Used by the validator and the tests."""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = ["magic", "pokemon", "yugioh", "onepiece", "dbsfw", "dbsm"]


def read(game, root=ROOT):
    """[{name, set, set_name, number, rarity, version, price, type, img, key}] in catalogue order."""
    base = os.path.join(root, "data", game)
    with open(os.path.join(base, "cat.json"), encoding="utf-8") as f:
        d = json.load(f)
    with open(os.path.join(base, "img.json"), encoding="utf-8") as f:
        imgs = json.load(f)
    st, c, rows, seen = d["stride"], d["c"], [], {}
    r = 0
    for si, n in d["blocks"]:
        s = d["sets"][si]
        for _ in range(n):
            ni, no, ri, vi, price, tov = c[r * st:(r + 1) * st]
            rec = {"name": d["names"][ni], "set": s[0], "set_name": s[1], "number": str(no), "rarity": d["rars"][ri],
                   "version": d["vars"][vi], "price": price, "type": d["types"][tov - 1] if tov else d["types"][d["nameType"][ni]],
                   "img": imgs[r] if r < len(imgs) else None, "i": r}
            k = f"{rec['set']}|{rec['number']}|{rec['rarity']}|{rec['version']}"
            n_ = seen.get(k, 0); seen[k] = n_ + 1
            rec["key"] = f"{k}|{n_}"
            rows.append(rec); r += 1
    return d, rows
