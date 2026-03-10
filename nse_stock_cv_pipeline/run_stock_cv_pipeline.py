from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


SCRIPT_ORDER = [
    "build_stock_cv_summary.py",
    "extract_filing_inventory.py",
    "download_nse_docs.py",
    "route_documents.py",
    "build_pdf_branch_outputs.py",
    "parse_shareholding_xbrl.py",
    "normalize_shareholding_xbrl.py",
    "build_shareholding_features.py",
    "normalize_filing_metadata.py",
    "parse_financials_xbrl.py",
    "normalize_financials_xbrl.py",
    "build_financial_features.py",
    "parse_insider_trading.py",
    "build_insider_features.py",
    "build_stock_cv_master.py",
]


def run(script_dir: Path, script_name: str, base_dir: Path):
    cmd = [sys.executable, str(script_dir / script_name), "--base-dir", str(base_dir)]
    print(f"running: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(description="Run full NSE Stock CV layered pipeline")
    parser.add_argument("--base-dir", type=Path, default=Path("./nse_stock_cv_raw"))
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent

    for script in SCRIPT_ORDER:
        if args.skip_download and script == "download_nse_docs.py":
            continue
        run(script_dir, script, args.base_dir)


if __name__ == "__main__":
    main()
