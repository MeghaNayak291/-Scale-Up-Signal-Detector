"""
Scoring logic: turns keyword/numeric matches into a single 0-100 confidence
score, plus a plain-language reason string.

Design intent (see README "Scoring Logic" for the full writeup):
- Start from keyword weights (specific phrases > generic "hiring")
- Add a magnitude bonus for numeric hiring figures (500+/1000+/10000+)
- Boost if matches occur in the article TITLE, not just the body
- Discount for article age (a 6-month-old article is a weaker live signal)
- Heavily penalize / suppress if negative context (layoffs, freeze) is present
"""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from utils.config import (
    TITLE_MATCH_MULTIPLIER,
    RECENCY_FULL_CONFIDENCE_DAYS,
    RECENCY_DECAY_FLOOR_DAYS,
    RECENCY_MIN_MULTIPLIER,
    SCORE_MIN,
    SCORE_MAX,
)
from utils.text_match import find_keyword_matches, find_negative_matches, find_numeric_signals


def score_article(article: dict):
    """
    Given an article dict with title/description/pub_date/link, return a
    dict describing the scoring outcome, or None if this article should
    be suppressed entirely (strong negative signal, e.g. layoffs).

    Returned dict:
    {
        "score": int,
        "signal_type": str,
        "matched_keywords": [str, ...],
        "reason": str,
        "suppressed": bool,
    }
    """
    title = article.get("title", "") or ""
    description = article.get("description", "") or ""
    full_text = f"{title} {description}"

    negative_hits = find_negative_matches(full_text)
    keyword_hits = find_keyword_matches(full_text)
    numeric_hits = find_numeric_signals(full_text)
    title_keyword_hits = find_keyword_matches(title)

    if not keyword_hits and not numeric_hits:
        return None  # nothing relevant at all, not worth a record

    # --- base score from keywords ---
    keyword_score = sum(weight for _, weight in keyword_hits)

    # --- numeric magnitude bonus (only the single strongest tier counts,
    # to avoid inflating the score just because a figure is repeated) ---
    numeric_score = numeric_hits[0][1] if numeric_hits else 0

    raw_score = keyword_score + numeric_score

    # --- title boost: matches in the headline are much less likely to be
    # incidental mentions buried in an unrelated article ---
    if title_keyword_hits:
        raw_score *= TITLE_MATCH_MULTIPLIER

    # --- recency discount ---
    recency_multiplier = _recency_multiplier(article.get("pub_date"))
    raw_score *= recency_multiplier

    # --- negative context penalty ---
    suppressed = False
    if negative_hits:
        raw_score -= 45
        if raw_score < 20:
            suppressed = True

    final_score = int(max(SCORE_MIN, min(SCORE_MAX, round(raw_score))))

    signal_type = _classify_signal_type(keyword_hits, numeric_hits)
    matched_keywords = [k for k, _ in keyword_hits]
    if numeric_hits:
        matched_keywords.append(f"{numeric_hits[0][0]}+")
    reason = _build_reason(
        keyword_hits, numeric_hits, title_keyword_hits, negative_hits,
        recency_multiplier, final_score, suppressed,
    )

    return {
        "score": final_score,
        "signal_type": signal_type,
        "matched_keywords": matched_keywords,
        "reason": reason,
        "suppressed": suppressed,
    }


def _classify_signal_type(keyword_hits, numeric_hits):
    phrases = {k for k, _ in keyword_hits}
    if "mass hiring" in phrases:
        return "mass_hiring"
    if "engineering hiring" in phrases:
        return "engineering_hiring"
    if "campus drive" in phrases or "campus hiring" in phrases:
        return "campus_drive"
    if "scale up" in phrases or "scale-up" in phrases:
        return "scale_up"
    if numeric_hits:
        return "numeric_hiring_signal"
    if "expansion" in phrases:
        return "expansion_signal"
    return "general_hiring_mention"


def _recency_multiplier(pub_date_str):
    if not pub_date_str:
        return 1.0  # unknown date - don't penalize, we simply can't tell
    try:
        pub_dt = parsedate_to_datetime(pub_date_str)
        if pub_dt.tzinfo is None:
            pub_dt = pub_dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return 1.0

    age_days = (datetime.now(timezone.utc) - pub_dt).days
    if age_days <= RECENCY_FULL_CONFIDENCE_DAYS:
        return 1.0
    if age_days >= RECENCY_DECAY_FLOOR_DAYS:
        return RECENCY_MIN_MULTIPLIER

    # Linear decay between the "full confidence" window and the floor.
    span = RECENCY_DECAY_FLOOR_DAYS - RECENCY_FULL_CONFIDENCE_DAYS
    progressed = age_days - RECENCY_FULL_CONFIDENCE_DAYS
    decay_range = 1.0 - RECENCY_MIN_MULTIPLIER
    return 1.0 - (progressed / span) * decay_range


def _build_reason(keyword_hits, numeric_hits, title_keyword_hits,
                   negative_hits, recency_multiplier, final_score, suppressed):
    parts = []
    if keyword_hits:
        phrases = ", ".join(f"'{k}'" for k, _ in keyword_hits)
        parts.append(f"matched hiring keyword(s) {phrases}")
    if numeric_hits:
        parts.append(f"found numeric hiring figure '{numeric_hits[0][0]}+' in the text")
    if title_keyword_hits:
        parts.append("at least one keyword appeared in the headline, which raised confidence")
    if recency_multiplier < 0.95:
        parts.append(f"article age reduced confidence (recency factor {recency_multiplier:.2f})")
    if negative_hits:
        parts.append(
            f"negative/noise context detected ({', '.join(negative_hits)}), score was penalized"
        )
    if suppressed:
        parts.append("signal was suppressed as a likely false positive")

    base = "; ".join(parts) if parts else "no strong indicators found"
    return f"{base}. Final score: {final_score}."
