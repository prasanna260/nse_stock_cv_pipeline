from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from common import RAW_ROOT, iter_symbol_snapshot_dirs, load_json, parse_date_mixed, unwrap_response


INSIDER_PATTERNS = [
    r"\binsider\b",
    r"\bpit\b",
    r"promoter",
    r"regulation\s*7",
    r"trading\s*window",
]


def is_insider_event(text: str) -> bool:
    t = (text or "").lower()
    return any(re.search(p, t) for p in INSIDER_PATTERNS)


def parse_transaction_type(text: str) -> str | None:
    t = (text or "").lower()
    if "buy" in t or "acquir" in t:
        return "buy"
    if "sell" in t or "dispos" in t:
        return "sell"
    return None


def main():
    parser = argparse.ArgumentParser(description="Parse insider-trading related filings from announcements")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    rows = []

    for symbol, snap_dir in iter_symbol_snapshot_dirs(args.base_dir):
        ann_payload = load_json(snap_dir / "announcements.json", default={})
        ann_rows = unwrap_response(ann_payload)

        for r in ann_rows:
            text = " ".join(str(r.get(k, "")) for k in ["desc", "attchmntText", "attchmntFile"])
            if not is_insider_event(text):
                continue

            filing_date = parse_date_mixed(r.get("sort_date") or r.get("an_dt") or r.get("dt"))

            rows.append(
                {
                    "symbol": symbol,
                    "filing_date": filing_date.isoformat() if filing_date else None,
                    "insider_name": None,
                    "role": None,
                    "transaction_type": parse_transaction_type(text),
                    "quantity": None,
                    "value": None,
                    "price": None,
                    "mode": "announcement_attachment",
                    "is_promoter_or_director": True if "promoter" in text.lower() or "director" in text.lower() else None,
                    "attachment_url": r.get("attchmntFile"),
                    "subject": r.get("desc"),
                    "notes": r.get("attchmntText"),
                    "source_snapshot": str(snap_dir),
                }
            )

    out = pd.DataFrame(rows)
    out_dir = args.base_dir / "parsed"
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_dir / "insider_trading_normalized.csv", index=False)


if __name__ == "__main__":
    main()
