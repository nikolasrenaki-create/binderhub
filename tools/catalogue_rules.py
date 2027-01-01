"""Validation and correction rules for catalogue rows, shared by tools/build_catalogue.py (every import) and
tools/repair_catalogue.py (to correct already published files without a full rebuild). QA audit BH-01, BH-02, BH-03.

A row is [name, set_index, number, rarity, version, img, price, type], as in build_catalogue.py.

validate(game, sets, cards) returns (cards, report):
  - rarities are mapped to one canonical spelling (CANON_YGO, RARITY_ALIASES);
  - values that are not rarities at all (print status such as "New" or "Reprint", copy counts such as "2",
    template words such as "force-SMW") are never published as a rarity: the row stays, with an empty rarity, and
    goes to the quarantine list, to be checked against the official database (never guessed from a sibling);
  - another spelling of a rarity the same printing already has ("Starfoil" next to "Starfoil Rare") is a duplicate
    and is dropped;
  - corrections confirmed against an official source (catalogue_overrides.json) are applied;
  - a row the source lists twice (same set, number, name, rarity, version and picture) is published once; a row the
    official list confirms as a second artwork ("second_of" in catalogue_overrides.json) gets a version of its own;
  - Fusion World / Masters numbers are checked against the number written in the product name.
report = {"aliases": {old key: new key or [candidate keys]}, "quarantine": [...], "dropped": [...], "fixed": [...], "review": [...],
          "names": {former name: today's name}}   (published as cat.json "formerNames", so old names are still found)
Old keys are the keys of the uncorrected rows, i.e. the keys existing listings, wishlists and price history use.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))

# Yu-Gi-Oh! TCG rarities, as Konami names them (plus the long-standing names the source uses for the same thing)
CANON_YGO = {
    "Common", "Rare", "Super Rare", "Ultra Rare", "Secret Rare", "Ultimate Rare", "Ghost Rare", "Gold Rare", "Gold Secret Rare",
    "Ghost/Gold Rare", "Premium Gold Rare", "Platinum Rare", "Platinum Secret Rare", "Prismatic Secret Rare", "Starlight Rare",
    "Collector's Rare", "Quarter Century Secret Rare", "Ultra Secret Rare", "Extra Secret Rare", "10000 Secret Rare",
    "Starfoil Rare", "Shatterfoil Rare", "Mosaic Rare", "Short Print", "Super Short Print", "Ultra Rare (Pharaoh's Rare)",
    "Grand Master Rare", "Normal Parallel Rare", "Super Parallel Rare", "Ultra Parallel Rare",
    "Duel Terminal Normal Parallel Rare", "Duel Terminal Rare Parallel Rare", "Duel Terminal Super Parallel Rare",
    "Duel Terminal Ultra Parallel Rare", "Duel Terminal Normal Rare Parallel Rare",
}
# other spellings of a canonical rarity (compared case-insensitively, spaces collapsed)
RARITY_ALIASES = {
    "yugioh": {"starfoil": "Starfoil Rare", "extra secret": "Extra Secret Rare"},
}
# source values that are not a rarity: print status, copy counts in a deck list, wiki template words
NOT_RARITY = re.compile(r"^(\d+|new|reprint|new artwork|new art|(european|oceanian|european & oceanian|north american|worldwide) debut|force-.*)$", re.I)


def _norm(s):
    return " ".join(str(s or "").split()).lower()


def canon_rarity(game, r):
    """(canonical rarity, kind): kind is "ok", "fixed" (spelling corrected), "meta" (not a rarity), "unknown" or "empty"."""
    if not r:
        return "", "empty"
    if game != "yugioh":
        return r, "ok"
    if r in CANON_YGO:
        return r, "ok"
    n = _norm(r)
    for c in CANON_YGO:
        if _norm(c) == n:
            return c, "fixed"
    if n in RARITY_ALIASES.get(game, {}):
        return RARITY_ALIASES[game][n], "fixed"
    if NOT_RARITY.match(r.strip()):
        return r, "meta"
    return r, "unknown"


def load_overrides(path=None):
    path = path or os.path.join(HERE, "catalogue_overrides.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def keys_of(sets, cards):
    seen, out = {}, []
    for c in cards:
        k = f"{sets[c[1]][0]}|{c[2]}|{c[3]}|{c[4]}"
        n = seen.get(k, 0); seen[k] = n + 1
        out.append(f"{k}|{n}")
    return out


def _match(o, sets, c):
    return (sets[c[1]][0] == o["set"] and c[2] == o["number"] and c[0] == o["name"]
            and (o.get("rarity") is None or c[3] == o["rarity"]) and (o.get("version") is None or c[4] == o["version"]))


# Parenthesised words that are part of the publisher's card name, not a special version: Bandai lists
# "Fasha (Great Ape)" and "Son Goku (Mini)" as the names (QA audit BH-04). Everything else in trailing
# parentheses ("(Alternate Art)", "(Judge Pack Vol.14)") is a version.
NAME_PARTS = {"dbsfw": {"Mini", "Great Ape"}, "dbsm": {"Mini", "Great Ape"}}

# games whose source has no id of its own per printing, so a row it lists twice can only be the same printing again.
# (Magic, Pokemon and Dragon Ball rows each have their own product or picture id: two rows are two products.)
REPEATS = {"yugioh", "onepiece"}


def same_looking(sets, cards):
    """Printings nobody could tell apart on the site: [[row index, ...], ...]. Rows still waiting for a rarity are
    left out (quarantine.json lists them)."""
    by = {}
    for i, c in enumerate(cards):
        if c[3]:
            by.setdefault((c[1], c[2], c[0], c[3], c[4], str(c[5])), []).append(i)
    return [ix for ix in by.values() if len(ix) > 1]


NAME_NO = re.compile(r"\s*-\s*([A-Z]{1,4}\d{0,3}[A-Z]?-[A-Z]?\d{2,4}[A-Z]?)$")


def validate(game, sets, cards, overrides=None):
    overrides = load_overrides() if overrides is None else overrides
    ov = overrides.get(game, {})
    cards = [list(c) for c in cards]
    old_keys = keys_of(sets, cards)
    source_rarity = [c[3] for c in cards]
    report = {"aliases": {}, "quarantine": [], "dropped": [], "fixed": [], "review": [], "names": {}}
    used = [False] * len(cards)
    drop, dup_of, same_as, copy_to = set(), {}, {}, {}

    par_review, img_ok, src_fixed = [], set(), []
    # 0. Dragon Ball: card numbers are upper case (Bandai's "BT26-016", not "Bt26-016", QA audit BH-05), and words
    # of the publisher's name that an older parser moved into the version go back into the name (BH-04)
    if game in ("dbsfw", "dbsm"):
        for i, c in enumerate(cards):
            before = list(c)
            if c[2] != c[2].upper():
                c[2] = c[2].upper()
            terms = c[4].split(" · ") if c[4] else []
            moved = []
            while terms and terms[0] in NAME_PARTS[game]:
                moved.append(terms.pop(0))
            if moved:
                c[0] = c[0] + "".join(f" ({t})" for t in moved)
                c[4] = " · ".join(terms)
                if re.fullmatch(re.escape(c[2]) + r"_p\d+\.\w+", c[5] or ""):
                    # its picture was chosen as a special version's parallel: not confirmed for this printing
                    # (listed for review below unless a confirmed correction sets its picture)
                    par_review.append(i)
            if c != before:
                report["fixed"].append({"key": old_keys[i], "name": before[0],
                                        "change": {k: v for k, v, w in (("to_number", c[2], before[2]), ("to_name", c[0], before[0]), ("to_version", c[4], before[4])) if v != w},
                                        "why": "QA audit BH-04/BH-05: publisher name and number format"})

    # 1. corrections confirmed against an official source: number, name, rarity, picture of one exact row
    for o in ov.get("rows", []):
        hits = [i for i, c in enumerate(cards) if _match(o, sets, c)]
        first = o.get("second_of")
        if first:
            # the second artwork: the row that shares the first one's key, or the one the source marks (never the first)
            twin = first.rsplit("|", 1)[0] + "|1"
            hits = [i for i, k in enumerate(old_keys) if k == twin and cards[i][0] == o["name"]] or [i for i in hits if old_keys[i] != first]
        done = {**o, "number": o.get("to_number", o["number"]), "name": o.get("to_name", o["name"]),
                "rarity": o.get("to_rarity", o.get("duplicate_of", o.get("rarity"))), "version": o.get("to_version", o.get("version"))}
        if not hits and any(_match(done, sets, c) for c in cards):
            if "to_name" in o and o["to_name"] != o["name"]:
                report["names"][o["name"]] = o["to_name"]      # the old name stays searchable after the source is corrected
            # the source now has the corrected number, rarity or version itself: the key listings saved before the
            # source changed still has to find the card (FB12-112 -> FB12-120 arrived this way on 19 December)
            was = f"{o['set']}|{o['number']}|{o.get('rarity', '')}|{o.get('version') or ''}"
            if "rarity" in o and was != f"{o['set']}|{done['number']}|{done['rarity']}|{done.get('version') or ''}":
                at = [j for j, c in enumerate(cards) if _match(done, sets, c)]
                if len(at) == 1:
                    src_fixed.append((was, at[0]))
            # its confirmed picture still applies: the build chose one itself, and a promo version gets TCGplayer's
            at = [j for j, c in enumerate(cards) if _match(done, sets, c)]
            if "to_img" in o and len(at) == 1:
                c, pic = cards[at[0]], o["to_img"] if o["to_img"] is not None else ""
                img_ok.add(at[0])
                if c[5] != pic:
                    c[5] = pic
                    report["fixed"].append({"key": old_keys[at[0]], "name": c[0], "change": {"to_img": o["to_img"]},
                                            "source": o.get("source"), "why": o.get("why")})
            continue                     # already corrected earlier in the build (Dragon Ball: before pictures are chosen)
        if "copy_of" in o and not hits:
            continue                     # the copy is gone already (published files, or the source corrected itself)
        if len(hits) != 1:
            report["review"].append({"override": o, "problem": f"matches {len(hits)} rows (expected 1): not applied"})
            continue
        c = cards[hits[0]]
        before = list(c)
        if "copy_of" in o:
            # the source files this card a second time under another card's number (YGOPRODeck lists BLCR-EN012 and EN013
            # under both Crystal Beasts): the official list has it only under copy_of's number, so the row is dropped
            drop.add(hits[0]); copy_to[hits[0]] = o["copy_of"]; used[hits[0]] = True
            report["dropped"].append({"key": old_keys[hits[0]], "set": o["set"], "number": c[2], "name": c[0], "source_rarity": c[3],
                                      "why": o.get("why"), "source": o.get("source"), "copy_of": o["copy_of"]})
            continue
        if "duplicate_of" in o:
            # the official list has no printing for this row besides one the catalogue already lists: a duplicate
            drop.add(hits[0]); dup_of[hits[0]] = o["duplicate_of"]; used[hits[0]] = True
            report["dropped"].append({"key": old_keys[hits[0]], "set": o["set"], "number": c[2], "name": c[0], "source_rarity": c[3],
                                      "why": o.get("why"), "source": o.get("source"), "duplicate_of": o["duplicate_of"]})
            continue
        for field, idx in (("to_number", 2), ("to_rarity", 3), ("to_version", 4), ("to_name", 0)):
            if field in o:
                c[idx] = o[field]
        if "to_img" in o:
            c[5] = o["to_img"] if o["to_img"] is not None else ""
        if "to_price" in o:
            c[6] = o["to_price"]
        used[hits[0]] = True
        if "to_img" in o:
            img_ok.add(hits[0])
        if c == before:
            continue                     # already as confirmed (a correction that only confirms a value, or applied before)
        if "to_name" in o and o["to_name"] != before[0]:
            report["names"][before[0]] = o["to_name"]
        report["fixed"].append({"key": old_keys[hits[0]], "name": before[0], "change": {k: v for k, v in o.items() if k.startswith("to_")},
                                "source": o.get("source"), "why": o.get("why")})

    for i in par_review:
        if i not in img_ok:
            report["review"].append({"key": old_keys[i], "name": cards[i][0], "img": cards[i][5],
                                     "problem": "picture was chosen as a parallel while the printing is the card itself; check against the official list"})

    # 2. Dragon Ball: a number written in the product name ("Piccolo - FB10-067") must agree with the number field
    if game in ("dbsfw", "dbsm"):
        for i, c in enumerate(cards):
            m = NAME_NO.search(c[0])
            if m and m.group(1) != c[2] and not used[i]:
                report["review"].append({"key": old_keys[i], "name": c[0], "problem": f"the name says {m.group(1)}, the number field says {c[2]}"})
        # different cards sharing one number in one set (spelling variants and judge/championship copies are fine)
        def words(n):
            n = re.sub(r"\s*[(\[].*$", "", NAME_NO.sub("", n))       # judge / championship copies: "Raditz (Judge Pack ...)"
            return frozenset(re.sub(r"[^a-z0-9 ]", " ", n.lower()).split())
        by = {}
        for i, c in enumerate(cards):
            by.setdefault((c[1], c[2]), []).append(i)
        for (si, no), ix in by.items():
            ws = list({words(cards[i][0]) for i in ix})
            far = [(a, b) for k, a in enumerate(ws) for b in ws[k + 1:] if len(a & b) / max(1, len(a | b)) < 0.5]
            if far:
                report["review"].append({"set": sets[si][0], "number": no, "names": sorted({cards[i][0] for i in ix}),
                                         "problem": "different cards share this number"})

    # 3. rarities (Yu-Gi-Oh!): canonical spelling; values that are not rarities are dropped or quarantined
    pending = ov.get("pending", {})
    if game == "yugioh":
        real, exact = {}, set()
        for i, c in enumerate(cards):
            r, kind = canon_rarity(game, c[3])
            if kind in ("ok", "fixed"):
                real.setdefault((c[1], c[2], c[0], c[4]), set()).add(r)
            if kind == "ok":
                exact.add((c[1], c[2], c[0], c[4], r))
        for i, c in enumerate(cards):
            if i in drop:
                continue
            r, kind = canon_rarity(game, c[3])
            if kind == "fixed" and (c[1], c[2], c[0], c[4], r) in exact:
                # another spelling of a printing that is already listed under the canonical name: a duplicate
                drop.add(i)
                report["dropped"].append({"key": old_keys[i], "set": sets[c[1]][0], "set_name": sets[c[1]][1], "number": c[2], "name": c[0],
                                          "source_rarity": c[3], "why": f"duplicate of the same printing listed as {r}"})
            elif kind == "fixed":
                c[3] = r
            elif kind in ("meta", "unknown"):
                sib = real.get((c[1], c[2], c[0], c[4]))
                entry = {"key": old_keys[i], "set": sets[c[1]][0], "set_name": sets[c[1]][1], "number": c[2], "name": c[0], "source_rarity": c[3]}
                # kept, with no rarity: the row may be a finish of its own whose rarity the source overwrote, so it is
                # neither dropped nor given a sibling's rarity until the official database confirms one (QA audit BH-01)
                report["quarantine"].append({**entry, "why": "not a rarity" if kind == "meta" else "unknown rarity", "siblings": sorted(sib or []),
                                             **({"official": pending[old_keys[i]]} if old_keys[i] in pending else {})})
                c[3] = ""

    # 3b. the same printing listed twice by the source: published once, its key leads to the row that stays
    if game in REPEATS:
        seen = {}
        for i, c in enumerate(cards):
            if i in drop or i in img_ok or not c[3]:      # without a rarity nobody knows yet whether it is the same
                continue
            first = seen.setdefault((c[1], c[2], c[0], source_rarity[i], c[3], c[4], str(c[5])), i)
            if first != i:
                drop.add(i); same_as[i] = first
                report["dropped"].append({"key": old_keys[i], "set": sets[c[1]][0], "number": c[2], "name": c[0], "source_rarity": source_rarity[i],
                                          "why": "the source lists this printing twice", "duplicate_of": old_keys[first]})

    # 4. keys: every row whose key changed, and every dropped row, maps its old key to the new one
    keep = [i for i in range(len(cards)) if i not in drop]
    # a corrected row whose new key base (set|number|rarity|version) is already used by unchanged rows goes after
    # them, so it takes the next occurrence number and never the key existing listings use ("...|0" stays theirs)
    base = lambda c: f"{sets[c[1]][0]}|{c[2]}|{c[3]}|{c[4]}"
    unchanged = {i for i in keep if old_keys[i].rsplit("|", 1)[0] == base(cards[i])}
    for i in [i for i in keep if i not in unchanged]:
        b = base(cards[i])
        after = [p for p, j in enumerate(keep) if j in unchanged and base(cards[j]) == b]
        if after and keep.index(i) < after[-1]:
            keep.remove(i); keep.insert(after[-1], i)          # after[-1] shifted left by one: lands right after it
    new_cards = [cards[i] for i in keep]
    new_keys = keys_of(sets, new_cards)
    new_of = dict(zip(keep, new_keys))
    for i in keep:
        if old_keys[i] != new_of[i]:
            report["aliases"][old_keys[i]] = new_of[i]
    for was, j in src_fixed:
        # only when no printing has that key base today: then the retired key was its first (and only) occurrence
        # nor when a row of today's source still has that key (its own alias, if it moved, wins)
        if j in new_of and was + "|0" not in old_keys and not any(k.rsplit("|", 1)[0] == was for k in new_keys):
            report["aliases"][was + "|0"] = new_of[j]
    for i in drop:
        c = cards[i]
        if i in same_as:
            report["aliases"][old_keys[i]] = new_of[same_as[i]]
            continue
        if i in copy_to:
            if copy_to[i] not in new_of.values():
                report["review"].append({"override": {"copy_of": copy_to[i]}, "problem": "copy_of names a printing the catalogue does not have"})
            report["aliases"][old_keys[i]] = copy_to[i]
            continue
        cand = [new_of[j] for j in keep if cards[j][1] == c[1] and cards[j][2] == c[2] and cards[j][0] == c[0] and cards[j][4] == c[4]]
        r, kind = canon_rarity(game, c[3])
        if i in dup_of:                      # confirmed duplicate: exactly the printing the official list names
            cand = [k for j, k in zip(keep, new_keys) if k in cand and cards[j][3] == dup_of[i]]
        elif kind == "fixed":                # another spelling of one printing: exactly that printing
            cand = [k for j, k in zip(keep, new_keys) if k in cand and cards[j][3] == r] or cand
        report["aliases"][old_keys[i]] = cand[0] if len(cand) == 1 else cand
    live_names = {c[0] for c in new_cards}
    report["names"] = {o: n for o, n in sorted(report["names"].items()) if o not in live_names and n in live_names}
    live = set(new_keys)
    # second artworks: while both looked the same nobody could choose one, so every key the second row had leads to the
    # first (normal) printing. A listing is never turned into the rarer artwork by itself.
    for o in ov.get("rows", []):
        first = o.get("second_of")
        if first in live:
            for k in (first.rsplit("|", 1)[0] + "|1", f"{o['set']}|{o['number']}|{o['rarity']}|{o.get('version') or ''}|0"):
                if k not in live:
                    report["aliases"][k] = first
    # an old key that is now another row's key stays that row's. When the row that had it was another card, what was
    # saved under that card's name still moves: {"name", "to"} (the site and the database compare the saved name)
    old_name = dict(zip(old_keys, (c[0] for c in cards)))
    now_name = dict(zip(new_keys, (c[0] for c in new_cards)))
    for k in [k for k in report["aliases"] if k in live]:
        v = report["aliases"].pop(k)
        if isinstance(v, str) and v in live and old_name.get(k) not in (None, now_name[k]):
            report["aliases"][k] = {"name": old_name[k], "to": v}
        else:
            report["review"].append({"key": k, "problem": "old key is reused by another printing; alias not kept", "was": v})
    for v in [v for v in report["aliases"].values() if isinstance(v, dict) and v["to"] not in live]:
        raise ValueError(f"name alias to a printing that is not published: {v}")
    # Yu-Gi-Oh!: Konami gives every card of a set its own number. Two cards under one number mean the source filed one
    # of them under the wrong number: listed for a check, never dropped by itself (confirmed ones become copy_of)
    if game == "yugioh":
        by_no = {}
        for c in new_cards:
            by_no.setdefault((c[1], c[2]), set()).add(c[0])
        for (si, no), names in sorted(by_no.items(), key=lambda x: (sets[x[0][0]][0], x[0][1])):
            if len(names) > 1:
                report["review"].append({"set": sets[si][0], "number": no, "names": sorted(names),
                                         "problem": "two cards share this number; check Konami's list before confirming one (copy_of)"})
    return new_cards, report


def continuity(prev, now, known=()):
    """Keys the source retired between two builds, mapped to today's printing. prev and now are [(key, set code,
    number, name)]. The source can change a printing's version or rarity (Scryfall added "Borderless" to 19 Magic
    printings in December), and both are part of the key: without a mapping the listings, wishlists and price
    history saved under the old key lose their card. Exactly one new printing with the same set, number and name
    becomes the alias; several, or a printing of the same name in the set under another number, are listed as
    candidates (the database leaves those for review, nothing is moved); none at all means the card left the source."""
    live = {k for k, *_ in now}
    was = {k for k, *_ in prev}
    fresh = [(k, s, no, n) for k, s, no, n in now if k not in was]
    by_no, by_name = {}, {}
    for k, s, no, n in fresh:
        by_no.setdefault((s, no, n), []).append(k)
        by_name.setdefault((s, n), []).append(k)
    out, gone = {}, []
    for k, s, no, n in prev:
        if k in live or k in known:
            continue
        hit = by_no.get((s, no, n), [])
        if len(hit) > 1:
            # a plain and a special version of one card: the same version, else the same rarity, decides
            _, r, v, _ = k.rsplit("|", 3)
            for same in (lambda h: h.rsplit("|", 3)[2] == v, lambda h: h.rsplit("|", 3)[1] == r):
                one = [h for h in hit if same(h)]
                if len(one) == 1:
                    hit = one
                    break
        if len(hit) == 1:
            out[k] = hit[0]
        elif hit or by_name.get((s, n)):
            out[k] = sorted(hit or by_name[(s, n)])
        else:
            gone.append(k)
    return out, gone


def load_art(game):
    """tools/<game>_art.json (made by build_ygo_art.py and build_card_art.py): the artwork each printing shows."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), game + "_art.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def apply_art(sets, cards, art):
    """Each printing's own artwork, and the printings the source merges with their alternate artwork. No key changes."""
    if not art:
        return cards
    keys = keys_of(sets, cards)
    live, pics, names, out = set(keys), art.get("pictures", {}), art.get("names", {}), []
    add = {}
    for x in art.get("add", []):
        add.setdefault(x["after"], []).append(x)
    for k, c in zip(keys, cards):
        if k in pics and names.get(k, c[0]) == c[0]:      # the same card still, when several share all but the running number
            c = [*c[:5], pics[k], *c[6:]]
        out.append(c)
        for x in add.get(k, []):
            if f"{sets[c[1]][0]}|{c[2]}|{c[3]}|{x['version']}|0" not in live:
                out.append([*c[:4], x["version"], x["img"], None, *c[7:]])      # the source's price is the first artwork's
    return out


