from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from common import PARSED_DIR, RAW_ROOT, iter_symbol_snapshot_dirs


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def clean_member_name(member_text: str | None) -> str | None:
    if not member_text:
        return None
    name = member_text.split(":", 1)[1] if ":" in member_text else member_text
    return re.sub(r"Member$", "", name)


def build_context_map(root: ET.Element):
    ns = {
        "xbrli": "http://www.xbrl.org/2003/instance",
        "xbrldi": "http://xbrl.org/2006/xbrldi",
    }
    ctx_map = {}

    for ctx in root.findall(".//xbrli:context", ns):
        ctx_id = ctx.attrib.get("id")
        if not ctx_id:
            continue

        identifier = ctx.find(".//xbrli:identifier", ns)
        instant = ctx.find(".//xbrli:instant", ns)
        start = ctx.find(".//xbrli:startDate", ns)
        end = ctx.find(".//xbrli:endDate", ns)
        member = ctx.find(".//xbrldi:explicitMember", ns)

        ctx_map[ctx_id] = {
            "symbol": identifier.text.strip() if identifier is not None and identifier.text else None,
            "as_of_date": instant.text.strip() if instant is not None and instant.text else None,
            "period_start": start.text.strip() if start is not None and start.text else None,
            "period_end": end.text.strip() if end is not None and end.text else None,
            "category": clean_member_name(member.text.strip()) if member is not None and member.text else None,
        }

    return ctx_map


def parse_xbrl_file(xml_path: Path):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    context_map = build_context_map(root)

    grouped: dict[str, dict] = {}

    skip_tags = {
        "xbrl",
        "context",
        "schemaRef",
        "identifier",
        "period",
        "instant",
        "entity",
        "scenario",
        "explicitMember",
        "startDate",
        "endDate",
        "unit",
        "measure",
    }

    for elem in root.iter():
        tag = strip_ns(elem.tag)
        if tag in skip_tags:
            continue

        context_ref = elem.attrib.get("contextRef")
        if not context_ref or context_ref not in context_map:
            continue

        text = elem.text.strip() if elem.text else None
        if not text:
            continue

        row = grouped.setdefault(
            context_ref,
            {
                "symbol": context_map[context_ref]["symbol"],
                "as_of_date": context_map[context_ref]["as_of_date"],
                "period_start": context_map[context_ref]["period_start"],
                "period_end": context_map[context_ref]["period_end"],
                "category": context_map[context_ref]["category"],
                "source_file": str(xml_path),
            },
        )
        row[tag] = text

    return list(grouped.values())


def _candidate_files_from_routed_inventory(base_dir: Path) -> list[Path]:
    routed_path = PARSED_DIR / "filings_inventory_routed.csv"
    if not routed_path.exists() or routed_path.stat().st_size == 0:
        return []

    routed = pd.read_csv(routed_path)
    if routed.empty:
        return []

    rows = routed[
        (routed["route_branch"] == "xml_xbrl")
        & (
            (routed["filing_family"] == "shareholding_xbrl")
            | routed["local_path"].astype(str).str.contains("SHP_", case=False, na=False)
            | routed["local_path"].astype(str).str.contains("shareholding", case=False, na=False)
        )
    ]

    files = []
    for p in rows["local_path"].dropna().unique().tolist():
        fp = Path(str(p))
        if fp.exists() and fp.suffix.lower() == ".xml":
            files.append(fp)
    return files


def main():
    parser = argparse.ArgumentParser(description="Parse downloaded shareholding XBRL XML to wide rows")
    parser.add_argument("--base-dir", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    all_rows = []
    xml_files = _candidate_files_from_routed_inventory(args.base_dir)

    if not xml_files:
        for _, snap_dir in iter_symbol_snapshot_dirs(args.base_dir):
            xbrl_dir = snap_dir / "downloaded" / "shareholding_xbrl"
            if not xbrl_dir.exists():
                continue
            xml_files.extend(sorted(xbrl_dir.glob("*.xml")))

    seen = set()
    unique_xml_files = []
    for f in xml_files:
        key = str(f.resolve())
        if key not in seen:
            seen.add(key)
            unique_xml_files.append(f)

    for xml_file in unique_xml_files:
        try:
            all_rows.extend(parse_xbrl_file(xml_file))
        except Exception:
            continue

    df = pd.DataFrame(all_rows)
    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(PARSED_DIR / "shareholding_xbrl_parsed_wide.csv", index=False)


if __name__ == "__main__":
    main()
