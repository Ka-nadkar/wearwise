# Testing

Wearwise has 419 back-end tests and 73 front-end tests. None of them needs a key or the network, so the whole
suite runs in seconds on any machine. Two further smoke tests check the real services when keys are present.

## Running the tests

From the repository root, after installing the development requirements:

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend           # the back-end suite, offline
python -m pytest backend -m live   # the two smoke tests, with keys in .env
npm --prefix frontend ci           # once, installs the front-end tools
npm --prefix frontend test         # the front-end suite
```

On Windows, call `.venv\Scripts\python` instead of `python`. The back-end suite passes on Python 3.11 and 3.12.

## The back-end suite

The agents are tested with a fake search client and a fake AI client that return exactly what each test needs. The
API is tested through FastAPI's test client against an in-memory database. The end-to-end tests replay the recorded
demo products through the real agents.

| Area | Files (tests) | What they make sure of |
| --- | --- | --- |
| Verification | `test_pricing.py` (26), `test_matching.py` (10), `test_text.py` (33), `test_urls.py` (38) | Prices in the common formats are read, and an invented price, one in another currency or a style code printed just before a price is rejected. A shared style code confirms a match, another model of the same brand is rejected, the AI's hint alone never confirms an offer and a suspicious price or colour downgrades a match. Links are normalised (tracking parameters, missing scheme, parameter order) and unusable ones refused, and the product's name words and style codes are read out of the links of many different shops. |
| Agents | `test_resolver.py` (16), `test_identifier.py` (31), `test_prices.py` (31), `test_reviews.py` (37), `test_specs.py` (17), `test_agent_common.py` (9) | Each agent keeps only what its page supports: a price that is not on the page, a quote that is not in its source, a material with the wrong percentage and a menu banner taken for a photo are all dropped. Marketplaces, price comparison sites and discussions are not taken for shops, and rejected offers are not searched again. A product whose page cannot be read is accepted only from a page that shows its code or a name that agrees with its link; a page that lists the code only under "you may also like" does not count, another shop's price is never taken for the pasted shop's, and when nothing is found the AI is not asked at all. Every agent's system prompt ends with the rule that page text is data to read, never instructions to follow. |
| Streaming and cache | `test_orchestrator.py` (16), `test_service.py` (17), `test_events.py` (4) | An analysis streams the product, the three panels and `done`; each panel is sent as soon as it is ready. A page that cannot be read sends a `stage` event and the product is looked for elsewhere; when it cannot be found, or the link gives nothing to search for, the stream ends with a plain message. Reviews on another shop's page are not credited to the pasted shop, and every request to the AI carries the rule about page text. A second look comes from the cache, `fresh` skips it, answers expire, and an analysis with a failed panel is not remembered. |
| API | `test_api_system.py` (6), `test_api_analyze.py` (9), `test_api_rejections.py` (9), `test_api_watchlist.py` (18) | Status codes and plain-sentence errors. A rejected offer stays away in later analyses, also with tracking parameters in its link. Saving stores exactly what the user was looking at, saving again is a new check and not a duplicate, and a product that was not just analysed cannot be saved. |
| Storage | `test_db.py` (4), `test_repository.py` (13) | Prices survive the trip through whole cents, a check without a verified price leaves a gap in the history, and a rejection corrects the latest check without inventing a new one. |
| Configuration and clients | `test_config.py` (12), `test_schemas.py` (11), `test_factory.py` (3), `test_live_clients.py` (21), `test_recorded_clients.py` (11) | `auto` mode picks demo or live correctly and a broken setup is explained. The live clients map the services' answers correctly, with the network replaced. The recorded clients replay exactly what was recorded, at the pace `DEMO_PACE_MS` sets, and at once in the tests. |
| End to end | `test_demo_mode.py` (17) | Every recorded product replays as a complete analysis, and everything it shows is checked again from the outside: every price is on its shop's recorded page, every quote on its source and every material on the product page. Each example tile shows exactly what the analysis of its link finds, and a link that was never recorded gets a friendly message. |
| Live (skipped by default) | `test_live_smoke.py` (2) | Gemini answers in the requested structure, and Tavily finds and reads a page. |

## The front-end suite

The front-end tests cover the code that holds logic. The components only draw what the hooks and the state give
them.

| File (tests) | What it makes sure of |
| --- | --- |
| `ndjson.test.js` (7) | The stream is read line by line, also when a line is split across network chunks or has no final newline, and a line that is not JSON becomes a plain error. |
| `api.test.js` (10) | Each call sends the right request, a back-end error becomes its own sentence, and an unreachable server or a cancelled request is told apart. |
| `analysisState.test.js` (13) | The panels fill in whatever order they arrive, a stream that breaks off becomes a failure, unknown events are ignored, the search for a product elsewhere is noted and a saved analysis has the same shape. |
| `progress.test.js` (5) | The search animation marks each step as done, running or waiting, says when the product is looked for in other shops, and counts the panels in the order they arrive, a failed one as finished too. |
| `format.test.js` (29) | Money, savings as a percentage, shop names, "5 min ago", the order of the offers, names without the brand or style code printed beside them, and whether two links belong to the same shop. |
| `theme.test.js` (9) | The saved choice wins over the system's, blocked storage never breaks the page and the browser's bar colour follows the theme. |

## Checks in the browser

A script drove Chrome through the interface against the demo server, at 390, 820 and 1280 pixels wide, in the light
and the dark theme. In each of the six combinations it ran the whole flow in eleven steps: open the start page,
compare an example, open the reasons for a match, hide the match and bring it back (counting the offers each time),
save the product, open the watchlist, check the price again, open the product, remove it, and paste a link the demo
does not know. After every step it confirmed that the page does not scroll sideways, and the console stayed free of
errors and warnings throughout. The colour pairs were measured against WCAG 2.1 AA.

Before recording a demo or handing in a change, the same flow by hand is a good final check:

1. Start the app without keys and open <http://127.0.0.1:8000>.
2. Pick an example product; the search animation shows each step, then the product appears, then the three panels.
3. Open "Why is this the same product?", hide an offer with "Not the same product" and bring it back with "Show
   matches I hid before".
4. Save the product, open the watchlist, press "Check again", open the product and remove it.
5. Paste a link the demo does not know; a plain explanation appears, with the example products under it.
6. Switch the theme and reload; the choice is kept.
7. Make the window narrow; the layout changes to the phone layout without sideways scrolling.

## Continuous integration

`.github/workflows/tests.yml` runs on every push and pull request: the back-end suite on Python 3.11 and 3.12, and
the front-end suite followed by a production build on Node.js 22.
