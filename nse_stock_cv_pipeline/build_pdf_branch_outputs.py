from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import PARSED_DIR, RAW_ROOT


def main():
    parser = argparse.ArgumentParser(description="Build PDF branch inventory + lightweight features")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    routed_path = PARSED_DIR / "filings_inventory_routed.csv"
    if not routed_path.exists() or routed_path.stat().st_size == 0:
        pd.DataFrame().to_csv(PARSED_DIR / "pdf_documents_inventory.csv", index=False)
        pd.DataFrame().to_csv(PARSED_DIR / "pdf_document_features.csv", index=False)
        return

    routed = pd.read_csv(routed_path)
    pdfs = routed[routed["detected_type"] == "pdf"].copy()
    pdfs.to_csv(PARSED_DIR / "pdf_documents_inventory.csv", index=False)

    if pdfs.empty:
        pd.DataFrame().to_csv(PARSED_DIR / "pdf_document_features.csv", index=False)
        return

    feature_rows = []
    for symbol, grp in pdfs.groupby("symbol"):
        feature_rows.append(
            {
                "symbol": symbol,
                "pdf_docs_total": int(len(grp)),
                "annual_reports_pdf_count": int((grp["filing_family"] == "annual_reports").sum()),
                "announcements_pdf_count": int((grp["filing_family"] == "announcements").sum()),
                "board_meetings_pdf_count": int((grp["filing_family"] == "board_meetings").sum()),
                "actions_pdf_count": int((grp["filing_family"] == "actions").sum()),
                "latest_pdf_snapshot": grp["snapshot_ts"].astype(str).max(),
            }
        )

    pd.DataFrame(feature_rows).to_csv(PARSED_DIR / "pdf_document_features.csv", index=False)


if __name__ == "__main__":
    main()
