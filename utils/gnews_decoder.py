"""
Best-effort decoder for Google News RSS redirect links.

Google News RSS `<link>` values look like:
    https://news.google.com/rss/articles/CBMi....?oc=5

Opening that link in a browser lands on an interstitial page whose
JavaScript calls an internal Google endpoint to fetch the real publisher
URL, then redirects there. A plain HTTP client (this system, curl,
requests) can't run that JavaScript - but it CAN call the same internal
endpoint directly, using values embedded in the interstitial page's HTML.
That's what this module does.

This is reverse-engineered from observed browser network behavior. It is
NOT an official or documented Google API, and Google can change the page
format or endpoint at any time without notice - if that happens, every
function here should fail closed (return None) rather than raise, so
calling code can fall back to the original Google News link, which always
still works for a human clicking it.
"""

import json
import re
import urllib.parse
import urllib.request
from urllib.parse import urlparse

from utils.config import USER_AGENT, URL_RESOLVE_TIMEOUT

BATCHEXECUTE_ENDPOINT = "https://news.google.com/_/DotsSplashUi/data/batchexecute"


def _extract_base64_id(url: str):
    """Pull the encoded article id out of a Google News RSS link."""
    parsed = urlparse(url)
    if parsed.hostname != "news.google.com":
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2 or parts[-2] not in ("articles", "read"):
        return None
    return parts[-1]


def _fetch_signature_and_timestamp(base64_id: str):
    """
    Load the interstitial page and pull the `data-n-a-sg` (signature) and
    `data-n-a-ts` (timestamp) attributes out of its HTML. These are the
    two values Google's own JS passes to the internal endpoint.
    """
    url = f"https://news.google.com/rss/articles/{base64_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=URL_RESOLVE_TIMEOUT) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    sig_match = re.search(r'data-n-a-sg="([^"]+)"', html)
    ts_match = re.search(r'data-n-a-ts="([^"]+)"', html)
    if not sig_match or not ts_match:
        return None
    return sig_match.group(1), ts_match.group(1)


def _call_batchexecute(base64_id: str, signature: str, timestamp: str):
    """
    Call Google's internal batchexecute RPC endpoint with the same
    payload shape the interstitial page's JS sends, and pull the decoded
    URL back out of the (deliberately obscure) response format.
    """
    inner_request = json.dumps(
        [
            "Fbv4je",
            json.dumps(
                [
                    "garturlreq",
                    [
                        ["X", "X", ["X", "X"], None, None, 1, 1, "US:en",
                         None, 1, None, None, None, None, None, 0, 1],
                        "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0,
                    ],
                    base64_id,
                    int(timestamp),
                    signature,
                ]
            ),
        ]
    )
    payload = json.dumps([[inner_request]])
    data = urllib.parse.urlencode({"f.req": payload}).encode("utf-8")

    req = urllib.request.Request(
        BATCHEXECUTE_ENDPOINT,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        },
    )
    with urllib.request.urlopen(req, timeout=URL_RESOLVE_TIMEOUT) as resp:
        body = resp.read().decode("utf-8", errors="replace")

    # Google prefixes this response with an anti-hijacking token and splits
    # it into length-prefixed chunks. We don't parse the framing precisely -
    # we just scan for the one line that contains the actual payload.
    for line in body.split("\n"):
        line = line.strip()
        if not line.startswith('[["wrb.fr"'):
            continue
        try:
            parsed = json.loads(line)
            inner_json = json.loads(parsed[0][2])
            return inner_json[1]
        except (json.JSONDecodeError, IndexError, TypeError, KeyError):
            continue
    return None


def decode_google_news_url(url: str):
    """
    Attempt to resolve a Google News RSS link to the real publisher URL.
    Returns the resolved URL string on success, or None on any failure -
    callers should treat None as "couldn't resolve, use the original link"
    rather than as an error.
    """
    try:
        base64_id = _extract_base64_id(url)
        if not base64_id:
            return None
        params = _fetch_signature_and_timestamp(base64_id)
        if not params:
            return None
        signature, timestamp = params
        return _call_batchexecute(base64_id, signature, timestamp)
    except Exception:
        return None
