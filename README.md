# Mass Hiring / Scale-Up Signal Detector

A small serverless-style Python system that scans public news for signs a
company is entering a large hiring phase (mass hiring, engineering hiring,
campus drives, scale-ups) and outputs structured, scored signal records.

## Setup and Run

Requires Python 3.9+.

```bash
# 1. Clone the repo and enter it
git clone <your-repo-url>
cd your-repo

# 2. (Recommended) create a virtual environment
python3 -m venv venv
source venv/bin/activate     # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the detector against a list of companies (comma-separated)
python handler.py --companies "Infosys,TCS,Wipro" --output sample_output/signals_output.json

# Optional: also write to SQLite
python handler.py --companies "Infosys,TCS" --sqlite sample_output/signals.db

# --no-resolve-urls is a no-op today since URL resolution is off by
# default (see Data Ingestion Approach below for why) - flag kept for
# forward-compatibility if resolution is ever re-enabled

# Optional: run the FastAPI wrapper instead of the CLI
uvicorn handler:app --reload
# then: POST http://127.0.0.1:8000/detect   body: {"companies": ["Infosys", "TCS"]}
```

The `requests` library is intentionally not used — the fetcher relies on
`urllib` and `xml.etree.ElementTree` from the standard library, so the core
detector runs with **zero external dependencies**. FastAPI/uvicorn/pydantic
are only needed if you want the optional HTTP wrapper.

### Running without network access (offline verification)

Because live news content changes constantly and can't be guaranteed at
grading time, there's also a mock-data test that runs the real scoring
pipeline against fixed, hand-written sample articles, so the logic itself
can be verified without depending on the internet or on today's headlines:

```bash
python tests/test_with_mock_data.py
python tests/generate_sample_output.py   # regenerates sample_output/signals_output.json
```

`sample_output/signals_output.json` in this repo was produced by
`tests/generate_sample_output.py`, not by a live run, so the reviewer can see
example output immediately without needing internet access. Running
`handler.py` with real company names hits live Google News RSS and will
produce different, real results.

## Data Ingestion Approach

I used **Google News RSS** (`https://news.google.com/rss/search?q=...`) as
the only data source, for a few reasons:

- It's free, requires no API key, and is not rate-limited the way scraping
  individual news sites or careers pages would be.
- It already aggregates across hundreds of outlets, so I get breadth
  (business press, regional papers, HR trade publications) without writing
  a scraper per site.
- It returns clean, structured RSS/XML (title, link, pubDate, description,
  source), which is far more reliable to parse than arbitrary HTML from
  press-release pages or careers sites, which vary wildly in structure and
  often require JavaScript to render.

I did **not** use company careers pages or press releases directly, even
though they're allowed, because:
- Careers pages tell you a company is hiring in general, not that it just
  *announced* a mass-hiring event — which is the actual signal Vikaas.ai
  cares about (a trigger event, not a steady state).
- Press release pages have no consistent format across companies, so
  parsing them reliably would need per-company scrapers, which doesn't
  scale to "a list of target companies" the way a single RSS query does.

**Query construction:** for each company, I query Google News RSS three
times with different qualifiers appended (`hiring`, `mass hiring`,
`expansion jobs`) rather than one generic query. This was a deliberate
choice to pre-filter at the source instead of pulling everything ever
written about a company and filtering client-side — a plain
`"Infosys"` search returns mostly irrelevant business/financial news.

**What I worked around:**
- Google News RSS `pubDate` is in RFC 822 format, not ISO — I parse it with
  `email.utils.parsedate_to_datetime` rather than assuming a format.
- Some RSS items omit `source` or have malformed dates — the parser skips
  or defaults these instead of crashing the whole batch.
- Duplicate articles: the same story often shows up in more than one of the
  three qualifier queries (or via syndication), each time under a
  *different* Google News redirect link. Deduping on exact `link` alone
  missed these, so results are now also deduped on near-identical article
  titles (`difflib.SequenceMatcher`, 0.85 similarity threshold) before
  scoring — otherwise the same real-world hiring event could be reported
  as two or three separate "signals."
