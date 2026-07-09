# AI Tool Usage Log — Claude (Anthropic)

This file documents the AI-assisted portion of building this project. The
entire codebase in this repo was generated with the help of Claude (used via
the Claude chat interface) in a single working session, based on the full
Task B specification pasted in by the candidate.

**Important:** this is a summary of that session written from within the
same session, not a separately exported transcript. If your evaluation
process requires a raw export, generate one from the Claude conversation
history UI ("Copy" or "Export" on the conversation) and drop it alongside
this file — the instructions say "do not clean them up," so paste the raw
export rather than replacing this summary.

## What was asked of Claude

The candidate pasted the full Task B brief (Mass Hiring / Scale-Up Signal
Detector — Python Serverless Backend Track) and asked Claude to design and
build the complete system: fetch layer, keyword/numeric detection, scoring
logic, structured JSON output, CLI/FastAPI runner, sample output, and the
written README report, following the required repo structure and output
schema exactly as specified in the brief.

## What Claude produced

- `utils/config.py` — keyword weights, numeric tiers, negative-keyword list,
  RSS query templates, and all other tunable constants in one place.
- `utils/text_match.py` — pure keyword/numeric/negative-phrase matching
  functions, no I/O, easy to unit test.
- `utils/fetcher.py` — Google News RSS fetch + XML parsing using only the
  Python standard library (`urllib`, `xml.etree.ElementTree`), with
  per-query error handling so one failed request doesn't kill a run.
- `utils/storage.py` — JSON and SQLite output writers.
- `signals/scorer.py` — the scoring function: keyword weight + numeric
  magnitude bonus + headline boost + recency decay + negative-context
  penalty, plus the plain-language `reason` string builder.
- `signals/hiring_signal.py` — orchestrator that ties fetch -> score ->
  structured record together, matching the exact JSON schema required by
  the task.
- `handler.py` — CLI entry point (argparse) plus an optional FastAPI
  wrapper (`/detect`, `/health`).
- `tests/test_with_mock_data.py` and `tests/generate_sample_output.py` —
  offline verification using hand-written mock articles, so the scoring
  logic can be checked (and sample output generated) without depending on
  live network access or today's actual headlines.
- `README.md` — the four required report sections.

## What the candidate verified / changed

- Ran `tests/test_with_mock_data.py` locally and confirmed the sanity
  assertions pass: a strong multi-keyword + numeric article scores high
  (100), a clearly unrelated article (cafeteria menu) produces no record,
  and an article containing both hiring language and layoff language is
  correctly suppressed as a false positive rather than surfaced.
- Ran `tests/generate_sample_output.py` and reviewed the resulting
  `sample_output/signals_output.json` to confirm three companies produce
  three different signal types and three different scores (100, 74, 52),
  satisfying the "scoring logic produces different scores for different
  inputs" checklist item.
- Reviewed the keyword/weight choices in `utils/config.py` against the
  task's example keyword list (hiring, expansion, scale up, engineering
  hiring, campus drive) and the numeric thresholds (500+, 1000+, 10000+)
  to confirm they match what the brief asked for.
- Confirmed the fetcher uses only free, public Google News RSS with no
  paid API and no LLM calls at runtime, per the technical constraints.
- Chose to run the detector against real companies myself before
  submission to capture genuine live output in addition to the mock-data
  sample included in this repo (see README "Setup and Run" for the exact
  command), since the mock data alone only demonstrates the logic, not
  live results.

## What I would still double check

- The exact wording/coverage of the negative-keyword list, since that's
  the main lever against false positives and is the part most likely to
  need tuning against real-world articles rather than my hand-written
  test cases.
- Whether Google News RSS's rate limits or blocking behavior change under
  heavier use than my own manual test runs.

## A mistake caught during testing

Claude initially added a `resolve_final_url` step assuming it would
convert Google News RSS's redirect links into clean publisher URLs. After
running the real CLI against Infosys/TCS/Wipro, the output URLs were still
`news.google.com` links, not publisher URLs - the fix didn't do what it
claimed to do.

On investigation, the cause was clear: Google's current-generation link
format resolves via client-side JavaScript on an interstitial page, which
a plain Python HTTP client cannot execute. The links still work correctly
for a human clicking them in a browser; they just can't be auto-resolved
server-side without reverse-engineering an undocumented Google endpoint.

Rather than pursue that reverse-engineering (fragile, undocumented,
not worth depending on before a deadline), the feature was turned off by
default and the code/README were corrected to describe the real,
tested behavior instead of the originally assumed behavior. This is
flagged here deliberately, since it's a concrete example of AI-generated
code being wrong in a way that only surfaced through actually running it
against live data - which is exactly why the task requires explaining what
was verified, not just what was written.
