"""How much text each step reads.

The numbers live in one place because the demo recorder must store exactly as much text as the
agents will read. A replay then sees precisely what the live run saw.
"""

ORIGIN_TEXT_CHARS = 12_000  # the product page the user pasted
CANDIDATE_TEXT_CHARS = 3_000  # a page from another shop
REVIEW_TEXT_CHARS = 2_500  # one review source
SNIPPET_CHARS = 1_000  # the short snippet a search engine returns

MAX_PAGE_IMAGES = 24  # picture addresses kept for a page; the product photo is among the first

MIN_PAGE_CHARS = 200  # shorter pages are treated as unreadable
MAX_CANDIDATES = 6  # pages from other shops that are read and priced
MAX_REVIEW_SOURCES = 6  # pages that are read for review opinions
