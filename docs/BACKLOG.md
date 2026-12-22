# Backlog

Open tasks, known bugs and risks, by priority. Written 2026-12-21 against `main` at `1a53852`.

**P0** = blocks real use · **P1** = needed before launch · **P2** = should do · **P3** = nice to have / watch.
**Owner** = only a founder can do it (accounts, money, secrets, legal) · **Dev** = code work.
The owner steps, in Greek and in full, are in `OWNER_TODO.md`. This file only tracks them.

---

## P0: production database (Owner)

- [ ] **Run `binderhub_setup.sql` in the Supabase SQL Editor.** Production lacks the objects from every round since 12-15: **37 objects** according to the QA report (Blocker 1, BH-08). These features stay off on the live site until it runs: messages, offers, follow, holiday mode, saved searches, tracking numbers, Ships fast, one parcel per seller, tracked postage, buyer ratings, reports and blocks, store pickup, lots, events, buying preferences, listing photos, contact support, the dashboard, the offer index (BH-11) and the card key aliases.
  - Run the dry run first: `tools/setup_dry_run.sh` (`04b8f9d`).
- [ ] **Make the founder(s) admin** with the `insert into public.admins …` line in `OWNER_TODO.md`.
- [ ] **Add the GitHub secret `SUPABASE_DB_URL`** (session pooler), or decide to stay manual. Until then `database.yml` fails on every SQL change (latest run 2026-12-20, failure). See ⚠️ C6 in `IDEAS.md`.

## P1: before inviting real users

**Owner**
- [ ] Resend domain and SMTP for sign-up emails from binderhub.eu; Resend API key as a Supabase secret; deploy `mail`; cron jobs `bh-mail` and `bh-digest`; then Dev sets `emails: true`.
- [ ] Google and Facebook sign-in provider setup (Facebook needs the legal pages to be live).
- [ ] Imprint details (operator, address, email, VAT). The `site` block in `config.js` is empty.
- [ ] Legal review of the Terms, Privacy and Imprint drafts, plus refund rules.
- [ ] Cloudflare Web Analytics token. It is public, so it can be pasted.
- [ ] **Decide the name** (⚠️ C2) and register the domains *before* SEO and the app stores.
- [ ] Decide the repository home and branch flow (⚠️ C4, C5).

**Dev**
- [ ] Deploy and verify the Seller API `api` function, then set `apiUrl`. It is the main selling point against Cardmarket and is not live (`apiUrl: ''`).
- [ ] After the DB update: a live smoke test of every 🟡 feature in `FEATURES.md` with two real test accounts.
- [ ] Production RLS policies have not been verified. They were only tested on a local database (QA report).
- [ ] Click "Track parcel" for each of the 13 carriers. The carrier pages could not be opened from the build sandbox.
- [ ] Test the card scanner with real Yu-Gi-Oh! cards. Set-code reading is untested.
- [ ] Test Back closing windows on a real Android device and iPhone, and in the Capacitor app. So far it was tested only in a phone-sized browser.
- [ ] Reconcile the QA report status (⚠️ C1) and the overlap between Contact support and Problems with an order (⚠️ C8).

## P1: at go-live, only our own prices (founder's decision, 2026-12-22)

- [ ] Remove every outside price: TCGplayer (Yu-Gi-Oh!, One Piece, both Dragon Ball games) and Cardmarket via Scryfall (Magic). That covers the catalogue files, the price history, the nightly price job and the wording on the site.
- [ ] Replace them with prices from our own offers and completed sales. Affected: Trend, price charts, Rising this week, Best deals, price-band chips, the price filled in when selling, Sell several, scan a stack and repricing.
- Go-live means the day real payments are switched on (`payments: true` with live Stripe keys). **Do not switch payments on before this section is done.**
- [ ] Decide what a card shows before it has any sales.

## P1: payments (on hold; Owner first)

- [ ] Stripe company account with Connect; legal review; DAC7 reporting; VAT position.
- [ ] Fee policy decision (⚠️ C3).
- [ ] Outside prices removed (see "at go-live, only our own prices" above).
- [ ] Then Dev: set the `pay` secrets, deploy, set `payUrl` and `payments: true`, and run test-mode checkouts end to end. So far it is tested against a fake Stripe only.

## P2: product work (proposals waiting for a decision, see `IDEAS.md`)

- [ ] Price help on the sell page.
- [ ] "Just added" tab, follow a game or set.
- [ ] "For sale only" switch and min/max price when browsing.
- [ ] Help centre / FAQ (six languages).
- [ ] Next games (Digimon, Gundam, Lorcana, Flesh and Blood, Star Wars Unlimited).
- [ ] Postponed items: My collection, Complete a set, Graded cards, Quick repricing, Auctions, SEO pages and sitemap.

## P2: apps (Owner + Dev)

- [ ] Test the APK from the `app-latest` release on a real phone.
- [ ] Google Play ($25 once) and App Store ($99/year) accounts; final name and icon before submitting.

## P3: known limitations and things to watch

- **Pokémon has no prices** in its source, so Rising, Best deals and price chips don't work there.
- **One Piece and Pokémon upcoming sets** depend on what their sources publish. Pokémon adds sets only after release.
- **`.ydk` decklists** (ID based) are not supported in Buy a deck.
- **The cart is stored per browser**, not per account.
- **Postal tariffs** in `data/shipping.json` carry a date. Review them yearly (about January).
- **Nightly bot commits to `main`.** Always `git pull --rebase origin main` before pushing.
- **GitHub pauses scheduled workflows** after 60 days without commits. The nightly bot commits should prevent this, but check Actions if prices stop moving.
- **Yu-Gi-Oh! "corrections" churn.** On 12-19 the daily check saved Yu-Gi-Oh! with 0 new cards. It did not recur on 12-20 or 12-21. If it comes back, make `catalogue_check.py` stricter.
- **Local set covers removed by the 12-20 nightly run** (`dbsfw/SB02`, `SB02_RE`, `dbsm/TPR`, `pokemon/me2`). `sets.json` still points those sets at their remote images (TCGplayer CDN, pokemontcg.io), so they should still show. Check that this ageing-out of saved covers is intended, and that the remote images load for visitors.
- **The claude.ai preview artifact** lacks price charts (too many files) and the scanner's language file. The real site has both.
- **Older automated tests for payments and the Seller API** were reported out of date on 12-16. The QA work added new suites; confirm whether the old ones are still run.
- **Translations** are machine-written. A native-speaker review is pending.
