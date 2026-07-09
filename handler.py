"""
Entry point for the signal detector.

Two ways to run it:

1. CLI (no dependencies beyond requirements.txt):
   python handler.py --companies "Infosys,TCS,Wipro" --output signals_output.json

2. Lightweight FastAPI wrapper (optional, for local API-style access):
   uvicorn handler:app --reload
   then POST /detect  with body {"companies": ["Infosys", "TCS"]}
"""

import argparse
import json
import sys

from signals.hiring_signal import detect_signals
from utils.storage import save_json, save_sqlite


def run_cli():
    parser = argparse.ArgumentParser(description="Mass hiring / scale-up signal detector")
    parser.add_argument(
        "--companies",
        required=True,
        help="Comma-separated list of company names, e.g. 'Infosys,TCS,Wipro'",
    )
    parser.add_argument(
        "--output",
        default="sample_output/signals_output.json",
        help="Path to write JSON output (default: sample_output/signals_output.json)",
    )
    parser.add_argument(
        "--sqlite",
        default=None,
        help="Optional path to also write results into a SQLite DB",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=30,
        help="Minimum signal_score required to keep a record (default: 30)",
    )
    parser.add_argument(
        "--no-resolve-urls",
        action="store_true",
        help="Skip following Google News redirect links to real publisher URLs "
             "(faster, but source_url will be a Google News tracking link)",
    )
    args = parser.parse_args()

    companies = [c.strip() for c in args.companies.split(",") if c.strip()]
    if not companies:
        print("No valid companies provided.", file=sys.stderr)
        sys.exit(1)

    print(f"Running signal detection for: {companies}")
    records = detect_signals(
        companies, min_score=args.min_score, resolve_urls=not args.no_resolve_urls
    )
    print(f"Detected {len(records)} signal record(s).")

    save_json(records, args.output)
    print(f"JSON output written to: {args.output}")

    if args.sqlite:
        save_sqlite(records, args.sqlite)
        print(f"SQLite output written to: {args.sqlite}")

    print(json.dumps(records[:3], indent=2))


# --- Optional FastAPI wrapper ---------------------------------------------
try:
    from fastapi import FastAPI
    from pydantic import BaseModel

    app = FastAPI(title="Mass Hiring Signal Detector")

    class DetectRequest(BaseModel):
        companies: list[str]
        min_score: int = 30

    @app.post("/detect")
    def detect(req: DetectRequest):
        records = detect_signals(req.companies, min_score=req.min_score)
        return {"count": len(records), "signals": records}

    @app.get("/health")
    def health():
        return {"status": "ok"}

except ImportError:
    # FastAPI is optional - the CLI still works without it.
    app = None


if __name__ == "__main__":
    run_cli()
