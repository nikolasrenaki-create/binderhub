# Instructions for AI agents

Read this before changing anything in this repository.

## 1. Read first

1. `docs/VISION.md`: what we are building and the product principles.
2. `docs/FEATURES.md`: what exists and its status (✅ / 🟡 / 📝). **Check it before building something: it may already exist.**
3. `docs/IDEAS.md`: what was proposed, postponed or rejected, and why. **Do not re-propose a rejected idea, or build a postponed one, unless a founder asks.** Read the ⚠️ conflicts table before touching those areas.
4. `docs/BACKLOG.md`: priorities and known issues.
5. `README.md`: how each feature works and how to set it up. `OWNER_TODO.md` (Greek): the owner's own steps. `QA-REPORT-2026-12-19.md`: audit IDs (BH-xx, UI-20) and the catalogue quarantine policy.

## 2. Keep the docs true

- When you ship something, add it to `CHANGELOG.md` with its commit, and update its row in `FEATURES.md`.
- Mark a feature ✅ only with evidence: code on `main` plus a test or check you actually ran. Code that waits on a setup step is 🟡. Say which step.
- Record a founder's decision in `IDEAS.md` with the date and their reason.
- **Never silently overwrite a recorded decision.** If new information contradicts one, add a row to the ⚠️ conflicts table and leave it for the founders.
- Do not edit `QA-REPORT-2026-12-19.md` or `OWNER_TODO.md` to make them agree with the docs. Flag the difference instead.

## 3. Hard rules (from earlier decisions)

- **Data.** Never scrape or copy Cardmarket data, and never copy time-chamber.net data. Use the sources already in `tools/` (Scryfall, pokemontcg.io, YGOPRODeck, the official One Piece site, Bandai, TCGCSV) and our own words and drawings.
- **Secrets.** Never commit or ask for secret keys in chat: service_role, DB URL or password, Resend key, Stripe secret. Only the Supabase publishable key and the Cloudflare analytics token are public. Never put personal data (emails, names, addresses) in the repository, which is public.
- **UI.** Minimal, few words, mobile first. Keep extras (events, stores, tools) off the main pages. Back closes the top window. Show a price next to every card.
- **Speed.** Nothing may slow the first screen. Check on a throttled phone profile.
- **Languages.** Every new UI string needs DE, FR, IT, ES and EL translations (`i18n/*.json`). `tests/test_i18n.py` checks this.
- **Database.** All schema changes go into `binderhub_setup.sql`, which must stay idempotent (safe to run again). Add the change to the owner's list, because production is updated by hand until `SUPABASE_DB_URL` exists. The site must keep working on the old schema (`tests/e2e/old_schema.e2e.mjs`).
- **Catalogue.** Respect the quarantine policy (QA report, `tools/catalogue_rules.py`, `catalogue_overrides.json`). When a card key changes, add an alias, never just a rename.

## 4. Working practice

- **The nightly bot commits to `main`** (catalogue at 03:41 UTC, prices at 05:17 UTC). Always `git pull --rebase origin main` before pushing.
- **Cache busting.** Bump the `data-v` tag on the `i18n.js` script in `index.html` when the front end changes.
- **Testing.** Test in demo mode (empty Supabase values in `config.js`, served by `python3 -m http.server`), then restore `config.js` before committing. Run `tests/` (Python, JS, e2e, SQL), the same as `.github/workflows/tests.yml`.
- **Merge requests.** Don't push work-in-progress to `main` without a founder's OK. Use a branch.
- **Planning.** Read `docs/` → list what is affected → check `IDEAS.md` for earlier decisions → build → test → update `docs/`.
