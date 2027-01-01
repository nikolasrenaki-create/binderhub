"""Which TCGplayer product each printing of the catalogue is, so its price can be read from TCGCSV (tools/update_prices.py).

match(game, rows, products) -> {printing key: product id}. A printing without a clear product is left out: no price is
better than another card's price. For Magic, Scryfall says which product each printing is."""
import collections, re

CATEGORY = {"magic": 1, "yugioh": 2, "pokemon": 3, "onepiece": 68, "dbsfw": 80, "dbsm": 27}
# products: [id, name, number, rarity, set code, set name, set id]
ID, NAME, NO, RARITY, CODE, SET, GROUP = range(7)


def bare(s):
    return re.sub(r"[\W_]+", "", (s or "").lower().replace("é", "e").replace("’", "'"))


# ---------- Yu-Gi-Oh! ----------
YGO_MARK = re.compile(r"\((?:[^)]*\b(?:alternate|extended|new|\d+th)\s+art(?:work)?\b[^)]*|alternate|version \d|[B-H])\)", re.I)
YGO_RARITY = {"prismaticultimaterare": "ultimaterare", "prismaticcollectorsrare": "collectorsrare", "shortprint": "common", "supershortprint": "common",
              "commonshortprint": "common", "duelterminaltechnologycommon": "duelterminalnormalparallelrare",
              "duelterminaltechnologyultrarare": "duelterminalultraparallelrare", "ultrararepharaohsrare": "ultrapharaohsrare",
              "ultraparallelrare": "parallelrare", "superparallelrare": "parallelrare", "normalparallelrare": "parallelrare",
              "extrasecretrare": "secretrare", "ultrasecretrare": "secretrare"}


def yugioh(rows, products):
    rar = lambda r: YGO_RARITY.get(bare(r), bare(r))
    by, ours = collections.defaultdict(list), collections.defaultdict(set)
    for p in products:
        by[p[NO].strip()].append(p)
    for r in rows:
        ours[r["number"]].add(rar(r["rarity"]))
    out = {}
    for r in rows:
        ps = by.get(r["number"], [])
        named = [p for p in ps if bare(p[NAME]).startswith(bare(r["name"])[:10])]
        hit = [p for p in named if rar(p[RARITY]) == rar(r["rarity"])]
        if not hit and len({rar(p[RARITY]) for p in named}) == 1 == len(ours[r["number"]]):
            hit = named                                  # one rarity on both sides, only written differently
        marked = [p for p in hit if YGO_MARK.search(p[NAME])]
        plain = [p for p in hit if p not in marked]
        pick = marked if r["version"] else plain or marked
        if pick:
            out[r["key"]] = min(pick, key=lambda p: (len(p[NAME]), p[ID]))[ID]
    return out


# ---------- Pokemon ----------
def pokemon(rows, products):
    number = lambda n: re.sub(r"^([a-z]*)0+(?=\d)", r"\1", n.split("/")[0].strip().lower())
    word = lambda n: bare(re.split(r"[\s(\-]", n.strip())[0])
    at = collections.defaultdict(list)
    for p in products:
        at[number(p[NO])].append(p)
    # a set is the TCGplayer set in which most of its cards are found by number and name
    size, votes, cand = collections.Counter(), collections.defaultdict(collections.Counter), {}
    for r in rows:
        s = (r["set"], r["set_name"])
        size[s] += 1
        cand[r["key"]] = [p for p in at.get(number(r["number"]), []) if word(r["name"]) in bare(p[NAME])]
        for g in {p[GROUP] for p in cand[r["key"]]}:
            votes[s][g] += 1
    groups = {p[GROUP]: p[SET] for p in products}
    tail = lambda n: bare(re.sub(r"^(?:SM - |XY - |[A-Z]{2,4}\d*:\s*)", "", n))
    home = {}
    for s, n in size.items():
        named = [g for g in votes[s] if tail(groups[g]) in (bare(s[1]), bare(s[1]) + "set")]
        best = votes[s].most_common(2)
        if named and max(votes[s][g] for g in named) >= .3 * n:
            home[s] = max(named, key=lambda g: votes[s][g])
        elif best and best[0][1] >= .6 * n and n >= 8 and (len(best) < 2 or best[0][1] > 1.15 * best[1][1]):
            home[s] = best[0][0]
    # cards TCGplayer keeps in a set of their own ("Generations: Radiant Collection", the "111a" alternate arts)
    apart = lambda r, p: p[SET].startswith(groups.get(home.get((r["set"], r["set_name"])), "?") + ": ") or \
        re.search(r"\d[a-z]$", number(r["number"])) and p[SET] == "Alternate Art Promos"
    out = {}
    for r in rows:
        ps = [p for p in cand[r["key"]] if p[GROUP] == home.get((r["set"], r["set_name"]))] or [p for p in cand[r["key"]] if apart(r, p)]
        if ps:                                           # "(Cosmos Holo)", "(Staff)" ... are other printings: the plain name first
            out[r["key"]] = min(ps, key=lambda p: (p[NAME].count("("), len(p[NAME]), p[ID]))[ID]
    return out


