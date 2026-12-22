# Ideas and decisions

Every idea that was suggested, with the founder's decision and the reasoning given at the time. Dates are UTC from the conversation log. "Founder" means the founder who has been working with Claude so far; the second founder has not weighed in on any of these yet.

Categories: **⏸ Postponed** (saved for later) · **📝 Proposed** (offered, no answer or not chosen yet) · **✖ Rejected or skipped** · **⚠️ Conflicts** (sources disagree, for the founders to settle).

---

## ⚠️ Conflicts and open contradictions

| # | Conflict | Sources | Suggested resolution (not applied) |
|---|---|---|---|
| C1 | **Is the QA work merged?** `QA-REPORT-2026-12-19.md` says "no merge to main" and "Merging to main needs your approval". But `main` contains the QA branch: it was fast-forward pushed at 2026-12-20 20:22 (`eedf513`). | QA report vs git history | Update the report's status line, or note that it was approved after the fact. Nothing was edited. |
| C2 | **Product name.** The code, domain, README, SQL and store notes all say **Binderhub**. The founder chose **Cardstoa** "for now" (2026-12-16) because of the Jupyter "BinderHub" clash, but the domains are not registered and the rename is not done. The founder's request for these docs calls it "Cardstoa/BinderHub" and names a `Cardstoa/binderhub` repo. | Conversation, `OWNER_TODO.md` §Later | Register cardstoa.eu and .com, then rename in one pass (site, emails, README, apps). Do this before the app store listings and SEO, because both are hard to rename later. |
| C3 | **Fee level.** The code charges a 3% seller fee (`PLATFORM_FEE_PERCENT`, `config.js feePercent: 3`). `OWNER_TODO.md` adds an idea of **0% for early sellers**. "Lower fees for big sellers" (tiers like 3%, then 2%, then 1.5%) was offered on 2026-12-17 and **not chosen**. "Invite a friend" fee holidays were also not chosen. | Code, OWNER_TODO, conversation | Decide one launch fee policy before payments go live. |
| C4 | **Repository location.** Work happens in `nikolasrenaki-create/binderhub` (public). The founder's latest request names `Cardstoa/binderhub` with a `dev` branch. That repo is not reachable from the working session (private or not created yet), and `nikolasrenaki-create/binderhub` has no `dev` branch. | Request vs GitHub | Decide where the code lives and whether a `dev` → `main` flow is wanted. All workflows currently deploy from `main`, and the nightly bot commits to `main`. |
| C5 | **Public or private code.** The repo was made private once, out of fear of competitors, then made public again, because GitHub Pages on the free plan needs it public. Moving to Cloudflare Pages was noted as the path if the code should be private. | Conversation 12-14 | Open decision. A private repo needs a different host. |
| C6 | **Database migrations: automatic or manual.** `database.yml` is meant to apply `binderhub_setup.sql` automatically, but the founder has not added `SUPABASE_DB_URL`, and the job fails on every SQL change (latest failure: 2026-12-20). `OWNER_TODO.md` presents the secret as optional. | CI vs OWNER_TODO | Either add the secret or make the job skip quietly while it is missing. |
| C7 | **Dates of ongoing promo sets.** The DBS Masters JPR and TPR sets were given **empty** dates so they stop showing up as new (`5f7c9a5`). The QA audit's date rules (R-date checks) flag sets without dates. | Commits vs QA rules | Confirm that the QA rules allow empty dates for ongoing promos. |
| C8 | **"Report a problem" vs "Contact support".** On 2026-12-17 the founder asked for a Contact support button *instead of* Report a problem. A guided "Problems with an order" flow was then built in Round 8 (`b0f7030`) as part of "do all". Both exist. | Conversation | Check that the two don't overlap in the UI. |
| C9 | **Card source credits.** The source line under the card list was removed at the founder's request (`fdea38e`), but set pages still show source notes (for example "TCGCSV (TCGplayer)"), and the footer keeps the publisher notice. | Commits | Probably intended (credits where data is shown). Confirm. |
| C10 | **Reference prices (decided 2026-12-22).** A private trial matched every game to Cardmarket's price files. Because their terms are not confirmed, the founder **dropped it: TCGplayer prices stay as they were**. The founder also decided that **at go-live all outside prices are removed and only prices from our own site remain**. This differs from the earlier proposal to show trends from our own sales *next to* outside prices. | Conversation 12-22; unused code on branch `claude/cardmarket-prices` | Settled. Go-live means the day real payments are switched on (founder, 2026-12-22). Still open: what a card shows before it has any sales. See `BACKLOG.md`. |

---

## ⏸ Postponed (founder said "save for later" or "on hold")

