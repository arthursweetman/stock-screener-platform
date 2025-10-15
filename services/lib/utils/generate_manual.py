import datetime

try:
    from docx import Document
    from docx.shared import Pt, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
except ImportError as e:
    raise SystemExit("Missing dependency: python-docx. Please install it before running this script.")


def add_heading(document: Document, text: str, level: int = 1) -> None:
    heading = document.add_heading(text, level=level)
    heading.alignment = WD_ALIGN_PARAGRAPH.LEFT


def add_paragraph(document: Document, text: str, bold: bool = False) -> None:
    p = document.add_paragraph()
    run = p.add_run(text)
    if bold:
        run.bold = True
    p_format = p.paragraph_format
    p_format.space_after = Pt(6)


def add_bullets(document: Document, items: list[str]) -> None:
    for item in items:
        document.add_paragraph(item, style='List Bullet')


def add_numbered(document: Document, items: list[str]) -> None:
    for item in items:
        document.add_paragraph(item, style='List Number')


def add_table(document: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.style = 'Table Grid'
    hdr_cells = table.rows[0].cells
    for idx, h in enumerate(headers):
        hdr_cells[idx].text = h
    for row in rows:
        row_cells = table.add_row().cells
        for idx, cell_text in enumerate(row):
            row_cells[idx].text = str(cell_text)


def build_manual() -> Document:
    document = Document()

    # Title
    title = document.add_heading('EPS Data Analysis System – Developer and User Manual', 0)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_paragraph(document, f"Generated on {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Overview
    add_heading(document, '1. Overview', level=1)
    add_paragraph(document, (
        "This program analyzes U.S. equities using quarterly EPS, sales, and balance sheet data "
        "to identify high‑growth candidates. It computes EPS growth patterns, sales momentum, "
        "profitability proxies, and relative strength (RS) versus the S&P 500 proxy (SPY). "
        "Results can be exported to CSV and synchronized to Firebase for downstream consumption "
        "(e.g., dashboards or mobile apps)."
    ))

    # Architecture
    add_heading(document, '2. Architecture and Execution Flow', level=1)
    add_paragraph(document, 'Key modules and responsibilities:', bold=True)
    add_bullets(document, [
        "run.py: Orchestrator. Defines Config, initializes Firebase, processes tickers, exports results, and updates Firestore.",
        "main.py: Core analysis. Class StockAnalyzer performs EPS, sales, and price/RS analyses and decides buy/sell conditions.",
        "price_fundamentals.py: Computes RS metrics and a composite RS score from price history vs SPY.",
        "logging_config.py: Centralized logging utilities and performance/error helpers.",
        "stock_API.py: Utility for price and macro series retrieval (not used in core run flow).",
        "DataUpdater.py: Placeholder for updating historical data via yFinance (not yet implemented).",
    ])

    add_paragraph(document, 'High‑level execution:', bold=True)
    add_numbered(document, [
        "Initialize Config (directories, Firebase project, start date).",
        "Connect to Firebase and test.",
        "Iterate dates monthly from start_date to today (historical run).",
        "For each date: load Alphavantage CSVs for each ticker, run StockAnalyzer, filter qualifying tickers.",
        "Export buy/sell datasets and copy analysis CSVs to date‑stamped folders.",
        "Replace Firestore 'active-picks' with current set; log buy/sell events in collections.",
    ])

    # Data requirements
    add_heading(document, '3. Data Requirements and Folder Layout', level=1)
    add_paragraph(document, 'Expected input directories (relative to project root):', bold=True)
    add_table(document,
              ['Purpose', 'Path', 'Notes'],
              [
                  ['EPS (Earnings)', 'alphavantage_output/EARNINGS/nasdaq', 'One CSV per ticker (e.g., NVDA.csv). Columns include fiscalDateEnding, reportedDate, reportedEPS.'],
                  ['Income Statement (Sales)', 'alphavantage_output/INCOME_STATEMENT/nasdaq', 'Columns include totalRevenue, netIncome, depreciationAndAmortization, operatingIncome, grossProfit.'],
                  ['Balance Sheet', 'alphavantage_output/BALANCE_SHEET/nasdaq', 'Columns include totalShareholderEquity, commonStockSharesOutstanding, fiscalDateEnding.'],
                  ['Analysis Output', 'other_data/analysis', 'Per‑ticker processed CSVs written by StockAnalyzer.'],
                  ['Final Exports', 'analysis_output/data', 'Buy/Sell exports plus copied source CSVs under date‑stamped subfolders.'],
              ])

    add_paragraph(document, 'Minimum columns referenced by analysis:', bold=True)
    add_bullets(document, [
        "EPS: fiscalDateEnding, reportedDate, reportedEPS",
        "Sales/Income: fiscalDateEnding, totalRevenue, netIncome, depreciationAndAmortization, operatingIncome, grossProfit",
        "Balance Sheet: fiscalDateEnding, totalShareholderEquity, commonStockSharesOutstanding",
    ])

    # Analysis logic
    add_heading(document, '4. Analysis Logic and Criteria', level=1)
    add_paragraph(document, 'EPS and Sales Processing:', bold=True)
    add_bullets(document, [
        "Parses dates; adds year/quarter columns and computes quarter‑over‑quarter YoY‑style percentage changes per quarter cohort.",
        "Creates annual EPS by summing quarterly EPS.",
        "Computes sales profit_margin = netIncome / totalRevenue.",
        "Persists processed per‑ticker analysis CSV to other_data/analysis/{TICKER}_analysis.csv.",
    ])

    add_paragraph(document, 'EPS Condition Flags (main.py):', bold=True)
    add_table(document,
              ['Condition', 'Rule (current code)'],
              [
                  ['single_q_superhigh_eps', 'Latest quarter EPS pct_change > 300%'],
                  ['2q_eps_growth', 'Each of the last 2 quarters EPS pct_change > 40%'],
                  ['acc_qs', 'At least one run of 3 accelerating increases within last 10 quarters'],
                  ['2q_eps_vs_typical', 'Latest two quarters median_eps_growth > 60%'],
                  ['annual_eps_growth', 'Sum of last 3 annual EPS growth rates >= 60%'],
              ])

    add_paragraph(document, 'Price/RS Conditions (price_fundamentals.py):', bold=True)
    add_bullets(document, [
        "RS defined as stock Close divided by SPY Close (aligned by date, forward‑filled).",
        "Compute annualized alpha from log(RS) slope over windows: 2w, 1m, 3m, 6m, 1y.",
        "Normalize each alpha by mapping −50%..+50% to 0..1 and clamp to [0,1].",
        "Composite RS score = 0.3×(2w) + 0.3×(1m) + 0.2×(3m) + 0.1×(6m) + 0.1×(1y), scaled 0..100.",
        "Threshold: meets price criteria if RS score >= 80 (as invoked from main.py).",
    ])

    add_paragraph(document, 'Buy/Sell Decision (main.py):', bold=True)
    add_bullets(document, [
        "meets_eps_criteria(min_conditions=4) and mandatory 2q_eps_growth must be True.",
        "meets_price_criteria requires RS score condition to be True.",
        "meets_all_criteria = EPS criteria AND price criteria.",
        "meets_sell_criteria when EPS criteria fails.",
    ])

    # Configuration
    add_heading(document, '5. Configuration and Key Levers', level=1)
    add_paragraph(document, 'Config (run.py: Config dataclass):', bold=True)
    add_table(document, ['Parameter', 'Default', 'Description'], [
        ['start_date', '2023-07-01', 'Historical analysis begins at this date, stepping ~30 days per iteration.'],
        ['service_account_path', 'stonks-420620-27afe36c93eb.json', 'Path to Firebase service account JSON.'],
        ['project_id', 'stonks-420620', 'Firebase project ID.'],
        ['eps_dir', 'alphavantage_output/EARNINGS/nasdaq', 'Input EPS CSV directory.'],
        ['sales_dir', 'alphavantage_output/INCOME_STATEMENT/nasdaq', 'Input income statement CSV directory.'],
        ['balance_sheet_dir', 'alphavantage_output/BALANCE_SHEET/nasdaq', 'Input balance sheet CSV directory.'],
        ['analysis_dir', 'other_data/analysis', 'Intermediate per‑ticker outputs.'],
        ['output_dir', 'analysis_output/data', 'Final export root with per‑date subfolders.'],
    ])

    add_paragraph(document, 'Threshold levers (main.py and price_fundamentals.py):', bold=True)
    add_bullets(document, [
        "EPS growth thresholds: 40% on last two quarters; 300% super‑high flag; 60% median recent growth; annual growth sum >= 60%.",
        "RS score threshold: 80 (composite score scaled 0..100).",
        "Composite RS weights: 2w 30%, 1m 30%, 3m 20%, 6m 10%, 1y 10%.",
        "Minimum EPS conditions required: 4 (plus mandatory 2q_eps_growth).",
    ])

    add_paragraph(document, 'Logging (logging_config.py):', bold=True)
    add_bullets(document, [
        "File logging to stock_analysis.log (INFO by default).",
        "Helper utilities: log_performance, log_error_with_context.",
    ])

    # Running
    add_heading(document, '6. How to Run', level=1)
    add_numbered(document, [
        "Ensure input CSVs exist under the configured directories.",
        "Place Firebase service account JSON at service_account_path with correct project_id.",
        "Install dependencies (pandas, numpy, yfinance, firebase_admin, tqdm, matplotlib if needed).",
        "Run: python run.py",
        "Outputs will appear under analysis_output/data with date‑stamped subfolders and new_tickers.csv",
    ])

    add_paragraph(document, 'Notes:', bold=True)
    add_bullets(document, [
        "Importing main.py fetches SPY price history at import time (network call). Avoid importing main.py in tooling scripts unless needed.",
        "Historical analysis steps forward ~30 days each loop; adjust cadence by modifying run.py if finer granularity is desired.",
    ])

    # Firebase
    add_heading(document, '7. Firebase Integration', level=1)
    add_bullets(document, [
        "Collections: active-picks (fully replaced each run), new-tickers (buy events), sell-tickers (sell events).",
        "On each run date: export buy and sell datasets; clear active-picks; re‑add current active set.",
        "Export records include price at action date, today_price, recent sales metrics, and supplementary metrics (ROE, CFPS vs EPS, RS metrics).",
    ])

    # Outputs
    add_heading(document, '8. Outputs and File Conventions', level=1)
    add_bullets(document, [
        "Per‑ticker processed CSV: other_data/analysis/{TICKER}_analysis.csv",
        "Export root: analysis_output/data",
        "Per‑date folder: {output_dir}/{action}_tickers_{YYYY-MM-DD}/ with copied EPS/Sales/Analysis CSVs under data/",
        "Summary CSV: {output_dir}/{action}_tickers_{YYYY-MM-DD}/new_tickers.csv",
    ])

    # Troubleshooting
    add_heading(document, '9. Troubleshooting and Common Issues', level=1)
    add_bullets(document, [
        "Missing CSVs or empty data: ensure Alphavantage exports exist for the ticker across EPS, Sales, and Balance Sheet.",
        "Firebase initialization errors: verify service_account_path and project_id; network access required.",
        "Price fetch warnings: yfinance requests can fail transiently; RS or price fields may be 0.0 in exports.",
        "Performance: historical runs can be long; consider narrowing date range or reducing ticker set.",
    ])

    # Extensibility
    add_heading(document, '10. Extending the System', level=1)
    add_bullets(document, [
        "Adjust thresholds in main.py (e.g., EPS and RS criteria) to tune selectivity.",
        "Add new supplementary metrics in StockAnalyzer.calculate_supplementary_metrics.",
        "Implement DataUpdater.update_data to backfill gaps via yFinance.",
        "Introduce CLI arguments and/or environment variable overrides for Config to support different environments.",
    ])

    # Security
    add_heading(document, '11. Security Notes', level=1)
    add_bullets(document, [
        "Do not commit Firebase service account JSON to version control.",
        "Avoid hardcoding third‑party API keys in source (move to env vars or secrets).",
    ])

    return document


def main() -> None:
    document = build_manual()
    output_name = 'Stock_Analysis_Manual.docx'
    document.save(output_name)
    print(f"Manual generated: {output_name}")


if __name__ == '__main__':
    main()


