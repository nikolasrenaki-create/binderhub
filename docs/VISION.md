# Vision

> Status legend used across `docs/`:
> **✅ Verified**: in the code on `main`, with the commit that added it.
> **🟡 Partial**: code is on `main`, but it is not working in production yet (usually it waits on an owner setup step), or only part of it was built.
> **📝 Proposal**: discussed, not built.
> **⚠️ Conflict**: two sources disagree. The conflict is described, not resolved, so the founders can decide.

Snapshot taken on 2026-12-21 from `main` at `1a53852`, from the conversations behind the project, `README.md`, `OWNER_TODO.md` and `QA-REPORT-2026-12-19.md`.

## One line

A fast, simple, Europe-wide marketplace for trading card singles. Sellers can actually automate it, and buyers pay nothing extra.

## Where the idea came from

The project started on 2026-12-14 from a look at the complaints about **Cardmarket**, the dominant European card marketplace:

| Cardmarket problem (from that research) | Our answer |
|---|---|
| **API access.** New API applications are closed, old API versions were switched off, the address changed and broke tools, sharing keys with third-party tools is banned, and the API has been switched off before to save server load. Sellers who rely on repricing or stock-sync tools are stuck. | A **Seller API** of our own: keys are created by the seller, limited to the access each key is given, rate limited, and third-party tools are allowed (✅ `e452aa2`; live deployment depends on Supabase setup). |
| **Speed.** The site is slow. | Static catalogue files and sprite sheets. Measured on a throttled phone: first cards in about 0.3 s, switching game in about 0.16 s, opening a card in about 0.3 s (✅ `93230b3`, Round 12 `9a5dd9a`). |
| **Ease of use.** Searching, listing and managing stock are awkward. | One search box over every printing, search suggestions, a card scanner, scan a stack to sell, Sell several, CSV import, quick filters and a minimal UI (✅). |
| **Shopping Wizard is loved but slow.** | Cart plus **Buy a deck**: paste a decklist and get the cheapest mix with postage, including a "fewer sellers" option (✅ `ba7a098`). |

Original brief from the founder: *"lets start to create our own trading card sellers hub which tackles the problems, is smooth, easy to use and with lots of features"*. Further asks: a minimal UI, card art, fast and responsive, online, login and signup, shareable.

## Product principles (decided in conversation)

1. **Speed first.** Every change is checked on a throttled phone. Nothing should block the first screen.
2. **Minimal UI, fewer words.** The founder asked repeatedly to cut text, avoid bloat and keep extras off the main pages. Example: store events were kept *"so that it doesn't bloat the main pages"*.
3. **Mobile first.** There is a bottom bar on phones, Back closes the open card instead of leaving the page (`af63671`), and selling has its own page inside the card window (`4a21fbf`).
4. **Sellers before buyers.** A new marketplace grows through its sellers, so seller tools come first: shops, the API, bulk listing, scanning, stats, invoices and labels.
5. **Price beside every card.** *"remember this is a selling site"*: the trend price and the cheapest offer show everywhere (`912ba5d`, `9ade858`).
6. **European by design.** Six languages (EN, DE, FR, IT, ES, EL), postage presets from official EU postal tariffs, EU legal pages, and DAC7 and VAT in mind.
7. **Use our own data and words.** Never scrape or copy Cardmarket's data. Never copy time-chamber.net's data. Use official or openly licensed sources (Scryfall, YGOPRODeck, pokemontcg.io, Bandai, TCGCSV/TCGplayer) and credit them.
8. **Data stays fresh by itself.** Prices update every night, and the catalogue is checked every night (`9eaa940`).

## Unique selling points

- **A real, open seller API.** This is the reason sellers would switch.
- **Lower fee than Cardmarket.** The planned seller commission is **3%** (`PLATFORM_FEE_PERCENT`, default 3 in `supabase/functions/pay/handler.ts`) against Cardmarket's about 5%. Free for buyers, no ads. See the fee conflict in `IDEAS.md`.
- **Speed and simplicity** compared with the incumbent.
- **Buy a deck / Buy my wishlist**: the cheapest cart including postage.
- **Card scanner and scan a stack to sell**: they run on the phone, with no upload and no cost (`071f5f8`, `73af136`).
- **Six games in one place**: Magic, Pokémon, Yu-Gi-Oh!, One Piece, Dragon Ball Super Fusion World and Dragon Ball Super Masters.
- **Native apps** for Android and iOS (Capacitor wrapper, `d2e9689`), plus an installable web app.
- **Trust tools from day one**: ratings both ways, trusted and fast-shipper badges, tracking, held payments (Stripe Connect), Contact support, report and block, and two-step sign-in.

## Competitive landscape (from research, 2026-12)

- **Cardmarket**: the incumbent. It earns almost all its revenue from about 5% seller commission plus a small trustee fee, with no ads. Its real advantage is that every buyer is already there.
- **CardNexus**: a funded French card marketplace, a direct competitor.
- **FoilMarket** (foilmarket.eu): an EU Pokémon marketplace about to open.
- **CardTrader**, **TCGplayer** (US): reference points, not studied in depth.
- **time-chamber.net**: a DBS Masters database and simulator, not a marketplace. Studied only to learn its data sources.

## Business model (kept for reference, not live)

Seller commission on each sale, taken at checkout through Stripe Connect. Payments are held until the buyer confirms receipt, or for 14 days after shipping. Free for buyers, no ads. Payments are **on hold** until legal review, DAC7, a Stripe account and enough sellers are in place.

## Name and brand

Binderhouse became **Binderhub** (`9784503`), and binderhub.eu was bought. Then a clash was found with the Jupyter project "BinderHub". After a long name search, the founder chose to *"keep the cardstoa for now"*. **Cardstoa** (Greek *stoa*, a market hall) is the working new name. The domains are **not registered yet** and the rename is **not done**. See ⚠️ in `IDEAS.md`.

## Not yet true (be honest in pitches)

- The production database still lacks the objects from the latest `binderhub_setup.sql`. Many features show "starts with the next site update" until the owner runs it (see `BACKLOG.md`).
- There are no real payments, no outgoing email, and no Google/Facebook sign-in in production yet.
- There are no real sellers or buyers yet. Every test used demo or test accounts.
- Nobody has checked the site's legal texts yet (Terms, Privacy, Imprint).
