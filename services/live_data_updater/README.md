## Live Data Updater (Cloud Run + Cloud Scheduler)

A minimal service that fetches recent yFinance price data and uploads CSVs to Google Cloud Storage. Designed to run daily via Cloud Scheduler calling the Cloud Run service `/run` endpoint.

### How it works
- Flask app exposes:
  - `GET /healthz` for health checks
  - `GET/POST /run` to trigger the update job
- The job reads configuration from environment variables, downloads history for each ticker via yFinance, and writes both a dated snapshot and a `latest` CSV to a GCS bucket.

### Configuration
Set these environment variables on the Cloud Run service:
- `DATA_BUCKET` (required): GCS bucket name (without `gs://`)
- `DATA_PREFIX` (optional): path prefix within the bucket (default `yfinance/daily`)
- `TICKERS` (optional): comma/space/newline-separated list, e.g. `AAPL,MSFT,GOOGL`
- One of:
  - `LOOKBACK_DAYS` (e.g., `7`), or
  - `START_DATE` (format `YYYY-MM-DD`)
- `PRICE_INTERVAL` (optional): yfinance interval (default `1d`)

Credentials:
- In Cloud Run, Application Default Credentials are used automatically.
- For local runs, set `GOOGLE_APPLICATION_CREDENTIALS` to your service account key JSON.

### Local development
```bash
pip install -r requirements.txt
export DATA_BUCKET=your-bucket
export TICKERS=AAPL,MSFT
python app.py
# Visit http://localhost:8080/run
```

### Deploy to Cloud Run (Windows)
Use the provided script and edit variables at the top:
```bat
live_data_updater\gcloud_run_deploy.bat
```
It deploys the service with env vars and prints the service URL.

### Schedule daily runs
Option A: Public service (simpler; less secure)
```bat
gcloud scheduler jobs create http live-data-updater-daily ^
  --project YOUR_PROJECT ^
  --location us-central1 ^
  --schedule "0 5 * * *" ^
  --time-zone "UTC" ^
  --http-method GET ^
  --uri "https://<SERVICE_URL>/run"
```

Option B: Private service with OIDC (recommended)
1) Deploy without `--allow-unauthenticated`.
2) Create (or use) a service account for Scheduler with the `Cloud Run Invoker` role on this service.
3) Create the Scheduler job with OIDC:
```bat
gcloud scheduler jobs create http live-data-updater-daily ^
  --project YOUR_PROJECT ^
  --location us-central1 ^
  --schedule "0 5 * * *" ^
  --time-zone "UTC" ^
  --http-method GET ^
  --uri "https://<SERVICE_URL>/run" ^
  --oidc-service-account-email "scheduler-invoker@YOUR_PROJECT.iam.gserviceaccount.com" ^
  --oidc-token-audience "https://<SERVICE_URL>"
```

### Customize
- Adjust which columns are persisted or any post-processing inside `run_update_job()` in `app.py`.
- Change blob paths by editing `snapshot_blob` and `latest_blob` composition.

### Notes
- Cloud Run request timeout defaults to 15 minutes; keep the number of tickers and `LOOKBACK_DAYS` reasonable.
- For large lists, consider splitting by group or moving to Cloud Run Jobs.


