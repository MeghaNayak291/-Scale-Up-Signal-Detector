"""
Output layer: writes signal records to JSON (default) or SQLite.
"""

import json
import sqlite3
from pathlib import Path


def save_json(records, path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    return path


def save_sqlite(records, db_path: str):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company TEXT,
            signal_type TEXT,
            source_url TEXT,
            matched_keywords TEXT,
            signal_score INTEGER,
            detected_at TEXT,
            reason TEXT
        )
        """
    )
    for r in records:
        cur.execute(
            """
            INSERT INTO signals
                (company, signal_type, source_url, matched_keywords,
                 signal_score, detected_at, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r["company"],
                r["signal_type"],
                r["source_url"],
                json.dumps(r["matched_keywords"]),
                r["signal_score"],
                r["detected_at"],
                r["reason"],
            ),
        )
    conn.commit()
    conn.close()
    return db_path
