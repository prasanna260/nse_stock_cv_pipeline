from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from common import (
    PARSED_DIR,
    RAW_ROOT,
    classify_filing_family,
    detect_doc_type,
    is_valid_url,
    load_json,
    unwrap_response,
)


URL_KEYS = [
    "fileName",
    "xbrl",
    "attachment",
    "attchmntFile",
    "attchmntUrl",
    "file_url",
    "url",
    "ixbrl",
]


def extract_urls_from_row(row: dict[str, Any]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    for key in URL_KEYS:
        val = row.get(key)
        if is_valid_url(val):
            found.append((key, str(val)))

    for key, val in row.items():
        if key in URL_KEYS or not isinstance(val, str):
            continue
        if val.startswith("http://") or val.startswith("https://"):
            found.append((key, val))

    seen = set()
    uniq = []
    for k, u in found:
        t = (k, u)
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq


def source_records_for_json(payload: Any) -> list[dict[str, Any]]:
    # Standard wrapped payload from downloader: {ok, response, ...}
    if isinstance(payload, dict) and "response" in payload:
        payload = payload.get("response")

    # Normal list/dict variants used by NSE endpoints
    records = unwrap_response(payload)
    if records:
        return records

    if isinstance(payload, dict):
        # Fallback to treating a single dict as one record if it has potential URLs.
        if any(is_valid_url(v) for v in payload.values() if isinstance(v, str)):
            return [payload]

    return []


def row_filing_date(row: dict[str, Any]) -> Any:
    for key in [
        "date",
        "submissionDate",
        "broadcastDate",
        "an_dt",
        "sort_date",
        "bm_date",
        "bm_timestamp",
        "exDate",
        "recDate",
        "broadcast_dttm",
        "disseminationDateTime",
        "dt",
    ]:
        if row.get(key) not in (None, "", "-"):
            return row.get(key)
    return None


def row_record_id(row: dict[str, Any]) -> Any:
    for key in ["recordId", "seq_id", "dt", "bm_timestamp", "symbol", "id"]:
        if row.get(key) not in (None, "", "-"):
            return row.get(key)
    return None


def extract_inventory(base_dir: Path = RAW_ROOT) -> pd.DataFrame:
    inventory_rows: list[dict[str, Any]] = []

    for symbol_dir in sorted(p for p in base_dir.iterdir() if p.is_dir() and p.name not in {"parsed", "logs", "_GLOBAL"}):
        symbol = symbol_dir.name
        for snap_dir in sorted(d for d in symbol_dir.iterdir() if d.is_dir() and d.name != "latest"):
            snapshot_ts = snap_dir.name

            for source_path in sorted(snap_dir.glob("*.json")):
                source = source_path.name
                payload = load_json(source_path, default={})
                records = source_records_for_json(payload)

                for row in records:
                    urls = extract_urls_from_row(row)
                    for url_key, url in urls:
                        family = classify_filing_family(source, row, url)
                        doc_type = detect_doc_type(url)

                        inventory_rows.append(
                            {
                                "symbol": symbol,
                                "snapshot_ts": snapshot_ts,
                                "snapshot_dir": str(snap_dir),
                                "source_json": source,
                                "filing_family": family,
                                "filing_date": row_filing_date(row),
                                "record_id": row_record_id(row),
                                "url_key": url_key,
                                "document_url": url,
                                "document_type": doc_type,
                                "source_row_json": json.dumps(row, ensure_ascii=False, default=str),
                            }
                        )

    # Also scan global snapshots for document links.
    global_root = base_dir / "_GLOBAL"
    if global_root.exists():
        for snap_dir in sorted(d for d in global_root.iterdir() if d.is_dir()):
            for source_path in sorted(snap_dir.glob("*.json")):
                source = source_path.name
                payload = load_json(source_path, default={})
                records = source_records_for_json(payload)

                for row in records:
                    urls = extract_urls_from_row(row)
                    for url_key, url in urls:
                        family = classify_filing_family(source, row, url)
                        doc_type = detect_doc_type(url)

                        inventory_rows.append(
                            {
                                "symbol": "_GLOBAL",
                                "snapshot_ts": snap_dir.name,
                                "snapshot_dir": str(snap_dir),
                                "source_json": source,
                                "filing_family": family,
                                "filing_date": row_filing_date(row),
                                "record_id": row_record_id(row),
                                "url_key": url_key,
                                "document_url": url,
                                "document_type": doc_type,
                                "source_row_json": json.dumps(row, ensure_ascii=False, default=str),
                            }
                        )

    df = pd.DataFrame(inventory_rows)
    if df.empty:
        return df

    df = df.drop_duplicates(subset=["symbol", "snapshot_ts", "source_json", "url_key", "document_url"])
    return df.sort_values(["symbol", "snapshot_ts", "source_json", "document_url"]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description="Extract filing inventory from raw NSE JSONs")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    df = extract_inventory(args.base_dir)
    out = PARSED_DIR / "filings_inventory.csv"
    df.to_csv(out, index=False)


if __name__ == "__main__":
    main()
