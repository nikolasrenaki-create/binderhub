#!/usr/bin/env python3
"""Which artwork each Yu-Gi-Oh! printing shows: writes tools/yugioh_art.json, which every catalogue build applies
(catalogue_rules.apply_art). Run by hand when new sets with alternate artworks are out:

    pip install opencv-python-headless numpy
    python3 tools/build_ygo_art.py            # downloads to .cache/ygoart, about 5 minutes the first time

YGOPRODeck lists the artworks of a card but not which printing has which one. TCGplayer (through tcgcsv.com) has a
picture per printing, so that picture is compared with the card's artworks:
  - it shows one of them: the printing gets YGOPRODeck's clean picture of that artwork;
  - it shows none of them, or it is not clear: the printing gets TCGplayer's own picture, which is right either way;
  - TCGplayer sells one number and rarity with two artworks and says so in the name: the missing printing is added.
Printings without a picture to compare keep the card's first picture and are listed under "unknown"."""
import collections, json, multiprocessing, os, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catalogue_lib import ROOT, read
from catalogue_rules import load_overrides

CACHE = os.path.join(ROOT, ".cache", "ygoart")
OUT = os.path.join(ROOT, "tools", "yugioh_art.json")
UA = {"User-Agent": "BinderhubCatalogue/0.1"}
TP = "https://tcgplayer-cdn.tcgplayer.com/product/{}_400w.jpg"
MARK = re.compile(r"\((?:[^)]*\b(?:alternate|extended|new|\d+th)\s+art(?:work)?\b[^)]*|alternate|version \d|[B-H])\)", re.I)
SAYS = re.compile(r"\((?:[^)]*\b(?:alternate|extended|new|\d+th)\s+art(?:work)?\b[^)]*|alternate)\)", re.I)
EXTENDED = re.compile(r"\([^)]*\bextended\s+art", re.I)
# foils and drawings the comparison cannot read, checked by eye on 28 December 2026: number -> another artwork than usual?
CHECKED = {"OP09-EN001": False, "NKRT-EN028": False, "PGL2-EN051": False, "PGL2-EN063": False, "TDGS-EN040": False, "PGLD-EN033": False,
           "PGLD-EN051": False,
           "MVP1-ENG55": True, "MVP1-ENG56": True,
           **{f"RA05-EN{n:03d}": True for n in range(83, 141)}}    # Rarity Collection 5: each with Japanese words drawn in
RARITY = {"Prismatic Ultimate Rare": "Ultimate Rare", "Prismatic Collector's Rare": "Collector's Rare", "Common / Short Print": "Common",
          "Short Print": "Common", "Super Short Print": "Common"}
_lock, _last = threading.Lock(), [0.0]


def get(url):
    for a in range(3):
        with _lock:
            wait = _last[0] + 0.09 - time.time()
            _last[0] = max(time.time(), _last[0] + 0.09)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return b""
        except Exception:
            pass
        time.sleep(1 + a)
    return None


def products():
    """[[product id, name, number, rarity, group]] of every Yu-Gi-Oh! single on TCGplayer."""
    path = os.path.join(CACHE, "products.json")
    if not os.path.exists(path):
        groups = json.loads(get("https://tcgcsv.com/tcgplayer/2/groups"))["results"]
        with ThreadPoolExecutor(6) as ex:
            pages = list(ex.map(lambda g: get(f"https://tcgcsv.com/tcgplayer/2/{g['groupId']}/products"), groups))
        if not all(pages):
            raise SystemExit("tcgcsv did not answer for every set: run again later")
        out = []
        for g, page in zip(groups, pages):
            for p in json.loads(page)["results"]:
                e = {k["name"]: k["value"] for k in p.get("extendedData", [])}
                if e.get("Number"):
                    out.append([p["productId"], p["name"], e["Number"].strip(), RARITY.get(e.get("Rarity", ""), e.get("Rarity", "")), g["name"]])
        with open(path, "w") as f:
            json.dump(out, f)
    return json.load(open(path))