# ---------- One Piece ----------
def onepiece(rows, products, split):
    """split(product name) -> (bare name, version), as the catalogue build splits the source's names."""
    code = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper())
    called = {("PRB-02", "Manga"): "Alternate Art", ("EB-02", "SPR"): "SP"}
    exact, loose = collections.defaultdict(list), collections.defaultdict(list)
    for p in products:
        n, v = split(p[NAME])
        exact[code(p[CODE] or ""), p[NO], v].append((n, p))
        loose[p[NO], v].append((n, p))
    out = {}
    for r in rows:
        v, number = called.get((r["set"], r["version"]), r["version"]), re.sub(r"_[pr]\d+$", "", r["number"])
        name = bare(re.sub(r"\s*\([A-Z]+\d*-\d+\)$", "", r["name"]))
        hits = exact[code(r["set"]), number, v] or (exact[code(r["set"]), number, "Reprint"] if not v else [])
        hits = [p for n, p in hits if n == name] or [p for n, p in hits if n[:6] == name[:6]]
        if not hits and v:
            hits = [p for n, p in loose[number, v] if n[:6] == name[:6]]
            hits = hits if len(hits) == 1 else []
        if hits:
            out[r["key"]] = min(p[ID] for p in hits)
    return out


# ---------- Dragon Ball ----------
def dragonball(rows, products, split):
    """The catalogue has one row per product, so set, number and version say which; corrected rows are found by the rest."""
    code, seen = {}, set()
    by, loose = collections.defaultdict(list), collections.defaultdict(list)
    for p in products:
        if p[GROUP] not in code:
            c = (p[CODE] or "").strip() or str(p[GROUP])
            code[p[GROUP]] = f"{c}-{p[GROUP]}" if c in seen else c
            seen.add(code[p[GROUP]])
        name, version = split(p[NAME], p[NO])
        by[code[p[GROUP]], p[NO].strip().upper(), version].append((name, p[ID]))
        loose[code[p[GROUP]], bare(name), version].append(p[ID])
    out = {}
    for r in rows:
        q = by[r["set"], r["number"], r["version"]]
        hit = next((x for x in q if bare(x[0]) == bare(r["name"])), None) or (q[0] if len(q) == 1 else None)
        if hit:
            q.remove(hit)
            out[r["key"]] = hit[1]
        elif len(loose[r["set"], bare(r["name"]), r["version"]]) == 1:
            out[r["key"]] = loose[r["set"], bare(r["name"]), r["version"]][0]
    return out


# ---------- Magic ----------
def magic(rows, cards):
    """cards: [set code, collector number, TCGplayer id, its etched id, finishes], from Scryfall. A printing that only exists
    in foil can share its product with the plain one (7th Edition's "1★"): "<id>f" asks for the foil's price."""
    at = {(c[0].upper(), c[1]): (c[2] if "nonfoil" in c[4] else f"{c[2]}f") if c[2] else c[3] for c in cards if c[2] or c[3]}
    return {r["key"]: at[r["set"], r["number"]] for r in rows if (r["set"], r["number"]) in at}


def match(game, rows, products):
    import build_catalogue as bc
    if game == "magic":
        return magic(rows, products)
    products = [[*p[:NO], p[NO].strip(), *p[NO + 1:]] for p in products]
    if game == "yugioh":
        return yugioh(rows, products)
    if game == "pokemon":
        return pokemon(rows, products)
    if game == "onepiece":
        return onepiece(rows, products, bc.op_product_name)
    return dragonball(rows, products, bc.db_product_name)
