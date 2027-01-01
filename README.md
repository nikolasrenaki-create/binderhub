# Binderhub (prototype)

The owner's to-do list (settings only the owner can make, in Greek) is in [`OWNER_TODO.md`](OWNER_TODO.md).

A trading card seller hub with the full catalogues of Yu-Gi-Oh!, Pokémon, Magic, One Piece and Dragon Ball Super
(Fusion World and the older Masters game).

- `index.html`: the whole app (catalogue browser, stock, orders, CSV import, repricing, API keys, fee calculator).
- `data/<game>/first.json`: the newest set only, so the first screen shows in a fraction of a second.
- `data/<game>/cat.json`: the compact full catalogue (names, types, rarities and versions stored once; rows as indexes; sets as runs).
- `data/<game>/img.json`: image ids, loaded only where remote images can show.
- `data/<game>/hist/s<set>.json`: the price history of one set, loaded when one of its cards opens; `data/<game>/movers.json`: the week's biggest risers and fallers. Both are made by `tools/update_prices.py apply` (not in git; the publish workflow makes them).
- `data/<game>/sets.json`: set covers (product images, logos or symbols), plus release dates and announced products the card data lacks (`tools/build_setinfo.py`). Dragon Ball covers are a booster box (or the starter deck, or another sealed product) from the TCGplayer data the catalogue build saves, and its announced sets are TCGplayer sets dated after today with no cards yet. Covers of recent and upcoming sets are copied to `data/img/sets/`.
- `data/img/`: WebP sprite sheets of 60 cards for the newest sets (`tools/build_sprites.py`).
- `history/tcg/`: a year of reference prices per game, the TCGplayer product of every printing, and the euro rates (not served; kept on the `prices` branch). Daily for 35 days, then weekly (Mondays). The older `history/<game>/<date>.json.gz` snapshots (other price sources, December 2026) are no longer used.
- `tools/build_catalogue.py`: downloads the sources and rebuilds `data/`; run `tools/build_sprites.py` and `tools/build_setinfo.py` after it, to pick up new cards and sets.
- `tools/update_prices.py`: `fetch` brings the price history up to date (needs `pip install py7zr`), `apply` puts the latest prices into `data/` and writes the history slices and movers. `tools/price_match.py` says which TCGplayer product each printing is.

Prices update by themselves: the publish workflow runs every day at 05:17 UTC, records that day's prices, keeps the history on
the `prices` branch (one commit, replaced each day, so main does not grow) and publishes the site. Run it by hand from
Actions → Publish site → Run workflow. GitHub pauses scheduled workflows after 60 days without a commit to the repository:
if prices stop moving, re-enable it on the Actions tab.

New sets and cards come in by themselves too: the **Daily catalogue check** workflow (`.github/workflows/daily-catalogue.yml`)
runs every night at 03:41 UTC, before the publish run. It rebuilds each game's card list from its source and
`tools/catalogue_check.py` keeps only the games that really changed (new or renamed sets, release dates, cards added,
removed or corrected; prices and the build date alone do not count). It then updates set covers, release dates and
announced sets, rebuilds the picture sheets of changed games and, on Mondays, the card names in other languages. Changes
are committed to main with a list of what is new (also shown on the run's summary page) and published at 05:17.
A source that fails, or a rebuild with fewer than 98% of the cards or sets it had before, changes nothing and leaves a
warning on the run. Run it by hand from Actions → Daily catalogue check → Run workflow (it then publishes at once); the
games box picks which games to check. Because the bot commits to main, pull before pushing your own changes.

```
python3 tools/build_catalogue.py            # all games
python3 tools/build_catalogue.py magic      # one game
python3 tools/build_catalogue.py --offline  # rebuild from the .cache downloads
```

| Game | Card list from | Its own prices |
|---|---|---|
| Magic | Scryfall bulk data (Default Cards, paper only) | not used |
| Pokémon | github.com/PokemonTCG/pokemon-tcg-data | none in this source |
| Yu-Gi-Oh! | YGOPRODeck card database (TCG printings) | not used |
| One Piece | optcgapi.com (boosters and starter decks; promos not included) | not used |
| Dragon Ball Super Fusion World (`dbsfw`) | TCGCSV (tcgcsv.com, TCGplayer category 80); pictures from dbs-cardgame.com/fw | not used |
| Dragon Ball Super Masters (`dbsm`) | TCGCSV (TCGplayer category 27); pictures from dbs-cardgame.com | not used |

**Reference prices** are the same for all games: TCGplayer's market price (what the card really sold for) from TCGCSV's daily archive, in
euros at the European Central Bank's rate of the day. A product with no sales all year shows its lowest asking price, up to $1,000 (above that, none). The price is
for the ordinary copy: not the foil or reverse holo when there is a plain one, and Unlimited before 1st Edition. A printing that is not
clearly one product shows no price. Missing days are fetched again by the next run.

**When Binderhub has enough sellers** to show its own prices: set `REFERENCE_PRICES = False` in `tools/update_prices.py` and publish.
Trend, price charts, "Rising this week" and "Best deals" then disappear until they run on Binderhub's own prices (still to be built).
Those are already being recorded: every night at 23:47 UTC the database notes the cheapest and the middle offer of each card for sale
(`own_prices`, `record_own_prices()` in `schema.sql`, scheduled there with pg_cron), and `orders` keeps every sale. To see that it runs:
`select * from public.own_price_days order by day desc limit 7;` in the SQL Editor. To start afresh at launch, without test listings:
`truncate public.own_prices, public.own_price_days;`.

Dragon Ball: one row per TCGplayer product. A foil is a listing option, not a printing of its own; special versions
(“Alternate Art”, “Gold Stamped”) are the row's version. Pictures come from the official card lists; where none matches
for sure (some special versions), TCGplayer's picture is used. If the official site does not answer, cards keep the picture they have. The sources are not reachable from every network, so the
catalogue is built on GitHub: Actions → “Build catalogue” → Run workflow (games, e.g. `dbsfw dbsm`). It saves the result on
the `catalogue` branch; merge that into main to publish. Daily prices for both run with the others.

Card images are linked from each source's image host. Before launch, cache images on our own storage
(YGOPRODeck asks apps not to hotlink) and check each source's terms for commercial use.
Serve the folder over HTTP (`python3 -m http.server`) because the app fetches `data/` files.

## Catalogue checks

Every catalogue build runs `tools/catalogue_rules.py` before writing `data/` (QA audit BH-01 to BH-07):

- **Rarities** are mapped to one spelling (`CANON_YGO`: “PLatinum Secret Rare” → “Platinum Secret Rare”). Values that are
  not rarities (print status such as “New”, “Reprint”, “New artwork”, “European debut”; copy counts such as “2”;
  template words such as “force-SMW”) never reach the site: the row stays, with an empty rarity (“Rarity not confirmed
  yet” on the card), and is listed in `data/<game>/quarantine.json` with the rarities its siblings have, to be checked
  against the official database (https://www.db.yugioh-card.com/yugiohdb/). It is never merged into a sibling and no
  rarity is guessed. Only another spelling of a rarity the same printing already has (“Starfoil” next to “Starfoil
  Rare”) is a duplicate and is dropped.
- **Confirmed corrections** go in `tools/catalogue_overrides.json`, one row per printing, with the official source.
  If the source changes so that a correction no longer matches, the build stops. A corrected name keeps its old name
  searchable and importable (`formerNames` in `cat.json`).
- **Look-alike printings**: One Piece and Yu-Gi-Oh! rows the source lists twice (same set, number, name, rarity, version and
  picture) are published once, and the second key leads to the first. A second artwork the official list confirms has a
  `second_of` row in `tools/catalogue_overrides.json`: it gets its own version (“Extended art”) and picture, and old keys
  lead to the first, normal artwork, because the site could not show which one a listing meant. The build stops if two
  printings would still look the same. (27 December 2026: 41 pairs checked, 3 merged, 38 told apart.)
- **Misnumbered copies**: YGOPRODeck sometimes files a card a second time under another card's number (BLCR-EN012 and
  EN013 each list both Crystal Beasts). Konami gives each card of a set one number, so every build lists two cards under
  one number in `quarantine.json` (`review`) and drops nothing by itself. A copy confirmed on Konami's card page becomes a
  `copy_of` row: it is dropped and its key leads to the real printing. When the real card of that number takes the key
  over, `aliases.json` holds `{"name", "to"}`: only what was saved under the old card's name moves (browser stock on the
  site, listings, offers and wishlists through `card_key_name_moves`); what was saved under today's card stays.
  (1 January 2027: 8 copies removed; LDS3-EN063 and SBCB-ENS08 still listed for a check.)
