from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import zipfile
from pathlib import Path

import pandas as pd

from common import PARSED_DIR, RAW_ROOT, detect_doc_type


def _safe_member_path(base: Path, member: str) -> Path:
    target = (base / member).resolve()
    if not str(target).startswith(str(base.resolve())):
        raise ValueError(f"Unsafe zip member path: {member}")
    return target


def _copy_routed(local_path: Path, symbol: str, snapshot_ts: str, branch: str) -> Path:
    src = local_path
    snap_dir = RAW_ROOT / symbol / snapshot_ts
    routed_dir = snap_dir / "routed" / branch
    routed_dir.mkdir(parents=True, exist_ok=True)

    digest = hashlib.sha1(str(src).encode("utf-8")).hexdigest()[:10]
    out = routed_dir / f"{digest}_{src.name}"
    if not out.exists() and src.exists():
        shutil.copy2(src, out)
    return out


def _route_for_type(doc_type: str) -> str:
    if doc_type == "xml":
        return "xml_xbrl"
    if doc_type == "pdf":
        return "pdf_doc"
    if doc_type == "zip":
        return "zip_container"
    return "inventory_only"


def _extract_zip_recursive(
    zip_path: Path,
    extract_root: Path,
    symbol: str,
    snapshot_ts: str,
    filing_family: str,
    source_json: str,
    parent_local_path: str,
    depth: int,
    max_depth: int,
    manifest_rows: list[dict],
    routed_rows: list[dict],
):
    if depth > max_depth:
        return

    zip_key = hashlib.sha1(str(zip_path).encode("utf-8")).hexdigest()[:12]
    this_extract_dir = extract_root / f"d{depth}_{zip_key}"
    this_extract_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = [m for m in zf.namelist() if m and not m.endswith("/")]
            for member in members:
                try:
                    target = _safe_member_path(this_extract_dir, member)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                except Exception:
                    continue

                doc_type = detect_doc_type(target.name)
                route_branch = _route_for_type(doc_type)

                routed_local = None
                if route_branch in {"xml_xbrl", "pdf_doc"}:
                    try:
                        routed_local = _copy_routed(target, symbol=symbol, snapshot_ts=snapshot_ts, branch=route_branch)
                    except Exception:
                        routed_local = None

                manifest_rows.append(
                    {
                        "symbol": symbol,
                        "snapshot_ts": snapshot_ts,
                        "filing_family": filing_family,
                        "source_json": source_json,
                        "parent_zip_local_path": str(parent_local_path),
                        "zip_local_path": str(zip_path),
                        "member_path": member,
                        "extracted_local_path": str(target),
                        "depth": depth,
                        "detected_type": doc_type,
                        "route_branch": route_branch,
                        "routed_local_path": str(routed_local) if routed_local else None,
                    }
                )

                routed_rows.append(
                    {
                        "symbol": symbol,
                        "snapshot_ts": snapshot_ts,
                        "filing_family": filing_family,
                        "source_json": source_json,
                        "is_extracted": True,
                        "parent_zip_local_path": str(parent_local_path),
                        "document_url": None,
                        "local_path": str(target),
                        "detected_type": doc_type,
                        "route_branch": route_branch,
                        "routed_local_path": str(routed_local) if routed_local else None,
                    }
                )

                if doc_type == "zip":
                    _extract_zip_recursive(
                        zip_path=target,
                        extract_root=extract_root,
                        symbol=symbol,
                        snapshot_ts=snapshot_ts,
                        filing_family=filing_family,
                        source_json=source_json,
                        parent_local_path=str(target),
                        depth=depth + 1,
                        max_depth=max_depth,
                        manifest_rows=manifest_rows,
                        routed_rows=routed_rows,
                    )
    except Exception:
        return


def build_routing(base_dir: Path, max_depth: int = 4):
    download_log_path = PARSED_DIR / "document_download_log.csv"
    inv_path = PARSED_DIR / "filings_inventory.csv"

    if not download_log_path.exists() or not inv_path.exists():
        raise FileNotFoundError("Missing parsed/document_download_log.csv or parsed/filings_inventory.csv")

    download_log = pd.read_csv(download_log_path)
    inventory = pd.read_csv(inv_path)

    ok_log = download_log[download_log["status"].isin(["downloaded", "skipped_exists"])].copy()
    if ok_log.empty:
        pd.DataFrame().to_csv(PARSED_DIR / "zip_extraction_manifest.csv", index=False)
        pd.DataFrame().to_csv(PARSED_DIR / "filings_inventory_routed.csv", index=False)
        return

    merged = ok_log.merge(
        inventory[["symbol", "snapshot_ts", "filing_family", "source_json", "document_url", "document_type"]],
        on=["symbol", "snapshot_ts", "filing_family", "document_url"],
        how="left",
    )

    routed_rows: list[dict] = []
    manifest_rows: list[dict] = []

    for _, row in merged.iterrows():
        symbol = str(row.get("symbol"))
        snapshot_ts = str(row.get("snapshot_ts"))
        filing_family = str(row.get("filing_family") or "misc")
        source_json = str(row.get("source_json") or "unknown.json")
        local_path = Path(str(row.get("local_path")))
        doc_type = str(row.get("document_type") or detect_doc_type(local_path.name))
        route_branch = _route_for_type(doc_type)

        routed_local = None
        if local_path.exists() and route_branch in {"xml_xbrl", "pdf_doc"}:
            try:
                routed_local = _copy_routed(local_path, symbol=symbol, snapshot_ts=snapshot_ts, branch=route_branch)
            except Exception:
                routed_local = None

        routed_rows.append(
            {
                "symbol": symbol,
                "snapshot_ts": snapshot_ts,
                "filing_family": filing_family,
                "source_json": source_json,
                "is_extracted": False,
                "parent_zip_local_path": None,
                "document_url": row.get("document_url"),
                "local_path": str(local_path),
                "detected_type": doc_type,
                "route_branch": route_branch,
                "routed_local_path": str(routed_local) if routed_local else None,
            }
        )

        if doc_type == "zip" and local_path.exists():
            snap_dir = base_dir / symbol / snapshot_ts
            extract_root = snap_dir / "extracted" / filing_family
            extract_root.mkdir(parents=True, exist_ok=True)

            _extract_zip_recursive(
                zip_path=local_path,
                extract_root=extract_root,
                symbol=symbol,
                snapshot_ts=snapshot_ts,
                filing_family=filing_family,
                source_json=source_json,
                parent_local_path=str(local_path),
                depth=0,
                max_depth=max_depth,
                manifest_rows=manifest_rows,
                routed_rows=routed_rows,
            )

    manifest_df = pd.DataFrame(manifest_rows)
    routed_df = pd.DataFrame(routed_rows)

    if not manifest_df.empty:
        manifest_df = manifest_df.drop_duplicates(subset=["symbol", "snapshot_ts", "zip_local_path", "member_path", "depth"]).reset_index(drop=True)
    if not routed_df.empty:
        routed_df = routed_df.drop_duplicates(subset=["symbol", "snapshot_ts", "local_path", "route_branch", "is_extracted"]).reset_index(drop=True)

    manifest_df.to_csv(PARSED_DIR / "zip_extraction_manifest.csv", index=False)
    routed_df.to_csv(PARSED_DIR / "filings_inventory_routed.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description="ZIP extraction + recursive document routing")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    parser.add_argument("--max-depth", type=int, default=4)
    args = parser.parse_args()

    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    build_routing(base_dir=args.base_dir, max_depth=args.max_depth)


if __name__ == "__main__":
    main()
