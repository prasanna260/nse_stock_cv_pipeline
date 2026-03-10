from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from common import RAW_ROOT


def run(script_dir: Path, script: str, base_dir: Path):
    cmd = [sys.executable, str(script_dir / script), "--base-dir", str(base_dir)]
    print("running:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def run_zip_branch(script_dir: Path, base_dir: Path):
    run(script_dir, "extract_filing_inventory.py", base_dir)
    run(script_dir, "download_nse_docs.py", base_dir)
    run(script_dir, "route_documents.py", base_dir)


def run_pdf_branch(script_dir: Path, base_dir: Path):
    # Requires routed inventory; create it if absent.
    routed = base_dir / "parsed" / "filings_inventory_routed.csv"
    if not routed.exists():
        run_zip_branch(script_dir, base_dir)
    run(script_dir, "build_pdf_branch_outputs.py", base_dir)


def run_xml_branch(script_dir: Path, base_dir: Path):
    # Requires routed inventory for zip-extracted XMLs.
    routed = base_dir / "parsed" / "filings_inventory_routed.csv"
    if not routed.exists():
        run_zip_branch(script_dir, base_dir)

    run(script_dir, "parse_shareholding_xbrl.py", base_dir)
    run(script_dir, "normalize_shareholding_xbrl.py", base_dir)
    run(script_dir, "build_shareholding_features.py", base_dir)

    run(script_dir, "parse_financials_xbrl.py", base_dir)
    run(script_dir, "normalize_financials_xbrl.py", base_dir)
    run(script_dir, "build_financial_features.py", base_dir)


def main():
    parser = argparse.ArgumentParser(description="Run document processing branch independently")
    parser.add_argument("--branch", choices=["zip", "pdf", "xml", "all"], required=True)
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent

    if args.branch == "zip":
        run_zip_branch(script_dir, args.base_dir)
    elif args.branch == "pdf":
        run_pdf_branch(script_dir, args.base_dir)
    elif args.branch == "xml":
        run_xml_branch(script_dir, args.base_dir)
    else:
        run_zip_branch(script_dir, args.base_dir)
        run_pdf_branch(script_dir, args.base_dir)
        run_xml_branch(script_dir, args.base_dir)


if __name__ == "__main__":
    main()