- **Printings the source leaves out** stay in the catalogue with their last price, listed under `kept` in
  `data/<game>/quarantine.json` and as a warning on the nightly run, until the source has them again. One that never
  existed goes under `removed` in `tools/catalogue_overrides.json` (key, official source, why).
  `python3 tools/repair_catalogue.py yugioh --from <commit>` brings back printings an earlier commit had.
- **Artworks** (Yu-Gi-Oh!): YGOPRODeck does not say which printing has which artwork. `tools/build_ygo_art.py` compares
  TCGplayer's picture of each printing with the card's artworks and writes `tools/yugioh_art.json`, which every build
  applies: the picture, the “Alternate art” label (display only, not part of the key) and printings sold with two artworks.
  Run it by hand after new sets with alternate artworks, then `python3 tools/repair_catalogue.py yugioh`.
- **Artworks** (One Piece, Pokémon): `tools/build_card_art.py` does the same for One Piece special versions that optcgapi
  shows with the ordinary picture, and labels the Pokémon alternate full arts. Run it after new One Piece sets.
- **Dragon Ball names**: words in brackets that are part of Bandai's card name (“(Great Ape)”, “(Mini)”, `NAME_PARTS`)
  stay in the name; other brackets (“(Alternate Art)”) are the version. Card numbers are upper case.
- **Dragon Ball numbers**: a number is trusted for the official picture only if the number in the product name agrees and
  no other card in the set has the same number. The official picture is used for the
  ordinary card in its own set; reprints in other sets, promos and (Masters) special versions show their own product
  picture, because the drawing or stamp often differs. Leaders keep the official front. Doubtful numbers are listed in `quarantine.json` under `review`.
- **Keys**: when a correction changes a printing's key, `data/<game>/aliases.json` keeps old key → new key. The site
  reads old keys through it (browser stock, collections, wishlists, listings). `binderhub_setup.sql` moves active
  listings, their offers and wishlists to the new key. Orders keep the key they were sold under. Old keys that could be
  several printings are not moved: the owner sees them with `select * from card_key_review;` in the SQL Editor.
  Price history follows renamed keys. Every moved row is logged in `card_key_moves`; `supabase/rollback/2026-12-qa-audit.sql`
  puts them back and removes the new objects (run it only together with a code revert).
- **Keys the source retires**: the version and rarity are part of a key, and sources change them (Scryfall added
  "Borderless" to 19 Magic printings on 19 December). Every build compares itself with the published catalogue: a
  retired key whose card is still there under the same set, number and name (same version or rarity when several)
  gets an alias. A doubtful successor is only a candidate, and a card that left the source is listed under `review`.
  `tools/key_continuity.py` did the same once for the builds made before this check.
- **Picture sheets**: a correction that keeps the build date also fixes `data/img/<game>.json`. A tile whose printing
  now has another picture is marked missing, so the site shows the printing's own picture. A set whose rows moved
  loses its sheets until the next sheet build.
- **Optional files**: `data/index.json` lists, per game, which optional files exist (`assets`: `sets.json`, sprites).
  The site asks only for those. Every tool that writes `data/` refreshes the list.

```
python3 tools/repair_catalogue.py yugioh     # apply the rules to the published files (no download, prices untouched)
python3 tools/repair_catalogue.py --check    # are all games clean?
python3 tools/build_setup.py                 # regenerate binderhub_setup.sql (+ supabase/card_key_aliases.sql); the nightly check runs it too
python3 tools/key_continuity.py origin/main  # keys earlier builds retired without an alias (--write to record them)
```

Tests: `python3 -m unittest discover -s tests`, `node --test "tests/js/*.test.mjs"`, `tests/test_migration.sh` (a throwaway
local PostgreSQL), and `tests/e2e/*.e2e.mjs` (Playwright). `.github/workflows/tests.yml` runs them all on every push.

## Accounts: sign up, buy, sell, wishlist

- `js/backend.js`: one interface for accounts, listings, wishlist and orders, with two implementations.
  With `config.js` filled in it uses Supabase; with it empty it runs in **demo mode**, keeping everything in the visitor's browser.
- `config.js`: the Supabase project URL and anon public key. The anon key is meant to be public; row level security protects the data.
- `vendor/supabase.js`: supabase-js 2.120.0 (MIT), bundled so the site needs no CDN. It loads only when Supabase is configured.
- `supabase/schema.sql`: tables (`profiles`, `listings`, `wishlist`, `orders`), row level security, and the two functions
  that change orders: `buy_listing` (checks and takes stock in one locked step) and `set_order_status`
  (seller ships, buyer confirms receipt, either cancels before shipping, which returns the stock).

### Hosting

The site is published by GitHub Pages from the `main` branch (`.github/workflows/pages.yml`) at https://www.binderhub.eu (the bare https://binderhub.eu redirects there). The `CNAME` file holds the domain; with Actions publishing, the one that counts is Settings → Pages → Custom domain. DNS at the registrar: four `A` records for `@` (185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153) and a `CNAME` record for `www` pointing to `nikolasrenaki-create.github.io`.

### Connect Supabase

