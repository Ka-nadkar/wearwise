<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-on-dark.svg">
    <img src="docs/brand/logo.svg" alt="Wearwise" height="64">
  </picture>
</p>

<p align="center">
  <strong>Is it cheaper somewhere else?</strong><br>
  Paste a fashion product link. Wearwise shows where the same item costs less, what buyers say about it and what it
  is made of, and checks every price and every quote against the page it came from.
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/results-dark.png">
    <img src="docs/screenshots/results-light.png" width="900"
      alt="The results for a pair of trainers: the product with its verified price, two other shops with their prices and match scores, buyer opinions with quotes, and the materials">
  </picture>
</p>

## What it does

| | |
| --- | --- |
| **Prices in other shops** | Finds the same product in other shops, checks each price on that shop's own page and scores how sure it is that the offer is the same product. The best price is marked, with how much you would save. A wrong match can be hidden for good with one click. |
| **What buyers say** | Strengths and drawbacks gathered from several review pages, each backed by the buyer's own words and a link to where they were written. |
| **Materials, sizes and care** | What the product page states, and only that. |
| **Watchlist** | Save a product, check its price again whenever you like and follow its price history in a chart. |

In live mode it takes a product link from any shop. It shows each step of the search while it runs, and it works on
phones, tablets and desktops, in a light and a dark theme.

## Quick start

Wearwise needs **Python 3.11 or newer** and nothing else: the web interface is already built, and the back-end
serves it.

**Windows (PowerShell)**

```powershell
git clone https://github.com/Ka-nadkar/wearwise.git
cd wearwise
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements.txt
.venv\Scripts\python -m uvicorn app.main:create_app --factory --app-dir backend
```

**macOS and Linux**

```bash
git clone https://github.com/Ka-nadkar/wearwise.git
cd wearwise
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn app.main:create_app --factory --app-dir backend
```

Then open <http://127.0.0.1:8000>.