def keep_dropped(game, sets, cards, before, before_sets, gone, today, listed=None, overrides=None):
    """Printings the last build published and today's source leaves out stay in the catalogue. (On 27 December 2026
    YGOPRODeck left out 64 real cards for a day; their listings, wishlists and collections lost their card.)
    gone: keys continuity() found no printing for. listed: the published quarantine.json. Adds the rows to sets and
    cards with everything they had, and returns (cards, [quarantine.json "kept" entry], keys that were not kept).
    A printing the publisher confirms never existed goes in catalogue_overrides.json: "removed": {key: {source, why}}."""
    removed = ((overrides if overrides is not None else load_overrides()).get(game) or {}).get("removed", {})
    since = {x["key"]: x["since"] for x in (listed or {}).get("kept", [])}
    base = lambda k: k.rsplit("|", 1)[0]
    gone, rest = [k for k in gone if k not in removed], [k for k in gone if k in removed]
    lost, rows = {}, {}
    for k in gone:
        lost.setdefault(base(k), []).append(k)
    for r in before:
        if base(r["key"]) in lost:
            rows.setdefault(base(r["key"]), []).append(r)
    now = {}
    for i, k in enumerate(keys_of(sets, cards)):
        if base(k) in lost:
            now.setdefault(base(k), []).append(i)
    at = {}
    for i, s in enumerate(sets):
        at.setdefault((s[0], s[1]), i)
    cards, kept = list(cards), []
    for b, ks in lost.items():
        # several printings can share a key up to its last number: the ones missing are those whose name and picture are
        here = [(cards[i][0], str(cards[i][5])) for i in now.get(b, [])]
        order = [(r["name"], str(r["img"])) for r in rows.get(b, [])]
        missing = [r for r in rows.get(b, []) if (r["name"], str(r["img"])) not in here][-len(ks):]
        rest += ks[len(missing):]
        if not missing:
            continue
        new = []
        for r in missing:
            s = (r["set"], r["set_name"])
            if s not in at:      # the whole set is missing: it goes last, so the other sets keep their place
                at[s] = len(sets)
                sets.append(next(list(x[:4]) for x in before_sets if (x[0], x[1]) == s))
            new.append([r["name"], at[s], r["number"], r["rarity"], r["version"], r["img"], r["price"], r["type"]])
            kept.append({"key": r["key"], "set": r["set"], "number": r["number"], "name": r["name"], "rarity": r["rarity"],
                         "since": since.get(r["key"], today), "why": "the source leaves this printing out; it stays as it was"})
        # the same order as before, so every one of them keeps its own key
        place = lambda c: order.index((c[0], str(c[5]))) if (c[0], str(c[5])) in order else len(order)
        group = sorted([cards[i] for i in now.get(b, [])] + new, key=place)
        for i, c in zip(now.get(b, []), group):
            cards[i] = c
        cards += group[len(now.get(b, [])):]
    return cards, kept, rest


