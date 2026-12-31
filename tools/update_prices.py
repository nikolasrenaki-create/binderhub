#!/usr/bin/env python3
"""Reference prices in euros, price charts and the week's biggest movers, for every game.

  fetch [game ...]   bring the price history up to date
  apply [game ...]   put the latest prices into the served catalogue and write, under data/<game>/:
                       hist/s<set>.json   price history of one set, loaded when a card of it opens
                       movers.json        biggest 7-day risers and fallers ("Rising this week")

The prices are TCGplayer's market prices (what cards really sold for), from the daily archive of TCGCSV. A product without any
in the last year shows its lowest asking price, but not above MAX_ASK: nobody paid it, and some sellers ask 200,000 for a common. Dollars become euros at the European Central Bank's rate of
the day. Missing days are filled in from the archive, so charts go back a year and a failed run repairs itself.

Kept in history/tcg/ (on the "prices" branch, so the daily data does not grow main):
  <game>.json.gz         {"dates": [...], "p": {product id: [price in dollar cents or null, per date]}}
                         below zero: an asking price, there was no market price
  <game>.match.json.gz   {"on": date, "cards": fingerprint, "ids": {printing key: product id}} (tools/price_match.py)
  rates.json             {date: euros for one dollar}
Kept daily for KEEP_DAILY days, then one a week (Mondays) for KEEP_WEEKLY days.

To take TCGplayer's prices off the site, set REFERENCE_PRICES to False: prices, charts and "Rising this week" then disappear.
Needs py7zr to read the archive. Usage: python3 tools/update_prices.py fetch|apply [game ...]
"""
import csv, datetime, glob, gzip, hashlib, io, json, os, sys, tempfile, threading, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_catalogue as bc, catalogue_lib, price_match  # noqa: E402

REFERENCE_PRICES = True
ROOT, DATA = bc.ROOT, os.path.join(bc.ROOT, "data")
HISTORY = os.path.join(ROOT, "history", "tcg")
CACHE = os.path.join(ROOT, ".cache", "tcgcsv")
PRICED = ["magic", "pokemon", "yugioh", "onepiece", "dbsfw", "dbsm"]
NOTE = "TCGplayer market price, converted to euros"
KEEP_DAILY, KEEP_WEEKLY = 35, 370
MAX_ASK = 100_000                                  # dollar cents
MATCH_DAYS = 7                                     # look the products up again after this long, or when the card list changed
WEEK, WEEK_MAX = 7, 10                            # compare with the prices 7 days back (or up to 10, if a day is missing)
MIN_NEW, MIN_OLD, MIN_CHANGE, TOP = 1.0, 0.5, 0.10, 60
# the ordinary copy of a card first; a reverse holo only when nothing else has a price
FINISH = ["Normal", "Unlimited", "Unlimited Holofoil", "Holofoil", "1st Edition", "Limited", "1st Edition Holofoil", "Foil", "Reverse Holofoil"]
UA = {"User-Agent": "BinderhubCatalogue/0.1", "Accept": "*/*"}      # Scryfall insists on an Accept header
_lock, _last = threading.Lock(), [0.0]


def day(s):
    return datetime.date.fromisoformat(s)


def get(url):
    """The bytes at url, at most ten requests a second. None when it does not exist."""
    for a in range(4):
        with _lock:
            wait = _last[0] + 0.1 - time.time()
            _last[0] = max(time.time(), _last[0] + 0.1)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
        except Exception:
            pass
        time.sleep(1 + 2 * a)
    raise RuntimeError(f"no answer from {url}")


