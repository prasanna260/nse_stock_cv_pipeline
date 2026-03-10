from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import (
    DEFAULT_SLEEP_SEC,
    PARSED_DIR,
    RAW_ROOT,
    deterministic_filename,
    make_session,
    request_with_retries,
)


FAMILY_DIR_MAP = {
    "shareholding_xbrl": "shareholding_xbrl",
    "annual_reports": "annual_reports",
    "announcements": "announcements",
    "actions": "actions",
    "board_meetings": "board_meetings",
    "insider_trading": "insider_trading",
    "financial_xbrl": "financial_xbrl",
    "misc": "misc",
}


def should_skip_existing(local_path: Path) -> bool:
    return local_path.exists() and local_path.stat().st_size > 0


def main():
    parser = argparse.ArgumentParser(description="Download NSE filing documents from extracted inventory")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    parser.add_argument("--inventory", type=Path, default=PARSED_DIR / "filings_inventory.csv")
    parser.add_argument("--sleep-sec", type=float, default=DEFAULT_SLEEP_SEC)
    args = parser.parse_args()

    if not args.inventory.exists():
        raise FileNotFoundError(f"Inventory not found: {args.inventory}")

    inv = pd.read_csv(args.inventory)
    if inv.empty:
        (PARSED_DIR / "document_download_log.csv").write_text("", encoding="utf-8")
        return

    session = make_session()
    log_rows: list[dict] = []

    for _, row in inv.iterrows():
        symbol = str(row.get("symbol"))
        snapshot_ts = str(row.get("snapshot_ts"))
        family = str(row.get("filing_family") or "misc")
        url = str(row.get("document_url"))

        family_dir = FAMILY_DIR_MAP.get(family, "misc")
        snap_dir = args.base_dir / symbol / snapshot_ts
        out_dir = snap_dir / "downloaded" / family_dir

        filename = deterministic_filename(
            url=url,
            record_date=row.get("filing_date"),
            record_id=row.get("record_id"),
        )
        local_path = out_dir / filename

        if should_skip_existing(local_path):
            log_rows.append(
                {
                    "symbol": symbol,
                    "snapshot_ts": snapshot_ts,
                    "filing_family": family,
                    "document_url": url,
                    "local_path": str(local_path),
                    "status": "skipped_exists",
                    "error": None,
                }
            )
            continue

        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            response = request_with_retries(session, "GET", url)
            local_path.write_bytes(response.content)
            status = "downloaded"
            err = None
        except Exception as exc:  # pragma: no cover - network dependent
            status = "failed"
            err = repr(exc)

        log_rows.append(
            {
                "symbol": symbol,
                "snapshot_ts": snapshot_ts,
                "filing_family": family,
                "document_url": url,
                "local_path": str(local_path),
                "status": status,
                "error": err,
            }
        )

        if args.sleep_sec > 0:
            import time

            time.sleep(args.sleep_sec)

    pd.DataFrame(log_rows).to_csv(PARSED_DIR / "document_download_log.csv", index=False)


if __name__ == "__main__":
    main()
