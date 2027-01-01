#!/usr/bin/env python3
"""Download the public card databases for each game and build the compact
catalogue files the hub loads (data/<game>.json).

Run it again any day: it refreshes the catalogue. The prices some of these
sources carry are never shown: every game's reference price comes from
TCGplayer through tools/update_prices.py when the site is published.

Sources
  Magic      Scryfall bulk "Default Cards"          prices: EUR (Cardmarket trend, via Scryfall)
  Pokemon    PokemonTCG/pokemon-tcg-data on GitHub  prices: none in this source
  Yu-Gi-Oh!  YGOPRODeck card database API           prices: USD (TCGplayer, per printing)
  One Piece  optcgapi.com                           prices: USD (TCGplayer market)
  Dragon Ball Super Fusion World and Masters
             TCGCSV (tcgcsv.com, a daily copy of TCGplayer's catalogue)   prices: USD (TCGplayer market)
             pictures: the official card lists on dbs-cardgame.com (TCGplayer's picture when no official one matches)

Usage: python3 tools/build_catalogue.py [--cache DIR] [--offline] [game ...]
"""
import argparse, collections, datetime, gzip, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalogue_lib, catalogue_rules, price_match

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data")
UA = {"User-Agent": "BinderhubCatalogue/0.1", "Accept": "application/json"}
TODAY = datetime.date.today().isoformat()


def get(url, path, offline):
    if os.path.exists(path) and (offline or os.path.getmtime(path) > datetime.datetime.now().timestamp() - 20 * 3600):
        return path
    if offline:
        sys.exit(f"missing cached file {path}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print("  downloading", url)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(path + ".part", "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    os.replace(path + ".part", path)
    return path


def load(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8") as f:
        if path.endswith((".jsonl", ".jsonl.gz")):
            return [json.loads(l) for l in f if l.strip()]
        return json.load(f)


def num(x):
    try:
        v = float(x)
        return round(v, 2) if v > 0 else None
    except (TypeError, ValueError):
        return None


# Each game returns: meta, sets [[code, name, date, series]], cards [[name, set_i, number, rarity, variant, img, price, type]]

MTG_STAPLES = 300


def magic(cache, offline):
    bulk = json.load(urllib.request.urlopen(urllib.request.Request("https://api.scryfall.com/bulk-data", headers=UA), timeout=60)) if not offline else None
    if bulk:
        uri = next(b for b in bulk["data"] if b["type"] == "default_cards")["jsonl_download_uri"]
        get(uri, os.path.join(cache, "mtg", "default.jsonl.gz"), False)
    get("https://api.scryfall.com/sets", os.path.join(cache, "mtg", "sets.json"), offline)
    rows = load(os.path.join(cache, "mtg", "default.jsonl.gz"))
    smeta = {s["code"]: s for s in load(os.path.join(cache, "mtg", "sets.json"))["data"]}
    sets, sidx, cards = [], {}, []
    rank = {}
    for c in rows:
        if c.get("edhrec_rank") and c.get("layout") != "art_series":  # art cards share the real card's rank
            rank[c["name"]] = min(rank.get(c["name"], 10**9), c["edhrec_rank"])
    rows.sort(key=lambda c: (c.get("released_at", ""), c["set"]))
    for c in rows:
        if c.get("digital"):
            continue
        code = c["set"]
        if code not in sidx:
            s = smeta.get(code, {})
            sidx[code] = len(sets)
            sets.append([code.upper(), c["set_name"], c.get("released_at", ""), (s.get("set_type") or "").replace("_", " ")])
        v = []
        fe = c.get("frame_effects") or []
        if c.get("border_color") == "borderless": v.append("Borderless")
        if "showcase" in fe: v.append("Showcase")
        if "extendedart" in fe: v.append("Extended art")
        if c.get("full_art") and not c.get("type_line", "").startswith("Basic"): v.append("Full art")
        if c.get("frame") in ("1993", "1997") and c.get("released_at", "") >= "2020": v.append("Retro frame")
        if c.get("textless"): v.append("Textless")
        if "serialized" in (c.get("promo_types") or []): v.append("Serialized")
        elif c.get("promo"): v.append("Promo")
        if c.get("finishes") == ["etched"]: v.append("Etched")
        if c.get("lang", "en") != "en": v.append(c["lang"].upper() + " only")
        p = c.get("prices") or {}
        price = num(p.get("eur")) or num(p.get("eur_foil"))
        cards.append([c["name"], sidx[code], c["collector_number"], (c.get("rarity") or "").title(), " · ".join(v), c["id"], price, c.get("type_line", "")])
    meta = {"source": "Scryfall", "sourceUrl": "https://scryfall.com", "currency": "EUR", "priceNote": "Cardmarket trend price, via Scryfall",
            "img": "https://cards.scryfall.io/normal/front/{0}/{1}/{id}.jpg",
            "staples": sorted((n for n, r in rank.items() if r <= MTG_STAPLES), key=lambda n: (rank[n], n)), "stapleLabel": f"Commander staples (top {MTG_STAPLES} on EDHREC)"}
    return meta, sets, cards


PKM_VARIANT = {"Illustration Rare": "Illustration rare", "Special Illustration Rare": "Special illustration", "Hyper Rare": "Gold",
               "Rare Secret": "Secret", "Rare Rainbow": "Rainbow", "Rare Shiny": "Shiny", "Shiny Rare": "Shiny", "Shiny Ultra Rare": "Shiny",
               "Rare Shiny GX": "Shiny", "Trainer Gallery Rare Holo": "Trainer gallery", "Rare Holo Star": "Gold star", "Amazing Rare": "Amazing rare",
               "Radiant Rare": "Radiant", "Rare Ultra": "Full art", "Double Rare": "", "Ultra Rare": "Full art", "ACE SPEC Rare": "ACE SPEC",
               "Rare Prism Star": "Prism star", "Black White Rare": "Black white rare", "Mega Hyper Rare": "Gold"}


def pokemon(cache, offline):
    base = "https://raw.githubusercontent.com/PokemonTCG/pokemon-tcg-data/master"
    sp = get(base + "/sets/en.json", os.path.join(cache, "pkm", "sets.json"), offline)
    smeta = sorted(load(sp), key=lambda s: s["releaseDate"])
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda s: get(f"{base}/cards/en/{s['id']}.json", os.path.join(cache, "pkm", "cards", s["id"] + ".json"), offline), smeta))
    sets, cards = [], []
    for i, s in enumerate(smeta):
        sets.append([s.get("ptcgoCode") or s["id"].upper(), s["name"], s["releaseDate"].replace("/", "-"), s["series"], s["id"], s.get("printedTotal")])
        rows = load(os.path.join(cache, "pkm", "cards", s["id"] + ".json"))
        rows.sort(key=lambda c: (int(re.sub(r"\D", "", c["number"]) or 0), c["number"]))
        for c in rows:
            r = c.get("rarity") or ""
            img = c["images"]["small"].replace("https://images.pokemontcg.io/", "")
            cards.append([c["name"], i, c["number"], r, PKM_VARIANT.get(r, ""), img, None, " ".join([c.get("supertype", "")] + (c.get("subtypes") or []))])
    meta = {"source": "Pokémon TCG data (pokemontcg.io)", "sourceUrl": "https://github.com/PokemonTCG/pokemon-tcg-data", "currency": None,
            "priceNote": "This source has no prices", "img": "https://images.pokemontcg.io/{id}"}
    return meta, sets, cards


