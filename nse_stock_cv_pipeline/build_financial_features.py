from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import RAW_ROOT


def pct_change(curr, prev):
    if pd.isna(curr) or pd.isna(prev) or prev == 0:
        return None
    return (curr - prev) / abs(prev) * 100.0


def main():
    parser = argparse.ArgumentParser(description="Build financial feature table")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    in_file = args.base_dir / "parsed" / "financials_quarterly_normalized.csv"
    out_file = args.base_dir / "parsed" / "financial_ratios_derived.csv"

    if not in_file.exists() or in_file.stat().st_size == 0:
        pd.DataFrame().to_csv(out_file, index=False)
        return

    df = pd.read_csv(in_file)
    if df.empty:
        pd.DataFrame().to_csv(out_file, index=False)
        return

    df["period_end"] = pd.to_datetime(df["period_end"], errors="coerce")
    df = df.sort_values(["symbol", "period_end"]).reset_index(drop=True)

    rows = []
    for symbol, grp in df.groupby("symbol"):
        grp = grp.sort_values("period_end").reset_index(drop=True)
        for i, row in grp.iterrows():
            prev_q = grp.iloc[i - 1] if i > 0 else None
            prev_y = grp.iloc[i - 4] if i >= 4 else None

            out = {
                "symbol": symbol,
                "period_end": row.get("period_end"),
                "revenue": row.get("revenue"),
                "net_profit": row.get("net_profit"),
                "eps_basic": row.get("eps_basic"),
                "total_debt": row.get("total_debt"),
                "operating_cash_flow": row.get("operating_cash_flow"),
                "revenue_growth_qoq_pct": pct_change(row.get("revenue"), prev_q.get("revenue") if prev_q is not None else None),
                "revenue_growth_yoy_pct": pct_change(row.get("revenue"), prev_y.get("revenue") if prev_y is not None else None),
                "net_profit_growth_qoq_pct": pct_change(row.get("net_profit"), prev_q.get("net_profit") if prev_q is not None else None),
                "net_profit_growth_yoy_pct": pct_change(row.get("net_profit"), prev_y.get("net_profit") if prev_y is not None else None),
                "debt_to_revenue": (row.get("total_debt") / row.get("revenue")) if pd.notna(row.get("total_debt")) and pd.notna(row.get("revenue")) and row.get("revenue") not in (0, None) else None,
            }
            rows.append(out)

    pd.DataFrame(rows).to_csv(out_file, index=False)


if __name__ == "__main__":
    main()
