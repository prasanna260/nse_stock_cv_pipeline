from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import RAW_ROOT


def main():
    parser = argparse.ArgumentParser(description="Build insider trading feature summary")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    in_file = args.base_dir / "parsed" / "insider_trading_normalized.csv"
    out_file = args.base_dir / "parsed" / "insider_features.csv"

    if not in_file.exists() or in_file.stat().st_size == 0:
        pd.DataFrame().to_csv(out_file, index=False)
        return

    df = pd.read_csv(in_file)
    if df.empty:
        pd.DataFrame().to_csv(out_file, index=False)
        return

    df["filing_date"] = pd.to_datetime(df["filing_date"], errors="coerce")

    rows = []
    for symbol, grp in df.groupby("symbol"):
        buys = grp[grp["transaction_type"] == "buy"]
        sells = grp[grp["transaction_type"] == "sell"]
        rows.append(
            {
                "symbol": symbol,
                "recent_buys_count": int(len(buys)),
                "recent_sells_count": int(len(sells)),
                "latest_insider_filing_date": grp["filing_date"].max(),
            }
        )

    pd.DataFrame(rows).to_csv(out_file, index=False)


if __name__ == "__main__":
    main()
