"""
Orchestrator: for a list of companies, fetch candidate articles, score them,
and emit structured signal records matching the required output shape:

{
  "company": "Example Corp",
  "signal_type": "your_signal_type",
  "source_url": "https://...",
  "matched_keywords": ["keyword1", "keyword2"],
  "signal_score": 82,
  "detected_at": "ISO timestamp",
  "reason": "Plain language explanation of why this was surfaced"
}
"""

from datetime import datetime, timezone

from utils.fetcher import fetch_articles_for_company, resolve_final_url
from utils.config import RESOLVE_FINAL_URLS
from signals.scorer import score_article


def detect_signals_for_company(company: str, fetch_fn=None, min_score: int = 30,
                                resolve_urls: bool = None):
    """
    Run the full pipeline for a single company: fetch -> parse -> score ->
    build signal records. Articles scoring below `min_score`, or flagged
    as suppressed false positives, are left out of the final output.

    `resolve_urls`: if True, follows Google News redirect links to the real
    publisher URL before returning each kept record. Defaults to the
    RESOLVE_FINAL_URLS config setting. This only runs for records that
    already passed scoring/filtering, so filtered-out articles never cost
    an extra network round trip.
    """
    if resolve_urls is None:
        resolve_urls = RESOLVE_FINAL_URLS

    if fetch_fn is not None:
        articles = fetch_articles_for_company(company, fetch_fn=fetch_fn)
    else:
        articles = fetch_articles_for_company(company)

    records = []
    for article in articles:
        result = score_article(article)
        if result is None or result["suppressed"]:
            continue
        if result["score"] < min_score:
            continue

        source_url = article["link"]
        if resolve_urls:
            source_url = resolve_final_url(source_url)

        records.append(
            {
                "company": company,
                "signal_type": result["signal_type"],
                "source_url": source_url,
                "matched_keywords": result["matched_keywords"],
                "signal_score": result["score"],
                "detected_at": datetime.now(timezone.utc).isoformat(),
                "reason": result["reason"],
            }
        )

    # Highest-confidence signals first.
    records.sort(key=lambda r: r["signal_score"], reverse=True)
    return records


def detect_signals(companies, fetch_fn=None, min_score: int = 30, resolve_urls: bool = None):
    """Run detection across a list of companies, return a flat list of records."""
    all_records = []
    for company in companies:
        all_records.extend(
            detect_signals_for_company(
                company, fetch_fn=fetch_fn, min_score=min_score, resolve_urls=resolve_urls
            )
        )
    return all_records
