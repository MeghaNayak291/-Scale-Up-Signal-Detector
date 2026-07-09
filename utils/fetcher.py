"""
Fetching layer: pulls candidate articles about a company from Google News RSS.

Kept separate from parsing/scoring so the network call is the only thing
that needs mocking in tests, and so swapping in another free source later
(e.g. a company's own press-release RSS) only means changing this file.
"""

import time
from difflib import SequenceMatcher
from urllib.parse import quote_plus
import urllib.request
import xml.etree.ElementTree as ET

from utils.config import (
    GOOGLE_NEWS_RSS_TEMPLATE,
    QUERY_QUALIFIERS,
    MAX_ARTICLES_PER_QUERY,
    REQUEST_TIMEOUT,
    USER_AGENT,
    MAX_FETCH_RETRIES,
    RETRY_BACKOFF_SECONDS,
    URL_RESOLVE_TIMEOUT,
    TITLE_SIMILARITY_THRESHOLD,
)


def build_query_urls(company: str):
    """Build one Google News RSS URL per qualifier for a given company."""
    urls = []
    for qualifier in QUERY_QUALIFIERS:
        query = quote_plus(f"{company} {qualifier}")
        urls.append(GOOGLE_NEWS_RSS_TEMPLATE.format(query=query))
    return urls


def fetch_rss(url: str) -> str:
    """
    Fetch raw RSS XML text from a URL, retrying a couple of times with a
    short backoff first. Google News RSS occasionally returns a transient
    error or times out under normal use - a single failed attempt shouldn't
    mean we silently lose that entire query's results.

    Raises the last exception if all retries are exhausted.
    """
    last_error = None
    for attempt in range(MAX_FETCH_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 - deliberately broad, network errors vary
            last_error = exc
            if attempt < MAX_FETCH_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
    raise last_error


def resolve_final_url(url: str) -> str:
    """
    Attempt to resolve a Google News RSS link to the real publisher URL.

    Two-stage attempt:
    1. `gnews_decoder.decode_google_news_url` - replicates the internal
       Google endpoint the interstitial page's own JavaScript calls.
       This is reverse-engineered, undocumented behavior, so it's wrapped
       to fail closed rather than raise.
    2. Plain HTTP redirect-follow - works for older-style Google News
       links that still do a simple server-side redirect. Does nothing
       useful for the current "CBMi..." link format (see module docstring
       in gnews_decoder.py) but is nearly free to attempt.

    If both fail, returns the original Google News link unchanged - it
    still opens correctly for a human in a browser, so a failed resolution
    never removes an otherwise-valid signal.
    """
    from utils.gnews_decoder import decode_google_news_url

    decoded = decode_google_news_url(url)
    if decoded:
        return decoded

    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=URL_RESOLVE_TIMEOUT) as resp:
            resolved = resp.geturl()
            return resolved if resolved else url
    except Exception:
        return url


def parse_rss_items(xml_text: str):
    """
    Parse an RSS 2.0 feed into a list of dicts:
    {title, link, pubDate, description, source}
    Tolerant of missing fields - Google News RSS items are fairly
    consistent but we don't want one malformed item to kill the batch.
    """
    items = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    for item in root.findall(".//item")[:MAX_ARTICLES_PER_QUERY]:
        title = _text_or_none(item, "title")
        link = _text_or_none(item, "link")
        pub_date = _text_or_none(item, "pubDate")
        description = _text_or_none(item, "description")
        source_el = item.find("source")
        source = source_el.text if source_el is not None else None

        if not title or not link:
            continue

        items.append(
            {
                "title": title,
                "link": link,
                "pub_date": pub_date,
                "description": description or "",
                "source": source or "unknown",
            }
        )
    return items


def _text_or_none(item, tag):
    el = item.find(tag)
    return el.text.strip() if el is not None and el.text else None


def fetch_articles_for_company(company: str, fetch_fn=fetch_rss):
    """
    Fetch and parse articles for a single company across all query
    qualifiers, de-duplicated by link AND by near-identical title.

    Why both: the same underlying story frequently shows up under a
    *different* Google News redirect link in each of the three query
    qualifiers (e.g. the "hiring" search and the "mass hiring" search both
    surface the same article, wrapped in different tracking URLs). Exact
    link dedup alone misses this, so the same event could otherwise be
    scored and reported multiple times.

    `fetch_fn` is injectable so tests can pass a fake fetcher instead of
    hitting the network.
    """
    seen_links = set()
    seen_titles = []
    all_items = []

    for url in build_query_urls(company):
        try:
            xml_text = fetch_fn(url)
        except Exception as exc:  # network errors, timeouts, DNS, etc.
            # We don't want one failing query to kill the whole company
            # run - log and move on to the next qualifier/source.
            print(f"[fetcher] warning: failed to fetch {url}: {exc}")
            continue

        for item in parse_rss_items(xml_text):
            if item["link"] in seen_links:
                continue
            if _is_duplicate_title(item["title"], seen_titles):
                continue
            seen_links.add(item["link"])
            seen_titles.append(item["title"])
            all_items.append(item)

    return all_items


def _is_duplicate_title(title: str, seen_titles: list) -> bool:
    """True if `title` is near-identical to something already collected."""
    for existing in seen_titles:
        if SequenceMatcher(None, title.lower(), existing.lower()).ratio() >= TITLE_SIMILARITY_THRESHOLD:
            return True
    return False
