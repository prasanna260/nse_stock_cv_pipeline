from __future__ import annotations

import argparse
import csv
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from nse import NSE

from common import (
    DEFAULT_SLEEP_SEC,
    PROTOTYPE_SYMBOLS,
    RAW_ROOT,
    configure_logging,
    dump_json,
    ensure_dirs,
    utc_stamp,
)


def load_symbols(mode: str, symbols_csv: Path | None) -> list[str]:
    if mode == "prototype":
        return PROTOTYPE_SYMBOLS.copy()

    if symbols_csv and symbols_csv.exists():
        out: list[str] = []
        with symbols_csv.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                sym = (row.get("norm_tradingsymbol") or row.get("symbol") or "").strip()
                if sym:
                    out.append(sym)
        return sorted(set(out))

    default_csv = Path("./data/nifty500_instruments_matched.csv")
    if default_csv.exists():
        return load_symbols(mode="scale", symbols_csv=default_csv)

    raise FileNotFoundError("No symbols CSV found for scale mode")


def _safe_getattr(obj: Any, method_name: str):
    try:
        return getattr(obj, method_name)
    except Exception:
        return None


def call_method_with_variants(
    nse: NSE,
    filename: str,
    method_candidates: list[str],
    call_variants: list[dict[str, Any]],
) -> tuple[bool, Any, dict[str, Any]]:
    errors = []

    for mname in method_candidates:
        method = _safe_getattr(nse, mname)
        if method is None:
            errors.append({"method": mname, "error": "method_not_found"})
            continue

        for variant in call_variants:
            args = variant.get("args", ())
            kwargs = variant.get("kwargs", {})
            try:
                data = method(*args, **kwargs)
                return True, data, {"method": mname, "args": list(args), "kwargs": kwargs}
            except Exception as exc:
                errors.append(
                    {
                        "method": mname,
                        "args": list(args),
                        "kwargs": kwargs,
                        "error": repr(exc),
                    }
                )

    return False, {"error": "all_variants_failed", "details": errors, "target_file": filename}, {}


def save_endpoint(
    nse: NSE,
    out_dir: Path,
    filename: str,
    method_candidates: list[str],
    call_variants: list[dict[str, Any]],
    logger,
    symbol: str | None = None,
):
    ok, payload, meta = call_method_with_variants(nse, filename, method_candidates, call_variants)

    wrapped = {
        "file": filename,
        "ok": ok,
        "method_meta": meta,
        "response": payload,
    }
    dump_json(out_dir / filename, wrapped)

    scope = symbol if symbol is not None else "GLOBAL"
    if ok:
        logger.info("%s | %s saved", scope, filename)
    else:
        logger.error("%s | %s failed", scope, filename)

    return ok


def build_symbol_endpoints(symbol: str, from_date: datetime, to_date: datetime):
    # List matches requested output filenames exactly.
    return [
        ("actions.json", ["actions"], [{"kwargs": {"symbol": symbol, "segment": "equities", "from_date": from_date, "to_date": to_date}}]),
        ("announcements.json", ["announcements"], [{"kwargs": {"symbol": symbol, "index": "equities", "from_date": from_date, "to_date": to_date}}]),
        ("annual_reports.json", ["annual_reports"], [{"args": (symbol,), "kwargs": {}}]),
        ("boardMeetings.json", ["boardMeetings", "board_meetings"], [{"kwargs": {"symbol": symbol, "index": "equities", "from_date": from_date, "to_date": to_date}}]),
        ("equityMetaInfo.json", ["equityMetaInfo", "equity_meta_info"], [{"args": (symbol,), "kwargs": {}}]),
        ("equityQuote.json", ["quote", "equityQuote", "equity_quote"], [{"args": (symbol,), "kwargs": {}}]),
        ("fetch_equity_historical_data.json", ["fetch_equity_historical_data"], [
            {"args": (symbol, from_date, to_date), "kwargs": {}},
            {"kwargs": {"symbol": symbol, "from_date": from_date, "to_date": to_date}},
            {"args": (symbol,), "kwargs": {"from_date": from_date, "to_date": to_date}},
        ]),
        ("fetch_historical_fno_data.json", ["fetch_historical_fno_data"], [
            {"args": (symbol, from_date, to_date), "kwargs": {}},
            {"kwargs": {"symbol": symbol, "from_date": from_date, "to_date": to_date}},
        ]),
        ("getDetailedScripData.json", ["getDetailedScripData", "get_detailed_scrip_data"], [{"args": (symbol,), "kwargs": {}}]),
        ("lookup.json", ["lookup"], [{"args": (symbol,), "kwargs": {}}, {"kwargs": {"symbol": symbol}}]),
        ("quote-trade_info.json", ["quote"], [{"args": (symbol,), "kwargs": {"section": "trade_info"}}]),
        ("quote.json", ["quote"], [{"args": (symbol,), "kwargs": {}}]),
        ("shareholding.json", ["shareholding"], [{"args": (symbol,), "kwargs": {}}]),
    ]