def yugioh(cache, offline):
    cp = get("https://db.ygoprodeck.com/api/v7/cardinfo.php?misc=yes", os.path.join(cache, "ygo", "cards.json"), offline)
    sp = get("https://db.ygoprodeck.com/api/v7/cardsets.php", os.path.join(cache, "ygo", "sets.json"), offline)
    st = get("https://db.ygoprodeck.com/api/v7/cardinfo.php?staple=yes", os.path.join(cache, "ygo", "staples.json"), offline)
    smeta = {s["set_name"]: s for s in load(sp)}
    rows = load(cp)["data"]
    by_set = {}
    alts = {}
    for c in rows:
        if len(c.get("card_images", [])) > 1:
            alts[c["name"]] = [im["id"] for im in c["card_images"]]
        for p in c.get("card_sets") or []:
            by_set.setdefault(p["set_name"], []).append((c, p))
    names = sorted(by_set, key=lambda n: ((smeta.get(n, {}).get("tcg_date") or "9999"), n))
    sets, cards = [], []
    for i, n in enumerate(names):
        s = smeta.get(n, {})
        prs = by_set[n]
        code = s.get("set_code") or prs[0][1]["set_code"].split("-")[0]
        sets.append([code, n, s.get("tcg_date") or "", ""])
        prs.sort(key=lambda cp: cp[1]["set_code"])
        for c, p in prs:
            # YGOPRODeck writes a second artwork's print status ("New") or a deck's copy count ("2") in the rarity field
            # and gives every row the first artwork's picture: catalogue_rules.validate() and apply_art() sort these out
            r = p.get("set_rarity") or ""
            cards.append([c["name"], i, p["set_code"], r, "", c["card_images"][0]["id"], num(p.get("set_price")), c.get("humanReadableCardType", c.get("type", ""))])
    meta = {"source": "YGOPRODeck", "sourceUrl": "https://ygoprodeck.com", "currency": "USD", "priceNote": "TCGplayer price for this printing, via YGOPRODeck",
            "img": "https://images.ygoprodeck.com/images/cards_small/{id}.jpg", "alts": alts,
            "tags": {c["name"]: [c["archetype"]] for c in rows if c.get("archetype")}, "tagLabel": "archetype",
            "staples": sorted({c["name"] for c in load(st)["data"]}), "stapleLabel": "Staples"}
    return meta, sets, cards


