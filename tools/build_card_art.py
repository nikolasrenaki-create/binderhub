#!/usr/bin/env python3
"""Writes tools/onepiece_art.json and tools/pokemon_art.json, which every build applies (catalogue_rules.apply_art).

    python3 tools/build_card_art.py [onepiece] [pokemon]     # needs Pillow and numpy; run it after new sets, then
    python3 tools/repair_catalogue.py onepiece pokemon

One Piece: optcgapi shows the ordinary card for some special versions (SP, Alternate Art, Manga ...) and has no picture
at all for a few. Each picture is compared with the product's own at TCGplayer; where they show another drawing, or ours
is missing, TCGplayer's is used.
Pokemon: the source calls the ordinary and the alternate full art of a card both "Rare Ultra" (or "Rare Rainbow").
TCGplayer's product names say which one is the alternate art: a label on the site, not part of the card key."""
import collections, hashlib, io, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_catalogue as bc, catalogue_lib

CACHE = os.path.join(bc.ROOT, ".cache", "cardart")
TP = "https://tcgplayer-cdn.tcgplayer.com/product/{}_{}.jpg"
OP = "https://optcgapi.com/media/static/Card_Images/{}.jpg"
OTHER = 0.6          # likeness below this: another drawing (checked by eye: 0.60 and up is always the same one)
# the same drawing, only cropped or lit differently (checked by eye on 29 December 2026)
SAME = {"OP-01|OP01-114|R||0", "OP-01|OP01-002|L||0", "OP-01|OP01-068|R||0", "OP-07|OP07-109|SR||0", "OP-02|OP02-008|R||0", "ST-01|ST01-001|L||0",
        "ST-02|ST02-001|L||0", "PRB-01|OP01-029|UC||0", "OP-05|OP05-041|L|Alternate Art|0", "OP-01|OP01-094|SR|Parallel|0",
        "OP-01|OP01-073|R|Parallel|0", "OP-01|OP01-070|SR|Parallel|0"}
# versions TCGplayer calls something else
CALLED = {("PRB-02", "Manga"): "Alternate Art", ("EB-02", "SPR"): "SP"}
# alternate arts TCGplayer does not name as such (checked by eye): the second full art of two tag teams
POKEMON_ALTERNATE = {("UNB", "197"), ("UNB", "199")}


def products(category):
    """[id, name, number, set code, set name, has a picture] of every card TCGplayer lists (via TCGCSV)."""
    out = []
    for g, ps, _ in bc.tcgcsv(CACHE, False, category):
        for p in ps:
            no = bc.ext(p, "Number")
            if no:
                out.append([p["productId"], p["name"], no.strip(), g.get("abbreviation") or "", g["name"], bool(p.get("imageCount"))])
    return out


def picture(url):
    from PIL import Image
    path = os.path.join(CACHE, "pic", hashlib.md5(url.encode()).hexdigest())
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = b""
        for wait in (1, 3, None):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={**bc.UA, "Accept": "image/*"}), timeout=30) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                if wait is None:
                    raise
            except Exception:
                if wait is None:
                    raise
            time.sleep(wait or 0)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    if not os.path.getsize(path):
        return None
    with open(path, "rb") as f:
        return Image.open(io.BytesIO(f.read())).convert("RGB").resize((200, 280))


def likeness(a, b):
    """1 = the same drawing, about 0 = another one; None without both pictures. The top half of the card is compared."""
    import numpy as np
    def vec(im):
        v = np.asarray(im.convert("L").resize((50, 70)), float)[7:46]
        v = v - v.mean()
        return v / (np.linalg.norm(v) + 1e-6)
    return None if a is None or b is None else float((vec(a) * vec(b)).sum())


def bare(name):
    return re.sub(r"[\W_]+", "", name.lower().replace("é", "e"))