def build_global_endpoints(from_date: datetime, to_date: datetime):
    # nse.bulkdeals() enforces max 1-year range and uses fromdate/todate naming.
    # Use YTD to keep the latest available data while staying inside allowed range.
    bulk_from = datetime(to_date.year, 1, 1, to_date.hour, to_date.minute, to_date.second, to_date.microsecond)
    return [
        ("blockDeals.json", ["blockDeals", "block_deals"], [{"kwargs": {"from_date": from_date, "to_date": to_date}}, {"args": (), "kwargs": {}}]),
        ("bulkdeals-block_deals.json", ["bulkdeals", "bulk_deals"], [
            {"args": ("block_deals", bulk_from, to_date), "kwargs": {}},
            {"args": ("block_deals",), "kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": ("block_deals",), "kwargs": {}},
            {"args": (bulk_from, to_date), "kwargs": {}},
            {"kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": (), "kwargs": {}},
        ]),
        ("bulkdeals-bulk_deals.json", ["bulkdeals", "bulk_deals"], [
            {"args": ("bulk_deals", bulk_from, to_date), "kwargs": {}},
            {"args": ("bulk_deals",), "kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": ("bulk_deals",), "kwargs": {}},
            {"args": (bulk_from, to_date), "kwargs": {}},
            {"kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": (), "kwargs": {}},
        ]),
        ("bulkdeals-short_selling.json", ["bulkdeals", "bulk_deals"], [
            {"args": ("short_selling", bulk_from, to_date), "kwargs": {}},
            {"args": ("short_selling",), "kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": ("short_selling",), "kwargs": {}},
            {"args": (bulk_from, to_date), "kwargs": {}},
            {"kwargs": {"fromdate": bulk_from, "todate": to_date}},
            {"args": (), "kwargs": {}},
        ]),
        ("circulars.json", ["circulars"], [{"kwargs": {}}, {"kwargs": {"from_date": from_date, "to_date": to_date}}]),
        ("listCurrentIPO.json", ["listCurrentIPO", "list_current_ipo"], [{"kwargs": {}}]),
        ("listEquityStocksByIndex.json", ["listEquityStocksByIndex", "list_equity_stocks_by_index"], [{"args": ("NIFTY 500",), "kwargs": {}}, {"kwargs": {"index": "NIFTY 500"}}]),
        ("listEtf.json", ["listEtf", "list_etf"], [{"kwargs": {}}]),
        ("listIndices.json", ["listIndices", "list_indices"], [{"kwargs": {}}]),
        ("listPastIPO.json", ["listPastIPO", "list_past_ipo"], [{"kwargs": {}}]),
        ("listSgb.json", ["listSgb", "list_sgb"], [{"kwargs": {}}]),
        ("listSme.json", ["listSme", "list_sme"], [{"kwargs": {}}]),
        ("listUpcomingIPO.json", ["listUpcomingIPO", "list_upcoming_ipo"], [{"kwargs": {}}]),
    ]