OP_VARIANT = re.compile(r"(art|foil|parallel|reprint|manga|^sp$|^spr$|^tr$|gold|pack|topper|poster|leader|gem|promo|stamp|^sec$|treasure|serial)", re.I)


def op_product_name(name):
    """(bare card name, version) of a One Piece product name, split as onepiece() below splits the source's."""
    var = []
    while (m := re.search(r"\s*\(([^()]*)\)\s*$", name)):
        t = m.group(1).strip()
        if t.isdigit() or re.fullmatch(r"[A-Z]{2,4}\d*-\d{3}", t):
            name = name[:m.start()]
        elif OP_VARIANT.search(t):
            var.insert(0, t); name = name[:m.start()]
        else:
            break
    return price_match.bare(name), " · ".join(var)


def onepiece(cache, offline):
    sp = get("https://optcgapi.com/api/allSets/", os.path.join(cache, "op", "sets.json"), offline)
    a = get("https://optcgapi.com/api/allSetCards/", os.path.join(cache, "op", "setcards.json"), offline)
    b = get("https://optcgapi.com/api/allSTCards/", os.path.join(cache, "op", "stcards.json"), offline)
    rows = load(a) + load(b)
    order = {s["set_id"]: k for k, s in enumerate(load(sp))}
    groups = {}
    for c in rows:
        groups.setdefault(c["set_id"], []).append(c)
    sids = sorted(groups, key=lambda s: (not s.startswith("ST"), order.get(s, 999), s))  # app lists newest first: boosters, then starter decks
    sets, cards = [], []
    for i, sid in enumerate(sids):
        g = groups[sid]
        sets.append([sid, g[0]["set_name"], "", "Starter deck" if sid.startswith("ST") else "Booster"])
        # optcgapi lists some prints twice (only the picture file's random suffix differs): both rows are read here, so
        # catalogue_rules.validate() can drop the second and keep its old key as an alias
        g.sort(key=lambda c: (c["card_set_id"], c["card_image_id"]))
        for c in g:
            name, var = c["card_name"], []
            while (m := re.search(r"\s*\(([^()]*)\)\s*$", name)):
                t = m.group(1).strip()
                if t.isdigit() or re.fullmatch(r"[A-Z]{2,4}\d*-\d{3}", t):
                    name = name[:m.start()]
                elif OP_VARIANT.search(t):
                    var.insert(0, t); name = name[:m.start()]
                else:
                    break
            cards.append([name.strip(), i, c["card_set_id"], c.get("rarity") or "", " · ".join(var), c["card_image_id"], num(c.get("market_price")),
                          " · ".join(x for x in [c.get("card_type"), c.get("card_color")] if x)])
    tags = {}
    for c, card in zip([c for sid in sids for c in groups[sid]], cards):
        for t in (c.get("sub_types") or "").split("/"):
            if t.strip():
                tags.setdefault(card[0], set()).add(t.strip())
    meta = {"source": "OPTCG API", "sourceUrl": "https://optcgapi.com", "currency": "USD", "priceNote": "TCGplayer market price, via optcgapi.com",
            "img": "https://optcgapi.com/media/static/Card_Images/{id}.jpg", "tags": {n: sorted(v) for n, v in tags.items()}, "tagLabel": "type"}
    return meta, sets, cards


# ---------- Dragon Ball Super Card Game: Fusion World and Masters (the older game) ----------
TCGCSV = "https://tcgcsv.com/tcgplayer"
DBS = "https://www.dbs-cardgame.com"


