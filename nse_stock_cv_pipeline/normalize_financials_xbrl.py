from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from common import RAW_ROOT


def pick_first_value(row: pd.Series, candidates: list[str]):
    for c in candidates:
        if c in row and pd.notna(row[c]) and str(row[c]).strip() not in {"", "-", "null"}:
            try:
                return float(str(row[c]).replace(",", ""))
            except ValueError:
                continue
    return None


def report_bucket(row: pd.Series) -> str:
    if pd.notna(row.get("period_start")) and pd.notna(row.get("period_end")):
        return "period"
    return "instant"


def main():
    parser = argparse.ArgumentParser(description="Normalize wide financial XBRL rows")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    parser.add_argument("--mapping", type=Path, default=Path(__file__).with_name("financial_mapping.json"))
    args = parser.parse_args()

    in_file = args.base_dir / "parsed" / "financials_xbrl_parsed_wide.csv"
    out_dir = args.base_dir / "parsed"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not in_file.exists() or in_file.stat().st_size == 0:
        pd.DataFrame().to_csv(out_dir / "financials_xbrl_normalized.csv", index=False)
        pd.DataFrame().to_csv(out_dir / "financials_quarterly_normalized.csv", index=False)
        pd.DataFrame().to_csv(out_dir / "financials_annual_normalized.csv", index=False)
        return

    df = pd.read_csv(in_file)
    if df.empty:
        pd.DataFrame().to_csv(out_dir / "financials_xbrl_normalized.csv", index=False)
        pd.DataFrame().to_csv(out_dir / "financials_quarterly_normalized.csv", index=False)
        pd.DataFrame().to_csv(out_dir / "financials_annual_normalized.csv", index=False)
        return

    mapping = json.loads(args.mapping.read_text(encoding="utf-8"))

    norm_rows = []
    for _, row in df.iterrows():
        out = {
            "symbol": row.get("symbol"),
            "instant": row.get("instant"),
            "period_start": row.get("period_start"),
            "period_end": row.get("period_end"),
            "dimensions": row.get("dimensions"),
            "source_file": row.get("source_file"),
        }
        for target_col, candidates in mapping.items():
            out[target_col] = pick_first_value(row, candidates)
        norm_rows.append(out)

    norm = pd.DataFrame(norm_rows)
    norm["report_bucket"] = norm.apply(report_bucket, axis=1)

    norm.to_csv(out_dir / "financials_xbrl_normalized.csv", index=False)

    quarterly = norm[norm["period_end"].notna()].copy()
    annual = quarterly[quarterly["period_end"].astype(str).str.endswith("-03-31", na=False)].copy()

    quarterly.to_csv(out_dir / "financials_quarterly_normalized.csv", index=False)
    annual.to_csv(out_dir / "financials_annual_normalized.csv", index=False)


if __name__ == "__main__":
    main()
