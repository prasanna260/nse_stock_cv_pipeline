from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from common import PARSED_DIR, RAW_ROOT, iter_symbol_snapshot_dirs


NS = {
    "xbrli": "http://www.xbrl.org/2003/instance",
    "xbrldi": "http://xbrl.org/2006/xbrldi",
}


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def get_context_map(root: ET.Element):
    out = {}
    for ctx in root.findall(".//xbrli:context", NS):
        ctx_id = ctx.attrib.get("id")
        if not ctx_id:
            continue

        identifier = ctx.find(".//xbrli:identifier", NS)
        instant = ctx.find(".//xbrli:instant", NS)
        start = ctx.find(".//xbrli:startDate", NS)
        end = ctx.find(".//xbrli:endDate", NS)
        members = [m.text for m in ctx.findall(".//xbrldi:explicitMember", NS) if m.text]

        out[ctx_id] = {
            "symbol": identifier.text.strip() if identifier is not None and identifier.text else None,
            "instant": instant.text.strip() if instant is not None and instant.text else None,
            "period_start": start.text.strip() if start is not None and start.text else None,
            "period_end": end.text.strip() if end is not None and end.text else None,
            "dimensions": members,
        }
    return out


def parse_file(xml_path: Path):
    root = ET.parse(xml_path).getroot()
    ctx_map = get_context_map(root)
    rows = {}

    skip = {
        "xbrl",
        "context",
        "schemaRef",
        "identifier",
        "entity",
        "period",
        "instant",
        "startDate",
        "endDate",
        "scenario",
        "explicitMember",
        "unit",
        "measure",
    }

    for elem in root.iter():
        tag = strip_ns(elem.tag)
        if tag in skip:
            continue

        context_ref = elem.attrib.get("contextRef")
        if not context_ref or context_ref not in ctx_map:
            continue

        value = elem.text.strip() if elem.text else None
        if not value:
            continue

        row = rows.setdefault(
            context_ref,
            {
                "context_id": context_ref,
                "symbol": ctx_map[context_ref]["symbol"],
                "instant": ctx_map[context_ref]["instant"],
                "period_start": ctx_map[context_ref]["period_start"],
                "period_end": ctx_map[context_ref]["period_end"],
                "dimensions": json.dumps(ctx_map[context_ref]["dimensions"], ensure_ascii=False),
                "source_file": str(xml_path),
            },
        )
        row[tag] = value

    return list(rows.values())


def _candidate_files_from_routed_inventory(base_dir: Path) -> list[Path]:
    routed_path = PARSED_DIR / "filings_inventory_routed.csv"
    if not routed_path.exists() or routed_path.stat().st_size == 0:
        return []

    routed = pd.read_csv(routed_path)
    if routed.empty:
        return []

    rows = routed[
        (routed["route_branch"] == "xml_xbrl")
        & (routed["filing_family"] != "shareholding_xbrl")
        & (~routed["local_path"].astype(str).str.contains("SHP_", case=False, na=False))
    ]

    files = []
    for p in rows["local_path"].dropna().unique().tolist():
        fp = Path(str(p))
        if fp.exists() and fp.suffix.lower() == ".xml":
            files.append(fp)
    return files


def main():
    parser = argparse.ArgumentParser(description="Parse financial XBRL/XML files into wide table")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    rows = []

    xml_files = _candidate_files_from_routed_inventory(args.base_dir)
    if not xml_files:
        for _, snap_dir in iter_symbol_snapshot_dirs(args.base_dir):
            fin_dir = snap_dir / "downloaded" / "financial_xbrl"
            if not fin_dir.exists():
                continue
            xml_files.extend(sorted(fin_dir.glob("*.xml")))

    seen = set()
    unique_xml_files = []
    for f in xml_files:
        key = str(f.resolve())
        if key not in seen:
            seen.add(key)
            unique_xml_files.append(f)

    for xml in unique_xml_files:
        try:
            rows.extend(parse_file(xml))
        except Exception:
            continue

    out_dir = args.base_dir / "parsed"
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out_dir / "financials_xbrl_parsed_wide.csv", index=False)


if __name__ == "__main__":
    main()
