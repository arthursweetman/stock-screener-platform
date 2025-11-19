import os
import io
from typing import Tuple, Dict, Optional

import pandas as pd
from flask import Flask, jsonify, request
from google.cloud import storage
import yfinance as yf
import traceback
import requests
import time


app = Flask(__name__)
yf.enable_debug_mode()


def _read_csv_from_gcs(bucket_name: str, blob_path: str) -> pd.DataFrame:
	"""Download a CSV from GCS into a pandas DataFrame. Returns empty DataFrame if not found."""
	client = storage.Client()
	bucket = client.bucket(bucket_name)
	blob = bucket.blob(blob_path)
	if not blob.exists():
		return pd.DataFrame()

	data = blob.download_as_bytes()
	df = pd.read_csv(io.BytesIO(data), index_col=0)
	return df


def _write_csv_to_gcs(df: pd.DataFrame, bucket_name: str, blob_path: str) -> str:
	"""Write a pandas DataFrame to GCS as CSV. Returns the gs:// URI."""
	client = storage.Client()
	bucket = client.bucket(bucket_name)
	blob = bucket.blob(blob_path)
	csv_bytes = df.to_csv(index=True).encode("utf-8")
	blob.upload_from_string(csv_bytes, content_type="text/csv")
	return f"gs://{bucket_name}/{blob_path}"


def _include_traceback() -> bool:
	return os.getenv("INCLUDE_TRACEBACK", "").lower() in ("1", "true", "yes", "y")


def _format_error_response(exc: Exception) -> Dict[str, str]:
	if _include_traceback():
		return {"status": "error", "error": str(exc), "traceback": traceback.format_exc()}
	return {"status": "error", "error": str(exc)}


def get_tickers():
    """Return the tickers to update. Leave empty for user implementation."""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.75 Safari/537.36',
        'Accept': 'application/json'
    }
    exchanges = ["nasdaq"]#, "nyse"]
    tickers = []
    for exchange in exchanges:
        ticker_url = f"https://api.nasdaq.com/api/screener/stocks?exchange={exchange}&download=true"
        response = requests.get(ticker_url, headers=headers)
        data = response.json()
        rows = data['data']['rows']
        tickers.extend([(row['symbol'], exchange) for row in rows])
    return tickers


def get_data_for_ticker(ticker: str, exchange: str) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
	"""Return (earnings, balance_sheet, income_statement) for the given ticker from GCS.

	Configure via environment variables (optional with sensible defaults):
	- DATA_BUCKET: GCS bucket name (required)
	"""
	bucket_name = os.getenv("DATA_BUCKET")
	if not bucket_name:
		raise ValueError("Missing required environment variable: DATA_BUCKET")

	earnings_path = f"EARNINGS/{exchange}/{ticker}.csv"
	balance_sheet_path = f"BALANCE_SHEET/{exchange}/{ticker}.csv"
	income_statement_path = f"INCOME_STATEMENT/{exchange}/{ticker}.csv"

	earnings_df = _read_csv_from_gcs(bucket_name, earnings_path)
	balance_sheet_df = _read_csv_from_gcs(bucket_name, balance_sheet_path)
	income_statement_df = _read_csv_from_gcs(bucket_name, income_statement_path)
	if not earnings_df.empty: # If earnings data is found, convert the date columns to datetime
		earnings_df['fiscalDateEnding'] = pd.to_datetime(earnings_df['fiscalDateEnding'], errors='raise')
		earnings_df['reportedDate'] = pd.to_datetime(earnings_df['reportedDate'], errors='raise')

	return earnings_df, balance_sheet_df, income_statement_df


def get_yf_data_for_ticker(ticker: str) -> pd.DataFrame:
	"""Return yfinance data for the ticker."""
	yf_ticker = yf.Ticker(ticker)
	yf_earnings = yf_ticker.earnings_history.sort_index(ascending=False).reset_index()
	
	if yf_earnings is None or yf_earnings.empty:
		return pd.DataFrame()
	
	yf_earnings['quarter'] = pd.to_datetime(yf_earnings['quarter'], errors='raise')  # Ensure quarter is a datetime object
	earnings_dates = yf_ticker.earnings_dates.dropna(how="all").reset_index()['Earnings Date'].dt.tz_localize(None)  # Ensure earnings dates are a datetime object (UTC) - For comparison with the quarter column
	yf_earnings = pd.concat([earnings_dates,yf_earnings])

	def align_dates(yf_earnings):
		test_df = yf_earnings.loc[~yf_earnings['quarter'].isna()]
		while not (test_df['Earnings Date'] >= test_df['quarter']).all():
			yf_earnings['Earnings Date'] = yf_earnings['Earnings Date'].shift()
			test_df = yf_earnings.loc[~yf_earnings['quarter'].isna()]
			if test_df['Earnings Date'].isna().all():
				raise Exception("Date alignment failed. Check code.")
		return test_df

	yf_earnings = align_dates(yf_earnings)
	yf_earnings.columns = ['reportedDate','fiscalDateEnding','reportedEPS','estimatedEPS','surprise','surprisePercentage']
	yf_earnings = yf_earnings.loc[:,['fiscalDateEnding','reportedDate','reportedEPS','estimatedEPS','surprise','surprisePercentage']]

	return yf_earnings