def load(name, default=None):
    p = os.path.join(HISTORY, name)
    if not os.path.exists(p):
        return default
    with (gzip.open if name.endswith(".gz") else open)(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def save(name, data):
    os.makedirs(HISTORY, exist_ok=True)
    b, p = json.dumps(data, separators=(",", ":")).encode(), os.path.join(HISTORY, name)
    with open(p + ".new", "wb") as f:              # mtime 0: the same prices give the same bytes
        f.write(gzip.compress(b, 9, mtime=0) if name.endswith(".gz") else b)
    os.replace(p + ".new", p)


# ---------- euros ----------
def update_rates():
    z = zipfile.ZipFile(io.BytesIO(get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip") or b""))
    first = (datetime.date.today() - datetime.timedelta(KEEP_WEEKLY + 15)).isoformat()
    got = {r["Date"]: round(1 / float(r["USD"]), 5) for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8")) if r["Date"] >= first}
    if not got:
        raise RuntimeError("the European Central Bank's list has no rates")
    save("rates.json", dict(sorted(got.items())))


def rate(rates, date):
    """Euros for one dollar on that day; weekends and holidays have the rate of the working day before."""
    before = [d for d in rates if d <= date]
    return rates[max(before) if before else min(rates)]


# ---------- which product is which printing ----------
def products(game):
    cat = price_match.CATEGORY[game]
    if game == "magic":
        info = json.loads(get("https://api.scryfall.com/bulk-data"))
        raw = get(next(b for b in info["data"] if b["type"] == "default_cards")["jsonl_download_uri"])
        cards = (json.loads(ln) for ln in gzip.GzipFile(fileobj=io.BytesIO(raw)) if ln.strip())
        return [[c["set"], c["collector_number"], c.get("tcgplayer_id"), c.get("tcgplayer_etched_id"), c.get("finishes") or []] for c in cards if not c.get("digital")]
    groups = json.loads(get(f"https://tcgcsv.com/tcgplayer/{cat}/groups"))["results"]
    with ThreadPoolExecutor(4) as ex:
        pages = list(ex.map(lambda g: get(f"https://tcgcsv.com/tcgplayer/{cat}/{g['groupId']}/products"), groups))
    out = []
    for g, page in zip(groups, pages):
        for p in json.loads(page)["results"] if page else []:
            e = {x["name"]: x["value"] for x in p.get("extendedData") or []}
            if e.get("Number"):
                out.append([p["productId"], p["name"], e["Number"], e.get("Rarity"), g["abbreviation"], g["name"], g["groupId"]])
    return out


def update_match(game):
    rows = catalogue_lib.read(game)[1]
    cards = hashlib.sha256("\n".join(f"{r['key']}~{r['name']}" for r in rows).encode()).hexdigest()[:16]
    old, today = load(f"{game}.match.json.gz"), datetime.date.today()
    if old and old["cards"] == cards and (today - day(old["on"])).days < MATCH_DAYS:
        return
    ids = price_match.match(game, rows, products(game))
    if old and len(ids) < .9 * len(old["ids"]):
        raise RuntimeError(f"only {len(ids)} printings found at TCGplayer, {len(old['ids'])} before: the old list is kept")
    save(f"{game}.match.json.gz", {"on": today.isoformat(), "cards": cards, "ids": ids})
    print(f"  {game}: {len(ids)} of {len(rows)} printings found at TCGplayer")


# ---------- the archive ----------
def price(finishes):
    """The price in cents of a product, from {finish: archive row}; below zero when it is only an asking price."""
    order = sorted(finishes, key=lambda f: FINISH.index(f) if f in FINISH else len(FINISH))
    main = [f for f in order if f != "Reverse Holofoil"] or order
    for field in ("marketPrice", "lowPrice", "midPrice"):
        for f in main:
            if finishes[f].get(field):
                return round(finishes[f][field] * 100) * (1 if field == "marketPrice" else -1)
    return None


def wanted(last):
    """The dates to keep, oldest first, when `last` is the newest."""
    days = [last - datetime.timedelta(n) for n in range(KEEP_WEEKLY + 1)]
    return [d.isoformat() for d in reversed(days) if (last - d).days <= KEEP_DAILY or d.weekday() == 0]


def archive(date):
    """Path of one day's archive, downloaded if needed; None when there is none for that day."""
    path = os.path.join(CACHE, date + ".7z")
    if not os.path.exists(path):
        b = get(f"https://tcgcsv.com/archive/tcgplayer/prices-{date}.ppmd.7z")
        if not b or b[:2] != b"7z":
            return None
        os.makedirs(CACHE, exist_ok=True)
        with open(path + ".new", "wb") as f:
            f.write(b)
        os.replace(path + ".new", path)
    return path


def read_archive(path, games, foils=frozenset()):
    """{game: {product id: cents}} of one day. foils: products also wanted as "<id>f", the foil's price."""
    import py7zr
    cats = {str(price_match.CATEGORY[g]): g for g in games}
    out = {g: {} for g in games}
    with tempfile.TemporaryDirectory() as tmp:
        with py7zr.SevenZipFile(path) as z:        # <date>/<category>/<set>/prices
            names = [n for n in z.getnames() if len(q := n.split("/")) == 4 and ".." not in q and q[1] in cats and q[3] == "prices"]
            z.extract(tmp, targets=names)
        for n in names:
            found = {}
            with open(os.path.join(tmp, n), encoding="utf-8") as f:
                for p in json.load(f).get("results") or []:
                    found.setdefault(str(p["productId"]), {})[p["subTypeName"]] = p
            out[cats[n.split("/")[1]]].update({i: c for i, fs in found.items() if (c := price(fs)) is not None})
            out[cats[n.split("/")[1]]].update({i + "f": c for i, fs in found.items() if i in foils and "Normal" in fs and "Foil" in fs
                                               and (c := price({"Foil": fs["Foil"]})) is not None})
    return out


def fetch(games):
    update_rates()
    failed = []
    for g in games:
        try:
            update_match(g)
        except Exception as e:
            failed.append(g); print(f"::warning::{g}: {e}")
    today = datetime.date.today()
    last = next((d for n in range(4) if archive((d := today - datetime.timedelta(n)).isoformat())), None)
    if not last:
        sys.exit("the price archive has no recent day")
    want = wanted(last)
    old = {g: load(f"{g}.json.gz", {"dates": [], "p": {}}) for g in games}
    missing = [d for d in want if any(d not in old[g]["dates"] for g in games)]
    with ThreadPoolExecutor(4) as ex:
        paths = [(d, p) for d, p in zip(missing, ex.map(archive, missing)) if p]
    foils = frozenset(i[:-1] for g in games for i in (load(f"{g}.match.json.gz") or {"ids": {}})["ids"].values() if str(i).endswith("f"))
    new = {}
    if paths:
        with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
            new = dict(zip([d for d, _ in paths], ex.map(read_archive, [p for _, p in paths], [games] * len(paths), [foils] * len(paths))))
    for g in games:
        have = {d: i for i, d in enumerate(old[g]["dates"])}
        # a day on which a game has far fewer prices than usual is a broken archive, not a real change
        usual = max([len(new[d][g]) for d in new] + [sum(v[-1] is not None for v in old[g]["p"].values())], default=0)
        dates = [d for d in want if d in have or d in new and len(new[d][g]) > .4 * usual]
        ids = set(old[g]["p"]).union(*(new[d][g] for d in new))
        hist = {}
        for i in sorted(ids, key=lambda i: (int(i.rstrip("f")), i)):
            o = old[g]["p"].get(i)
            row = [(o[have[d]] if o else None) if d in have else new[d][g].get(i) for d in dates]
            if any(v is not None for v in row):
                hist[i] = row
        save(f"{g}.json.gz", {"dates": dates, "p": hist})
        print(f"  {g}: {len(new)} days added, {len(dates)} kept, {dates[0]} to {dates[-1]}, {len(hist)} products")
    if failed:
        sys.exit("could not look up the products of " + ", ".join(failed))


# ---------- the served files ----------
def euros(line, fx):
    """(euros per date, real sales?) of one product. Asking prices only count when there was no market price all year."""
    sold = any(c is not None and c > 0 for c in line)
    line = [c if c is not None and c > 0 else None for c in line] if sold else [-c if c is not None and -c <= MAX_ASK else None for c in line]
    return [None if c is None else max(round(c * r / 100, 2), 0.01) for c, r in zip(line, fx)], sold


def apply(game):
    out = os.path.join(DATA, game)
    cp, fp = os.path.join(out, "cat.json"), os.path.join(out, "first.json")
    cat = json.load(open(cp, encoding="utf-8"))
    rows = catalogue_lib.read(game)[1]
    hist, found, rates = load(f"{game}.json.gz"), load(f"{game}.match.json.gz"), load("rates.json")
    on = bool(REFERENCE_PRICES and hist and hist["dates"] and found and rates)
    dates = hist["dates"] if on else []
    fx = [rate(rates, d) for d in dates]
    prices, sold = [], []                          # per row: euros per date, and whether they are real sales
    for r in rows:
        i = str(found["ids"].get(r["key"])) if on else ""
        line = hist["p"].get(i) or hist["p"].get(i.rstrip("f")) if on else None
        p, s = euros(line, fx) if line else ([], False)
        prices.append(p); sold.append(s)
    now = [next((v for v in reversed(p) if v is not None), None) for p in prices]     # the last known price
    # the prices the card sources carry are never shown, so no game mixes two sources
    k = cat["stride"]
    for i, v in enumerate(now):
        cat["c"][i * k + 4] = v
    first = json.load(open(fp, encoding="utf-8"))
    for row in first["rows"]:
        row[7] = now[row[0]]
    for f in (cat, first):
        if f is cat or "currency" in f:
            f.update({"currency": "EUR" if on else None, "priceNote": NOTE if on else "No reference prices"})
    bc.dump(cp, cat); bc.dump(fp, first)
    # history per set: {"dates": [...], "p": {key: [price or null per date]}}
    for p in glob.glob(os.path.join(out, "hist", "*.json")):
        os.remove(p)
    per = [{} for _ in cat["sets"]]
    si = (s for s, n in cat["blocks"] for _ in range(n))
    for s, r, p in zip(si, rows, prices):
        while p and p[-1] is None:
            p.pop()
        if p:
            per[s][r["key"]] = p
    for s, p in enumerate(per):                    # every set, so a card of a set without prices finds an empty history
        bc.dump(os.path.join(out, "hist", f"s{s}.json"), {"dates": dates, "p": p})
    # movers: the latest price against the one about a week earlier
    base = next((b for b in reversed(range(len(dates))) if WEEK <= (day(dates[-1]) - day(dates[b])).days <= WEEK_MAX), None)
    mv = {"ready": base is not None, "since": dates[0] if on else None, "to": dates[-1] if on else None, "currency": cat["currency"]}
    if base is not None:
        ch = []
        for i, p in enumerate(prices):
            a, b = (p[base], p[len(dates) - 1]) if sold[i] and len(p) == len(dates) else (None, None)
            if a and b and a >= MIN_OLD and max(a, b) >= MIN_NEW and abs(b / a - 1) >= MIN_CHANGE:
                ch.append((b / a - 1, i, a, b))
        ch.sort(key=lambda x: (-x[0], -x[3], x[1]))
        mv.update({"from": dates[base], "up": [[i, a, b] for c, i, a, b in ch if c > 0][:TOP],
                   "down": [[i, a, b] for c, i, a, b in reversed(ch) if c < 0][:TOP]})
    bc.dump(os.path.join(out, "movers.json"), mv)
    print(f"  {game}: {sum(v is not None for v in now)} of {len(rows)} printings with a price, {len(dates)} days" if on else f"::warning::{game}: shown without reference prices")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("fetch", "apply"):
        sys.exit(__doc__)
    games = sys.argv[2:] or PRICED
    for g in games:
        if g not in PRICED:
            sys.exit(f"unknown game {g}")
    if sys.argv[1] == "fetch":
        fetch(games)
    else:
        for g in games:
            apply(g)


if __name__ == "__main__":
    main()