1. Create a free project at supabase.com.
2. SQL Editor → New query → paste `supabase/schema.sql` → Run.
3. Authentication → URL Configuration: set Site URL to the site's address (this site: `https://www.binderhub.eu`, and add both `https://www.binderhub.eu/**` and `https://binderhub.eu/**` to Redirect URLs)
   and add it under Redirect URLs, so confirmation and password reset emails link back to the site.
4. Project Settings → API: copy the Project URL and the anon public key into `config.js`.

### Database changes apply by themselves

`.github/workflows/database.yml` runs `binderhub_setup.sql` on Supabase whenever that file changes on main (or by hand:
Actions → Update database → Run workflow), in one transaction. It needs one repository secret, set once:

1. Supabase → your project → **Connect** (top bar) → **Session pooler** → copy the URI. Put your database password in place of `[YOUR-PASSWORD]`
   (forgot it? Project Settings → Database → Reset database password).
2. GitHub → the repository → Settings → Secrets and variables → Actions → **New repository secret**: name `SUPABASE_DB_URL`, value the URI.

Without the secret the workflow fails (red) and says the database was not updated; run `binderhub_setup.sql` in the SQL
Editor instead. (It used to pass with only a warning, which hid that the live database was several rounds behind the
site: QA audit BH-08/BH-09.) `binderhub_setup.sql` is generated: edit `supabase/schema.sql`, then run
`python3 tools/build_setup.py`, which also adds `supabase/card_key_aliases.sql` (see “Catalogue checks”).

To check the live database before an update: Actions → Update database → Run workflow with **Dry run** ticked (the
default for a manual run), or `tools/setup_dry_run.sh "<connection string>"`. It runs the update in a transaction, shows
how many listings, offers and wishlist rows would move, then rolls everything back.

When the database is behind the site, the site asks for each newer column or table once per tab, then uses the older
query or says the feature “starts with the next site update”. Only PostgREST's “not found” error codes count as
behind; permission errors and other failures are shown as they are.

### Emails from binderhub.eu

Supabase's built-in sender is for testing only: it sends from Supabase's address and only a few emails an hour. Connect your own SMTP service under Authentication → Emails → SMTP Settings (for example Resend: host `smtp.resend.com`, port 465, user `resend`, password = a Resend API key; sender `noreply@binderhub.eu`, name `Binderhub`), after verifying the domain with the DNS records the service gives you. Branded templates are in `supabase/email/`: paste each into Authentication → Emails → Templates (Confirm signup, Reset password, Change email address, Magic link).

### Google and Facebook sign-in

The buttons listed in `providers` in `config.js` show in the sign-in window. Each provider sends people back to
Supabase's callback address, `https://<your-project>.supabase.co/auth/v1/callback`, which Supabase shows on each
provider's settings page. Accounts made this way get a username from the person's name; they can change it in Settings.

**Google**
1. console.cloud.google.com → create a project → APIs & Services → OAuth consent screen: app name, support email,
   your domain, and links to your home page and privacy policy.
2. Credentials → Create credentials → OAuth client ID → Web application. Authorized JavaScript origins: your site's
   address. Authorized redirect URIs: the Supabase callback address above.
3. Supabase → Authentication → Sign In / Providers → Google: switch on, paste the client ID and client secret.

**Facebook**
1. developers.facebook.com → My Apps → Create app → use case "Authenticate and request data from users with Facebook Login".
2. Facebook Login → Settings → Valid OAuth Redirect URIs: the Supabase callback address above.
3. App settings → Basic: add a privacy policy address and data deletion instructions, then switch the app to Live
   (until then only people you add to the app can sign in).
4. Supabase → Authentication → Sign In / Providers → Facebook: switch on, paste the App ID and App secret.

Orders are placed without payment for now: the buyer and seller arrange it. Card payments (for example Stripe Connect)
are the next step before real trading.

## Seller API

Sellers make keys on the Seller API page (More → Seller API). A key is shown once; the database keeps only its SHA-256
fingerprint. Each key has scopes (`listings:read`, `listings:write`, `orders:read`, `orders:write`), a limit of 600
requests a minute, and can be revoked at any time. Third-party tools are allowed.

- `supabase/functions/api/`: the API, a Supabase Edge Function. `handler.ts` checks the key, its scope and the rate
  limit, then calls one `api_*` database function. Only the function's own database connection can run those.
- Base address: `https://<your-project>.supabase.co/functions/v1/api/v1` (set `apiUrl` in `config.js` if you put it
  behind your own domain, for example `https://api.binderhub.eu/v1`).

Deploy (needs the Supabase CLI and your project ref):

```
supabase login
supabase link --project-ref <your-project-ref>
supabase functions deploy api --no-verify-jwt
```

`--no-verify-jwt` is needed because callers send Binderhub API keys, not Supabase sign-in tokens.
The endpoint list and examples are on the Seller API page.

## Cart and “Buy a deck”

- **Cart** (header icon, or More → Cart): add listings from any card's “For sale” list, or a whole playset. The cart is
  kept in the browser and grouped by seller. Each time it opens, prices and stock are checked again; changes are shown
  and sold-out listings are marked. “Buy all” buys everything; with payments on it is one card payment.
- **Buy a deck** (More → Buy a deck): paste a decklist. Understood: `3 Name`, `3x Name`, `Name x3`, card numbers
  (`4x OP01-016`, `LOB-EN001`), Moxfield/Arena (`1 Sol Ring (CMM) 400`), Pokémon TCG Live (`4 Pikachu ex SVI 57`);
  headings and comments are skipped. Spelling slips get a “Did you mean …?”. `.ydk` files (card passwords) are not
  supported; export the deck as names.
  - It finds the cheapest copies of each card, in any printing, at or above the chosen condition, from all sellers
    (`offers_for_names`).
  - When it can, it also offers a **fewer sellers** plan: sellers who have several of the cards at no more than 25%
    above the lowest price get them as a group, which saves shipping.
  - Missing cards go to the wishlist with one click, so you are told when they go on sale.

## Shipping

Every seller has a country and shipping settings. Buyers see real postage for their own country on every offer, in the cart and in “Buy a deck”. Each seller sends one parcel per order basket, so postage is charged once per seller, on the first order of that seller's group. If that order is cancelled, the postage moves to the next order still open.

**How the price is chosen.** A parcel is estimated at about 2 g a card plus packaging (8 g up to 3 cards, 25 g up to 12, 40 g up to 40, 80 g up to 100, 150 g up to 300, 300 g up to 1000), with a thickness for each band. Every method the seller allows that reaches the buyer's country and fits the weight and thickness is priced, and the cheapest wins. If the cards are worth more than the seller's limit (default €25), only tracked methods count. Sellers can also set free postage over an amount, add a handling fee, switch preset methods off, and add up to 10 methods of their own, for example a courier, a flat rate, or rates for a country with no presets. All of this is under Account → Shipping, with a preview of what buyers pay.

