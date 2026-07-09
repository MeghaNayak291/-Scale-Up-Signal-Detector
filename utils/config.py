"""
Central configuration for the signal detector.

Keeping every tunable value in one place makes the scoring logic auditable.
If you disagree with a weight, change it here - nothing else needs to move.
"""

# Positive keyword categories.
# Weight = how strong a standalone indicator this phrase is of a REAL hiring
# signal, versus generic noise. Multi-word, specific phrases score higher
# than the bare word "hiring" because "hiring" alone is extremely common
# in unrelated contexts (e.g. "hiring a lawyer", "hiring freeze").
KEYWORD_WEIGHTS = {
    "mass hiring": 30,
    "engineering hiring": 28,
    "scale up": 25,
    "scale-up": 25,
    "campus drive": 25,
    "campus hiring": 24,
    "expansion": 15,
    "hiring spree": 22,
    "hiring": 8,
}

# Regex-detected numeric hiring figures, e.g. "500+", "1,000+", "10000 hires"
# Bucketed bonus by magnitude - a company hiring 10,000 people is a far
# stronger signal than one hiring 50.
NUMERIC_TIERS = [
    (10000, 35),
    (1000, 25),
    (500, 15),
    (100, 8),
]

# Phrases that indicate the opposite of what we're looking for, or that
# commonly co-occur with "hiring" in a way that produces false positives.
# If any of these appear in the same article, we heavily discount or drop
# the signal rather than surface it as a real hiring event.
NEGATIVE_KEYWORDS = [
    "layoff",
    "layoffs",
    "hiring freeze",
    "freeze on hiring",
    "job cuts",
    "job cut",
    "downsizing",
    "not hiring",
    "pause hiring",
    "hiring slowdown",
    "slows hiring",
    "slashes jobs",
    "workforce reduction",
]

# If a positive keyword appears inside the article TITLE (not just the
# body/summary), it is far less likely to be incidental. Title matches
# get multiplied.
TITLE_MATCH_MULTIPLIER = 1.3

# Articles older than this are still scored, but their score is discounted,
# since "hiring 1000 people" from 8 months ago is a weaker live signal than
# the same claim from this week.
RECENCY_FULL_CONFIDENCE_DAYS = 14
RECENCY_DECAY_FLOOR_DAYS = 180
RECENCY_MIN_MULTIPLIER = 0.6

# Final score is clamped into this range.
SCORE_MIN = 0
SCORE_MAX = 100

# Google News RSS search template. `{query}` is URL-encoded company name
# plus a hiring-related qualifier, so results are already pre-filtered
# instead of pulling everything ever written about a company.
GOOGLE_NEWS_RSS_TEMPLATE = (
    "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
)

# Extra query qualifiers appended per company to bias results toward
# hiring news rather than generic company news.
QUERY_QUALIFIERS = [
    "hiring",
    "mass hiring",
    "expansion jobs",
]

# How many articles to keep per (company, qualifier) search.
MAX_ARTICLES_PER_QUERY = 8

# HTTP request timeout in seconds.
REQUEST_TIMEOUT = 10

# User-Agent string - some feeds reject requests with no UA at all.
USER_AGENT = "Mozilla/5.0 (compatible; SignalDetector/1.0; +https://vikaas.ai)"

# --- Real-world reliability settings ---------------------------------------

# Google News RSS occasionally rate-limits or briefly fails. Retry a couple
# of times with a short backoff before giving up on a query.
MAX_FETCH_RETRIES = 2
RETRY_BACKOFF_SECONDS = 1.5

# Google News RSS links are redirect wrappers, not the real article URL.
# When True, the system attempts to resolve each kept record's link to the
# real publisher URL via utils/gnews_decoder.py, which replicates the
# internal Google endpoint the interstitial page's own JS calls. This is
# reverse-engineered, undocumented behavior - it can break if Google
# changes the page format - so it is wrapped to fail closed and fall back
# to the original Google News link (which still opens fine in a browser)
# rather than ever dropping a signal. Only applied to records that already
# survived scoring/filtering, to avoid the extra network round trip on
# articles that get discarded anyway.
RESOLVE_FINAL_URLS = True
URL_RESOLVE_TIMEOUT = 8

# The same story often appears under different redirect links across the
# different query qualifiers for one company. Titles that are at least this
# similar (0-1 scale, difflib ratio) are treated as duplicates and only the
# first occurrence is kept.
TITLE_SIMILARITY_THRESHOLD = 0.85