def page(url):
    for wait in (5, 20, None):      # one dropped connection among a hundred pages must not lose every picture
        time.sleep(0.3)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, "Accept": "text/html"}), timeout=120) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            if wait is None:
                raise
            time.sleep(wait)


def tcgcsv(cache, offline, category):
    """Every TCGplayer group (set) of a category with its products and prices. TCGCSV asks for few requests: each
    file is cached for a day and requests are spaced out."""
    def js(path, file):
        got = get(f"{TCGCSV}/{path}", os.path.join(cache, f"tcgcsv{category}", file), offline)
        if not offline:
            time.sleep(0.1)
        return load(got).get("results") or []
    for g in js(f"{category}/groups", "groups.json"):
        gid = g["groupId"]
        yield g, js(f"{category}/{gid}/products", f"{gid}-products.json"), js(f"{category}/{gid}/prices", f"{gid}-prices.json")


def ext(product, *names):
    for f in product.get("extendedData") or []:
        if f.get("name") in names or f.get("displayName") in names:
            v = re.sub(r"<[^>]+>", " ", str(f.get("value") or "")).strip()
            if v:
                return " ".join(v.split())
    return ""


def fw_images():
    """Official picture of each Fusion World card and parallel ("FB01-001", "FB01-001_p1"), per set list."""
    out = {}
    for cat in sorted(set(re.findall(r"58\d{4}", page(f"{DBS}/fw/en/cardlist/")))):
        html = page(f"{DBS}/fw/en/cardlist/?search=true&category%5B0%5D={cat}")
        for no, par, path in re.findall(r'card_no=([^"&]+)(?:&(?:amp;)?p=(_p\d+))?"[^>]*><img[^>]*data-src="\.\./\.\./images/cards/card/en/([^"]+)"', html):
            out.setdefault(no + par, path)
    return out


def masters_images():
    """Official picture of each Masters card, by number ("BT1-001")."""
    out = {}
    for cat in sorted(set(re.findall(r"category=(\d+)", page(f"{DBS}/us-en/cardlist/?search=true")))):
        html = page(f"{DBS}/us-en/cardlist/?search=true&category={cat}")
        for no, path in re.findall(r'<dt class="cardNumber">([^<]+)</dt>.*?<img src="\.\./\.\./images/cardlist/cardimg/([^"]+)"', html, re.S):
            out.setdefault(no.strip().upper(), path)
    return out


def official(finder, what):
    """The official pictures by card number; None when the official site gave none (write() then keeps the published ones)."""
    try:
        got = finder()
        if not got:
            raise ValueError("no pictures found")
        print(f"  {len(got)} official {what} pictures")
        return got
    except Exception as e:  # the official site is down or changed: TCGplayer's pictures stand in for new cards
        print(f"::warning::official {what} pictures not available ({e}); keeping the published ones, TCGplayer's for new cards")
        return None


def dbs_series(code, name):
    """Booster (main sets, theme and draft boosters), Starter deck, Promo (promotion, pre-release and release-event
    cards) or Other (anniversary and expansion box sets, collections)."""
    c = re.sub(r"^DBS-", "", code.upper())
    if re.search(r"promo|pre-release|release event", name, re.I) or re.search(r"(_PR|PRE)$", c) or re.fullmatch(r"[A-Z]?PR", c):
        return "Promo"
    if re.search(r"start(er)? deck", name, re.I) or re.match(r"(FS|SD)\d", c):
        return "Starter deck"
    if re.search(r"expansion deck|anniversary|collector|theme selection", name, re.I):
        return "Other"
    if re.match(r"(FB|BT|B|TB|MB|EB|DB)-?\d", c) or re.search(r"booster|draft box", name, re.I):
        return "Booster"
    return "Other"


DBS_VARIANT = re.compile(r"\s*\(([^()]*)\)\s*$")


def db_product_name(name, no):
    """(card name, version) of a Dragon Ball product name. A trailing "(...)" is a special version, unless it is part of
    the publisher's name ("(Mini)", "(Great Ape)")."""
    name, var = re.sub(rf"\s*-\s*{re.escape(no)}\b", "", name or "").strip(), []
    while (m := DBS_VARIANT.search(name)) and m.group(1) not in catalogue_rules.NAME_PARTS["dbsfw"]:
        var.insert(0, m.group(1)); name = name[:m.start()].strip()
    return name, " · ".join(var)