- **Redirect links, not real article URLs (known limitation):** every
  `<link>` Google News RSS returns is a Google redirect wrapper, not the
  publisher's actual page. I initially tried to auto-resolve these to the
  real publisher URL server-side, but confirmed in testing that Google's
  current-generation link format resolves via **client-side JavaScript**
  on an interstitial page - a plain HTTP client (this system, `curl`,
  `requests`, anything without a JS engine) cannot execute that, so an
  automated fetch just bounces between `google.com` URLs and never
  reaches the publisher. The link still opens correctly for a human in an
  actual browser, so `source_url` in the output is fully usable, just not
  server-side "clean." The attempt is still in the code
  (`utils/fetcher.py: resolve_final_url`) but disabled by default
  (`RESOLVE_FINAL_URLS = False` in `utils/config.py`), since enabling it
  adds a network round trip per record for no real benefit. A true fix
  would mean reverse-engineering Google's undocumented internal endpoint
  the interstitial page calls - deliberately not done here, since that's
  unstable, undocumented behavior not worth depending on for a graded
  system.
- **Transient fetch failures:** Google News RSS occasionally times out or
  briefly rate-limits under normal use. `fetch_rss` retries up to 2 times
  with a short backoff before giving up on a query, so one flaky request
  doesn't silently drop a whole qualifier's worth of results.

## Scoring Logic

Every article that has at least one keyword or numeric match is scored on
a 0–100 scale, built from these layers:

1. **Keyword weight** — specific, multi-word phrases (`mass hiring`,
   `engineering hiring`, `campus drive`, `scale up`) score much higher
   (24–30 points) than the bare word `hiring` (8 points), because generic
   "hiring" mentions are extremely common and mostly noise (a single job
   posting, "hiring a lawyer", etc.). Multiple distinct keyword categories
   in the same article stack, since that's a stronger real-world signal
   than one keyword alone.

2. **Numeric magnitude bonus** — figures like `500+`, `1,000+`, `10000+`
   add a further 15–35 points depending on scale, since "1000+ hires" is a
   fundamentally stronger and more specific claim than the word "hiring"
   on its own. Only the single largest qualifying figure counts, so a
   repeated number doesn't artificially inflate the score.

3. **Headline boost (×1.3)** — if a keyword shows up in the article
   *title*, not just the body text, the combined keyword+numeric score is
   multiplied up. A hiring keyword in the headline is far less likely to
   be an incidental one-line mention buried in an otherwise unrelated
   article.

4. **Recency discount** — articles are scored at full confidence for 14
   days, then linearly decay down to a 0.6× floor by 180 days old. A
   "hiring 1,000 people" claim from eight months ago is a weaker live
   signal for outreach timing than the same claim from this week, even
   though it's still worth surfacing.

