"""How much text each step reads.

The numbers live in one place because the demo recorder must store exactly as much text as the
agents will read. A replay then sees precisely what the live run saw.
"""

# Shop pages open with long menus: on Backcountry the materials start after character 12,400 and on
# some shops the price comes after character 3,900. The limits leave room for both, and a model
# reads this much text in a second or two.
ORIGIN_TEXT_CHARS = 24_000  # the product page the user pasted
CANDIDATE_TEXT_CHARS = 5_000  # a page from another shop
REVIEW_TEXT_CHARS = 2_500  # one review source
SNIPPET_CHARS = 1_000  # the short snippet a search engine returns

MAX_PAGE_IMAGES = 24  # picture addresses kept for a page; the product photo is among the first

MIN_PAGE_CHARS = 200  # shorter pages are treated as unreadable
MAX_CANDIDATES = 6  # pages from other shops that are read and priced
MAX_REVIEW_SOURCES = 6  # pages that are read for review opinions

# When a shop's own page cannot be read, the product is identified from its link and from pages the
# search finds elsewhere. Gemini compares a few of them; the one it picks is also the specs' source.
IDENTIFY_TEXT_CHARS = 8_000  # one page found while identifying a product
MAX_IDENTIFY_PAGES = 3  # pages compared to find the product behind a link
IDENTIFY_SEARCH_RESULTS = 5  # results asked for per search while identifying