def dragonball(cache, offline, category, kind):
    """kind "fw": Fusion World; "masters": the older Dragon Ball Super Card Game. One row per TCGplayer product: the
    foil of a card is a listing option (Foil), not a printing of its own, so its price is used only when there is no
    plain one. Special versions ("(Alternate Art)", "(Gold Stamped)") become the row's version."""
    rows, sets, seen, pictured = [], [], set(), set()
    # TCGplayer moves the date of ongoing promo sets (judge, tournament cards) forward whenever it touches them:
    # promo sets already in the catalogue keep the date they have, so they do not look newly released every day
    key = "dbsfw" if kind == "fw" else "dbsm"
    try:
        had = {s[0]: s[2] for s in load(os.path.join(OUT, key, "cat.json"))["sets"]}
    except Exception:
        had = {}
    for g, products, prices in tcgcsv(cache, offline, category):
        pr = {}
        for p in prices:
            v = p.get("marketPrice") or p.get("midPrice")
            if v:
                pr.setdefault(p["productId"], {})[p.get("subTypeName") or "Normal"] = v
        cards = []
        for p in products:
            no = ext(p, "Number")
            if not no:      # boxes, packs and decks have no number
                continue
            name, version = db_product_name(p.get("name"), no)
            if p.get("imageCount"):
                pictured.add(p["productId"])
            sub = pr.get(p["productId"], {})
            price = sub.get("Normal") or sub.get("Foil") or next(iter(sub.values()), None)
            rar = ext(p, "Rarity")
            cards.append((p["productId"], name, no.strip(), "" if rar in ("None", "-") else rar, version, num(price),
                          " · ".join(x for x in [ext(p, "CardType", "Card Type", "Type"), ext(p, "Color")] if x)))
        if not cards:
            continue
        code = (g.get("abbreviation") or "").strip() or str(g["groupId"])
        if code in seen:
            code = f"{code}-{g['groupId']}"
        seen.add(code)
        nm = g.get("name") or code
        series = dbs_series(code, nm)
        date = (g.get("publishedOn") or "")[:10]
        if series == "Promo" and code in had:  # an empty date stays empty: an ongoing promo has no release date
            date = had[code]
        sets.append([code, nm, date, series])
        rows.append(cards)
    imgs = official(fw_images if kind == "fw" else masters_images, kind)
    keep_pictures = imgs is None
    imgs = imgs or {}
    # Corrections confirmed against the official list (tools/catalogue_overrides.json) come first, so the picture is
    # chosen by the right number. Then a number is trusted for the official picture only when it is consistent:
    # the number written in the product name agrees, and no other card in the set has the same number (QA audit BH-03).
    fixes = catalogue_rules.load_overrides().get("dbsfw" if kind == "fw" else "dbsm", {}).get("rows", [])
    for si, cards in enumerate(rows):
        for k, c in enumerate(cards):
            for o in fixes:
                if sets[si][0] == o["set"] and c[2] == o["number"] and c[1] == o["name"] and o.get("rarity", c[3]) == c[3] and o.get("version", c[4]) == c[4]:
                    c = list(c)
                    c[2], c[1] = o.get("to_number", c[2]), o.get("to_name", c[1])
                    cards[k] = tuple(c)
    def doubtful(cards):
        out, by = set(), {}
        for c in cards:
            m = catalogue_rules.NAME_NO.search(c[1])
            if m and m.group(1) != c[2]:
                out.add(c[0])
            by.setdefault(c[2].upper(), set()).add(re.sub(r"\s*[(\[].*$", "", c[1]).lower())
        for c in cards:
            if len(by[c[2].upper()]) > 1:
                out.add(c[0])
        return out
    # The official picture belongs to the number, not to the printing. A card that comes back in another set (the manga
    # cards of SB01), as a promo or as a special version often has another drawing or a stamp: it shows its own product
    # picture. Leaders keep the official front, because TCGplayer photographs their other side.
    homes = {}
    for (prefix, si), n in sorted(collections.Counter((c[2].split("-")[0].upper(), si) for si, cards in enumerate(rows) if sets[si][3] != "Promo"
                                                      for c in cards if not c[4]).items(), key=lambda t: (-t[1], t[0])):
        if re.search(r"\d", prefix):      # "P-201" is a promo number: no set is its home
            homes.setdefault(prefix, si)
    def own_picture(c, si):
        if c[0] not in pictured:
            return False
        if "leader" in c[6].lower():
            return kind == "masters" and bool(re.search(r"\balt", c[4], re.I))
        return bool(c[4]) and kind == "masters" or sets[si][3] == "Promo" or homes.get(c[2].split("-")[0].upper()) != si
    out = []
    for si, cards in enumerate(rows):
        bad = doubtful(cards)
        if bad:
            print(f"  {sets[si][0]}: {len(bad)} printings with a doubtful number keep TCGplayer's picture")
        promo = sets[si][3] == "Promo"
        if kind == "fw":
            # parallels: the special versions of a number take the official _p1, _p2 ... in TCGplayer's order
            by_no = {}
            for c in cards:
                by_no.setdefault(c[2].split("_")[0], []).append(c)
            pic = {}
            for no, vs in by_no.items():
                pars = sorted((k for k in imgs if k.startswith(no + "_p")), key=lambda k: int(k.rsplit("_p", 1)[1]))
                special = sorted((c for c in vs if c[4]), key=lambda c: ("Super" in c[4], c[0]))      # the Super Alternate Art is the later one
                for c in vs:
                    if not c[4] and no in imgs:
                        pic[c[0]] = imgs[no]
                # parallels by order only in the card's own set: a promo version (event packs, judge packs) is not
                # known to be any particular official parallel, so it keeps its own product picture
                if len(special) == len(pars) and not promo:
                    for c, k in zip(special, pars):
                        pic[c[0]] = imgs[k]
        else:
            count = {}
            for c in cards:
                count[c[2].upper()] = count.get(c[2].upper(), 0) + 1
            pic = {c[0]: imgs[c[2].upper()] for c in cards
                   if c[2].upper() in imgs and (count[c[2].upper()] == 1 or not c[4])}
        for c in cards:
            out.append([c[1], si, c[2], c[3], c[4], (None if c[0] in bad or own_picture(c, si) else pic.get(c[0])) or str(c[0]), c[5], c[6]])
    name = "Dragon Ball Super Fusion World" if kind == "fw" else "Dragon Ball Super Card Game (Masters)"
    meta = {"source": "TCGCSV (TCGplayer)", "sourceUrl": "https://tcgcsv.com", "currency": "USD",
            "priceNote": "TCGplayer market price, via TCGCSV", "fullName": name}
    if keep_pictures:
        meta["_keepPictures"] = True
    return meta, sets, out


