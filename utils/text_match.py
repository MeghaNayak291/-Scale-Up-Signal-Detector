"""
Text-matching helpers: keyword detection and numeric hiring-figure extraction.

These are pure functions with no I/O, which makes them trivial to unit test
without hitting the network.
"""

import re
from utils.config import KEYWORD_WEIGHTS, NEGATIVE_KEYWORDS, NUMERIC_TIERS

# Matches things like: 500+, 1,000+, 10000+, 1000 hires, 2,500 employees
NUMERIC_PATTERN = re.compile(
    r"(\d{1,3}(?:,\d{3})*|\d+)\s*\+?\s*(?:new\s+)?(?:hires|employees|jobs|positions|people|roles)?",
    re.IGNORECASE,
)

# A tighter pattern specifically for the "N+" shorthand the task calls out
# (500+, 1000+, 10000+), used to avoid picking up unrelated numbers like
# years or stock prices.
NUMERIC_PLUS_PATTERN = re.compile(r"(\d{1,3}(?:,\d{3})*|\d+)\s*\+")


def find_keyword_matches(text: str):
    """
    Return list of (keyword, weight) tuples found in text (case-insensitive).
    Longer/more specific phrases are checked first so that e.g. "campus
    drive" is recorded instead of being swallowed by a looser match.
    """
    if not text:
        return []

    text_lower = text.lower()
    matches = []
    # Sort by phrase length descending so multi-word phrases are matched
    # before their substrings could cause double-counting confusion.
    for phrase in sorted(KEYWORD_WEIGHTS, key=len, reverse=True):
        if phrase in text_lower:
            matches.append((phrase, KEYWORD_WEIGHTS[phrase]))
    return matches


def find_negative_matches(text: str):
    """Return list of negative/noise phrases found in text."""
    if not text:
        return []
    text_lower = text.lower()
    return [phrase for phrase in NEGATIVE_KEYWORDS if phrase in text_lower]


def find_numeric_signals(text: str):
    """
    Return list of (number:int, tier_bonus:int) for numeric hiring figures
    like '500+', '1,000+', '10000+'.

    We deliberately only trust the "N+" shorthand form for scoring bonus,
    per the task spec (500+, 1000+, 10000+). Plain numbers next to words
    like "hires" are returned too, but weighted only if they clear the
    same magnitude thresholds - this avoids treating "3 new hires" as a
    scale signal.
    """
    if not text:
        return []

    found = set()
    for match in NUMERIC_PLUS_PATTERN.finditer(text):
        raw = match.group(1).replace(",", "")
        try:
            value = int(raw)
        except ValueError:
            continue
        found.add(value)

    results = []
    for value in found:
        bonus = _tier_bonus(value)
        if bonus:
            results.append((value, bonus))
    return sorted(results, key=lambda x: x[0], reverse=True)


def _tier_bonus(value: int):
    for threshold, bonus in NUMERIC_TIERS:
        if value >= threshold:
            return bonus
    return 0