| Idea | Date | Reasoning |
|---|---|---|
| **Supabase production setup** (run the SQL, admin insert, `SUPABASE_DB_URL`) | 12-15 onward, repeatedly | Founder: "Remind me later about the supabase", "Save the supabase part for later". Reminders were sent and the steps are in `OWNER_TODO.md`. |
| **SEO: a real page per set and card, plus a sitemap** | 12-16 | "Lets focus on improving the site first then get ready for business. So 1 and 4 on hold." Best done after the rename. |
| **Payments (Stripe Connect go-live)** | 12-16 | Same decision. Also needs a Stripe company account, legal review and DAC7. |
| **My collection** (digital binder with value) | 12-16 | "1 and 2 save for later". Brings collectors back daily. |
| **Complete a set** ("112 of 165", buy the missing ones) | 12-16 | Builds on My collection. |
| **Graded cards** (PSA, BGS, CGC with grade and cert) | 12-17 | "Save 2 for later". |
| **Install as an app (PWA)** | 12-16 | Skipped at first, then built anyway with the native apps on 12-17 (`d2e9689`). No longer postponed. |
| **Auctions** | 12-18 | "5 keep for later". A bigger job that is better once payments are on. |
| **Quick repricing** (trend ±%, undercut by €X, floors, stale-price highlight) | 12-17 | "We'll get back to that in a while." |
| **Cardstoa rename and domain** | 12-16 | "ill register later. first wanna improve the site". |
| **Native translation review** | 12-16 | In `OWNER_TODO.md` §Later. |
| **App store publishing** (Google Play $25, App Store $99/yr) | 12-17 | "Just build the app we figure out the rest later". Name first. |

## 📝 Proposed, no decision yet

Latest list (2026-12-19). Only #3 was chosen and built:
1. **Price help on the sell page**: cheapest and trend next to the price box, "Match the cheapest", "Trend −5%", a rank line.
2. **"Just added" tab** from the nightly check, plus follow a game or set.
3. ~~Finish Dragon Ball~~: **done** (`74a351b`).
4. **"For sale only" switch and min/max price** when browsing.
5. **Help centre / FAQ** in six languages, linked from the menu and Contact support.

Other open offers:
- **Next games**: Digimon, Gundam, Lorcana, Flesh and Blood, Star Wars Unlimited (offered after DBS; no answer).
- **DBS card texts and a deck builder** from Bandai's official card list. We would read it ourselves, never copy time-chamber.
- **Real box art for Magic and Pokémon**: needs a source we are allowed to use.
- **Price trends from our own sales**, shown next to outside reference prices.
- **A shared demo marketplace using Claude accounts** for the claude.ai preview link (offered 12-14; the founder said "Ye", but the work then moved to the real Supabase backend).
- **Logo and site icon**: wait for the final name.

## ✖ Not chosen or skipped (with reason where one was given)

| Idea | Date | Decision / reason |
|---|---|---|
| Search all games at once | 12-17 | Skipped ("Do all except 9 and 10"). |
| Trades (have and want matching) | 12-17 | Skipped (same message). It would have set us apart from Cardmarket. Worth reconsidering later. |
| Report a problem (as a button) | 12-17 | Replaced by **Contact support** at the founder's request. |
| Relist and copy a listing | 12-18 | Skipped ("Do all except 6"). |
| Wanted lists / buy requests | 12-17 | Not chosen (the founder picked 6 to 10). |
| Lower fees for big sellers (tiers) | 12-17 | Not chosen. See C3. |
| Invite a friend (fee-free sales) | 12-17 | Not chosen. |
| Shop discount codes | 12-17 | Not chosen. |
| Sealed products as a category | 12-17 | Not chosen. Higher value per sale, so worth reconsidering. |
| Recent sales on the card page | 12-17 | Offered several times, never chosen. |
| Multi-buy discounts | 12-17 | Offered several times, never chosen. |
| Ask the seller before buying | 12-18 | Not chosen ("2 … 5 keep for later. Do 4"). |
| Phone (push) notifications | 12-18 | Not chosen. |
| Shop look and rules (logo, banner, rules) | 12-18 | Not chosen. |
| Cart watcher | 12-18 | Not chosen. |
| Scraping Cardmarket data (prices, shipping) | 12-14 | **Rejected on principle**: against their terms, a legal risk, and the postal tariffs are public anyway. Use official tariffs instead. |
| Copying time-chamber.net data | 12-18 | **Rejected**: use Bandai and TCGCSV sources directly. |
| Card data source line under the card list | 12-16 | Removed at the founder's request. The publisher notice stays in the footer. |
| Names: Binderhouse, Binderhub (Jupyter clash), Foilfair (FoilMarket nearby), CardNexus, Decklane, Rarelane, MintCards, Gemfair, Cardbay (taken, and eBay risk), Omegacards (watch brand, taken .com), Impermacards (YGO-only joke, bad meanings), Kartagora, Cardagora (.com for sale), Playset/Playsetter | 12-14 to 12-16 | Kartagora and Cardstoa had all domains free. **Cardstoa was chosen "for now".** The founder also asked to keep playset.com, cardagora.com and cardbay.com on the list; cardbay was later advised against. |

## Things the founder explicitly asked for (keep as constraints)

- Back on a phone closes the card instead of leaving the page (12-18).
- Listing options on a separate page in the card window (12-18).
- A price next to every card (12-14).
- Box covers, not a random card; a grey watermark tile if there is no cover; Full Cardlist last (12-14).
- Most popular as home; rarity symbol on tiles; fewer words (12-16).
- CSV and API tools inside the profile, not in More (12-16).
- Sellers can turn price offers off per listing, plus an "Accepts offers" filter (12-16).
- Store events must not bloat the main pages (12-18).
- Pickup from store is a toggle for professional sellers in their profile (12-18).
- A daily check of new releases and cards (12-19).
