from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from common import RAW_ROOT, iter_symbol_snapshot_dirs, load_json, safe_float, unwrap_response


def pick(*values):
    for v in values:
        if v not in (None, "", "-", "null"):
            return v
    return None


def latest_shareholding_summary(shareholding_rows: list[dict]) -> dict:
    if not shareholding_rows:
        return {}
    row = shareholding_rows[0]
    return {
        "date": row.get("date"),
        "promoter_and_group_pct": safe_float(row.get("pr_and_prgrp")),
        "public_pct": safe_float(row.get("public_val")),
        "record_id": row.get("recordId"),
        "xbrl": row.get("xbrl"),
    }


def build_symbol_summary(symbol: str, snap_dir: Path) -> dict:
    equity = load_json(snap_dir / "equityMetaInfo.json", {}) or {}
    quote = load_json(snap_dir / "quote.json", {}) or {}
    trade = load_json(snap_dir / "quote-trade_info.json", {}) or {}
    detailed = load_json(snap_dir / "getDetailedScripData.json", {}) or {}
    shareholding = load_json(snap_dir / "shareholding.json", []) or []
    announcements_payload = load_json(snap_dir / "announcements.json", {}) or {}

    info = quote.get("info", {}) if isinstance(quote, dict) else {}
    meta = quote.get("metadata", {}) if isinstance(quote, dict) else {}
    pinfo = quote.get("priceInfo", {}) if isinstance(quote, dict) else {}
    industry_info = quote.get("industryInfo", {}) if isinstance(quote, dict) else {}

    trade_info = ((trade.get("marketDeptOrderBook") or {}).get("tradeInfo") or {}) if isinstance(trade, dict) else {}

    eq_resp = {}
    if isinstance(detailed, dict) and isinstance(detailed.get("equityResponse"), list) and detailed["equityResponse"]:
        eq_resp = detailed["equityResponse"][0] or {}

    sec_info = eq_resp.get("secInfo", {}) if isinstance(eq_resp, dict) else {}

    announcements = unwrap_response(announcements_payload)
    top_ann = []
    for a in announcements[:10]:
        top_ann.append(
            {
                "date": a.get("an_dt") or a.get("sort_date") or a.get("dt"),
                "title": a.get("desc"),
                "text": a.get("attchmntText"),
                "attachment": a.get("attchmntFile"),
                "seq_id": a.get("seq_id"),
            }
        )

    summary = {
        "symbol": symbol,
        "snapshot_dir": str(snap_dir),
        "company_name": pick(info.get("companyName"), equity.get("companyName"), meta.get("companyName"), eq_resp.get("metaData", {}).get("companyName")),
        "isin": pick(info.get("isin"), meta.get("isin"), equity.get("isin"), eq_resp.get("metaData", {}).get("isinCode")),
        "industry": pick(info.get("industry"), meta.get("industry"), industry_info.get("industry"), sec_info.get("basicIndustry")),
        "sector": pick(industry_info.get("sector"), sec_info.get("sector")),
        "last_price": pick((pinfo.get("lastPrice") if isinstance(pinfo, dict) else None), eq_resp.get("metaData", {}).get("lastPrice")),
        "change_abs": pick((pinfo.get("change") if isinstance(pinfo, dict) else None), eq_resp.get("metaData", {}).get("change")),
        "change_pct": pick((pinfo.get("pChange") if isinstance(pinfo, dict) else None), eq_resp.get("metaData", {}).get("pChange")),
        "week52_high": pick((pinfo.get("weekHighLow") or {}).get("max") if isinstance(pinfo, dict) else None, eq_resp.get("priceInfo", {}).get("yearHigh")),
        "week52_low": pick((pinfo.get("weekHighLow") or {}).get("min") if isinstance(pinfo, dict) else None, eq_resp.get("priceInfo", {}).get("yearLow")),
        "market_cap": pick(trade_info.get("totalMarketCap"), eq_resp.get("tradeInfo", {}).get("totalMarketCap")),
        "pe": pick(meta.get("pdSymbolPe"), sec_info.get("pdSymbolPe")),
        "pb": None,
        "shareholding_summary": latest_shareholding_summary(shareholding if isinstance(shareholding, list) else []),
        "recent_announcements": top_ann,
    }
    return summary


def flatten_summary_for_table(summary: dict) -> dict:
    sh = summary.get("shareholding_summary", {}) or {}
    return {
        "symbol": summary.get("symbol"),
        "company_name": summary.get("company_name"),
        "isin": summary.get("isin"),
        "industry": summary.get("industry"),
        "sector": summary.get("sector"),
        "last_price": summary.get("last_price"),
        "change_abs": summary.get("change_abs"),
        "change_pct": summary.get("change_pct"),
        "week52_high": summary.get("week52_high"),
        "week52_low": summary.get("week52_low"),
        "market_cap": summary.get("market_cap"),
        "pe": summary.get("pe"),
        "pb": summary.get("pb"),
        "shareholding_date": sh.get("date"),
        "promoter_and_group_pct": sh.get("promoter_and_group_pct"),
        "public_pct": sh.get("public_pct"),
        "snapshot_dir": summary.get("snapshot_dir"),
    }


def main():
    parser = argparse.ArgumentParser(description="Build initial Stock CV summary from raw JSON")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    rows = []
    table_rows = []

    for symbol, snap_dir in iter_symbol_snapshot_dirs(args.base_dir):
        summary = build_symbol_summary(symbol, snap_dir)

        latest_dir = args.base_dir / symbol / "latest"
        latest_dir.mkdir(parents=True, exist_ok=True)
        (latest_dir / "stock_cv_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

        rows.append(summary)
        table_rows.append(flatten_summary_for_table(summary))

    df = pd.DataFrame(table_rows)
    df.to_csv(args.base_dir / "stock_cv_table.csv", index=False)


if __name__ == "__main__":
    main()
