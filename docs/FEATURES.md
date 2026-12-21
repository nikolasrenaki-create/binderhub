# Features

Legend: **✅ Verified** (on `main`, commit given) · **🟡 Partial** (code is on `main`, but it is not active in production or only partly built) · **📝 Proposal** (not built, see `IDEAS.md`).

Most account features run against Supabase. Until the owner runs the latest `binderhub_setup.sql` in production, those parts of the live site show "starts with the next site update", or an error on older builds. The demo backend (`window.BH` in localStorage, when `config.js` has no Supabase URL) runs every feature in a single browser. **"Verified" means the code exists and passed local, demo-mode and local-Postgres tests. It does not mean real users have used it.**

`config.js` on `main` today: `payments: false`, `emails: false`, `apiUrl: ''`, `cfAnalyticsToken: ''`, empty `site` imprint details, `providers: ['google','facebook']`. The Google and Facebook buttons need the owner's provider setup in Supabase.

User-facing details of almost every feature are in `README.md`. This file is the index and the status of each one.

---

## 1. Catalogue and data

| Feature | Status | Evidence / notes |
|---|---|---|
| Full catalogues for Magic (Scryfall), Pokémon (pokemontcg.io), Yu-Gi-Oh! (YGOPRODeck), One Piece (official site) | ✅ | `a9593c9` |
| Dragon Ball Super Fusion World and Masters (TCGCSV / TCGplayer data, Bandai images) | ✅ | `99618e9`, `e27a4c5`, `1b3c07e` |
| Every printing per card, set picker, alt arts | ✅ | `a9593c9`, `aa2d8ad` |
| Card art sprite sheets for the newest sets (60 cards per sheet) | ✅ | `82469c2`, `93230b3`. DBS sheets: `74a351b` |
| Speed: instant first screen (`first.json`), compact catalogue, price history split into buckets | ✅ | `93230b3` |
| Set covers (box/pack image, set logo or symbol, grey tile with the set name as fallback) | ✅ | `fabaf0a`, `3cd4956`. DBS covers: `74a351b` |
| Announced and upcoming sets (One Piece official list, YGO/Magic dates, DBS from TCGCSV) | ✅ | `8f3b2a4`, `74a351b` |
| Daily prices at 05:17 UTC, kept on the `prices` branch | ✅ | `a1b4177`. Pokémon has **no** prices in its source |
| **Daily catalogue check** at 03:41 UTC: new sets, cards and corrections, refuses to save a shrunken rebuild, writes a run summary | ✅ | `9eaa940`, `30882ad`. Runs on 12-19, 12-20 and 12-21 succeeded |
| QA hardening: quarantined unconfirmed rarities, publisher names and numbers, key aliases (`data/<game>/aliases.json`), overrides | ✅ | `2c5c630`, `3ecaed9`, `25dd2d5`, `eedf513`; see `QA-REPORT-2026-12-19.md` |
| Steady dates for ongoing DBS promo sets | ✅ | `5f7c9a5` |
| Foreign-language card names in search (DE/FR/IT/ES for YGO except ES, and for Magic) | ✅ | `b646065`. Names refresh on Mondays only (rate limit) |
| Deck / engine / staple filters (YGO archetypes, OP types, YGOPRODeck and EDHREC staples) | ✅ | `222b85f`. Not for Pokémon (no source data) |

## 2. Browsing and search

| Feature | Status | Evidence |
|---|---|---|
| Minimal search-first grid, one-row header | ✅ | `aa2d8ad` |
| Browse tabs: Most popular (home), Rising this week, New releases, Upcoming, Best deals, Just listed, Full Cardlist (last) | ✅ | `8f3b2a4`, `a1b4177`, `3cd4956`, `651f664`. Most popular uses site activity only after the DB update |
| Trend price and cheapest offer on every card tile, card page, printings and wishlist | ✅ | `912ba5d`, `9ade858` |
| Rarity badge as a tab above each card | ✅ | `651f664`, `2d14d98` |
| Search suggestions with pictures; quick filter chips (For sale, Accepts offers, price bands, rarity) | ✅ | `516267a`, `e26c38f` |
| Theme switch (Auto / Light / Dark), calm loading placeholders | ✅ | `516267a` |
| Recently viewed, big card picture with zoom, printings strip | ✅ | `5605236` |
| Price chart periods | ✅ | `4d325a6` |
| Condition guide (our own text and drawings) | ✅ | `b646065` |
| Back button closes the open card or window | ✅ | `af63671`, fixed in `4a21fbf` |
| Search all games at once | 📝 | Skipped by the founder |
| "For sale only" and min/max price when browsing | 📝 | Proposal 2026-12-19. A partial version exists as the "For sale" chip and price-band chips |
| "Just added" tab and follow a game or set | 📝 | Proposal 2026-12-19 |

## 3. Buying

| Feature | Status | Evidence |
|---|---|---|
| Accounts: sign up, buy, sell, wishlist, orders | ✅ | `64efe80` |
| Google / Facebook sign-in | 🟡 | `c39fcd9`. Buttons on; provider setup is on the owner to-do |
| Buy / list a playset (3 for YGO, 4 for the rest) | ✅ | `222b85f` |
| Cart, grouped per seller, rechecked when opened | ✅ | `ba7a098` |
| Buy a deck: paste a decklist, cheapest mix, "fewer sellers" plan, missing cards go to the wishlist | ✅ | `ba7a098`. `.ydk` (ID-based) not supported |
| Buy my wishlist (cheapest cart), follow shops | ✅ / 🟡 | `4d325a6`. Following needs the DB update |
| Price alerts (bell); alert emails | ✅ / 🟡 | `9a0b750`. Emails need Resend and `emails: true` |
| Saved searches with alerts | 🟡 | `b646065`. Needs the DB update |
| Make an offer (sellers can opt out per listing; offers expire after 3 days, 48 h to buy) | 🟡 | `e26c38f`. Needs the DB update |
| Shared lists (`#list/...`, packed in the link) | ✅ | `6627eb6` |
| Buying preferences, sort offers by total including postage, "Ships from" | 🟡 | `50d4635`. Preferences need the DB update |
| One parcel per seller (add to an open parcel), tracked postage over €25 | 🟡 | `b646065`. Needs the DB update |
| Store pickup (pro sellers), store finder, shop events (kept off the main pages) | 🟡 | `e822df8`, `50d4635`. Needs the DB update |