def merge_aliases(path, new):
    """data/<game>/aliases.json keeps every old key ever retired, pointing at today's key."""
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    out = dict(old)
    for k, v in new.items():
        out[k] = v
    # follow chains (a -> b, b -> c becomes a -> c). A name alias ({"name", "to"}) applies only to what was saved under
    # that name: an unconditional alias is never followed into it, and its own "to" follows the chain
    def follow(k, v):
        seen = {k}
        while isinstance(v, str) and isinstance(out.get(v), str) and v not in seen:
            seen.add(v); v = out[v]
        return v
    for k, v in list(out.items()):
        out[k] = {**v, "to": follow(k, v["to"])} if isinstance(v, dict) else follow(k, v)
    return dict(sorted(out.items()))


def rekey_history(game, aliases, root):
    """Price history snapshots (history/<game>/*.json.gz) follow renamed keys, so a corrected printing keeps its chart."""
    import gzip
    d = os.path.join(root, "history", game)
    moves = {k: v for k, v in aliases.items() if isinstance(v, str)}
    if not os.path.isdir(d) or not moves:
        return 0
    n = 0
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json.gz"):
            continue
        path = os.path.join(d, f)
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            snap = json.load(fh)
        hit = [k for k in snap if k in moves]
        if not hit:
            continue
        for k in hit:
            v = snap.pop(k)
            snap.setdefault(moves[k], v)
        with gzip.open(path, "wb") as fh:
            fh.write(json.dumps(snap, separators=(",", ":"), sort_keys=True).encode())
        n += len(hit)
    return n