5. **Negative-context penalty** — if the same article also contains
   phrases like `layoffs`, `hiring freeze`, `job cuts`, or `downsizing`,
   45 points are subtracted, and if the result drops below 20 the record
   is suppressed entirely rather than surfaced. This directly targets the
   most common false-positive pattern: articles about a company *reducing*
   headcount that still contain the word "hiring" (e.g. "hiring freeze
   amid layoffs of 500+ staff").

**What a score roughly means:**
- **80–100:** multiple strong keyword categories and/or a large numeric
  figure, often in the headline, recent. High confidence this is a real,
  current mass-hiring trigger worth acting on.
- **50–79:** a solid single signal (e.g. a specific numeric figure, or a
  strong keyword like "campus drive") but without multiple corroborating
  indicators. Worth a human glance before outreach.
- **30–49:** a real keyword match but weak on its own (e.g. only the
  generic word "hiring", or an older article) — borderline, kept in
  output but flagged as lower confidence by its score.
- **Below 30 (or suppressed):** filtered out of the default output
  entirely (`--min-score`, default 30) as more likely noise than signal.

**What the score cannot capture:**
- Whether the hiring is actually happening *now* versus being a stale
  announcement that was later scaled back or cancelled — the scorer has
  no way to verify follow-through, only that it was reported.
- Whether the company already has interview infrastructure in place (which
  would change how useful the signal actually is to Vikaas.ai) — that's
  business context outside what news text can tell you.
- Sarcasm, satire, or opinion pieces using hiring language rhetorically
  (e.g. "the industry's so-called 'mass hiring' spree is mostly PR") — the
  detector matches text patterns, not intent or tone.
- Translation/regional phrasing differences — the keyword list is
  English-only and tuned to how Indian and US business press typically
  phrase these announcements; hiring news in other phrasings would be
  missed.

## Assumptions and Limitations

**Assumptions made:**
- Google News RSS surfaces a representative enough sample of coverage for
  a given company within a reasonable number of queries (I used 3
  qualifiers per company); it isn't exhaustive, and paywalled or
  region-locked outlets may under-report in the feed.
- The keyword list (hiring, expansion, scale up, engineering hiring,
  campus drive, etc.) is a reasonable proxy for "a company entering a
  large hiring phase" as described in the task. A different HR/recruiting
  vocabulary (e.g. "talent acquisition surge", "headcount growth") would
  currently be missed, since the list isn't exhaustive.
- English-language phrasing conventions from Indian/US business press were
  assumed; this would need adjustment for other markets or languages.
- `pubDate` from Google News RSS reasonably approximates when the
  underlying story was published, though RSS aggregators occasionally
  re-timestamp syndicated content.

**What the system gets wrong (known false positives/negatives):**
- A company could run a genuine, large campus drive that a headline
  describes only as "X visits colleges" with no numeric figure and no
  matched keyword phrase — this would be missed entirely (false negative),
  since detection is keyword/numeric-pattern based, not semantic.
- Satirical, opinion, or retrospective ("last year's mass hiring push
  backfired") articles can still slip through if they don't contain the
  negative-keyword list, since the scorer doesn't understand tense or tone
  (false positive risk, partially mitigated but not eliminated by the
  negative-keyword and recency logic).
- Numeric detection is regex-based on the literal `N+` shorthand pattern;
  figures spelled out in words ("ten thousand new hires") are not caught.
- Company name collisions: a common company name (e.g. a generic word) could
  pull in unrelated articles; this isn't disambiguated against a company ID
  or domain, only the plain text name passed in.

**What I would fix first with more time:**
1. Add a lightweight second-pass check for negation/tense around matched
   keywords (e.g. distinguishing "plans to hire" from "hired last year")
   instead of only a fixed negative-keyword list.
2. Pull each article's canonical URL (Google News RSS links are often
   redirect URLs) and dedupe by canonical source, not just the redirect
   link, since the same underlying story can appear as multiple distinct
   links.
3. Add a second free source — company press-release RSS feeds where
   available — to cross-validate signals instead of relying on Google News
   alone, and use agreement across sources as an additional score input.
4. Expand the keyword list based on a review of actual mass-hiring
   announcements over the past year, rather than the task's example list,
   to reduce both false negatives and false positives.
5. Persist previously-seen signals (e.g. in the SQLite output) so re-runs
   can report *new* signals only, instead of re-surfacing the same
   announcement every run.

## Project Structure

```
your-repo/
├── README.md                     ← this file
├── ai-tool-usage-log/            ← AI tool usage log
├── signals/
│   ├── hiring_signal.py          ← orchestrates fetch -> score -> record
│   └── scorer.py                 ← scoring logic (keywords, numeric, recency, noise)
├── utils/
│   ├── config.py                 ← keyword weights, thresholds, RSS templates
│   ├── fetcher.py                ← Google News RSS fetch + XML parsing
│   ├── text_match.py             ← keyword/numeric/negative phrase detection
│   └── storage.py                ← JSON / SQLite output writers
├── tests/
│   ├── test_with_mock_data.py    ← offline sanity test (no network needed)
│   └── generate_sample_output.py ← regenerates sample_output/signals_output.json
├── sample_output/
│   └── signals_output.json       ← example output (from mock data, see note above)
├── handler.py                    ← CLI runner + optional FastAPI wrapper
└── requirements.txt
```
