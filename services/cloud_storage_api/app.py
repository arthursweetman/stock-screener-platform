import io
import json
import os
from typing import Dict, Any

import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS
from google.cloud import storage

# Initialize a single Storage client; Cloud Run will reuse the process
_storage_client = storage.Client()
_data_bucket_name = os.environ.get("DATA_BUCKET") or "stonks-data-dev"

app = Flask(__name__)
CORS(app, resources={r"/get_*": {"origins": ["http://localhost:5173"]}})


@app.get("/healthz")
def healthz():
	return ("ok", 200)


def _read_csv_from_gcs(category: str, ticker: str, exchange: str) -> pd.DataFrame:
	"""
	Read a CSV into a Pandas DataFrame from GCS at:
	{category}/{exchange}/{ticker}.csv
	"""
	if not _data_bucket_name:
		raise RuntimeError("DATA_BUCKET env var is not set.")
	if not ticker:
		raise ValueError("ticker is required")

	path = f"{category}/{exchange}/{ticker}.csv"
	bucket = _storage_client.bucket(_data_bucket_name)
	blob = bucket.blob(path)
	if not blob.exists():
		raise FileNotFoundError(f"gs://{_data_bucket_name}/{path}")

	data_bytes = blob.download_as_bytes()
	return pd.read_csv(io.BytesIO(data_bytes), index_col=0)


def _read_with_exchange_resolution(category: str, ticker: str, exchange: str):
	"""
	Read CSV resolving exchange:
	- If exchange is provided (non-empty), use it directly.
	- If not provided, try 'nasdaq' first, then 'nyse'.
	Returns (df, used_exchange).
	"""
	ex = (exchange or "").strip().lower()
	if ex:
		df = _read_csv_from_gcs(category=category, ticker=ticker, exchange=ex)
		return df, ex

	for candidate in ("nasdaq", "nyse"):
		try:
			df = _read_csv_from_gcs(category=category, ticker=ticker, exchange=candidate)
			return df, candidate
		except FileNotFoundError:
			continue

	raise FileNotFoundError(f"gs://{_data_bucket_name}/{category}/{{nasdaq,nyse}}/{ticker}.csv")


def _df_to_json_records(df: pd.DataFrame) -> Any:
	"""
	Serialize a DataFrame to JSON records with proper null handling.
	Returns a Python object suitable for jsonify().
	"""
	# Using pandas' to_json ensures NaN -> null, then parse back to Python
	return json.loads(df.to_json(orient="records"))


def _build_response(category: str, ticker: str, exchange: str) -> Dict[str, Any]:
	df, used_exchange = _read_with_exchange_resolution(category=category, ticker=ticker, exchange=exchange)
	if df.empty:
		raise FileNotFoundError(f"gs://{_data_bucket_name}/{category}/{used_exchange}/{ticker}.csv")
	return {
		"ticker": ticker,
		"exchange": used_exchange,
		"category": category,
		"columns": list(df.columns),
		"rows": _df_to_json_records(df),
	}


@app.get("/get_earnings")
def get_earnings():
	ticker = request.args.get("ticker", "").strip().upper()
	exchange = request.args.get("exchange", "").strip().lower()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	try:
		payload = _build_response("EARNINGS", ticker, exchange)
		return jsonify(payload), 200
	except FileNotFoundError as e:
		return jsonify({"error": "not found", "detail": str(e)}), 404
	except Exception as e:
		return jsonify({"error": "internal", "detail": str(e)}), 500


@app.get("/get_balance_sheet")
def get_balance_sheet():
	ticker = request.args.get("ticker", "").strip().upper()
	exchange = request.args.get("exchange", "").strip().lower()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	try:
		payload = _build_response("BALANCE_SHEET", ticker, exchange)
		return jsonify(payload), 200
	except FileNotFoundError as e:
		return jsonify({"error": "not found", "detail": str(e)}), 404
	except Exception as e:
		return jsonify({"error": "internal", "detail": str(e)}), 500


@app.get("/get_income_statement")
def get_income_statement():
	ticker = request.args.get("ticker", "").strip().upper()
	exchange = request.args.get("exchange", "").strip().lower()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	try:
		payload = _build_response("INCOME_STATEMENT", ticker, exchange)
		return jsonify(payload), 200
	except FileNotFoundError as e:
		return jsonify({"error": "not found", "detail": str(e)}), 404
	except Exception as e:
		return jsonify({"error": "internal", "detail": str(e)}), 500


if __name__ == "__main__":
	port = int(os.environ.get("PORT", "8080"))
	app.run(host="0.0.0.0", port=port)


