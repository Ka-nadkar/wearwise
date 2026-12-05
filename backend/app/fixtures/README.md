# Recorded demo data

Demo mode runs Wearwise without API keys and without a network connection. These files are what
makes that possible: each one holds every external response the live pipeline received for one
sample product.

| File | Product |
| --- | --- |
| `nike-air-force-1.json` | Nike Air Force 1 '07, read from nike.com |
| `patagonia-better-sweater.json` | Patagonia Better Sweater 1/4-Zip, read from backcountry.com |
| `birkenstock-arizona.json` | Birkenstock Arizona Birko-Flor, read from theflipflopzone.com |

A file contains:

* `extract`: the pages Tavily read (the text is clipped to what the agents read, see `app/limits.py`),
* `search`: the web searches the agents ran and their results,
* `llm`: the structured answers Gemini gave for each task (`resolve`, `prices`, `reviews`, `specs`).

Replaying a file does **not** skip the checks. The recorded answers go through the same
verification code as live answers, so a price is still believed only if it is in the page text and a
review point only if its quote is on the page. Only the network is replaced.

## Recording a new sample

Put real keys in `.env`, then run from the repository root:

```powershell
python backend/scripts/record_fixtures.py --slug my-product --label "My product" --url "https://shop.example/p/1"
```

`--dry-run` shows what would be recorded and saves nothing. The script refuses to save when the
product page could not be read or when a panel failed.

## About the page text

The text in these files is a short excerpt of public product pages and review pages. It belongs to
its publishers. It is stored only so that the demo and the automated tests can run offline, and it is
not meant for any other use.