def merge_earnings(earnings_df: pd.DataFrame, yf_earnings_df: pd.DataFrame) -> pd.DataFrame:
	if earnings_df is None:  # If no earnings data is found, return the yf earnings data without merging
		return yf_earnings_df
	is_new_row = ~(yf_earnings_df['fiscalDateEnding'].isin(earnings_df['fiscalDateEnding']))
	new_rows = yf_earnings_df.loc[is_new_row]
	write_to_gcloud = pd.concat([earnings_df, new_rows]).sort_values("fiscalDateEnding", ascending=False).reset_index(drop=True)
	return write_to_gcloud


def write_data_for_ticker(
	ticker: str,
	exchange: str,
	earnings_df: Optional[pd.DataFrame] = None,
	balance_sheet_df: Optional[pd.DataFrame] = None,
	income_statement_df: Optional[pd.DataFrame] = None,
) -> Dict[str, str]:
	"""Write provided DataFrames to GCS under standard paths for the given ticker.

	Returns a dict of dataset name to gs:// URI for those written.
	"""
	bucket_name = os.getenv("DATA_BUCKET")
	if not bucket_name:
		raise ValueError("Missing required environment variable: DATA_BUCKET")

	result: Dict[str, str] = {}

	if earnings_df is not None:
		earnings_path = f"EARNINGS/{exchange}/{ticker}.csv"
		result["earnings"] = _write_csv_to_gcs(earnings_df, bucket_name, earnings_path)

	if balance_sheet_df is not None:
		balance_sheet_path = f"BALANCE_SHEET/{exchange}/{ticker}.csv"
		result["balance_sheet"] = _write_csv_to_gcs(balance_sheet_df, bucket_name, balance_sheet_path)

	if income_statement_df is not None:
		income_statement_path = f"INCOME_STATEMENT/{exchange}/{ticker}.csv"
		result["income_statement"] = _write_csv_to_gcs(income_statement_df, bucket_name, income_statement_path)

	return result


def entry():
	"""Entry function exposed to '/run'."""
	tickers = get_tickers()
	for ticker, exchange in tickers:
		result, status_code = update_ticker(ticker, exchange)
		if status_code != 200:
			return result, status_code
		time.sleep(0.1)
	return jsonify({"status": "success"}), 200



@app.route("/healthz", methods=["GET"])
def healthz():
	return jsonify({"status": "ok"}), 200


@app.route("/", methods=["GET"])
def root():
	return jsonify({"service": "live-data-updater", "endpoints": ["/healthz", "/run", "/run_test_ticker"]}), 200


@app.route("/run", methods=["POST", "GET"])
def trigger_run():
	# Call the user-implemented entry function; currently a stub.
	result, status_code = entry()
	return result, status_code

@app.route("/run_test_ticker", methods=["POST", "GET"])
def run_test_ticker():
	ticker = request.args.get("ticker")
	exchange = request.args.get("exchange")
	if ticker is None or exchange is None:
		return jsonify({"status": "error", "error": "Missing ticker or exchange"}), 400
	return update_ticker(ticker, exchange)

def update_ticker(ticker: str, exchange: str):
	try:
		earnings_df, balance_sheet_df, income_statement_df = get_data_for_ticker(ticker, exchange)
		yf_earnings_df = get_yf_data_for_ticker(ticker)
		if yf_earnings_df.empty: # If no earnings data is found, skip the ticker
			return jsonify({"status": "no_earnings_data", "ticker": ticker, "exchange": exchange}), 200
		updated_earnings_df = merge_earnings(earnings_df, yf_earnings_df)
		write_data_for_ticker(ticker, earnings_df=updated_earnings_df, exchange=exchange)
		return jsonify({"status": "success"}), 200
	except Exception as e:
		return jsonify(_format_error_response(e).update({"ticker": ticker, "exchange": exchange})), 500


if __name__ == "__main__":
	# Local development entrypoint
	port = int(os.getenv("PORT", "8080"))
	app.run(host="0.0.0.0", port=port)

