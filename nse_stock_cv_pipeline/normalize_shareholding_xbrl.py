from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from common import PARSED_DIR, RAW_ROOT


NUMERIC_COLUMNS = [
    "NumberOfShareholders",
    "NumberOfFullyPaidUpEquityShares",
    "NumberOfPartlyPaidUpEquityShares",
    "NumberOfSharesUnderlyingOutstandingDepositoryReceipts",
    "NumberOfShares",
    "ShareholdingAsAPercentageOfTotalNumberOfShares",
    "NumberOfVotingRightsHeldBySameClassOfSecurities",
    "NumberOfVotingRightsHeldByDifferentialVotingRights",
    "NumberOfVotingRights",
    "PercentageOfTotalVotingRights",
    "NumberOfSharesUnderlyingOutstandingConvertibleSecurities",
    "NumberOfWarrants",
    "NumberOfConvertibleSecuritiesAndWarrants",
    "ShareholdingAsAPercentageAssumingFullConversionOfConvertibleSecuritiesAndWarrants",
    "NumberOfTheLockedInShares",
    "LockedInSharesAsAPercentageOfTotalNumberOfShares",
    "PledgedOrEncumberedNumberOfShares",
    "PledgedOrEncumberedSharesHeldAsPercentageOfTotalNumberOfShares",
    "NumberOfEquitySharesHeldInDematerializedForm",
    "NumberOfSharesEncumberedUnderPledged",
    "EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares",
]


def main():
    parser = argparse.ArgumentParser(description="Normalize parsed shareholding XBRL into stable schema")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    in_file = args.base_dir / "parsed" / "shareholding_xbrl_parsed_wide.csv"
    if not in_file.exists():
        raise FileNotFoundError(in_file)

    df = pd.read_csv(in_file)

    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    normalized = pd.DataFrame(
        {
            "symbol": df.get("symbol"),
            "company_name": df.get("NameOfTheCompany"),
            "isin": df.get("ISIN"),
            "as_of_date": pd.to_datetime(df.get("as_of_date"), errors="coerce"),
            "report_date": pd.to_datetime(df.get("DateOfReport"), errors="coerce"),
            "category": df.get("category"),
            "shareholders_count": df.get("NumberOfShareholders"),
            "shares_fully_paid": df.get("NumberOfFullyPaidUpEquityShares"),
            "shares_partly_paid": df.get("NumberOfPartlyPaidUpEquityShares"),
            "shares_dr": df.get("NumberOfSharesUnderlyingOutstandingDepositoryReceipts"),
            "shares_total": df.get("NumberOfShares"),
            "shareholding_pct": df.get("ShareholdingAsAPercentageOfTotalNumberOfShares"),
            "voting_rights_same_class": df.get("NumberOfVotingRightsHeldBySameClassOfSecurities"),
            "voting_rights_dvr": df.get("NumberOfVotingRightsHeldByDifferentialVotingRights"),
            "voting_rights_total": df.get("NumberOfVotingRights"),
            "voting_rights_pct": df.get("PercentageOfTotalVotingRights"),
            "convertible_shares": df.get("NumberOfSharesUnderlyingOutstandingConvertibleSecurities"),
            "warrants": df.get("NumberOfWarrants"),
            "convertible_and_warrants": df.get("NumberOfConvertibleSecuritiesAndWarrants"),
            "diluted_shareholding_pct": df.get("ShareholdingAsAPercentageAssumingFullConversionOfConvertibleSecuritiesAndWarrants"),
            "locked_in_shares": df.get("NumberOfTheLockedInShares"),
            "locked_in_pct": df.get("LockedInSharesAsAPercentageOfTotalNumberOfShares"),
            "pledged_shares": df.get("PledgedOrEncumberedNumberOfShares", df.get("NumberOfSharesEncumberedUnderPledged")),
            "pledged_pct": df.get(
                "PledgedOrEncumberedSharesHeldAsPercentageOfTotalNumberOfShares",
                df.get("EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares"),
            ),
            "demat_shares": df.get("NumberOfEquitySharesHeldInDematerializedForm"),
            "shareholder_name": df.get("NameOfTheShareholder"),
            "type_of_report": df.get("TypeOfReport"),
            "shareholding_pattern_filed_under": df.get("ShareholdingPatternFiledUnder"),
            "source_file": df.get("source_file"),
        }
    )

    normalized = normalized.dropna(subset=["symbol", "as_of_date", "category"], how="any")
    normalized = normalized.sort_values(["symbol", "as_of_date", "category"]).reset_index(drop=True)

    out_dir = args.base_dir / "parsed"
    out_dir.mkdir(parents=True, exist_ok=True)

    normalized.to_csv(out_dir / "shareholding_xbrl_normalized.csv", index=False)

    latest_dates = normalized.groupby("symbol", as_index=False)["as_of_date"].max()
    latest = normalized.merge(latest_dates, on=["symbol", "as_of_date"], how="inner")
    latest.to_csv(out_dir / "shareholding_xbrl_latest.csv", index=False)

    pivot = (
        normalized.pivot_table(
            index=["symbol", "as_of_date"],
            columns="category",
            values="shareholding_pct",
            aggfunc="first",
        )
        .reset_index()
        .rename_axis(None, axis=1)
    )
    pivot.to_csv(out_dir / "shareholding_xbrl_pct_pivot.csv", index=False)


if __name__ == "__main__":
    main()
