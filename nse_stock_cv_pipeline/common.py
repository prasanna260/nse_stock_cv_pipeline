from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import requests


PROTOTYPE_SYMBOLS = ["360ONE", "3MINDIA", "AADHARHFC", "AARTIIND"]

RAW_ROOT = Path("./nse_stock_cv_raw")
PARSED_DIR = RAW_ROOT / "parsed"
LOG_DIR = RAW_ROOT / "logs"

DEFAULT_SLEEP_SEC = 0.8
DEFAULT_TIMEOUT_SEC = 45
DEFAULT_RETRIES = 3


@dataclass
class RunContext:
    run_ts: str
    run_dir: Path


def utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%SZ")


def ensure_dirs() -> None:
    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    PARSED_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def configure_logging(name: str) -> logging.Logger:
    ensure_dirs()
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers = []

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    file_handler = logging.FileHandler(LOG_DIR / f"{name}.log")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    return logger


def dump_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def latest_snapshot_dir(symbol_dir: Path) -> Path | None:
    snapshots = sorted(d for d in symbol_dir.iterdir() if d.is_dir() and d.name != "latest")
    return snapshots[-1] if snapshots else None


def iter_symbol_snapshot_dirs(base_dir: Path = RAW_ROOT) -> Iterable[tuple[str, Path]]:
    if not base_dir.exists():
        return
    for symbol_dir in sorted(p for p in base_dir.iterdir() if p.is_dir() and p.name not in {"parsed", "logs"}):
        snap = latest_snapshot_dir(symbol_dir)
        if snap is not None:
            yield symbol_dir.name, snap


def unwrap_response(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        if isinstance(payload.get("response"), list):
            return [x for x in payload["response"] if isinstance(x, dict)]
        if isinstance(payload.get("data"), list):
            return [x for x in payload["data"] if isinstance(x, dict)]
    return []


def parse_date_mixed(value: Any):
    if value in (None, "", "-", "null"):
        return None
    text = str(value).strip()
    fmts = [
        "%d-%b-%Y",
        "%d-%b-%Y %H:%M:%S",
        "%d-%b-%Y %H:%M",
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d-%B-%Y",
        "%d-%b-%Y %I:%M:%S",
    ]
    for fmt in fmts:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def safe_float(value: Any) -> float | None:
    if value in (None, "", "-", "null"):
        return None
    text = str(value).replace(",", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def safe_int(value: Any) -> int | None:
    f = safe_float(value)
    if f is None:
        return None
    return int(f)


def sanitize_filename(name: str) -> str:
    name = name.strip().replace(" ", "_")
    return re.sub(r"[^a-zA-Z0-9._-]", "_", name)


def file_extension_from_url(url: str) -> str:
    path = urlparse(url).path
    ext = Path(path).suffix.lower()
    return ext or ""


def basename_from_url(url: str) -> str:
    path = urlparse(url).path
    return Path(path).name or "downloaded_file"


def is_valid_url(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    u = url.strip()
    if not u or u in {"-", "null", "None"}:
        return False
    if u.lower().endswith("/null"):
        return False
    return u.startswith("http://") or u.startswith("https://")


def deterministic_filename(url: str, record_date: Any = None, record_id: Any = None) -> str:
    tail = sanitize_filename(basename_from_url(url))
    date_part = sanitize_filename(str(record_date)) if record_date not in (None, "", "-") else "NA_DATE"
    id_part = sanitize_filename(str(record_id)) if record_id not in (None, "", "-") else "NA_ID"
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"{date_part}_{id_part}_{digest}_{tail}"


def classify_filing_family(source_file: str, row: dict[str, Any], url: str) -> str:
    source = source_file.lower()
    url_l = (url or "").lower()
    row_text = json.dumps(row, ensure_ascii=False).lower()

    if "shareholding" in source or "_shp_" in url_l or "/shp_" in url_l:
        return "shareholding_xbrl"
    if "annual_reports" in source:
        return "annual_reports"
    if "boardmeetings" in source:
        if "insider" in row_text or "pit" in row_text:
            return "insider_trading"
        if any(k in row_text for k in ["financial", "result", "quarter", "yearly"]):
            if url_l.endswith(".xml") or "xbrl" in url_l:
                return "financial_xbrl"
        return "board_meetings"
    if "actions" in source:
        return "actions"
    if "announcements" in source:
        if any(k in row_text for k in ["insider", "pit", "regulation 7", "trading window"]):
            return "insider_trading"
        if any(k in row_text for k in ["financial", "result", "earnings", "q1", "q2", "q3", "q4"]):
            if url_l.endswith(".xml") or "xbrl" in url_l or "ixbrl" in url_l:
                return "financial_xbrl"
        return "announcements"
    return "misc"


def detect_doc_type(url: str) -> str:
    ext = file_extension_from_url(url)
    if ext in {".xml", ".xbrl"}:
        return "xml"
    if ext == ".pdf":
        return "pdf"
    if ext == ".zip":
        return "zip"
    if ext in {".html", ".htm"}:
        return "html"
    return "other"


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0",
        "Accept": "*/*",
    })
    return session


def request_with_retries(
    session: requests.Session,
    method: str,
    url: str,
    timeout: int = DEFAULT_TIMEOUT_SEC,
    retries: int = DEFAULT_RETRIES,
    backoff: float = 1.6,
):
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            response = session.request(method, url, timeout=timeout)
            response.raise_for_status()
            return response
        except Exception as exc:  # pragma: no cover - network dependent
            last_exc = exc
            if attempt == retries:
                break
            sleep_for = backoff ** (attempt - 1)
            time.sleep(sleep_for)
    if last_exc:
        raise last_exc
    raise RuntimeError("request failed without exception")