**Official price lists** are in `data/shipping.json`. Each one was taken from the operator's own published tariff and checked on 2026-12-14:

| Country | Operator | Valid from | Source |
|---|---|---|---|
| Germany | Deutsche Post / DHL | 2026-01-01 (list dated 01.09.2026) | deutschepost.de “Leistungen und Preise” |
| Austria | Österreichische Post | 2026-01-01 | post.at “Brief und Päckchen” folder |
| Belgium | bpost | 2026-01-01 | bpost 2026 practical guide and pricing leaflet |
| Italy | Poste Italiane | 2026-05-01 | Poste listino, Ed. Maggio 2026 |
| Spain | Correos | 2026-01-01 | Tarifas 2026, Península y Baleares |
| Portugal | CTT | 2026-02-03 | Preços 2026 |
| Greece | ELTA | 2023-07-27 (still current, checked 2026-12-24) | elta.gr Τιμοκατάλογοι, letters and parcels |
| France | La Poste | 2027-01-01 (checked 2026-12-24) | laposte.fr 2027 tariffs and the press release of 27 July 2026 |
| Poland | Poczta Polska | 2025-03-01 (still current) | cennik.poczta-polska.pl |

Some things to know:

- International letters and registered letters are for documents only in Germany (Brief International), Belgium, Spain and Portugal. For cards going abroad from those countries, the presets use the operator's small-goods products (Päckchen, parcels, Paq Ligero, pacote).
- **Europe only.** Buyers and sellers must be in one of the 44 European countries listed under `eu` and `europe` in `data/shipping.json`. The database refuses any other country in a profile, and refuses postage and checkout (store pickup too) for an account that already has one. To add a country, add it to that list and its name, then run `tools/build_shipping.py` and `tools/build_setup.py`.
- **The Netherlands has no presets yet** (PostNL's pages did not answer). Sellers there add their own methods.
- **France uses the prices from 1 January 2027.** La Poste's pages refuse automated reading, so the figures came through web search of laposte.fr and were compared between its pages. Check them by eye when the prices change.
- Greek domestic parcels (only used over 2 kg) are priced for collection at an ELTA office.
- **BOX NOW (Greece).** Sellers in Greece get an “Add BOX NOW” button under Account → Shipping. It adds two of their own methods,
  “BOX NOW S” (€3, up to 300 cards) and “BOX NOW M” (€5, up to 1000), tracked and inside Greece only; they check and can change the
  prices. The site knows them by the name (`isBN`): the cart says the parcel goes to a locker, and the buyer's order has a “Send your
  locker” button that opens a message to the seller.
- **Poland's prices are in złoty.** They stay off until `fx.PLN` in `data/shipping.json` holds a euro rate (no exchange-rate source could be reached for this build).
- Deutsche Post's 2027 prices are not included yet.
- Buyers' street addresses are not collected yet. Only their country is, and the seller sees it on the order.

**Setup.** Run `supabase/shipping_data.sql` after `supabase/schema.sql`. When you change `data/shipping.json`, run `python3 tools/build_shipping.py`: it checks the data, rewrites the file and regenerates the SQL. The database computes postage itself (`_ship_quote`, `buy_cart`) with the same rules as `js/shipping.js`, so a buyer's browser cannot set the price. To check that the two agree, run `node tools/shipcheck.mjs "psql -X -q -t -A -d <db>" 2000`, which compares them on random baskets.

## Prices on card tiles

Every card shows two prices: on every tile (full card list and all browse tabs), on the card's page (and for each printing in its table). **Trend** is the reference price (TCGplayer's market price in euros, see above). It is updated daily. **From** is the cheapest Binderhub offer, with the number of offers. With no listings the tile says "No offers yet". The offers come from `offer_summary(game, keys)` in `schema.sql`: up to 300 printings per call, for the tiles on screen. They are kept for a minute and refreshed as soon as you list, edit, remove or buy.

## Browse categories

The Cards page has tabs (`#cards/popular`, `/rising`, `/new`, `/upcoming`, `/deals`, `/listed`, and last the full card list at `#cards`), per game:

- **Most popular**: printings ranked by distinct buyers (×3), people who wishlisted them (×2) and sellers listing them (×1) on Binderhub in the last 30 days (`popular_cards` in `schema.sql`: counts only, never names). While there is little activity it is topped up with Commander staples by EDHREC rank (Magic), tournament staples (Yu-Gi-Oh!), or the highest-priced / rarest cards of the newest set (Pokémon, One Piece). Each part has its own heading.
Four tabs: Popular, New, For sale and All cards. Popular ends with the first few of Rising this week; New starts with Upcoming; For sale
starts with Best deals, Lots and Boxes and packs, then Just listed. Each of these has “See all” to its own page (`CATS`, `fill` in `renderCat`). In the card list, everything but “For sale” opens with Filter.

- **Rising this week**: printings worth at least €1 whose reference price changed by 10% or more against the snapshot a week earlier; top 30 risers and fallers (`movers.json`).
- **New releases** and **Upcoming**: sets released in the last four months, and sets dated after today. Release dates come from the card data, for One Piece from the official product list, which also adds announced products not in the card data yet (they link to the official page). Pokémon's source lists sets only once released.
- Set tiles show the product: booster pack or box image (Yu-Gi-Oh! from YGOPRODeck, One Piece from the official site), the official set logo (Pokémon, whose source has no product images) or the set symbol (Magic, likewise). Without a cover (or when it cannot load), a grey tile shows the set name as a watermark.
- **Best deals**: of the 500 newest listings, those in Excellent condition or better at least 15% under the reference price of the same printing.
- **Just listed**: the 60 newest listings.

## Site background

Behind the top of the home page (every other page is plain) is a slow slideshow of the chosen game only: the top cards of its newest set, then the next set to come
(when at least 8 of its cards are known) and the three sets before it. It all comes from the catalogue files, so the
nightly check keeps it current. A veil of the page colour keeps text readable: further down 16% of the pictures shows
through, as much as grey text can bear on any picture. On computers (from 1000 px) the page has a soft outline (on the home page it fades in below the banner), and inside it the pictures are fainter still. It is thinner only at the top, where the set's name and a label from its release date show: “New this week”, “Out now” (up to 60 days), “Coming soon”, or
the month it came out. Tapping the set name opens the set. It does not turn by itself with Reduce motion or Data saver on.
It stands still while the page scrolls, as one layer of plain pictures: canvases, movement or extra see-through layers
made scrolling lag on slow devices. Code: `heroShow`, `heroSlide` and `#bgs` in `index.html`.

## Owner dashboard

**Account → Seller tools → Dashboard** shows how the marketplace is doing: sales and their value, new members, new listings and stock on sale, per day as bar charts (each has a "Show as table" view), with a table per game, the top sellers, the most sold cards and members by country. Pick 7 days, 30 days, 90 days or a year.

Only accounts in the `admins` table see it; the database refuses everyone else. To make your account the owner, open Supabase → SQL Editor → New query, run this once with your own sign-in email, then reload the site:

