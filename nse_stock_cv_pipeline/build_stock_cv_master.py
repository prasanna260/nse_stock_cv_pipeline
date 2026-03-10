from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from common import RAW_ROOT, iter_symbol_snapshot_dirs, load_json


def safe_head(df: pd.DataFrame, n: int = 5) -> list[dict]:
    if df is None or df.empty:
        return []
    return df.head(n).to_dict(orient="records")


def maybe_read_csv(path: Path) -> pd.DataFrame:
    if path.exists() and path.stat().st_size > 0:
        return pd.read_csv(path)
    return pd.DataFrame()


def main():
    parser = argparse.ArgumentParser(description="Build merged per-stock CV objects and master CSV")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    parsed = args.base_dir / "parsed"
    share_bucket = maybe_read_csv(parsed / "shareholding_bucketed.csv")
    fin_feats = maybe_read_csv(parsed / "financial_ratios_derived.csv")
    insider_feats = maybe_read_csv(parsed / "insider_features.csv")
    ann = maybe_read_csv(parsed / "announcements_normalized.csv")
    actions = maybe_read_csv(parsed / "actions_normalized.csv")
    board = maybe_read_csv(parsed / "board_meetings_normalized.csv")
    inv = maybe_read_csv(parsed / "filings_inventory.csv")

    master_rows = []

    for symbol, snap_dir in iter_symbol_snapshot_dirs(args.base_dir):
        latest_summary_path = args.base_dir / symbol / "latest" / "stock_cv_summary.json"
        summary = load_json(latest_summary_path, default={}) if latest_summary_path.exists() else {}

        sh = share_bucket[share_bucket["symbol"] == symbol] if not share_bucket.empty else pd.DataFrame()
        sh_latest = sh.sort_values("date").tail(1)

        fin = fin_feats[fin_feats["symbol"] == symbol] if not fin_feats.empty else pd.DataFrame()
        fin_latest = fin.sort_values("period_end").tail(1)

        ins = insider_feats[insider_feats["symbol"] == symbol] if not insider_feats.empty else pd.DataFrame()
        ins_latest = ins.tail(1)

        sym_ann = ann[ann["symbol"] == symbol] if not ann.empty else pd.DataFrame()
        sym_actions = actions[actions["symbol"] == symbol] if not actions.empty else pd.DataFrame()
        sym_board = board[board["symbol"] == symbol] if not board.empty else pd.DataFrame()
        sym_inv = inv[inv["symbol"] == symbol] if not inv.empty else pd.DataFrame()

        stock_cv = {
            "symbol": symbol,
            "company_name": summary.get("company_name"),
            "isin": summary.get("isin"),
            "industry": summary.get("industry"),
            "market": {
                "last_price": summary.get("last_price"),
                "change_pct": summary.get("change_pct"),
                "market_cap": summary.get("market_cap"),
                "pe": summary.get("pe"),
                "pb": summary.get("pb"),
            },
            "shareholding": {
                "latest_date": sh_latest.iloc[0]["date"] if not sh_latest.empty else None,
                "promoter_pct": sh_latest.iloc[0].get("promoter_pct") if not sh_latest.empty else None,
                "fpi_pct": sh_latest.iloc[0].get("fpi_pct") if not sh_latest.empty else None,
                "dii_pct": sh_latest.iloc[0].get("dii_pct") if not sh_latest.empty else None,
                "retail_pct": sh_latest.iloc[0].get("retail_pct") if not sh_latest.empty else None,
                "corporate_pct": sh_latest.iloc[0].get("corporate_pct") if not sh_latest.empty else None,
                "trend_4q": safe_head(sh.sort_values("date", ascending=False), 4),
            },
            "financials": {
                "latest_quarter": fin_latest.iloc[0].get("period_end") if not fin_latest.empty else None,
                "revenue": fin_latest.iloc[0].get("revenue") if not fin_latest.empty else None,
                "net_profit": fin_latest.iloc[0].get("net_profit") if not fin_latest.empty else None,
                "eps": fin_latest.iloc[0].get("eps_basic") if not fin_latest.empty else None,
                "debt": fin_latest.iloc[0].get("total_debt") if not fin_latest.empty else None,
                "operating_cash_flow": fin_latest.iloc[0].get("operating_cash_flow") if not fin_latest.empty else None,
            },
            "corporate_actions": {
                "last_dividend": (
                    sym_actions[sym_actions["action_type"].str.contains("dividend", case=False, na=False)]
                    .sort_values("ex_date")
                    .tail(1)
                    .to_dict(orient="records")
                ),
                "last_split": (
                    sym_actions[sym_actions["action_type"].str.contains("split|sub-division", case=False, na=False)]
                    .sort_values("ex_date")
                    .tail(1)
                    .to_dict(orient="records")
                ),
                "last_bonus": (
                    sym_actions[sym_actions["action_type"].str.contains("bonus", case=False, na=False)]
                    .sort_values("ex_date")
                    .tail(1)
                    .to_dict(orient="records")
                ),
            },
            "governance": {
                "latest_board_meeting": (
                    sym_board.sort_values("meeting_date").tail(1).to_dict(orient="records") if not sym_board.empty else []
                ),
                "recent_announcements": safe_head(sym_ann.sort_values("announcement_date", ascending=False), 10),
            },
            "insider_trading": {
                "recent_buys": ins_latest.iloc[0].get("recent_buys_count") if not ins_latest.empty else None,
                "recent_sells": ins_latest.iloc[0].get("recent_sells_count") if not ins_latest.empty else None,
            },
            "documents": {
                "annual_reports_count": int((sym_inv["filing_family"] == "annual_reports").sum()) if not sym_inv.empty else 0,
                "shareholding_xbrl_count": int((sym_inv["filing_family"] == "shareholding_xbrl").sum()) if not sym_inv.empty else 0,
                "financial_xbrl_count": int((sym_inv["filing_family"] == "financial_xbrl").sum()) if not sym_inv.empty else 0,
                "last_filing_date": sym_inv["filing_date"].dropna().head(1).iloc[0] if not sym_inv.empty and not sym_inv["filing_date"].dropna().empty else None,
            },
        }

        latest_dir = args.base_dir / symbol / "latest"
        latest_dir.mkdir(parents=True, exist_ok=True)
        (latest_dir / "stock_cv_merged.json").write_text(
            json.dumps(stock_cv, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

        master_rows.append(
            {
                "symbol": symbol,
                "company_name": stock_cv.get("company_name"),
                "last_price": stock_cv["market"].get("last_price"),
                "change_pct": stock_cv["market"].get("change_pct"),
                "market_cap": stock_cv["market"].get("market_cap"),
                "promoter_pct": stock_cv["shareholding"].get("promoter_pct"),
                "fpi_pct": stock_cv["shareholding"].get("fpi_pct"),
                "dii_pct": stock_cv["shareholding"].get("dii_pct"),
                "retail_pct": stock_cv["shareholding"].get("retail_pct"),
                "corporate_pct": stock_cv["shareholding"].get("corporate_pct"),
                "financial_latest_quarter": stock_cv["financials"].get("latest_quarter"),
                "revenue": stock_cv["financials"].get("revenue"),
                "net_profit": stock_cv["financials"].get("net_profit"),
                "insider_recent_buys": stock_cv["insider_trading"].get("recent_buys"),
                "insider_recent_sells": stock_cv["insider_trading"].get("recent_sells"),
                "annual_reports_count": stock_cv["documents"].get("annual_reports_count"),
                "shareholding_xbrl_count": stock_cv["documents"].get("shareholding_xbrl_count"),
                "financial_xbrl_count": stock_cv["documents"].get("financial_xbrl_count"),
            }
        )

    pd.DataFrame(master_rows).to_csv(args.base_dir / "stock_cv_master.csv", index=False)


if __name__ == "__main__":
    main()