def picture(path):
    import cv2, numpy as np
    if not os.path.exists(path) or os.path.getsize(path) < 500:
        return None
    a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if a is None:
        return None
    cv2.setNumThreads(1)
    g = cv2.createCLAHE(2, (4, 4)).apply(cv2.cvtColor(cv2.resize(a, (200, 292), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    art = g[50:212, 20:180]                                        # the artwork box
    k, d = cv2.SIFT_create(400, contrastThreshold=.02).detectAndCompute(cv2.resize(cv2.GaussianBlur(art, (0, 0), 1), None, fx=1.6, fy=1.6), None)
    return cv2.GaussianBlur(art, (0, 0), 3).astype(np.float32), np.float32([q.pt for q in k]) if k else None, d


def likeness(f, g):
    """(correlation of the blurred artwork, details found in the same place): foil patterns disturb one or the other."""
    import cv2
    ncc, same = float(cv2.matchTemplate(f[0], g[0][10:-10, 10:-10], cv2.TM_CCOEFF_NORMED).max()), 0
    if f[2] is not None and g[2] is not None and len(f[2]) > 8 and len(g[2]) > 8:
        m = [p[0] for p in cv2.BFMatcher().knnMatch(f[2], g[2], k=2) if len(p) > 1 and p[0].distance < .8 * p[1].distance]
        if len(m) >= 5:
            _, ok = cv2.estimateAffinePartial2D(f[1][[a.queryIdx for a in m]], g[1][[a.trainIdx for a in m]], ransacReprojThreshold=6)
            same = int(ok.sum()) if ok is not None else 0
    return ncc, same


def verdict(scores):
    """scores: [(picture id, correlation, details)]. The picture id, "other" (none of them) or None (not clear)."""
    if not scores:
        return None
    s = sorted(scores, key=lambda x: -(x[1] + min(x[2], 150) / 150))
    (i, c, n), (_, c2, n2) = s[0], s[1] if len(s) > 1 else (0, 0, 0)
    if c >= .6 and n >= 25 and (c - c2 >= .25 or c >= .9 and c - c2 >= .1 or c - c2 >= .1 and n >= 2 * n2) or c > .45 and n >= 60 and n >= 4 * max(n2, 5):
        return i
    return "other" if max(x[1] for x in s) < .45 and max(x[2] for x in s) < 70 else None


def compare(job):
    ids, pids = job
    refs = []
    for i in ids:                                                  # the same picture under two ids counts once
        f = picture(os.path.join(CACHE, "yg", f"{i}.jpg"))
        if f and not any(likeness(f, g)[0] > .985 for _, g in refs):
            refs.append((i, f))
    out = {}
    for p in pids:
        f = picture(os.path.join(CACHE, "tp", f"{p}.jpg"))
        out[p] = "none" if f is None or not refs else verdict([(i, *likeness(f, g)) for i, g in refs])
    return out


def bare(name):             # "Maliss <P> White Rabbit" is "Maliss P White Rabbit" at TCGplayer
    return re.sub(r"[\W_]+", "", name.lower())


def decide(rows, cards, prods, seen, dates):
    """The contents of yugioh_art.json. rows: catalogue rows; cards: {name: [picture ids]}; prods: products();
    seen: {product id: verdict, or "none" without a picture}; dates: {set name: release date}."""
    by_no, count = {}, collections.Counter((r["number"], r["rarity"]) for r in rows if not r["version"])
    extended_no = {p[2] for p in prods if EXTENDED.search(p[1])}
    def borderless(q):             # the Starlight and Grand Master Rares of a number sold with extended art have that art (Konami)
        return bool(EXTENDED.search(q[1])) or q[2] in extended_no and q[3] in ("Starlight Rare", "Grand Master Rare")
    second = {o["second_of"] for o in load_overrides()["yugioh"]["rows"] if "second_of" in o}      # already told apart there
    for p in prods:
        by_no.setdefault(p[2], []).append(p)
    pics, labels, extended, named, add, unknown, art = {}, [], [], {}, [], [], {}
    for r in rows:
        ids = cards.get(r["name"], [])
        ps = [p for p in by_no.get(r["number"], []) if bare(p[1]).startswith(bare(r["name"])[:10])]
        if not ids or r["version"]:
            continue
        several = len(ids) > 1
        if not several and not CHECKED.get(r["number"]) and not any(MARK.search(p[1]) for p in ps):
            continue
        mine = [p for p in ps if p[3] == r["rarity"]] if r["rarity"] else []
        plain, marked = [p for p in mine if not MARK.search(p[1])], [p for p in mine if MARK.search(p[1])]
        def look(q):       # (picture, artwork) of a product; a card with one known artwork is compared as well
            v = seen.get(q[0], "none")
            if v == "none":
                return None
            if borderless(q) or CHECKED.get(q[2]):                 # the same drawing without its frame, or with something added
                return TP.format(q[0]), "other"
            return (v, v) if v not in ("other", None) else (TP.format(q[0]), v)
        two = plain and marked and count[(r["number"], r["rarity"])] == 1 and r["key"] not in second
        found = [x for x in map(look, sorted(plain or marked)) if x]
        if not found and not mine and (several or CHECKED.get(r["number"])):     # rarity named differently: all printings of the number agree
            all_ = [x for x in map(look, sorted(ps)) if x]
            if all_ and len({a for _, a in all_}) == 1 and all_[0][1] is not None:
                found = all_
        if found:
            pics[r["key"]], art[r["key"]] = found[0]
            named[r["key"]] = next(("(Extended Art)" if borderless(p) else p[1] for p in sorted(plain or marked) if look(p)), "")
        elif several:
            unknown.append(r["key"])
        if two:
            other = [x for x in map(look, sorted(marked)) if x]
            base = art.get(r["key"], ids[0] if not several else None)
            if other and (other[0][1] != base or other[0][1] == "other") and base is not None:
                add.append({"after": r["key"], "version": "Extended art" if re.search("extended", marked[0][1], re.I) else "Alternate art",
                            "img": other[0][0], "source": f"https://www.tcgplayer.com/product/{sorted(marked)[0][0]}"})
    # "Alternate art": neither the artwork of the card's first printing nor its usual one (by card number: a rarity
    # collection has one number in seven rarities). TCGplayer's own wording and pictures checked by eye go first.
    first, uses = {}, {}
    for r in sorted(rows, key=lambda r: (dates.get(r["set_name"]) or "9999", art.get(r["key"]) in (None, "other"), r["i"])):
        a = art.get(r["key"])
        if a is not None and r["number"] not in CHECKED:
            first.setdefault(r["name"], a)
            uses.setdefault(r["name"], {}).setdefault(a, set()).add(r["number"])
    said, matched = set(), {}
    for r in rows:
        a = art.get(r["key"])
        if a not in (None, "other"):
            matched.setdefault(r["number"], set()).add(a)
            if SAYS.search(named[r["key"]]) and a != first.get(r["name"]):
                said.add((r["name"], a))
    usual = {n: max(sorted((a for a in u if (n, a) not in said), key=str), key=lambda a: len(u[a]), default=None) for n, u in uses.items()}
    for r in rows:
        k = r["key"]
        if k not in art:
            continue
        near = matched.get(r["number"], set())
        a = next(iter(near)) if art[k] in (None, "other") and len(near) == 1 else art[k]      # a foil: as the number's other rarities
        base, name = {first.get(r["name"]), usual.get(r["name"])}, named.get(k, "")
        if r["number"] in CHECKED:
            alt = CHECKED[r["number"]]
        elif SAYS.search(name):
            alt = True
        elif a == "other" and len(cards[r["name"]]) == 1:
            alt = False                                            # one known artwork and no such wording: a foil it cannot read
        else:
            alt = a is not None and base != {None} and a not in base
        if alt:
            (extended if re.search("extended", name, re.I) else labels).append(k)
    return {"pictures": dict(sorted(pics.items())), "alternate": sorted(labels), "extended": sorted(extended), "add": sorted(add, key=lambda x: x["after"]), "unknown": sorted(unknown)}


def main():
    os.makedirs(os.path.join(CACHE, "tp"), exist_ok=True); os.makedirs(os.path.join(CACHE, "yg"), exist_ok=True)
    d, rows = read("yugioh")
    src = os.path.join(CACHE, "cards.json")
    if not os.path.exists(src):
        with open(src, "wb") as f:
            f.write(get("https://db.ygoprodeck.com/api/v7/cardinfo.php"))
    cards = {c["name"]: [i["id"] for i in c["card_images"]] for c in json.load(open(src))["data"]}
    prods, names = products(), {r["number"]: r["name"] for r in rows}
    marked = {p[2] for p in prods if MARK.search(p[1])}
    want = [p for p in prods if p[2] in names and names[p[2]] in cards and (len(cards[names[p[2]]]) > 1 or p[2] in marked or CHECKED.get(p[2]))]
    groups = {}
    for p in want:
        groups.setdefault(names[p[2]], []).append(p[0])
    jobs = [(f"tp/{p[0]}.jpg", f"https://tcgplayer-cdn.tcgplayer.com/product/{p[0]}_200w.jpg") for p in want]
    jobs += [(f"yg/{i}.jpg", f"https://images.ygoprodeck.com/images/cards_small/{i}.jpg") for n in groups for i in cards[n]]
    jobs = [j for j in jobs if not os.path.exists(os.path.join(CACHE, j[0]))]
    print(f"{len(groups)} cards, {len(want)} products, {len(jobs)} pictures to download", flush=True)
    def fetch(j):
        b = get(j[1])
        if b is not None:
            with open(os.path.join(CACHE, j[0]), "wb") as f:
                f.write(b)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(fetch, jobs))
    with multiprocessing.Pool() as pool:
        seen = {k: v for part in pool.map(compare, [(cards[n], ps) for n, ps in groups.items()], 4) for k, v in part.items()}
    out = decide(rows, cards, prods, seen, {s[1]: s[2] for s in d["sets"]})
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
        f.write("\n")
    print({k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main()