def dbsfw(cache, offline):
    return dragonball(cache, offline, 80, "fw")


def dbsm(cache, offline):
    return dragonball(cache, offline, 27, "masters")


GAMES = {"magic": ("Magic", magic), "pokemon": ("Pokémon", pokemon), "yugioh": ("Yu-Gi-Oh!", yugioh), "onepiece": ("One Piece", onepiece),
         "dbsfw": ("DB Fusion World", dbsfw), "dbsm": ("DB Masters", dbsm)}


MAIN = {"magic": {"expansion", "core", "masters", "draft innovation"}, "onepiece": {"Booster"}, "dbsfw": {"Booster"}, "dbsm": {"Booster"}}


def row_keys(sets, cards):
    """Stable id per printing: set|number|rarity|version|n (n separates exact duplicates)."""
    seen, out = {}, []
    for c in cards:
        k = f"{sets[c[1]][0]}|{c[2]}|{c[3]}|{c[4]}"
        n = seen.get(k, 0); seen[k] = n + 1
        out.append(f"{k}|{n}")
    return out


def natural(c):
    """Within a set, cards follow their collector number, the order the app shows them in."""
    m = re.search(r"\d+", c[2])
    return (c[1], int(m.group()) if m else 0, c[2])


def default_set(key, sets):
    order = sorted(range(len(sets)), key=lambda i: (sets[i][2] or "0", i), reverse=True)
    for i in order:
        if (not sets[i][2] or sets[i][2] <= TODAY) and (key not in MAIN or sets[i][3] in MAIN[key]):
            return i
    return order[0]


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    return os.path.getsize(path)


def keep_details(meta, old, names):
    """Archetypes, staple mark and number of artworks of kept printings whose card the source leaves out altogether."""
    at = {n: i for i, n in enumerate(old["names"])}
    for n in sorted(names):
        if "tags" in meta and old.get("nameTags") and n not in meta["tags"] and old["nameTags"][at[n]]:
            meta["tags"][n] = [old["tags"][t] for t in old["nameTags"][at[n]]]
        if "alts" in meta and n in old.get("alts", {}) and n not in meta["alts"]:
            meta["alts"][n] = [0] * old["alts"][n]
        if "staples" in meta and at[n] in old.get("staples", []) and n not in meta["staples"]:
            meta["staples"] = [*meta["staples"], n]