## 4. Selling

| Feature | Status | Evidence |
|---|---|---|
| Sell page (step by step), Sell button, phone bottom bar | ✅ | `cd87b2f` |
| **Selling as its own page inside the card window** ("Sell this card", More options folded) | ✅ | `4a21fbf` |
| Listing photos (up to 4, resized in the browser) | 🟡 | `9a0b750`. Needs the storage bucket from the DB update |
| Sell several (up to 500 cards, trend ±%) | ✅ | `e26c38f` |
| CSV import, bulk repricing with undo, orders board with pick list | ✅ | early commits; README "Seller tools" |
| Seller tools inside Account | ✅ | `46c0dc1` |
| Card scanner (on the phone, OCR of set codes) | ✅ | `071f5f8`. YGO set-code reading not tested with real cards |
| Scan a stack to sell | ✅ | `73af136` |
| Seller shops (`#seller/name`), share button | ✅ | `5605236` |
| Holiday mode | 🟡 | `4d325a6`. Needs the DB update |
| Sales stats | ✅ | `6627eb6` |
| Lots and bundles | 🟡 | `e822df8`. Needs the DB update |
| Listing notes; special copies (1st edition, signed, altered) | 🟡 | `50d4635`, `b0f7030` |
| Shipping labels, packing lists, invoices (PDF for pro sellers), addresses | 🟡 | `b0f7030` |
| Shipping costs per seller from official postal tariffs (10+ EU countries, dated sources) | ✅ | `a1b16f2`. Tariffs change about once a year (see BACKLOG) |
| Tracking numbers (13 carriers) | 🟡 | `f92b29a`. Marking orders shipped works; saving tracking numbers needs the DB update |
| Seller API (own keys, scopes, rate limit, listings and orders endpoints) | 🟡 | `e452aa2`. `config.js` has `apiUrl: ''`, so the `api` function is not live |
| Quick repricing ("undercut by €X", floors) | 📝 | Saved for later |
| Price help on the sell page | 📝 | Proposal 2026-12-19 |

## 5. Trust and communication

| Feature | Status | Evidence |
|---|---|---|
| Seller ratings; sellers rate buyers | ✅ / 🟡 | `d88ab80`, `b646065` |
| Trusted seller and Ships fast badges | ✅ / 🟡 | `f92b29a`. Ships fast needs the DB update and counts only parcels shipped after it |
| Notifications (bell) | ✅ | `d88ab80` |
| Order messages between buyer and seller | 🟡 | `e26c38f` |
| Contact support (instead of "Report a problem"), owner inbox in Dashboard | 🟡 | `6627eb6` |
| Problems with an order (guided flow) | 🟡 | `b0f7030` |
| Report a listing, block a member | 🟡 | `b646065` |
| Two-step sign-in (TOTP) | ✅ | `b646065` |
| Weekly email digest | 🟡 | `b0f7030`. Needs the `mail` function and cron |

## 6. Payments

| Feature | Status | Evidence |
|---|---|---|
| Stripe Connect: one checkout, held until received or 14 days after shipping, 3% fee, refund when cancelled | 🟡 | `d88ab80`. Tested against a fake Stripe only. **On hold**, `payments: false` |

## 7. Platform, owner and apps

| Feature | Status | Evidence |
|---|---|---|
| GitHub Pages at www.binderhub.eu | ✅ | `879ccde`, `11bde80`, `d6b3856` |
| Supabase project connected (publishable key in `config.js`) | ✅ | `c0adf5a` |
| One-file DB setup `binderhub_setup.sql`; `database.yml` applies it automatically | 🟡 | `2627dcc`, `8c865b4`. Automatic apply fails without the `SUPABASE_DB_URL` secret (latest run 2026-12-20: failure) |
| DB dry run, rollback with move log, authorization tests | ✅ | `04b8f9d`, `3d941d8` |
| Owner dashboard (admins only) | 🟡 | `4a21edf`. Needs the DB update and the admin insert |
| About / Contact / Terms / Privacy / Imprint pages | 🟡 | `cd87b2f`. Imprint details are empty; legal texts are unreviewed drafts |
| Six languages (EN, DE, FR, IT, ES, EL) | ✅ | `140c158`, `f70d18b`. Machine-written; native review pending |
| Email templates and SMTP notes | 🟡 | `44c15ef`. Resend not set up |
| Cloudflare Web Analytics | 🟡 | Wired; token not provided |
| Installable web app (PWA) | ✅ | `d2e9689` |
| Android / iOS apps (Capacitor, builds published to the `app-latest` release) | 🟡 | `d2e9689`, `3c5c961`. Not published to stores |
| Tests workflow (Python, JS, e2e, SQL) | ✅ | `.github/workflows/tests.yml`, `tests/` |
| SEO pages and sitemap | 📝 | On hold |
| Cardstoa rename and domain | 📝 | Chosen as the working name, not registered |
