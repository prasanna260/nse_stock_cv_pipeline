from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import RAW_ROOT, iter_symbol_snapshot_dirs, load_json, unwrap_response


def normalize_annual_reports(base_dir: Path):
    rows = []
    for symbol, snap in iter_symbol_snapshot_dirs(base_dir):
        payload = load_json(snap / "annual_reports.json", default={})
        for rec in unwrap_response(payload):
            rows.append(
                {
                    "symbol": symbol,
                    "company_name": rec.get("companyName"),
                    "from_year": rec.get("fromYr"),
                    "to_year": rec.get("toYr"),
                    "submission_type": rec.get("submission_type"),
                    "broadcast_datetime": rec.get("broadcast_dttm"),
                    "dissemination_datetime": rec.get("disseminationDateTime"),
                    "file_url": rec.get("fileName"),
                    "local_path": None,
                    "extension": Path(str(rec.get("fileName") or "")).suffix.lower(),
                    "snapshot_dir": str(snap),
                }
            )
    return pd.DataFrame(rows)


def normalize_announcements(base_dir: Path):
    rows = []
    for symbol, snap in iter_symbol_snapshot_dirs(base_dir):
        payload = load_json(snap / "announcements.json", default={})
        for rec in unwrap_response(payload):
            url = rec.get("attchmntFile")
            ext = Path(str(url or "")).suffix.lower()
            rows.append(
                {
                    "symbol": symbol,
                    "announcement_date": rec.get("sort_date") or rec.get("an_dt"),
                    "subject": rec.get("desc"),
                    "category": rec.get("desc"),
                    "subcategory": None,
                    "attachment_url": url,
                    "local_path": None,
                    "whether_xbrl": bool(rec.get("hasXbrl")) or "xbrl" in str(url).lower(),
                    "whether_pdf": ext == ".pdf",
                    "whether_zip": ext == ".zip",
                    "source_snapshot": str(snap),
                    "text": rec.get("attchmntText"),
                }
            )
    return pd.DataFrame(rows)


def normalize_actions(base_dir: Path):
    rows = []
    for symbol, snap in iter_symbol_snapshot_dirs(base_dir):
        payload = load_json(snap / "actions.json", default={})
        for rec in unwrap_response(payload):
            rows.append(
                {
                    "symbol": symbol,
                    "action_type": rec.get("subject"),
                    "ex_date": rec.get("exDate"),
                    "record_date": rec.get("recDate"),
                    "description": rec.get("subject"),
                    "ratio_or_amount": None,
                    "source": str(snap / "actions.json"),
                }
            )
    return pd.DataFrame(rows)


def normalize_board_meetings(base_dir: Path):
    rows = []
    for symbol, snap in iter_symbol_snapshot_dirs(base_dir):
        payload = load_json(snap / "boardMeetings.json", default={})
        for rec in unwrap_response(payload):
            rows.append(
                {
                    "symbol": symbol,
                    "meeting_date": rec.get("bm_date"),
                    "purpose": rec.get("bm_purpose"),
                    "filing_date": rec.get("bm_timestamp"),
                    "attachment_url": rec.get("attachment"),
                    "outcome_reference": rec.get("bm_desc"),
                    "ixbrl_url": rec.get("ixbrl"),
                    "source_snapshot": str(snap),
                }
            )
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description="Normalize non-XBRL filing metadata tables")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    out_dir = args.base_dir / "parsed"
    out_dir.mkdir(parents=True, exist_ok=True)

    normalize_annual_reports(args.base_dir).to_csv(out_dir / "annual_reports_inventory.csv", index=False)
    normalize_announcements(args.base_dir).to_csv(out_dir / "announcements_normalized.csv", index=False)
    normalize_actions(args.base_dir).to_csv(out_dir / "actions_normalized.csv", index=False)
    normalize_board_meetings(args.base_dir).to_csv(out_dir / "board_meetings_normalized.csv", index=False)


if __name__ == "__main__":
    main()
