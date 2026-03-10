from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import RAW_ROOT


CATEGORY_MAP = {
    "promoter": ["Promoter", "PromoterGroup"],
    "fpi": ["ForeignPortfolioInvestor", "ForeignInstitutions", "ForeignGovernment", "OtherForeignShareholders"],
    "dii": [
        "IndianFinancialInstitutionsOrBanks",
        "InsuranceCompanies",
        "MutualFunds",
        "AssetManagementCompanies",
        "AlternativeInvestmentFunds",
    ],
    "retail": ["IndividualsOrHinduUndividedFamily", "NonResidentIndividualsOrForeignIndividuals"],
    "corporate": ["BodiesCorporate", "Trusts", "ClearingMembers", "OtherIndianShareholders", "AssociateCompaniesOrSubsidiaries"],
}


def main():
    parser = argparse.ArgumentParser(description="Build shareholding feature buckets")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    in_file = args.base_dir / "parsed" / "shareholding_xbrl_normalized.csv"
    if not in_file.exists():
        raise FileNotFoundError(in_file)

    df = pd.read_csv(in_file)
    df["shareholding_pct"] = pd.to_numeric(df["shareholding_pct"], errors="coerce")

    records = []
    for (symbol, date), grp in df.groupby(["symbol", "as_of_date"]):
        row = {"symbol": symbol, "date": date}
        for bucket, cats in CATEGORY_MAP.items():
            row[f"{bucket}_pct"] = round(grp[grp["category"].isin(cats)]["shareholding_pct"].sum(min_count=1) or 0, 4)
        records.append(row)

    out = pd.DataFrame(records).sort_values(["symbol", "date"]).reset_index(drop=True)
    out.to_csv(args.base_dir / "parsed" / "shareholding_bucketed.csv", index=False)


if __name__ == "__main__":
    main()