```sql
insert into public.admins (user_id) select id from auth.users where email = 'you@example.com' on conflict do nothing;
```

In demo mode every signed-in visitor sees the dashboard, with the numbers saved in their own browser.

Visitor numbers (page views, countries, where people come from) come from Cloudflare Web Analytics, which needs no cookies and no cookie banner. Put its token in `cfAnalyticsToken` in `config.js` to switch it on; the Privacy page then mentions it.

## Help, and when an order goes wrong

`#info/help` answers the usual questions; `#info/orders` shows the steps when something goes wrong with an order and says who
holds the money. Both have two versions of the payment texts (`data-pay="1"` and `"0"`): `payments` in `config.js` picks the
one that is true. The cart and the card page (when there are offers) link to the order page.

## About, Contact, Terms, Privacy and Imprint

The footer links to these pages (`#info/about` and so on). They are plain-language starting points, not legal advice: have them checked before taking real payments. The Contact and Imprint pages show what you put in `site` in `config.js` (operator name, address, email, VAT number); everything there is public.

## Languages

The site speaks English, German, French, Italian, Spanish and Greek. It picks the visitor's browser language the first time, and the language menu in the footer (on phones: under More) changes it; the choice is kept in the browser.

The page is written in English, and `js/i18n.js` swaps each English text for the visitor's language as it appears, using `i18n/<lang>.json`. Each file maps the English text to its translation. Numbers become `{0}`, `{1}`… (so `"{0} offers"` covers 3 offers and 12 offers), and `{A}`, `{B}`… stand for free text such as a card name (`"Listed {0}× {A} at {B}"`). Card names, set names, rarities and the German or Austrian postal product names stay as they are. Prices and dates use the language's own format.

To change a translation, edit the JSON file. To add a text, add its English key to every file. Bump `data-v` on the `js/i18n.js` script tag in `index.html` so browsers fetch the new files.

## Seller ratings and notifications

- **Ratings:** once an order is received, the buyer can rate the seller (1 to 5 stars and a comment) from Account →
  Purchases, and change it later. Offers show each seller's average and count, or “New seller”. Clicking a seller
  opens their page with completed sales and recent reviews. One rating per order, only by its buyer
  (`leave_review`); averages come from `seller_stats`.
- **Notifications** (the bell, checked every minute while the page is open):
  - a card on your wishlist goes on sale, gets cheaper, or comes back in stock at or under your max price (once a
    day per listing);
  - new order, shipped, delivered, cancelled (sent to the other side).
  They are made by database triggers, so listings made through the Seller API notify too.

Both need nothing extra: they come with `supabase/schema.sql`.

## Price alerts and emails

- **Price alert:** a wish with “Price up to (€)”. The heart in a card's window saves the card; tapped again it opens the wish's
  options: this or any printing, lowest condition, language, how many, price limit. The bell says when an offer fits them.