def op_name(name):
    """(card name, version) of a product name, split as build_catalogue.onepiece() splits the source's."""
    var = []
    while (m := re.search(r"\s*\(([^()]*)\)\s*$", name)):
        t = m.group(1).strip()
        if t.isdigit() or re.fullmatch(r"[A-Z]{2,4}\d*-\d{3}", t):
            name = name[:m.start()]
        elif bc.OP_VARIANT.search(t):
            var.insert(0, t); name = name[:m.start()]
        else:
            break
    return bare(name), " · ".join(var)


def onepiece(rows, prods, like=None):
    code = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper())
    by = collections.defaultdict(list)
    for p in prods:
        name, version = op_name(p[1])
        by[code(p[3]), p[2], name, version].append(p)
    pairs = []
    for r in rows:
        hit = [p for p in by[code(r["set"]), r["number"], bare(r["name"]), CALLED.get((r["set"], r["version"]), r["version"])] if p[5]]
        if len(hit) == 1 and r["key"] not in SAME:
            pairs.append((r, hit[0][0]))
    if like is None:
        with ThreadPoolExecutor(6) as ex:
            theirs = dict(zip((p for _, p in pairs), ex.map(lambda x: picture(TP.format(x[1], "200w")), pairs)))
        shown = {p: im.tobytes() for p, im in theirs.items() if im}
        many = collections.Counter(shown.values())       # a picture several cards share is TCGplayer's "Image Coming Soon"
        def like(pair):
            return 1 if many[shown.get(pair[1])] != 1 else likeness(picture(OP.format(pair[0]["img"])), theirs[pair[1]])
    out, names = {}, {}
    with ThreadPoolExecutor(6) as ex:
        for (r, pid), v in zip(pairs, ex.map(like, pairs)):
            if v is None or v < OTHER:
                out[r["key"]] = TP.format(pid, "400w")
                names[r["key"]] = r["name"]
    print(f"onepiece: {len(pairs)} of {len(rows)} printings compared, {len(out)} pictures corrected")
    return {"pictures": dict(sorted(out.items())), "names": dict(sorted(names.items()))}


def pokemon(rows, prods):
    number = lambda n: re.sub(r"^([a-z]*)0+(?=\d)", r"\1", n.split("/")[0].strip().lower())
    group = lambda n: bare(re.sub(r"^(?:SM - |XY - |(?:SWSH|SV|ME|SM|XY)\d*:\s*)", "", n))
    by = collections.defaultdict(list)
    for r in rows:
        by[bare(r["set_name"]), number(r["number"])].append(r)
    out = {r["key"] for r in rows if (r["set"], r["number"]) in POKEMON_ALTERNATE}
    for p in prods:
        if re.search(r"\(Alternate (?:Full Art|Art Secret)\)", p[1]):
            first = bare(re.split(r"[\s(-]", p[1])[0])
            hit = [r for r in by[group(p[4]), number(p[2])] if first in bare(r["name"])]
            if len(hit) == 1:
                out.add(hit[0]["key"])
            else:
                print(f"  not found: {p[1]} {p[2]} ({p[4]})")
    print(f"pokemon: {len(out)} alternate arts")
    return {"alternate": sorted(out)}


def source_rows():
    """The One Piece rows as a build makes them, before this tool's pictures are applied."""
    _, sets, cards = bc.onepiece(CACHE, False)
    cards.sort(key=bc.natural)
    cards, _ = bc.catalogue_rules.validate("onepiece", sets, cards)
    return [{"key": k, "set": sets[c[1]][0], "number": c[2], "name": c[0], "rarity": c[3], "version": c[4], "img": c[5]}
            for k, c in zip(bc.catalogue_rules.keys_of(sets, cards), cards)]


def main():
    for game in sys.argv[1:] or ["onepiece", "pokemon"]:
        if game == "onepiece":
            art = onepiece(source_rows(), products(68))
        else:
            art = pokemon(catalogue_lib.read("pokemon")[1], products(3))
        with open(os.path.join(bc.ROOT, "tools", game + "_art.json"), "w", encoding="utf-8") as f:
            json.dump(art, f, ensure_ascii=False, indent=1)
            f.write("\n")


if __name__ == "__main__":
    main()
