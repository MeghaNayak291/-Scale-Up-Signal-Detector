import sys
import os
import json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone
from email.utils import format_datetime
from signals import hiring_signal
from signals.hiring_signal import detect_signals_for_company
from utils.storage import save_json

MOCK_FEEDS = {
    "TechCorp": [
        {
            "title": "TechCorp Announces Mass Hiring of 10,000+ Engineers for New Campus",
            "link": "https://example-news.com/techcorp-mass-hiring",
            "pub_date": format_datetime(datetime.now(timezone.utc)),
            "description": "TechCorp today confirmed a large scale up in engineering hiring, "
                           "with a campus drive planned across five cities.",
            "source": "Example News",
        },
        {
            "title": "TechCorp expands cafeteria menu",
            "link": "https://example-news.com/techcorp-cafeteria",
            "pub_date": format_datetime(datetime.now(timezone.utc)),
            "description": "The company added three new dishes to its cafeteria.",
            "source": "Example News",
        },
    ],
    "BuildRight Retail": [
        {
            "title": "BuildRight Retail to open 1,000+ new roles in expansion drive",
            "link": "https://example-news.com/buildright-expansion",
            "pub_date": format_datetime(datetime.now(timezone.utc)),
            "description": "BuildRight Retail announced an expansion plan with 1000+ new "
                           "roles across its stores this year.",
            "source": "Example News",
        },
    ],
    "NimbleSoft": [
        {
            "title": "NimbleSoft holds campus drive at three universities",
            "link": "https://example-news.com/nimblesoft-campus",
            "pub_date": format_datetime(datetime.now(timezone.utc)),
            "description": "NimbleSoft conducted a campus hiring drive, though exact "
                           "headcount was not disclosed.",
            "source": "Example News",
        },
    ],
}


def fake_fetch_articles_for_company(company, fetch_fn=None):
    return MOCK_FEEDS.get(company, [])


def run():
    hiring_signal.fetch_articles_for_company = fake_fetch_articles_for_company
    all_records = []
    for company in MOCK_FEEDS:
        all_records.extend(detect_signals_for_company(company, min_score=20))

    out_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "sample_output", "signals_output.json",
    )
    save_json(all_records, out_path)
    print(json.dumps(all_records, indent=2))
    print(f"\nWrote {len(all_records)} records to {out_path}")


if __name__ == "__main__":
    run()