- **Emails:** the bell's news (price alerts, wishlist, orders) also goes out by email, at most one email per member
  every few minutes, in the language the member uses the site in. Each member chooses under Account → Settings →
  Emails. The database queues them (`notify_prefs`, `notifications.emailed_at`, `mail_claim`); the Edge Function
  in `supabase/functions/mail` sends them with [Resend](https://resend.com). A send that fails is tried again on the
  next run; news older than a day is never sent.

Set up (once; until then the bell works as before and no emails go out):

1. Run `binderhub_setup.sql` (or let the Update database workflow do it).
2. Resend: verify the domain (the same DNS records as for the sign-up emails) and make an API key with
   “Sending access”.
3. Supabase → Edge Functions → Secrets: add `RESEND_API_KEY` (that key), `SITE_URL` (`https://www.binderhub.eu/`) and
   `CRON_SECRET` (a long random text; the same one as the payments service if it is set up). Optional: `MAIL_FROM`
   (default `Binderhub <noreply@binderhub.eu>`) and `SITE_NAME`.
4. Deploy the function: `supabase functions deploy mail --no-verify-jwt`. Without the command line: Edge Functions →
   Deploy a new function → Via Editor, name it `mail`, paste `index.ts` and `handler.ts`, and turn off “Verify JWT”.
5. SQL editor, so it runs every 10 minutes:
   ```
   create extension if not exists pg_cron;  create extension if not exists pg_net;
   select cron.schedule('bh-mail', '*/10 * * * *', $$select net.http_post('https://<your-project>.supabase.co/functions/v1/mail/run', '{}'::jsonb, '{}'::jsonb, '{"x-cron-secret":"<the same CRON_SECRET>"}'::jsonb)$$);
   ```
6. `config.js`: `emails: true`, so members see the email settings.

## Listing photos

Sellers can add up to 4 photos to a listing: when listing from a card's window, or later under Account → Listings →
Photos. The browser makes each photo smaller before it uploads (at most 1600 pixels, WebP or JPEG, under 1 MB) and
also makes a small copy for the offer list. Buyers see a photo button in the offer list and open the photos full size.

The photos sit in the public storage bucket `listing-photos`, which `binderhub_setup.sql` creates: each seller can
only write and delete in a folder named after their account, and a listing can only name photos from its seller's
folder. Removing a listing deletes its photos. Nothing else to set up.

## Seller shops, recently viewed, big pictures

- **Shop page:** `#seller/<username>` lists everything a seller has for sale, across games, with a game filter, a name search, the postage to the buyer's country and a Share button. Open it from the seller window (“Open shop”) or, for your own shop, Account → Seller tools → Your shop. No database change: it reads public profiles and active listings.
- **Recently viewed:** the last 30 cards opened are kept in this browser only (`bh-recent` in localStorage); Most popular shows the newest 12 for the chosen game, with Clear.
- **Big picture:** tap the card art in a card's window for a full-screen picture (Scryfall `large`, Pokémon `_hires`, YGOPRODeck full size), falling back to the normal one. Tap the picture to zoom; move the pointer or finger to pan. Listing photos use the same viewer.
- **Printings strip:** above the printings table, up to 40 printings as small pictures with rarity, number and trend; the open one is outlined.

## Messages, price offers, Sell several

Needs the database update (`binderhub_setup.sql`): tables `messages` and `offers`, column `listings.accepts_offers`.

- **Messages:** buyer and seller can write to each other inside an order once it is paid (Message button on Account → Purchases and on the Orders board). Only the two people in the order can read it. Up to 1,000 characters a message, 60 an hour. The other person gets a notification (and an email, if order emails are on). A link `#msg/<order>` opens the thread.
- **Price offers:** on any listing that accepts offers, “Make offer” sends a price below the asking price for 1 or more cards. The seller answers in Account → Offers (Accept / Decline); offers expire after 3 days. An accepted offer must be bought within 48 hours: “Add to cart” puts it in the cart at the offer price, and checkout checks it on the server. Sellers turn offers off per listing (“Accept offers” when listing, or the Offers column in Account → Listings). The “Accepts offers” chip filters cards, the card window and shop pages to listings that take offers.
- **Sell several:** “Sell several” above the card grid lets a signed-in seller tick up to 500 cards, choose condition, language, quantity, foil and offers, and price them at the trend ± a percentage (with a lowest price) or at one fixed price. One confirm lists them all.

## Buy my wishlist, following shops, holiday mode, price chart periods

Following and holiday mode need the database update (`binderhub_setup.sql`): table `follows`, columns `profiles.away` and `profiles.away_until`.

- **Buy my wishlist:** Account → Wishlist → Find the cheapest sellers. It uses the “Buy a deck” planner with one line per wish, each with that wish's own options (`wishFits`). It picks sellers so cards plus postage cost the least, then “Add to cart”.
- **Following shops:** Follow on a seller's shop page. When the shop lists new cards, followers get one notification per shop (“ann listed 5 new cards”), kept up to date until it is read; by email too if price-alert emails are on. Who follows whom is private; the shop shows only how many. The list (with Unfollow) is at the bottom of Account → Wishlist.
- **Holiday mode:** Account → Seller tools → Holiday mode, with an optional return date. While away, the seller's listings are hidden everywhere and cannot be bought or receive offers; wishlist and follower alerts are not sent. Listings come back by themselves on the return date. Orders already placed are not affected.
- **Price chart:** the card window's chart gets 1 month / 3 months / 1 year / All buttons (only those shorter than the history so far) and the low and high of the period. Prices are recorded once a day, so the chart fills in over time.

## Contact support, sales stats, shared lists

- **Contact support:** a button on every order (Account → Purchases and the Orders board) and on the Contact page. The member picks a topic and writes what happened; it is saved in `support_requests` (needs the database update, `binderhub_setup.sql`). Owners (the `admins` table) get a notification, and an email if emails are set up. The owner dashboard lists the requests (Open / All) with the member's email, the order and the other party; “Reply by email” opens your mail app, and Close / Reopen keeps track. Members can send up to 10 requests a day.
- **Sales stats:** Account → Seller tools → Sales stats. From the seller's own orders of the last 12 months: sales value, cards sold, average card price, buyers (and how many came back), monthly charts, best sellers, buyers by country, and “Not selling”: listings older than 60 days whose card has not sold in 60 days. No database change.
- **Share a list:** “Share this list” under Buy a deck, and “Share” in Account → Wishlist. The list travels inside the link (`#list/<game>/<packed text>`, compressed), so nothing is stored. Opening the link fills in Buy a deck and finds the cheapest sellers. No database change.

## Tracking numbers and trusted seller badges

**Tracking.** “Mark shipped” on the Orders board opens a small window: pick the carrier (it defaults to the
national post of the seller's country, or the last one used) and, optionally, type the tracking number.
The whole parcel (every card bought together) is marked shipped at once. Spaces are removed and letters
upper-cased; a number has 4 to 40 letters, digits or hyphens. Shipped orders have “Add tracking / Edit tracking”.
The buyer sees “Track parcel ↗” in Account → Purchases, opening the carrier's own tracking page, and the
notification and email say the number. Carriers: DHL / Deutsche Post, La Poste, Poste Italiane, Correos,
PostNL, bpost, Österreichische Post, Poczta Polska, CTT, ΕΛΤΑ, DPD, GLS, UPS, or “Other carrier” (no link).
The links are in `CARRIERS` in `index.html`; if a carrier changes its tracking address, edit it there.
Database: `orders.tracking_carrier`, `orders.tracking_number`, `orders.shipped_at` and `set_tracking()`.

**Badges**, shown next to the seller's rating in offers, the cart, the shop page and the seller window:
- **✓ Trusted seller**: 20 or more completed sales, at least 5 ratings, average 4.8★ or higher.
- **⚡ Ships fast**: at least 5 parcels shipped in the last 180 days, median time from order to “shipped” 2 days or less.
The rules are `TRUSTED` and `FAST` in `index.html`; `seller_stats()` returns `shipped` and `ship_days` for them.
Orders shipped before this update have no `shipped_at`, so “Ships fast” counts only parcels shipped from now on.

## Addresses, labels, invoices, problems, special copies, weekly email

**Postal address.** A member adds it once, on the first purchase (a small window asks) or under Account → Settings.
Each order keeps a copy (`orders.ship_address`), so only the sellers the member buys from see it. The database
refuses a purchase without an address. Table `addresses` (one row per member, private to them).

**Labels and packing lists.** Orders board: “Print label” on a parcel, or “Print labels and packing lists” for every
parcel waiting to be sent. It opens a print view (A4) with a cut-out address label (the seller's own address as
sender, if saved) and a packing list for the box. “Print or save as PDF” uses the browser's print window.

**Invoices.** Settings → “Invoice details for your sales” (optional): business name, VAT number, how VAT is shown
(none, prices include VAT at a rate, or the margin scheme for second-hand goods) and a note. Once a parcel is sent,
both sides get an “Invoice” button. Sellers with details get an invoice, others a receipt. Numbers run per seller and
year (`2026-00001`). The first time one is opened it is saved in `invoices` and never changes. `issue_invoice()`.

**Problem with an order.** In Purchases, a sent parcel has “Report a problem” (up to 60 days after it was sent):
what went wrong, the refund asked (up to the parcel total with postage) and up to 4 photos. The seller has 3 days to
agree or say no (with a reason). The buyer can then ask Binderhub to decide; the owner decides on the dashboard
(“Problems with orders”), with any refund from €0 to the parcel total. Until it is settled the parcel is not
marked received by itself. With Stripe payments, a refund comes from the money held for the seller; anything already
paid out is marked to refund by hand in Stripe. Table `order_problems`; functions `report_problem`,
`answer_problem`, `escalate_problem`, `close_problem`, `admin_problems`, `admin_decide_problem`.

**1st Edition, Signed, Altered.** Tick boxes in the sell form (1st Edition for Yu-Gi-Oh! and Pokémon only), tags on
the offers and filter chips above them. CSV import: optional columns `first_edition`, `signed`, `altered`.
Seller API: `first_ed`, `signed`, `altered` (true or false) on new listings.

**Weekly email.** Once a week: wishlist cards on sale (with the lowest price), new cards from followed shops, and
for sellers their sales, parcels to send and offers waiting. Nothing to say means no email. Members turn it off
under Settings → Emails, where they can also preview it. It needs the mail function (see “Price alerts and emails”)
deployed again, and one more schedule in the SQL editor:

```
select cron.schedule('bh-digest', '23 * * * *', $$select net.http_post('https://<your-project>.supabase.co/functions/v1/mail/digest', '{}'::jsonb, '{}'::jsonb, '{"x-cron-secret":"<the same CRON_SECRET>"}'::jsonb)$$);
```

It runs every hour and sends to up to 200 members a run, each about once a week.

## Open parcels, tracked postage, buyer ratings, blocks, reports, saved searches, other languages, two-step sign-in

**One box per seller.** A buyer's new order joins their open parcel from the same seller when it is still waiting to
be sent (same address, under 14 days old, nothing in it sent yet). The cart says so, and the buyer pays only the
difference between the old and the new postage. All orders of the parcel then share one postage method.

**Tracked above €25.** A parcel worth more than €25 (or the seller's own lower limit) goes tracked. Below that, the
buyer may tick “Send tracked” for the difference. If the seller has no tracked postage to the buyer's country, the
buyer must tick “Send untracked at my own risk”, and the order shows that to the seller. `js/shipping.js` and the
database function `_ship_quote` give the same answer (`tools/shipcheck.mjs` compares them).

**Sellers rate buyers.** Once a parcel is sent, the orders board shows “Rate buyer” (one rating per parcel). Buyer
ratings appear in the member's profile window. Table `buyer_reviews`; functions `rate_buyer`, `buyer_stats`.

**Block a member.** From a shop or a profile window. A blocked member cannot buy from you, make offers or send
messages; their listings are hidden from you; pending offers between you are declined. Settings lists the members
you blocked. Table `blocks`.

**Report a listing.** “Report” on every offer row: fake, wrong card, photo, price, offensive or something else. The
owner sees them on the dashboard (“Reported listings”) and removes the listing (the seller is told why) or dismisses
the reports. Table `listing_reports`; functions `report_listing`, `admin_reports`, `admin_decide_report`.

**Saved searches.** “Save search” next to a search on the cards page, with optional top price, condition, language
and 1st Edition. New listings that match send a note (and an email with the price alerts setting), at most one per
search every 30 minutes. They are listed under Account → Wishlist. Table `saved_searches`.

**Search in other languages.** Typing a German, French, Italian or Spanish card name finds the English card
(Yu-Gi-Oh!: de, fr, it; Magic: de, fr, it, es). The names are in `data/<game>/names-<lang>.json`, loaded only when
needed. Refresh them after new sets with `python3 tools/build_names.py yugioh magic` (uses YGOPRODeck and Scryfall).

**Condition guide.** `#info/conditions`: what MT, NM, EX, GD, LP, PL and PO mean, with drawings. Linked from the sell
form, the offers and the footer.

**Two-step sign-in.** Settings → Two-step sign-in: scan a QR code with an authenticator app and type a code. After
that, signing in asks for a code. Supabase Auth has app codes (TOTP) switched on by default. Until the code is given,
the database hides orders, addresses and messages, and refuses changes to listings (`aal_ok()`).

## Store pickup and lots

**Store pickup (professional sellers).** A seller whose invoice details (Account → Settings) hold a business name and a
VAT number is a professional seller: a “Pro” tag shows next to their name. Under Account → Shipping they can switch on
“Buyers can pick up orders at my store” and write the store address and opening hours. Buyers then see “🏬 Pickup” on
the seller's offers, the store details in the shop and profile window, and in the cart a “Pick up at the seller's
store” box per seller: no postage, and the cards go in a separate pickup order (it never joins a parcel that is sent).
The seller presses “Ready for pickup” (no label, no tracking); the buyer gets a “Ready for pickup” note and presses
“I picked it up”. Pickup orders complete by themselves after 30 days instead of 14. The database works out `pro`
from the address (`profile_pro`, `address_pro`); removing the VAT number turns pickup off.

**Lots and bundles.** Sell → “Sell a lot”: many cards for one price, with a title, how many cards, condition, language,
price, a description, an optional list of the cards (one name per line) and at least one photo. Lots have their own
category on the cards page (“Lots”), their own window (`#lot/<id>`), show in shops and in Account → Listings, and a
card's window shows “Also in lots” when a lot lists that card. Buy, cart, offers and reports work as for single cards.
Postage counts every card of the lot. Lots are listings with `lot = true`, `lot_cards`, `lot_items`, `lot_note` and a
`card_key` that starts with `lot:`; they stay out of “Most popular” and price trends.

**Boxes and packs.** Sell → “Sell a box or pack”: factory-sealed products, under For sale → Boxes and packs. They are lots
with a `lot_kind` (pack, box, deck, tin, other); `lot_cards` is then only the postage weight (grams / 2) and is never shown.
The form warns when the seller's own postage cannot carry the weight.

**Sold here.** The card page shows the average price of real sales of that printing in the last 90 days (`sold_prices`) and the
last ten. The average needs three sales to three different buyers. Nothing shows while there are no sales.

## Stores and events, offers sorting, listing notes, buying preferences

**Stores and events** (`#stores`, linked from the footer and the More menu, not from the main pages). “Stores” lists
the shops that offer pickup, by country, with their address and opening hours. “Events” lists tournaments, release
events and trade nights at those shops, by day, with game, entry fee and seats. Professional sellers add and remove
their events under Account → Shipping (up to 30 upcoming, within the next year). A shop page shows its upcoming events
folded under one line. Table `shop_events` (public to read; only professional sellers write their own).

**Offers: lowest price with postage, ships from.** Above a card's offers: sort by price or by price plus postage to
your country, and show only sellers in one country.

**Listing notes.** Sellers add a short note (up to 200 characters) when they list a card, and edit it under Account →
Listings. Buyers see it under the condition in the offers. Column `listings.note`.

**Buying preferences.** Account → Settings → Buying preferences: lowest condition, card languages and seller
countries. The offers then show only what fits, with a “My preferences” switch and “N offers are hidden … Show all”.
Kept in this browser and, when signed in, in table `buy_prefs` (private to the member).

## Motion, touch and speed

Pages, tabs, categories, sets and games fade in. Filters, menus, folded sections and suggestions slide open, and
dialogs pop in. When the device asks for less motion (Reduce motion), all of this is switched off. On touch screens
the small text buttons (Change set, Filter, Back, the theme switch) have bigger tap areas. On phones the
filters sit in a neat grid, and chip rows that scroll fade at the edge. A dialog locks the page behind it and gives
focus back to the button that opened it. The search index for a game is built in small pieces while the page is idle,
so opening a big game such as Magic no longer freezes the page. The phone's Back button (and swipe-back, or Android's back key in the app) closes the open card or window,
one at a time, instead of leaving the page.

In the card window, selling has its own page: “Sell this card” (beside the From price) opens the sell form with the
card's picture, name and prices at the top. Signed, Altered, the note for buyers and photos sit under “More options”.
Back, Escape or “Back to card” return to the card, and after listing you land back on the card with your new listing
under For sale. The card view itself keeps only what buyers need: picture, prices, chart, offers and printings.

## Card scanner

The camera button in the search box, and “Scan a card” on the Sell page, open the scanner. Point the camera at a
card and it reads the name and the set code or number printed on it, on the phone itself (nothing is uploaded),
then opens that printing, or lists the likely printings when unsure. “Choose a photo” works without a camera.
- Code: `js/scan.js` (reading and matching), the scanner window in `index.html` (`openScan`).
- Text recognition: [Tesseract.js](https://github.com/naptha/tesseract.js) 7 (Apache-2.0) in `vendor/ocr/`, with the
  English model; about 6 MB, downloaded only the first time the scanner opens, then kept by the browser.
- It reads three strips of the card: the name at the top, the band under the artwork (Yu-Gi-Oh! set code) and the
  bottom edge (Pokémon `150/193` + set code, Magic `0107/281` + `DMU`, One Piece `OP10-038` and name). It then looks for
  catalogue names in that text (allowing misread letters) and checks each printing's code or number, allowing one wrong
  character. A clear name-and-number match opens the card; otherwise the best few are listed.
- Tested on catalogue images and blurred, tilted copies: Magic and Pokémon found exactly; One Piece exactly when sharp,
  otherwise the right card among a short list; Yu-Gi-Oh! found by name with its printings listed when the small set code
  can't be read. Real cards in good light read better than that.
- **Scan a stack** (Sell page): the camera stays on and each recognised card is added to a stack with a beep
  (the same card is not added again while it stays in view; “+1” adds another copy, “Undo” takes the last one off).
  The stack is kept on the device (`localStorage` `bh-stack`) until listed. “Review” shows one row per card with
  condition, quantity and a price filled in from the trend (“Trend ±%” sets them all), then lists them in one go.
  Cards the scanner is unsure about appear as a short list to tap. Phones should give the camera's 1080p picture or
  better; at 720p the small print on cards is too small to read.
- The phone apps ask for camera permission (`app/android/.../AndroidManifest.xml`, `app/ios/App/App/Info.plist`).

## Apps (Android and iPhone)

There are two ways to get Binderhub on a phone, both built from this same site, so every change to the
site reaches them without a new app release:

- **Install from the browser.** The site is an installable web app (`manifest.webmanifest`, `sw.js`, `icons/`).
  Android Chrome offers “Install the app” (also a button in the footer); on iPhone: Share → Add to Home Screen.
  It opens full screen and shows the pages it has seen when offline.
- **Store apps** in `app/`, made with [Capacitor](https://capacitorjs.com): native Android (`app/android`) and
  iOS (`app/ios`) projects that open www.binderhub.eu inside the app, with a “No connection” screen
  (`app/www/offline.html`). App id `eu.binderhub.app`. Links to other sites (carriers, payments) open in the browser.
  Every push that changes `app/` runs `.github/workflows/app.yml`, which builds an installable Android `.apk`
  and an iOS Simulator build, opens each once and saves a screenshot (run page → Artifacts).
  Icons: replace the pictures in `app/assets/` and run `npm run icons` in `app/` (Node 24).

Still to do before the stores: Google Play developer account ($25 once) and a signed release build;
Apple Developer account ($99/year) and signing; the final name (Cardstoa?) before the first release;
Google/Apple sign-in inside the app (email sign-in works) and returning from card payment to the app.

## Payments (Stripe Connect)

Buyers pay by card at checkout. Binderhub holds the money until the buyer presses “I received it” (or 14 days after
the order was marked shipped), then sends the seller's share to the seller's bank. Cancelling a paid order before it
ships refunds the buyer. A playset from several sellers is paid in one checkout.

How it works (Stripe's “separate charges and transfers”):

1. The page asks `pay/checkout`. The database reserves the cards (`pay_reserve`; they wait as “Awaiting payment”) and
   Stripe Checkout opens. An unpaid checkout expires after 30 minutes and the cards go back on sale.
2. Stripe tells `pay/webhook` the payment went through: the orders become real orders, the seller is notified.
3. “I received it” (or cancel) queues a transfer (or refund) in `payment_jobs`. `pay/jobs` sends them to Stripe, with
   retries; one that fails five times shows as “Payment problem” on the order, for you to sort out in Stripe.
4. Sellers connect a Stripe Express account under Account → Payouts. Their listings can't be paid for until Stripe has
   switched on their payouts.

Binderhub keeps `PLATFORM_FEE_PERCENT` of each sale (default 3). Stripe's own card fee is charged to Binderhub,
so set the fee above it.

Set up:

1. Stripe dashboard: switch on Connect (platform, Express accounts). Copy the secret key.
2. Deploy the function and give it its settings:
   ```
   supabase functions deploy pay --no-verify-jwt
   supabase secrets set STRIPE_SECRET_KEY=sk_live_... SITE_URL=https://your-domain/ CRON_SECRET=<a long random text> PLATFORM_FEE_PERCENT=3
   ```
3. Stripe → Developers → Webhooks: add `https://<your-project>.supabase.co/functions/v1/pay/webhook` with the events
   `checkout.session.completed`, `checkout.session.expired`, `checkout.session.async_payment_succeeded`,
   `checkout.session.async_payment_failed` and `account.updated` (tick “Connected accounts” for that one). Copy its
   signing secret: `supabase secrets set STRIPE_WEBHOOK_SECRET=whsec_...`
4. Supabase SQL editor, so that payouts and the 14-day rule also run when nobody is on the page:
   ```
   create extension if not exists pg_cron;  create extension if not exists pg_net;
   select cron.schedule('bh-auto-receive', '17 3 * * *', 'select public.auto_receive_orders()');
   select cron.schedule('bh-pay-jobs', '*/10 * * * *', $$select net.http_post('https://<your-project>.supabase.co/functions/v1/pay/jobs', '{}'::jsonb, '{}'::jsonb, '{"x-cron-secret":"<the same CRON_SECRET>"}'::jsonb)$$);
   update app_settings set payments_required = true;
   ```
5. `config.js`: `payments: true` and the same `feePercent`.

Test it first with Stripe's test keys (`sk_test_...`) and card 4242 4242 4242 4242. Before taking real payments, check
your terms and refund rules, and the marketplace rules for your country (in the EU, sellers who sell a lot must be
reported to the tax office under DAC7; Stripe Connect can help with that).

## Decks, engines and staples

`cat.json` can carry `tags` (deck families) with `nameTags` (tags per card name), and `staples` (name indexes):

| Game | Decks | Staples |
|---|---|---|
| Yu-Gi-Oh! | archetypes from YGOPRODeck (decks and engines) | YGOPRODeck's staple list (`cardinfo.php?staple=yes`) |
| One Piece | card types (Straw Hat Crew, Navy…) | none in the source |
| Magic | none in the source | Commander staples: top 300 by EDHREC rank, via Scryfall |
| Pokémon | none in the source | none in the source |
| Dragon Ball (both) | none yet | none yet |

Under the search box, Decks opens a searchable list and Staples toggles the staple filter; both show one printing per card.
Archetype and type names are also searchable text. In a card window, Buy a playset (3 for Yu-Gi-Oh!, 4 for the other
games) buys the cheapest copies across sellers, and List a playset lists that many.