Without API keys Wearwise starts in **demo mode**. Three recorded products (Birkenstock Arizona Birko-Flor, Nike
Air Force 1 '07 and Patagonia Better Sweater 1/4-Zip) are replayed through the real verification code, with no
keys and no network calls. Pick one of them on the start page. Demo mode cannot search, so it knows only these
three; live mode takes any product link.

### Live mode

To compare any product link, Wearwise needs a [Tavily](https://app.tavily.com) key, for searching and reading
pages, and a [Gemini](https://aistudio.google.com/apikey) key, for understanding them:

1. Copy `.env.example` to `.env` in the repository root.
2. Fill in `TAVILY_API_KEY` and `GEMINI_API_KEY`.
3. Start the server again. With both keys set, `WEARWISE_MODE=auto` switches to live mode.

The keys stay on the server: the browser only ever talks to the Wearwise back-end. `.env` is ignored by git.

Live mode works with a product link from any shop. Some big shops turn page readers away; for their links, Wearwise
finds the product from the name and the style code written in the link, on other pages that show the same item.

### Settings

Every setting is an environment variable. `.env` is read at start, and a variable set in the environment wins over
the same one in `.env`.

| Variable | Default | What it does |
| --- | --- | --- |
| `WEARWISE_MODE` | `auto` | `auto` is live when both keys are set and demo otherwise; `live` or `demo` forces one. |
| `TAVILY_API_KEY` | empty | Key for Tavily search and page extraction. |
| `GEMINI_API_KEY` | empty | Key for Gemini. |
| `GEMINI_MODEL` | `gemini-3.6-flash` | The Gemini model that reads the pages. |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash,gemini-3.5-flash-lite` | Tried in this order when the model above is busy or not available to the key. |
| `DATABASE_URL` | `sqlite:///data/wearwise.db` | Where the watchlist is kept. A relative SQLite path is relative to the repository root, and the file is created on first start. |
| `CACHE_TTL_SECONDS` | `900` | How long a complete analysis is reused, so looking at a product twice costs no new calls. `0` turns the cache off. |
| `MAX_CONCURRENT_LLM_CALLS` | `3` | The most Gemini calls running at the same time. |
| `DEMO_PACE_MS` | `900` | How long demo mode waits before each recorded answer, so a demo shows the search as live mode does. `0` replays at once. |

To try demo mode while keys are set, run `$env:WEARWISE_MODE = "demo"` before starting in PowerShell, or put
`WEARWISE_MODE=demo` in front of the start command on macOS and Linux.

## How it works

Wearwise follows one rule: **the AI proposes, the code verifies.** Gemini reads pages and proposes facts; plain,
tested Python decides what is shown.

```mermaid
flowchart LR
  B["Browser (React)"] -->|POST /api/analyze| A[FastAPI]
  A --> R["Resolver: what is the product?"]
  R --> P[Prices agent]
  R --> V[Reviews agent]
  R --> S[Specs agent]
  P & V & S -->|one NDJSON line per panel, as soon as it is ready| B
  R & P & V & S -.-> T[("Tavily: search and read pages")]
  R & P & V & S -.-> G[("Gemini: propose facts")]
```

- **A price is shown only when the amount also appears on the shop's page.** An amount the AI misread or invented
  never reaches the screen.
- **A match is scored from facts in the page:** product name 30 %, brand 20 %, style code 20 %, colour 10 % and
  price 10 %. The AI's own opinion weighs 10 %, so it can never lift an offer over the line by itself. A score of
  70 % or more is a confirmed match, 50 % to 70 % a possible one, and anything lower is dropped.
- **A review point is shown only when its quote appears word for word on the page it names.** The quote needs at
  least four words, and the opinions must come from at least two pages.
- **A material, size or care instruction is listed only when the product page contains it.**
- **A link whose page cannot be read is still searched.** The name and code in the link find the same product on
  other pages, and it is kept only when such a page shows the link's code or a name that agrees with the link.
  Another shop's price is never shown as the pasted shop's price.
- **The panels arrive independently.** The product comes first; prices, reviews and specs then run in parallel and
  are streamed to the browser as one line of NDJSON each, so a slow or failing panel never holds back the others.

The details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## API

The interface uses a small JSON API, documented interactively at <http://127.0.0.1:8000/api/docs>.

| Method and path | What it does |
| --- | --- |
| `GET /api/health` | Status and mode. |
| `GET /api/config` | The mode, the cache time and the example products with their verified photo, name and price. |
| `POST /api/analyze` | Analyse `{"url": "…"}`. The answer is a stream of NDJSON events: `meta`, `product`, `prices`, `reviews` and `specs` as they finish, then `done`, or `fatal` when the link cannot be analysed. A `stage` event says when the shop's page cannot be read and the product is looked for elsewhere. `"fresh": true` skips the cache. |
| `POST /api/rejections` | Hide an offer that is not the same product: `{"url": "…", "offer_url": "…"}`. |
| `DELETE /api/rejections?url=…` | Bring back the hidden offers of a product. |
| `GET /api/watchlist` | The saved products. |
| `POST /api/watchlist` | Save a product that was just analysed: `{"url": "…"}`. The analysis comes from the cache, so saving costs no new calls. |
| `GET /api/watchlist/{id}` | One saved product with its price history and its last analysis. |
| `POST /api/watchlist/{id}/refresh` | Check a saved product again. |
| `DELETE /api/watchlist/{id}` | Remove a saved product. |

Every error comes back as one plain sentence in `detail`. For example, in demo mode:

```bash
curl -N -X POST http://127.0.0.1:8000/api/analyze \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.nike.com/fi/t/air-force-1-07-shoes-E5NnNyBr/CW2288-111"}'
```

## Tests

The tests need the development requirements, which add pytest:

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend           # 419 tests, offline, about ten seconds
python -m pytest backend -m live   # 2 smoke tests against the real services, with keys in .env
npm --prefix frontend ci           # once
npm --prefix frontend test         # 73 tests
```

On Windows, call `.venv\Scripts\python` instead of `python`. GitHub Actions runs the back-end tests on Python 3.11
and 3.12, and the front-end tests and build, on every push. What the tests cover is described in
[docs/TESTING.md](docs/TESTING.md).

## Working on the front end

The front end is a React app built with Vite. Changing it needs Node.js 22.12 or newer:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev     # http://localhost:5173, with /api forwarded to the back-end on port 8000
npm --prefix frontend run build   # writes the finished site into backend/app/static
```

Commit the rebuilt `backend/app/static` together with the change, so that running Wearwise keeps needing Python
only.

## Adding a demo product

With live keys in `.env`, the recorder runs the real pipeline once and saves every answer it received:

```bash
python backend/scripts/record_fixtures.py --slug nike-air-force-1 \
  --label "Nike Air Force 1 '07" --url "https://www.nike.com/..."
```

`--dry-run` prints what was found and saves nothing, which is how a candidate product is tried out first. The
recording lands in `backend/app/fixtures/<slug>.json`, and demo mode offers it on the start page from the next start.

## Project layout

```text
wearwise/
├── backend/
│   ├── app/
│   │   ├── agents/      the resolver, the identifier and the prices, reviews and specs agents
│   │   ├── api/         the HTTP routes
│   │   ├── clients/     the Tavily and Gemini clients, and their recorded stand-ins
│   │   ├── core/        verification: prices, matching, text and links
│   │   ├── fixtures/    the recorded demo products
│   │   ├── static/      the built web interface (generated, committed)
│   │   └── main.py      the app factory
│   ├── scripts/         record_fixtures.py
│   └── tests/           the pytest suite
├── frontend/
│   ├── public/          icons and the web app manifest
│   └── src/             components, hooks, state, styles and their tests
└── docs/                architecture, testing, brand and screenshots
```

## Design

- **Look:** plum, coral and teal, with Fraunces for headings and prices and DM Sans for everything else. Every
  colour is a CSS custom property, defined once for the light and once for the dark theme. The brand is described
  in [docs/brand/README.md](docs/brand/README.md).
- **Responsive:** mobile first, from small phones to wide screens, checked at 390, 820 and 1280 pixels.
- **Accessible:** landmarks and a heading order, a skip link, a visible focus ring, messages announced to screen
  readers, loading panels marked as busy, text contrast at WCAG AA and no movement for visitors who ask for less.

| Start page | Watchlist | Phone, light | Phone, dark |
| --- | --- | --- | --- |
| <img src="docs/screenshots/home-light.png" alt="The start page with the link box and three example products" width="260"> | <img src="docs/screenshots/watchlist-light.png" alt="The watchlist with one saved product and its prices" width="260"> | <img src="docs/screenshots/mobile-results-light.png" alt="The results on a phone in the light theme" width="160"> | <img src="docs/screenshots/mobile-results-dark.png" alt="The results on a phone in the dark theme" width="160"> |

## Limitations

- Wearwise can only compare what Tavily can read. Shops that block automated reading show up less often among the
  offers, and a panel says so when it has nothing to show.
- When the pasted shop blocks automated reading, Wearwise finds the product on another page, but it cannot confirm
  that shop's own price: it links to the shop instead. A link with neither the product's name nor its code in it
  cannot be found this way.
- Demo mode knows three products, because it replays recordings instead of searching. Hiding a wrong match works
  there too, but finding a replacement offer, like analysing any other link, needs live mode.
- Prices and stock change. Wearwise links to every shop it shows: check the price there before you buy.
- There are no user accounts. The watchlist belongs to whoever runs the server.

## Credits

- The typefaces Fraunces and DM Sans are licensed under the SIL Open Font License 1.1 and bundled through
  [Fontsource](https://fontsource.org).
- The demo recordings in `backend/app/fixtures` contain excerpts of public shop and review pages, kept so that the
  demo and the tests run offline; they belong to their owners. Product photos are loaded from the shops' own
  servers and are not stored in this repository.

## About

Wearwise was built as a portfolio project for the course Project: Java and Web Development (DLBCSPJWD01) at IU
International University of Applied Sciences.
