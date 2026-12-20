#!/usr/bin/env python3
"""Backfill data/<game>/aliases.json with the keys the source retired in earlier catalogue builds.

tools/build_catalogue.py now maps keys the source retires (a new version or rarity) on every build
(catalogue_rules.continuity). Builds made before that change retired keys without a mapping: this walks the
history of data/<game>/cat.json on a branch, oldest first, and records each build's retired keys the same way,
so listings, wishlists and price history saved under any earlier key find today's printing.

    python3 tools/key_continuity.py origin/main magic dbsfw      # print what it would add
    python3 tools/key_continuity.py origin/main magic --write    # merge into data/<game>/aliases.json

Read-only on git; writes only aliases.json with --write. Old keys that are a live key today are never mapped."""
import json, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalogue_rules
from catalogue_lib import GAMES, ROOT, read


def rows_at(ref, game):
    """[(key, set code, number, name)] of the catalogue as committed at ref (None if absent)."""
    def show(p):
        r = subprocess.run(["git", "-C", ROOT, "show", f"{ref}:{p}"], capture_output=True)
        return json.loads(r.stdout) if r.returncode == 0 else None
    d = show(f"data/{game}/cat.json")
    if d is None:
        return None
    out, seen, r = [], {}, 0
    st, c = d["stride"], d["c"]
    for si, n in d["blocks"]:
        code = d["sets"][si][0]
        for _ in range(n):
            ni, no, ri, vi = c[r * st:r * st + 4]
            js = lambda x: "null" if x is None else x      # the site builds keys in JavaScript: null, not None
            base = f"{code}|{js(no)}|{js(d['rars'][ri])}|{js(d['vars'][vi])}"
            k = seen.get(base, 0); seen[base] = k + 1
            out.append((f"{base}|{k}", code, str(no), d["names"][ni])); r += 1
    return out


def history(ref, game):
    log = subprocess.run(["git", "-C", ROOT, "log", "--first-parent", "--format=%H", "--reverse", ref, "--", f"data/{game}/cat.json"],
                         capture_output=True, text=True, check=True).stdout.split()
    return log


def backfill(ref, game):
    found, gone, prev = {}, set(), None
    for h in history(ref, game):
        now = rows_at(h, game)
        if now is None:
            continue
        if prev is not None:
            moved, g = catalogue_rules.continuity(prev, now)
            for k, v in moved.items():
                found.setdefault(k, v)        # the first build that retired a key decides; chains are followed on merge
            gone |= set(g)
        prev = now
    _, today = read(game)
    live = {r["key"] for r in today}
    return {k: v for k, v in found.items() if k not in live}, sorted(gone - live)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    ref, games = args[0], args[1:] or GAMES
    for g in games:
        add, gone = backfill(ref, g)
        path = os.path.join(ROOT, "data", g, "aliases.json")
        have = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        new = {k: v for k, v in add.items() if k not in have}
        print(f"{g}: {len(new)} retired keys to map ({sum(isinstance(v, str) for v in new.values())} exact, "
              f"{sum(isinstance(v, list) for v in new.values())} with candidates), {len(gone)} printings left the source")
        for k, v in sorted(new.items()):
            print(f"  {k} -> {v}")
        if "--write" in sys.argv and new:
            merged = catalogue_rules.merge_aliases(path, new)
            live = {r["key"] for r in read(g)[1]}
            # a chain must end on a live key: drop targets that no longer exist rather than point at nothing
            merged = {k: v for k, v in merged.items() if k not in live}
            with open(path, "w", encoding="utf-8") as f:
                json.dump(merged, f, ensure_ascii=False, indent=0, sort_keys=True)


if __name__ == "__main__":
    main()