def publish_report(game, report, out_dir, root):
    """data/<game>/aliases.json (old key -> today's key, kept across builds) and data/<game>/quarantine.json
    (rows needing a check against the official database), then a summary line. Raises when a confirmed
    correction no longer matches anything, so a changed source cannot silently undo it."""
    base = os.path.join(out_dir, game)
    os.makedirs(base, exist_ok=True)
    apath = os.path.join(base, "aliases.json")
    aliases = merge_aliases(apath, report["aliases"])
    with open(apath, "w", encoding="utf-8") as f:   # always written (also empty): the site loads it for every game
        json.dump(aliases, f, ensure_ascii=False, indent=0, sort_keys=True)
    qpath = os.path.join(base, "quarantine.json")
    q = {k: report[k] for k in ("quarantine", "kept", "dropped", "fixed", "review") if report.get(k)}
    if q:
        with open(qpath, "w", encoding="utf-8") as f:
            json.dump(q, f, ensure_ascii=False, indent=1)
    elif os.path.exists(qpath):
        os.remove(qpath)
    moved = rekey_history(game, report["aliases"], root)
    print(f"  checked: {len(report['fixed'])} corrected, {len(report['dropped'])} duplicates dropped, {len(report['quarantine'])} quarantined, "
          f"{len(report.get('kept', []))} kept that the source leaves out, {len(report['review'])} to review, {len(report['aliases'])} keys renamed ({moved} price history entries moved)")
    stale = [r for r in report["review"] if "override" in r]
    if stale:
        raise SystemExit(f"{game}: {len(stale)} confirmed corrections in tools/catalogue_overrides.json no longer match the source: {stale}")
