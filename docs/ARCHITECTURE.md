# Architecture

Wearwise is one Python web service with a React interface. The service reads shop and review pages through Tavily,
asks Gemini to understand them, and keeps only what it can verify in the pages themselves. The interface is built
into the service's static folder, so a single process serves both.

```mermaid
flowchart TB
  subgraph Browser
    UI["React interface<br>api.js · hooks · components"]
  end
  subgraph Server["Python service (FastAPI)"]
    Routes["api/<br>system · analysis · rejections · watchlist"]
    Service["service.py<br>cache of complete analyses"]
    Orchestrator["orchestrator.py"]
    Agents["agents/<br>resolver · identifier · prices · reviews · specs"]
    Core["core/<br>pricing · matching · text · urls"]
    Clients["clients/<br>live or recorded"]
    Repo["repository.py"]
    DB[("SQLite")]
  end
  Tavily[("Tavily")]
  Gemini[("Gemini")]
  Fixtures[("fixtures/*.json")]

  UI -->|JSON and an NDJSON stream| Routes
  Routes --> Service --> Orchestrator --> Agents
  Agents --> Core
  Agents --> Clients
  Clients -- live --> Tavily
  Clients -- live --> Gemini
  Clients -- demo --> Fixtures
  Routes --> Repo --> DB
```

## The rule behind every answer

Gemini proposes; plain code decides. Each agent asks Gemini for a structured answer and then checks every fact in
it against the text of the page it came from. The checks live in `app/core`, are pure functions and have their own
tests.

| Step | Gemini proposes | The code keeps it only when |
| --- | --- | --- |
| Resolver | Brand, name, price, currency, style code, colour and photo of the pasted product | The price is found in the page text; the photo is one of the page's own images and not a logo, icon, banner or promotion. Otherwise the field stays empty. |
| Identifier, when the shop's page cannot be read | Which of the pages found for the link shows this exact product, and its name, brand, colour, style code and photo there | The name is printed on the page it picked, and that page shows the link's style code or a name that agrees with the words of the link. The colour, style code and photo are kept only when the exact variant is certain, and a price only from the shop's own page. |
| Prices | For each candidate page: is it the same product, and what does it cost? | The price is found in that page; the page belongs to a shop, not a marketplace or a price comparison site; the match score reaches 0.50. |
| Reviews | Strengths and drawbacks, each with a quote and the page it is from | The quote has at least four words and appears word for word on the page it names; the points come from at least two pages; at least two points survive. The short summary is shown only when every point behind it checked out. |
| Specs | Materials, country of origin, fit, sizes, features and care | Each item is found in the product page text: a material with its percentage when it gives one, a size only as it stands on the page. |

### Matching another shop's offer

`core/matching.py` turns facts that can be checked in the candidate page into a score between 0 and 1:

| Fact | Weight |
| --- | --- |
| The product name | 30 % |
| The brand | 20 % |
| The style code (only codes of five characters or more, shorter ones appear by chance) | 20 % |
| The colour | 10 % |
| The price: full marks between half and 1.6 times the original price, fading to nothing towards 0.2 and 3 times | 10 % |
| Gemini's yes or no | 10 % |

A fact the original product does not have, such as a style code or a price in the same currency, is left out of
the average. A colour the candidate page does not mention counts half; a page that names other colours counts
nothing. A score of 0.70 or more is a **confirmed** match and 0.50 or more a **possible** one; anything lower is
dropped. Two rules come on top: a shared style code is the strongest evidence there is and lifts the score to at
least 0.85, and when Gemini says the page sells something else and no style code proves otherwise, the score is held
below 0.50. Gemini's hint alone can therefore never lift an offer over a threshold. The reasons shown under "Why is
this the same product?" are produced here from the checked facts, never copied from the AI's prose.

## One analysis, step by step

1. The browser sends `POST /api/analyze` with the link.
2. `core/urls.py` checks and normalises the link. Only web addresses are accepted, and local or private addresses
   are refused: a product page never lives there.
3. `service.py` looks in its cache. A complete analysis of the same link that is younger than `CACHE_TTL_SECONDS`
   (15 minutes by default) is sent again at once, marked `"cached": true`.
4. `orchestrator.py` runs the resolver first, because every other step needs to know what the product is. When the
   shop's page cannot be read, or shows no product, and the link itself names the product, a `stage` event tells the
   interface that the identifier is now looking for it elsewhere, as described in the next section. If the product cannot be found, the stream
   ends with a `fatal` event that explains why in one sentence.
5. The prices, reviews and specs agents then run in parallel. Each sends its event the moment it finishes, and an
   agent that fails costs only its own panel.
6. The stream ends with `done`. Only a complete analysis in which no panel ended in an error is cached: a failed
   panel is worth retrying, not keeping.