def write(key, title, meta, sets, cards, built=None, restore=None):
    """Write the files the app loads, all under data/<key>/:
    cat.json    compact catalogue: names, types, rarities and versions stored once, rows as indexes
    first.json  the default set only, for an instant first screen
    img.json    image ids per row, loaded only where remote images can show
    The prices shown on the site, price charts and movers are added when it is published (tools/update_prices.py).
    restore: the folder of an earlier copy of data/, to bring back printings that have gone since (repair_catalogue.py)."""
    cards.sort(key=natural)
    meta = dict(meta)
    keep_pictures = meta.pop("_keepPictures", False)
    # validation (tools/catalogue_rules.py): canonical rarities, no non-rarity values, confirmed corrections,
    # old keys of corrected printings kept as aliases so listings, wishlists and price history still find them
    cards, report = catalogue_rules.validate(key, sets, cards)
    art = catalogue_rules.load_art(key)
    cards = catalogue_rules.apply_art(sets, cards, art)
    # nothing is written when two printings would look exactly the same: the published files stay, and the row needs a
    # confirmed correction (second_of: another artwork; duplicate_of: the same card) in tools/catalogue_overrides.json
    twins = catalogue_rules.same_looking(sets, cards)
    if twins:
        raise SystemExit(f"{key}: {len(twins)} printings cannot be told apart: "
                         + "; ".join(f"{sets[cards[t[0]][1]][0]} {cards[t[0]][2]} {cards[t[0]][0]} ({cards[t[0]][3]})" for t in twins[:20]))
    report["kept"], kept_rows = [], set()
    # keys the source itself retired since the last build (a new version or rarity) keep leading to the card
    for root in ([os.path.dirname(OUT)] if os.path.exists(os.path.join(OUT, key, "cat.json")) else []) + ([restore] if restore else []):
        old_doc, before = catalogue_lib.read(key, root)
        now = [(k, sets[c[1]][0], c[2], c[0]) for k, c in zip(catalogue_rules.keys_of(sets, cards), cards)]
        moved, gone = catalogue_rules.continuity([(r["key"], r["set"], r["number"], r["name"]) for r in before], now, report["aliases"])
        report["aliases"].update(moved)
        if keep_pictures:   # the official site did not answer: a stand-in (a TCGplayer product id) never replaces its picture
            had = {r["key"]: r["img"] for r in before if r["img"] and not str(r["img"]).isdigit()}
            for (k, *_), c in zip(now, cards):
                if k in had and str(c[5]).isdigit():
                    c[5] = had[k]
        # what the source leaves out stays, also when it only has the same name under another number (moved: a list)
        number = {r["key"]: r["number"] for r in before}
        gone += [k for k, v in moved.items() if isinstance(v, list) and not any(n == number[k] for a, _, n, _ in now if a in v)]
        if root == restore:
            published = catalogue_rules.merge_aliases(os.path.join(OUT, key, "aliases.json"), report["aliases"])
            gone = [k for k in gone if not isinstance(published.get(k), str)]
        qpath = os.path.join(OUT, key, "quarantine.json")
        listed = json.load(open(qpath, encoding="utf-8")) if os.path.exists(qpath) else {}
        cards, kept, gone = catalogue_rules.keep_dropped(key, sets, cards, before, old_doc["sets"], gone, TODAY, listed)
        kept_rows |= {x["key"] for x in kept}
        for k in kept_rows:
            report["aliases"].pop(k, None)
        report["kept"] = sorted(report["kept"] + kept, key=lambda x: x["key"])   # a steady order: the same list is no change
        cards.sort(key=natural)
        keep_details(meta, old_doc, {x["name"] for x in kept})
        # a kept row still waiting for its rarity stays listed as such
        known = catalogue_rules.merge_aliases(os.path.join(OUT, key, "aliases.json"), report["aliases"])
        report["quarantine"] += [x for x in listed.get("quarantine", []) if known.get(x["key"], x["key"]) in kept_rows and x["key"] not in {q["key"] for q in report["quarantine"]}]
        # a confirmed correction whose printing is missing today is still in place on the kept row
        here = {(x["set"], x["number"], x["name"]) for x in kept}
        report["review"] = [r for r in report["review"] if not ("override" in r and r["problem"].startswith("matches 0 rows")
                            and any((r["override"]["set"], r["override"].get("to_number", r["override"]["number"]), n) in here for n in (r["override"]["name"], r["override"].get("to_name"))))]
        report["review"] += [{"key": k, "problem": "printing no longer in the source; listings with this key keep their text"} for k in gone]
    catalogue_rules.publish_report(key, report, OUT, ROOT)
    counts = [0] * len(sets)
    for c in cards:
        counts[c[1]] += 1
    for s, n in zip(sets, counts):
        s.append(n)
    keys = row_keys(sets, cards)
    tabs = {"names": {}, "types": {}, "rars": {}, "vars": {}}
    def ix(t, v):
        d = tabs[t]
        if v not in d: d[v] = len(d)
        return d[v]
    # rows: [name, number, rarity, version, price, type override]; sets as runs; type stored once per name
    name_type, flat, blocks = [], [], []
    for c in cards:
        ni = ix("names", c[0])
        if ni == len(name_type):
            name_type.append(ix("types", c[7]))
        ti = ix("types", c[7])
        no = int(c[2]) if c[2].isdigit() and str(int(c[2])) == c[2] else c[2]
        flat += [ni, no, ix("rars", c[3]), ix("vars", c[4]), c[6], 0 if ti == name_type[ni] else ti + 1]
        if blocks and blocks[-1][0] == c[1]:
            blocks[-1][1] += 1
        else:
            blocks.append([c[1], 1])
    alts = meta.pop("alts", None)
    tags, staples, tag_order = meta.pop("tags", None), meta.pop("staples", None), meta.pop("_tagOrder", None)
    out = os.path.join(OUT, key)
    if os.path.isdir(os.path.join(out, "hist")):  # the other files are rewritten; sets.json is build_setinfo.py's
        import shutil; shutil.rmtree(os.path.join(out, "hist"))
    doc = {"game": title, "built": built or TODAY, **meta, "sets": sets, **{t: list(d) for t, d in tabs.items()}, "nameType": name_type,
           "blocks": blocks, "stride": 6, "c": flat}
    for field, part in (("artAlt", "alternate"), ("artExt", "extended")):   # another artwork than usual: labelled on the site, the key stays
        other = set(art.get(part, []))
        if other:
            doc[field] = [i for i, k in enumerate(keys) if k in other]
    if report["names"]:   # former names of corrected cards, so searches and imports with the old name still find them
        doc["formerNames"] = report["names"]
    if alts:
        doc["alts"] = {n: len(v) for n, v in alts.items()}
    names = list(tabs["names"])
    if tags:  # decks: archetypes (Yu-Gi-Oh!) or types (One Piece), per card name
        tl = sorted({t for v in tags.values() for t in v}, key=lambda t: (t.lower(), t))
        if tag_order and set(tag_order) >= set(tl):   # tools/repair_catalogue.py: keep the published order
            tl = [t for t in tag_order if t in set(tl)]
        ti = {t: i for i, t in enumerate(tl)}
        doc["tags"] = tl
        doc["nameTags"] = [[ti[t] for t in tags.get(n, [])] for n in names]
    if staples:
        ni = tabs["names"]
        doc["staples"] = [ni[n] for n in staples if n in ni]  # in the order given: Magic by EDHREC rank, Yu-Gi-Oh! by name
    size = dump(os.path.join(out, "cat.json"), doc)
    dump(os.path.join(out, "img.json"), [c[5] for c in cards])
    si = default_set(key, sets)
    dump(os.path.join(out, "first.json"), {"built": built or TODAY, "set": si, "info": sets[si], "currency": meta.get("currency"),
                                           "rows": [[i, *c] for i, c in enumerate(cards) if c[1] == si]})
    print(f"  {title}: {len(sets)} sets, {len(cards)} printings, catalogue {size / 1e6:.1f} MB")
    return {"key": key, "game": title, "sets": len(sets), "cards": len(cards), "built": built or TODAY, "source": meta["source"], "currency": meta.get("currency")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.join(ROOT, ".cache"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("games", nargs="*", default=list(GAMES))
    a = ap.parse_args()
    idx_path = os.path.join(OUT, "index.json")
    index = {g["key"]: g for g in (json.load(open(idx_path)) if os.path.exists(idx_path) else [])}
    for key in a.games:
        title, fn = GAMES[key]
        print(title)
        index[key] = write(key, title, *fn(a.cache, a.offline))
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump([index[k] for k in GAMES if k in index], f, ensure_ascii=False, indent=1)
    catalogue_lib.refresh_manifest(ROOT)


if __name__ == "__main__":
    main()
