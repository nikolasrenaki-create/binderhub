# Changelog

Completed work on `main`, newest first, grouped by day. Each entry gives the commit that holds it, so everything here is **verified in git**. Nightly "Catalogue update" and price commits are left out, except the first one. Details for users are in `README.md`.

## 2026-12-21
- **docs/** knowledge base: this changelog, plus the vision, features, ideas, backlog and agent guide files.
- Nightly catalogue update `1a53852` (Magic additions, key aliases, DBS sprite refresh).

## 2026-12-20
- `eedf513` The QA audit branch `qa/audit-2026-12-19` merged into `main`. Keys the source retires are mapped through `data/<game>/aliases.json`. (See ⚠️ C1 in `IDEAS.md`: the report still says "not merged".)

## 2026-12-19
- `5f7c9a5` Dragon Ball: steady dates for ongoing promo sets (JPR and TPR are empty; existing promo dates are kept); covers credited once.
- `74a351b` Dragon Ball: set covers (43 Fusion World, 90 Masters), announced sets (SB02, FS13, FS14) and card picture sheets.
- `30882ad` Daily catalogue check: leaves the tracked price snapshots alone before saving; card names refresh on Mondays only (HTTP 429).
- `04b8f9d` Database dry run before the live update; report of the resolved blockers.
- `f70d18b` QA fix texts translated into DE, FR, IT, ES and EL.
- `25dd2d5` Fusion World pictures confirmed per variant on Bandai's pages (BH-03, BH-04).
- `3ecaed9` Yu-Gi-Oh!: 218 quarantined rarities confirmed against Konami's database (BH-01).
- `9eaa940` **Daily catalogue check** every night at 03:41 UTC (`daily-catalogue.yml`, `tools/catalogue_check.py`).
- `6939201` QA report per audit ID; the README catalogue checks follow the quarantine policy.
- `3d941d8` Database rollback with a move log; authorization checks; filter, paging and locale tests.
- `5ee9372` Asset manifest, full version filter, unsaved-stock notice, translation loading states.
- `2c5c630` Catalogue: keep unconfirmed rarities, publisher names and numbers (BH-01, BH-04 to BH-07).
- `60818d5` QA fixes: database compatibility, offer filter, catalogue accuracy.
- `4a21fbf` **Selling gets its own page in the card window.** Fixed Back closing windows when the page changes.
- First nightly "Catalogue update" commit.

## 2026-12-18
- `af63671` Back button closes the open card or window.
- `1b3c07e`, `e27a4c5`, `99618e9` Two more games: Dragon Ball Super Fusion World and Masters.
- `9a5dd9a` Round 12: smoother, faster, easier to tap (usability pass).
- `50d4635` Stores and events, offers sorting by total, listing notes, buying preferences.
- `e822df8` Store pickup for professional sellers, lots and bundles.

## 2026-12-17
- `b646065` Round 9: open parcels, tracked postage, buyer ratings, blocks, reports, saved searches, other-language names, condition guide, two-step sign-in.
- `b0f7030` Round 8: labels, problems with orders, special copies, weekly email, invoices, addresses.
- `02074c1` Owner notes: revenue model (seller commission, like Cardmarket).
- `73af136` Scan a stack of cards to sell.
- `071f5f8` Card scanner.
- `8b58068`, `ce866d3`, `3c5c961`, `d2e9689` Installable web app and Android/iOS apps; builds published as the `app-latest` release.
- `f92b29a` Parcel tracking and trusted seller badges.
- `6627eb6` Contact support, seller sales stats, shareable lists.

## 2026-12-16
- `4d325a6` Buy my wishlist, follow shops, holiday mode, price chart periods.
- `e26c38f` Order messages, price offers with per-listing opt-out, Sell several.
- `5605236` Seller shops, recently viewed, big card pictures, printings strip.
- `516267a` Search suggestions, quick filters, theme switch, calmer placeholders.
- `34d72ea` Publish waits a moment before deploying (Pages artifact race).
- `66dd0d3` Cleaner cards and card window.
- `47e1f87` `OWNER_TODO.md`.
- `9a0b750` Price alerts and listing photos.
- `46c0dc1` Seller tools moved inside Account.
- `6a36f9d` Fewer words.
- `2d14d98`, `651f664` Opens on Most popular; rarity badges.
- `f431e3f`, `140c158` German, French, Italian, Spanish and Greek.
- `50abd58` Phone layout fixes (overlapping text).
- `fdea38e` Removed the data source line under the card list.
- `cd87b2f` Welcome banner, Sell page and button, phone bottom bar, footer with legal pages.

## 2026-12-15
- `4a21edf` Owner dashboard (admins only).

## 2026-12-14
- `d6b3856` The main address becomes www.binderhub.eu.
- `8c865b4` Workflow that applies `binderhub_setup.sql` to Supabase.
- `9ade858`, `912ba5d` Trend price and cheapest offer on every card.
- `3cd4956` Grey name tiles for sets without a cover; Full Cardlist moved last.
- `a1b4177` Daily prices and "Rising this week".
- `fabaf0a` Set tiles show the product box instead of a card.
- `8f3b2a4` Browse categories.
- `9784503` Renamed Binderhouse to Binderhub.
- `e91752d`, `eb2b759`, `11543e0`, `e70445f` Pages fixes and republishing (repository made private, then public again).
- `44c15ef` Email templates and SMTP notes.
- `b86b654` API roles get table rights explicitly.
- `11bde80` Served at binderhub.eu.
- `c0adf5a` Connected to the Supabase project.
- `e0b0958`, `879ccde` GitHub Pages publishing.
- `2627dcc` One-file database setup.
- `a1b16f2` Per-seller shipping from official postal tariffs.
- `ba7a098` Cart and buy a whole deck.
- `d88ab80` Seller ratings, notifications, Stripe Connect payments (not live).
- `222b85f` Deck, engine and staple filters; playsets.
- `e452aa2` Seller API.
- `c39fcd9` Google and Facebook sign-in.
- `64efe80` Accounts: sign up, buy, sell, wishlist, orders.
- `6d0aa9e`, `93230b3` Speed work (first cards in about 0.3 s on a throttled phone).
- `82469c2` Card art sprites.
- `aa2d8ad` Minimal UI.
- `a9593c9` Full catalogues for four games.