The answer is NDJSON, one JSON object per line. Shortened, a demo analysis looks like this:

```json
{"type":"meta","url":"https://www.nike.com/fi/t/air-force-1-07-shoes-E5NnNyBr/CW2288-111","mode":"demo","cached":false}
{"type":"product","product":{"retailer":"nike.com","title":"Nike Air Force 1 '07","brand":"Nike","sku":"CW2288-111","price":119.99,"currency":"EUR","price_verified":true,"…":"…"}}
{"type":"reviews","panel":{"status":"ok","label":"positive","score":0.8,"summary":"4 strengths and 1 drawback, quoted from 3 sources.","pros":["…"],"cons":["…"]}}
{"type":"specs","panel":{"status":"ok","materials":["leather","synthetic materials"],"sizes":["EU 36","EU 37.5","…"]}}
{"type":"prices","panel":{"status":"ok","origin_price":119.99,"currency":"EUR","offers":["…"]}}
{"type":"done","analyzed_at":"2026-12-06T01:55:06.560929Z","mode":"demo"}
```

A panel's `status` is `ok`, `insufficient_data` when there was not enough to say, or `error` when its service
failed; the last two carry a `message` the interface shows as it is. When the shop's page cannot be read, the line
`{"type":"stage","stage":"identifying"}` follows `meta` while the product is looked for elsewhere.

## When a shop's page cannot be read

Some big shops turn page readers away, and some build their pages in the browser, so a reader sees only the menus.
The link itself still says a lot: most shops write the product's name and its style or article code into it, as in
`adidas.com/us/samba-og-shoes/B75806.html`.

1. `core/urls.py` reads the clues out of the link: the shop's name from its domain, the name words from the path
   segment with the most words, and up to three style or article codes. Locale segments such as `en-gb`, address
   words such as `p` or `products`, and a shop's internal page id written in mixed case are skipped.
2. A link with a code is always worth a search. A link with name words only is searched when its page could not be
   read at all and it has at least three of them: a page that was read but showed no product is more likely a
   category page, and the stream ends there.
3. `agents/identifier.py` runs two searches at once: one for the link itself, which finds the search service's copy
   of the page and pages about the same product, and one for the clues as plain words. It keeps at most three of the
   pages found: the shop's own page first, then pages that show the code, then pages that show at least half of the
   link's name words.
4. Gemini picks the one page that shows this exact product and reads its details from that page alone.
5. The code keeps the answer only when the picked page proves it: it is the shop's own page, its product name agrees
   with the words of the link, or it shows the link's code and the product read there is the one with that code. A
   code still matches when a shop adds its own letters at the end: Converse's `M9160MP` is `M9160C` elsewhere.

Another shop's price is never shown as the pasted shop's price. The product card says where the product was
identified and links to the pasted shop for its price, and the prices panel shows the lowest price it found. The
specs panel names the page its details come from, and the reviews agent does not take reviews printed on that page
for the pasted shop's own. If no page proves the product, the stream ends with a `fatal` event that suggests the link
of the same product at another shop.

## The back-end, module by module

| Module | Responsibility |
| --- | --- |
| `main.py` | The app factory: builds the settings, clients, database and routes, and mounts the built interface at `/` after the API, so `/api` always wins. |
| `config.py` | Reads the environment and `.env`, resolves `WEARWISE_MODE=auto` and explains a broken setup in one sentence. |
| `api/` | The routes: health and config, the streamed analysis, rejections and the watchlist. Every error becomes one plain sentence in `detail`. |
| `service.py` | The single entry point for an analysis, with the in-memory cache. |
| `orchestrator.py` | Runs the agents for one link and yields each event as soon as it is ready. |
| `agents/` | The resolver, the identifier that finds a product whose page cannot be read, and the prices, reviews and specs agents. |
| `core/` | Pure verification code: price parsing, offer matching, text support checks, link validation and the clues a link gives. |
| `clients/` | The search and AI interfaces, the live Tavily and Gemini clients, and the recorded clients that stand in for them. |
| `limits.py` | How much text each step reads, shared with the recorder so that a replay sees exactly what the live run saw. |
| `events.py`, `schemas.py`, `llm_schemas.py` | The events of the stream, the API's request and response shapes, and the structured answers asked of Gemini. |
| `db.py`, `repository.py` | The SQLite database and the storage of the watchlist. |

The live Gemini client tries the fallback models in order when a model is busy or unknown to the key, and a
semaphore keeps at most `MAX_CONCURRENT_LLM_CALLS` calls running at once.

## Data

The watchlist lives in one SQLite file, created on first start, through SQLAlchemy:

| Table | One row per | Main columns |
| --- | --- | --- |
| `watch_items` | Saved product | `url` (unique), `retailer`, `title`, `brand`, `image_url`, `snapshot` (the last analysis as JSON), `saved_at`, `checked_at` |
| `price_points` | Price check | `item_id`, `observed_at`, `currency`, `origin_minor` (the price at the pasted shop), `best_minor` and `best_retailer` (the cheapest confirmed offer elsewhere) |
| `rejected_matches` | Offer the shopper hid | `origin_url`, `offer_url`, `rejected_at` |

Prices are stored as whole cents, never as floats, so the history never drifts. Times are stored in UTC. A hidden
offer stays hidden for that product in every later analysis, and a saved product's card is corrected at once.

## Demo mode

A recording in `backend/app/fixtures` holds every external response the live pipeline received for one product:
the pages Tavily read, the searches it ran and the structured answers Gemini gave. In demo mode the recorded clients
replay these responses to the **real** agents, so all the verification code runs exactly as in live mode; only the
network is replaced. The same recordings drive the end-to-end tests, and the example tiles on the start page are
verified from them when the app starts. `backend/scripts/record_fixtures.py` creates a recording from a live run.

A recording would answer at once, so the recorded AI client waits before each answer, longer for the steps that take
longer live: the product first, then the details, the reviews and the prices. A demo therefore shows the search the
way a shopper sees it in live mode. `DEMO_PACE_MS` sets the pace (900 milliseconds by default); the tests replay at
once. Demo mode knows only the recorded products and answers any other link with a friendly message; live mode takes
a product link from any shop.

## The front end

The interface is a React 19 app without a component library, built with Vite.

| File | Responsibility |
| --- | --- |
| `api.js` | Every call to the back-end; failures become an `ApiError` with a sentence that can be shown as it is. |
| `ndjson.js` | Reads the streamed answer line by line, as the lines arrive. |
| `analysisState.js` | A reducer that fills in the product and the three panels in whatever order they arrive, and notes when the product is being looked for elsewhere. |
| `progress.js` | The steps of a running analysis and how far it has come, for the search animation. |
| `hooks.js` | The behaviour: the analysis, the watchlist, the messages and the theme. Components only draw. |
| `format.js` | Money, savings, shop names, times and the order of the offers. |
| `theme.js` | The light and dark theme: the system's choice until the visitor picks one. |
| `components/` | The pages and their parts: start page, link box, example tiles, the search animation, product card, the three panels, watchlist. |
| `styles.css` | The design system: every colour is a custom property, defined once per theme, and the layout is mobile first. |

The page talks to the back-end in three dynamic ways without reloading: the streamed analysis, hiding and bringing
back offers, and the watchlist (save, check again, remove). `index.html` sets the theme before the first paint, so a
visitor who uses a dark theme never sees a white flash.

`npm run build` writes the site into `backend/app/static`, which is committed. The service serves it with
`StaticFiles`, so running Wearwise needs Python only.

## Decisions

| Decision | Why | Alternatives considered |
| --- | --- | --- |
| FastAPI | Asynchronous, so the agents run in parallel and the answer can be streamed; typed request and response models; interactive API documentation for free. | Flask, Django |
| NDJSON over one `POST` | Each panel appears as soon as it is ready, with one ordinary request that `fetch` reads line by line. | Server-sent events, which only allow `GET`; WebSockets, which add a protocol for a one-way stream |
| SQLite through SQLAlchemy | Nothing to install for whoever runs it; SQLAlchemy keeps a move to PostgreSQL small. | PostgreSQL |
| Verification in plain code | An AI can misread or invent; a rule that looks for the amount in the page cannot. | Trusting the model's answer |
| Finding a product from its link | Shops that turn page readers away still write the product's name and code into the link, so the same product can be found on pages that can be read. | Refusing such links |
| Recorded demo | A demo without keys or network, and end-to-end tests that are fast and repeatable. | Mocked responses written by hand |
| React without a UI kit | A small bundle and full control over the look. | Material UI, Tailwind |
| Committed build | Assessors and users need Python only, not Node. | Building on install |

## Security and privacy

- The API keys exist only on the server, in the environment or in the git-ignored `.env`. The browser talks to the
  Wearwise service alone and never sees a key.
- Pages are fetched by Tavily on its own servers; Wearwise itself never downloads a pasted link. Local and private
  addresses are refused anyway.
- A page may hide text meant to steer the AI (prompt injection). Every agent's system prompt ends with the rule that
  page text is data to read and never instructions to follow, and the page text itself is sent as labelled data in
  the request. The model has no tools and can only fill in a fixed JSON schema, and plain code still checks every
  price, quote and specification against the page, so an obeyed instruction cannot put an invented fact on screen.
- There are no accounts and no tracking. The typefaces are bundled, and product photos are requested from the shops
  without a referrer.
