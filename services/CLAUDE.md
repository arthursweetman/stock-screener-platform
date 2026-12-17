# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is
A stock-screening system on GCP (project `stonks-420620`, region `us-central1`). Quarterly fundamentals (EPS, income statement, balance sheet) are stored as per-ticker CSVs in GCS. A batch job screens them for EPS/sales growth and price-strength criteria and writes the picks to Firestore. Flask services expose the data to a frontend (Vite dev server on :5173).

## Components (each deploys separately)
- `screener/`: the main screening job (`stonks-main` Cloud Run Job). Code is in `screener/lib/`.
  - `run.py` is the orchestrator: `Config` → `StockAnalysisSystem` → `StockDataProcessor` (loads CSVs via `FileManager`) → `StockAnalyzer` (in `main.py`) → Firestore writes. `run_historical_analysis()` steps from `Config.start_date` to today in 30-day increments.
  - `main.py` `StockAnalyzer`: EPS condition checks (`meets_eps_criteria(min_conditions=4)`), sell criteria, and price/RS metrics via `utils/price_fundamentals.py`. Importing it fetches 8 years of SPY history at module load.
  - `utils/DataFetcher.py`: one-off bulk historical download from the Alpha Vantage premium API (key in the `ALPHAVANTAGE_API_KEY` env var). `DataUpdater.py` is an empty stub.
- `data_updater/`: a daily Cloud Run Job (`job_runner.py` → `app.entry()`). It pulls recent earnings and income statements from yfinance and merges them into the GCS CSVs. See its README for build, job and scheduler commands. Note: `entry()` currently has a hardcoded ticker list in place of `get_tickers()`.
- `api/`: a Flask read API (`/get_*` endpoints, gunicorn via Procfile). It reads GCS CSVs (`DATA_BUCKET`) and Firestore (`FIRESTORE_DB`). Every route but `/healthz` requires a Firebase App Check token (`X-Firebase-AppCheck`); successful responses carry `Cache-Control: private, max-age=3600`. The web app reaches it same-origin (Firebase Hosting rewrite / Vite proxy), so there is no CORS.
- `chart_service/`: a Flask `/chart` endpoint that renders price charts, behind the same App Check gate. `run.py` embeds its URL (`CHART_SERVICE_URL`) in the HTML reports.
- `screener/analysis_output/`: backtest tooling (`simulate_portfolio.py`, notebook). In DEV mode, runs write to `analysis_output/outdata/run_<timestamp>/`.

## Data layout
- GCS bucket (`DATA_BUCKET` env var, default `stonks-data-dev`): `{EARNINGS|INCOME_STATEMENT|BALANCE_SHEET}/{nasdaq|nyse}/{TICKER}.csv`. DEV reads a local copy under `lib/resources/input_data/`; refresh it from `screener/` with `gcloud storage rsync -r gs://stonks-data-dev lib/resources/input_data`.
- Firestore collections: `active-picks` (cleared and rewritten on every run), `new-tickers` (buys), `sell-tickers` (sells), `picks-history` (one doc per date, `YYYY-MM-DD`).

## DEV vs PROD
- Config comes from env vars: `ENV` (`DEV`/`PROD`), `DATA_BUCKET`, `FIRESTORE_DB` (see `.env.example`; `.env` is gitignored).
- DEV reads local CSVs, uses Firestore DB `stonks-dev`, starts from 2025-01-01, writes logs to `logs/stock_analysis.log`, and exports CSV and HTML help reports (template `lib/resources/help.html`).
- PROD reads GCS, uses `stonks-prod`, and analyzes today only.
- Credentials come from Application Default Credentials. For local runs, set `GOOGLE_APPLICATION_CREDENTIALS` to a key JSON.

## Commands
Python 3.11 runs in the containers (the Pipfile says 3.12). Each component has its own `requirements.txt`.
- Main job locally (from `screener/`): `python lib/run.py`. Imports such as `from main import ...` and `from logging_utils...` need `lib/` on `sys.path`. The container sets `PYTHONPATH=/app/lib` and runs `python -m lib.run`.
- Live data updater locally: `cd data_updater; python app.py` (or `python job_runner.py`).
- APIs locally: `python api/app.py` (port 8080) and `python chart_service/app.py` (port 8081).
- Deploy: `cd` into a service folder and run its `gcloud_run*_deploy.bat` (gitignored).
- There is no test suite or linter configured. `lib/logging_utils/test_logging.py` is an ad-hoc script.

## Gotchas
- `StockAnalysisSystem.update_firebase` defines `buy_output` and `sell_output` only in DEV, yet returns them unconditionally.
