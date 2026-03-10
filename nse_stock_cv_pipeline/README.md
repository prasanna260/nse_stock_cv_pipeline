# NSE Stock CV Pipeline

Layered flow (never skips raw capture):

1. Raw API capture: `nse_stock_cv_downloader.py`
2. Raw summary from JSON: `build_stock_cv_summary.py`
3. Filing inventory extraction: `extract_filing_inventory.py`
4. Raw document download: `download_nse_docs.py`
5. ZIP extraction + recursive routing: `route_documents.py`
6. Branch processors:
   - XML/XBRL: `parse_shareholding_xbrl.py`, `normalize_shareholding_xbrl.py`, `build_shareholding_features.py`, `parse_financials_xbrl.py`, `normalize_financials_xbrl.py`, `build_financial_features.py`
   - PDF: `build_pdf_branch_outputs.py`
   - ZIP: `route_documents.py`
7. Final Stock CV merge: `build_stock_cv_master.py`

## Document-Type Routing

### XML/XBRL branch
- Parse structured facts
- Normalize into stable schema
- Derive features

### PDF branch
- Preserve raw file
- Keep inventory metadata
- Derive doc-level features without heavy parsing

### ZIP branch
- Preserve raw archive
- Extract to deterministic folders
- Write extraction manifest
- Recursively route extracted files:
  - XML/XBRL -> `xml_xbrl`
  - PDF -> `pdf_doc`
  - ZIP -> recursively extracted
  - other -> inventory only

ZIP is treated as a container, not terminal artifact.

## Raw endpoint coverage

### Per-symbol JSON files
- `actions.json`
- `announcements.json`
- `annual_reports.json`
- `boardMeetings.json`
- `equityMetaInfo.json`
- `equityQuote.json`
- `fetch_equity_historical_data.json`
- `fetch_historical_fno_data.json`
- `getDetailedScripData.json`
- `lookup.json`
- `quote-trade_info.json`
- `quote.json`
- `shareholding.json`

### Global JSON files (run-level)
Saved under `nse_stock_cv_raw/_GLOBAL/<run_ts>/`:
- `blockDeals.json`
- `bulkdeals-block_deals.json`
- `bulkdeals-bulk_deals.json`
- `bulkdeals-short_selling.json`
- `circulars.json`
- `listCurrentIPO.json`
- `listEquityStocksByIndex.json`
- `listEtf.json`
- `listIndices.json`
- `listPastIPO.json`
- `listSgb.json`
- `listSme.json`
- `listUpcomingIPO.json`

## Run All

```bash
cd Budhi-server/data_populate/nse_stock_cv_pipeline
python nse_stock_cv_downloader.py --mode prototype
python run_stock_cv_pipeline.py
```

## Run Branches Individually

```bash
cd Budhi-server/data_populate/nse_stock_cv_pipeline
python run_document_branch.py --branch zip
python run_document_branch.py --branch pdf
python run_document_branch.py --branch xml
```

Outputs are written under `../nse_stock_cv_raw/` including:
- `parsed/filings_inventory.csv`
- `parsed/document_download_log.csv`
- `parsed/zip_extraction_manifest.csv`
- `parsed/filings_inventory_routed.csv`
- `parsed/pdf_documents_inventory.csv`
- `parsed/pdf_document_features.csv`