def ingest_symbol(nse: NSE, symbol: str, lookback_days: int, sleep_sec: float, logger):
    run_ts = utc_stamp()
    snap_dir = RAW_ROOT / symbol / run_ts
    snap_dir.mkdir(parents=True, exist_ok=True)

    result = {
        "symbol": symbol,
        "snapshot_dir": str(snap_dir),
        "ok": True,
        "saved_files": [],
        "errors": [],
    }

    to_date = datetime.now()
    from_date = to_date - timedelta(days=lookback_days)

    for filename, methods, variants in build_symbol_endpoints(symbol, from_date, to_date):
        ok = save_endpoint(
            nse=nse,
            out_dir=snap_dir,
            filename=filename,
            method_candidates=methods,
            call_variants=variants,
            logger=logger,
            symbol=symbol,
        )
        result["saved_files"].append(filename)
        if not ok:
            result["ok"] = False
            result["errors"].append({"file": filename, "error": "failed"})
        time.sleep(sleep_sec)

    return result


def ingest_global_once(nse: NSE, lookback_days: int, sleep_sec: float, logger) -> dict[str, Any]:
    run_ts = utc_stamp()
    gdir = RAW_ROOT / "_GLOBAL" / run_ts
    gdir.mkdir(parents=True, exist_ok=True)

    to_date = datetime.now()
    from_date = to_date - timedelta(days=lookback_days)

    out = {"snapshot_dir": str(gdir), "ok": True, "saved_files": [], "errors": []}

    for filename, methods, variants in build_global_endpoints(from_date, to_date):
        ok = save_endpoint(
            nse=nse,
            out_dir=gdir,
            filename=filename,
            method_candidates=methods,
            call_variants=variants,
            logger=logger,
            symbol=None,
        )
        out["saved_files"].append(filename)
        if not ok:
            out["ok"] = False
            out["errors"].append({"file": filename, "error": "failed"})
        time.sleep(sleep_sec)

    return out


def main():
    parser = argparse.ArgumentParser(description="NSE Stock CV raw JSON downloader")
    parser.add_argument("--mode", choices=["prototype", "scale"], default="prototype")
    parser.add_argument("--symbols-csv", type=Path, default=None)
    parser.add_argument("--lookback-days", type=int, default=365 * 5)
    parser.add_argument("--sleep-sec", type=float, default=DEFAULT_SLEEP_SEC)
    parser.add_argument("--skip-global", action="store_true")
    args = parser.parse_args()

    logger = configure_logging("nse_stock_cv_downloader_v2")
    ensure_dirs()

    symbols = load_symbols(args.mode, args.symbols_csv)
    if not symbols:
        raise RuntimeError("No symbols found to ingest")

    symbols_master_path = RAW_ROOT / "symbols_master.csv"
    symbols_master_path.write_text("symbol\n" + "\n".join(symbols), encoding="utf-8")
    logger.info("symbols loaded: %s", len(symbols))

    run_summary = {
        "run_timestamp": utc_stamp(),
        "mode": args.mode,
        "lookback_days": args.lookback_days,
        "symbols_count": len(symbols),
        "global": None,
        "items": [],
    }

    with NSE(download_folder=str(RAW_ROOT), server=False) as nse:
        if not args.skip_global:
            run_summary["global"] = ingest_global_once(
                nse=nse,
                lookback_days=args.lookback_days,
                sleep_sec=args.sleep_sec,
                logger=logger,
            )

        for idx, symbol in enumerate(symbols, start=1):
            logger.info("[%s/%s] ingesting %s", idx, len(symbols), symbol)
            item = ingest_symbol(
                nse=nse,
                symbol=symbol,
                lookback_days=args.lookback_days,
                sleep_sec=args.sleep_sec,
                logger=logger,
            )
            run_summary["items"].append(item)

    out_summary = RAW_ROOT / f"RUN_SUMMARY_{utc_stamp()}.json"
    dump_json(out_summary, run_summary)
    logger.info("run complete: %s", out_summary)


if __name__ == "__main__":
    main()
