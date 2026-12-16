import io
import json
import os
from typing import Dict, Any, Tuple
import numpy as np
import yfinance as yf
from yfinance.exceptions import YFException
import pandas as pd
from flask import Flask, jsonify, request
from google.cloud import storage
import firebase_admin
from firebase_admin import app_check, credentials, firestore
import datetime

# Initialize a single Storage client; Cloud Run will reuse the process
_storage_client = storage.Client()
_data_bucket_name = os.environ.get("DATA_BUCKET")

# Initialize Firebase Admin SDK
# firebase_admin.delete_app(firebase_admin.get_app())
firebase_admin.initialize_app(
	credential = credentials.ApplicationDefault(), 
	options = {"projectId": "stonks-420620"}
)
db = firestore.client(database_id=os.environ.get("FIRESTORE_DB"))

app = Flask(__name__)


# Only the website (and local dev, via an App Check debug token) gets past this
@app.before_request
def require_app_check():
	if request.path == "/healthz":
		return None
	try:
		app_check.verify_token(request.headers.get("X-Firebase-AppCheck", ""))
	except Exception:
		return jsonify({"error": "unauthorized"}), 401


# The data changes once a day, so let the browser reuse it for an hour
@app.after_request
def cache_successes(response):
	if response.status_code == 200:
		response.headers["Cache-Control"] = "private, max-age=3600"
	return response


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


def _read_with_exchange_resolution(category: str, ticker: str, exchange: str) -> Tuple[pd.DataFrame, str]:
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


def _build_response(category: str, ticker: str, exchange: str, df: pd.DataFrame) -> Dict[str, Any]:
	return {
		"ticker": ticker,
		"exchange": exchange,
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
		earnings, used_exchange = _read_with_exchange_resolution("EARNINGS", ticker, exchange)
		payload = _build_response("EARNINGS", ticker, used_exchange, earnings)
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
		balance_sheet, used_exchange = _read_with_exchange_resolution("BALANCE_SHEET", ticker, exchange)
		payload = _build_response("BALANCE_SHEET", ticker, used_exchange, balance_sheet)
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
		income_statement, used_exchange = _read_with_exchange_resolution("INCOME_STATEMENT", ticker, exchange)
		payload = _build_response("INCOME_STATEMENT", ticker, used_exchange, income_statement)
		return jsonify(payload), 200
	except FileNotFoundError as e:
		return jsonify({"error": "not found", "detail": str(e)}), 404
	except Exception as e:
		return jsonify({"error": "internal", "detail": str(e)}), 500


@app.get("/get_earnings_processed_data")
def get_earnings_processed_data():
	ticker = request.args.get("ticker", "").strip().upper()
	exchange = request.args.get("exchange", "").strip().lower()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	earnings, used_exchange = _read_with_exchange_resolution("EARNINGS", ticker, exchange)
	incm_stmt, used_exchange = _read_with_exchange_resolution("INCOME_STATEMENT", ticker, exchange)
	earnings_processed = _process_data(earnings, incm_stmt)
	payload = _build_response("EARNINGS", ticker, used_exchange, earnings_processed)
	return jsonify(payload), 200

@app.get("/get_annual_earnings")
def get_annual_earnings():
	ticker = request.args.get("ticker", "").strip().upper()
	exchange = request.args.get("exchange", "").strip().lower()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	earnings, used_exchange = _read_with_exchange_resolution("EARNINGS", ticker, exchange)
	annual_eps = _create_annual_eps(earnings)
	payload = _build_response("EARNINGS", ticker, used_exchange, annual_eps)
	return jsonify(payload), 200


@app.get("/get_company_info")
def get_company_info():
	ticker = request.args.get("ticker", "").strip().upper()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	yf_ticker = yf.Ticker(ticker)
	payload = {
		"ticker": ticker,
		"name": yf_ticker.info.get('longName'),
		"country": yf_ticker.info.get('country'),
		"industry": yf_ticker.info.get('industry'),
		"sector": yf_ticker.info.get('sector'),
		"website": yf_ticker.info.get('website'),
		"company_description": yf_ticker.info.get('longBusinessSummary'),
		"market_cap": "{:,}".format(yf_ticker.info.get('marketCap')) if yf_ticker.info.get('marketCap') is not None else None,
		"floating_shares": "{:,}".format(yf_ticker.info.get('floatShares')) if yf_ticker.info.get('floatShares') is not None else None,
	}
	return jsonify(payload), 200


@app.get("/get_current_picks")
def get_current_picks():
	active_picks = db.collection('active-picks')
	docs = active_picks.stream()
	picks = [doc.id for doc in docs]
	return jsonify({"picks": picks}), 200

@app.get("/get_current_picks_with_data")
def get_current_picks_with_data():
	active_picks = db.collection('active-picks')
	docs = active_picks.stream()
	picks = {doc.id: doc.to_dict() for doc in docs}

	# Add number of passed conditions besides rs_score
	for ticker, data in picks.items():
		if 'conditions_df' in data and isinstance(data['conditions_df'], dict):
			# Exclude 'rs_score' from the conditions count if present
			num_conditions = sum(
				val for key, val in data['conditions_df'].items() if key != 'rs_score'
			)
			picks[ticker]['num_passed_conditions'] = num_conditions
	
	tickers_w_5_conditions = [ticker for ticker, data in picks.items() if data['num_passed_conditions'] >= 5]
	tickers_w_4_conditions = [ticker for ticker, data in picks.items() if data['num_passed_conditions'] == 4]
	tickers_w_rs_score = [ticker for ticker, data in picks.items() if data['conditions_df']['rs_score'] == True]
	tickers_w_sales_growth = [ticker for ticker, data in picks.items() if data['sales_metrics']['4q_sales_growth'][-1] >= 0.15]
	return jsonify({
		"tickers_w_5_conditions": tickers_w_5_conditions, 
		"tickers_w_4_conditions": tickers_w_4_conditions, 
		"tickers_w_rs_score": tickers_w_rs_score,
		"tickers_w_sales_growth": tickers_w_sales_growth,
		"tickers_in_20_perc_of_52_w_high": _get_tickers_in_20_perc_of_52_w_high(tickers=[ticker for ticker, data in picks.items()]),
		"earnings_dates": _get_earnings_dates(tickers=[ticker for ticker, data in picks.items()])
	}), 200

@app.get("/get_institutional_ownership")
def get_institutional_ownership():
	ticker = request.args.get("ticker", "").strip().upper()
	if not ticker:
		return jsonify({"error": "query parameter 'ticker' is required"}), 400
	yf_ticker = yf.Ticker(ticker)
	institutional_holders = yf_ticker.institutional_holders
	# Make data easy to read
	institutional_holders['Date Reported'] = institutional_holders['Date Reported'].dt.strftime('%Y-%m-%d')
	institutional_holders['pctHeld'] = round(institutional_holders['pctHeld'], 2)
	institutional_holders['pctChange'] = round(institutional_holders['pctChange'], 2)
	institutional_holders['Shares'] = institutional_holders['Shares'].apply(lambda x: "{:,}".format(x))
	institutional_holders['Value'] = institutional_holders['Value'].apply(lambda x: "{:,}".format(x))
	payload = _build_response("INSTITUTIONAL_OWNERSHIP", ticker, "unk", institutional_holders)
	return jsonify(payload), 200


@app.get("/get_picks_history")
def get_picks_history():
	# Picks history is kept in the dev db - manually update - temporary
	dev_db = firestore.client(database_id="stonks-dev")
	history = dev_db.collection('picks-history')
	docs = history.stream()
	picks_history = {doc.id: doc.to_dict() for doc in docs}
	cleaned_data = {}

	for date in picks_history.keys():
		# Add number of passed conditions besides rs_score
		for ticker, data in picks_history[date]['tickers'].items():
			if 'conditions_df' in data and isinstance(data['conditions_df'], dict):
				# Exclude 'rs_score' from the conditions count if present
				num_conditions = sum(
					val for key, val in data['conditions_df'].items() if key != 'rs_score'
				)
				picks_history[date]['tickers'][ticker]['num_passed_conditions'] = num_conditions
		tickers_w_5_conditions = [ticker for ticker, data in picks_history[date]['tickers'].items() if data['num_passed_conditions'] >= 5]
		tickers_w_4_conditions = [ticker for ticker, data in picks_history[date]['tickers'].items() if data['num_passed_conditions'] == 4]
		tickers_w_rs_score = [ticker for ticker, data in picks_history[date]['tickers'].items() if data['conditions_df']['rs_score'] == True]
		tickers_w_sales_growth = [ticker for ticker, data in picks_history[date]['tickers'].items() if data['4q_sales_growth'][-1] >= 0.15]
		cleaned_data[date] = {
			'tickers': [t for t in picks_history[date]['tickers'].keys()],
			"tickers_w_sales_growth": tickers_w_sales_growth,
			"tickers_w_rs_score": tickers_w_rs_score,
			"tickers_w_5_conditions": tickers_w_5_conditions,
			"tickers_w_4_conditions": tickers_w_4_conditions
		}
	return jsonify(cleaned_data), 200

def _get_earnings_dates(tickers: list) -> dict:
	earnings_dates = {}
	for ticker in tickers:
		yf_ticker = yf.Ticker(ticker)
		earnings_date = yf_ticker.calendar.get('Earnings Date', None)
		if earnings_date is not None:
			if len(earnings_date) > 0:
				earnings_date = earnings_date[0]
				if datetime.date.today() > (earnings_date + datetime.timedelta(days=1)):
					earnings_date = None
				# else:
				# 	earnings_date = earnings_date.strftime('%Y-%m-%d')
			else:
				earnings_date = None
		else:
			earnings_date = None
		print(ticker, earnings_date)
		earnings_dates[ticker] = earnings_date
	earnings_dates_sorted = {k: v for k, v in sorted(earnings_dates.items(), key=lambda item: item[1] if item[1] is not None else datetime.date.max, reverse=False)}
	earnings_dates_sorted = {k: v.strftime('%Y-%m-%d') for k, v in earnings_dates_sorted.items() if v is not None}
	return earnings_dates_sorted

def _process_data(earnings: pd.DataFrame, incm_stmt: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
	"""Process and clean the EPS and sales data."""
	try:
		# Convert date columns to datetime
		earnings['fiscalDateEnding'] = pd.to_datetime(earnings['fiscalDateEnding'])
		earnings['reportedDate'] = pd.to_datetime(earnings['reportedDate'])
		incm_stmt['fiscalDateEnding'] = pd.to_datetime(incm_stmt['fiscalDateEnding'])
		# self.balance_sheet['fiscalDateEnding'] = pd.to_datetime(self.balance_sheet['fiscalDateEnding'])
		
		# Calculate profit margin
		incm_stmt['profit_margin'] = round(
			incm_stmt['netIncome'] / incm_stmt['totalRevenue'], 2
		)
		
		sales_df = incm_stmt.loc[:, ['fiscalDateEnding', 'totalRevenue', 'profit_margin']]

		# Sort by date (ascending) for feeding to pct change calculation
		earnings = earnings.sort_values("fiscalDateEnding")
		sales_df = sales_df.sort_values("fiscalDateEnding")
		# self.balance_sheet = self.balance_sheet.sort_values("fiscalDateEnding")
		
		# Add time-based columns
		earnings = _add_time_columns(earnings)
		sales_df = _add_time_columns(sales_df)
		
		# Calculate percentage changes
		earnings = _calculate_percentage_changes(earnings, "reportedEPS")
		sales_df = _calculate_percentage_changes(sales_df, "totalRevenue")
		
		# Data manip
		earnings = earnings.sort_values("fiscalDateEnding", ascending=False)
		earnings = earnings.merge(sales_df, on='fiscalDateEnding', how='left', suffixes=('_eps', '_revenue'))
		earnings['fiscalDateEnding'] = earnings['fiscalDateEnding'].dt.strftime('%Y-%m-%d')
		earnings['reportedDate'] = earnings['reportedDate'].dt.strftime('%Y-%m-%d')
		earnings = earnings.loc[:, ['fiscalDateEnding', 'reportedDate', 'reportedEPS', 'pct_change_eps', 'totalRevenue', 'pct_change_revenue', 'profit_margin']]
		earnings['totalRevenue'] = earnings['totalRevenue'].apply(lambda x: "{:,}".format(x) if pd.notnull(x) else x)

		return earnings
		
	except Exception as e:
		raise Exception(f"Error processing data for earnings: {e}")

def _add_time_columns(df: pd.DataFrame) -> None:
	"""Add year and quarter columns to the data."""
	df['quarter'] = df['fiscalDateEnding'].dt.quarter
	df['year'] = df['fiscalDateEnding'].dt.year
	# self.sales_data['year'] = self.sales_data['fiscalDateEnding'].dt.year
	# self.sales_data['quarter'] = self.sales_data['fiscalDateEnding'].dt.quarter
	# self.balance_sheet['quarter'] = self.balance_sheet['fiscalDateEnding'].dt.quarter
	# self.balance_sheet['year'] = self.balance_sheet['fiscalDateEnding'].dt.year
	return df

def _calculate_percentage_changes(df: pd.DataFrame, column: str) -> None:
	"""Calculate percentage changes for EPS and sales by quarter."""
	for quarter in range(1, max(df['quarter']) + 1):
		# percentage change
		quarter_data = df[df['quarter'] == quarter][column]
		df.loc[df['quarter'] == quarter, 'pct_change'] = (
			_calculate_percentage_change(quarter_data)
		)

		# # Balance sheet percentage change
		# balance_sheet_quarter_data = self.balance_sheet[self.balance_sheet['quarter'] == quarter]['totalShareholderEquity']
		# self.balance_sheet.loc[self.balance_sheet['quarter'] == quarter, 'pct_change'] = (
		# 	self._calculate_percentage_change(balance_sheet_quarter_data)
		# )

		# # Sales percentage change
		# sales_quarter_data = self.sales_data[self.sales_data['quarter'] == quarter]['totalRevenue']
		# self.sales_data.loc[self.sales_data['quarter'] == quarter, 'pct_change'] = (
		# 	self._calculate_percentage_change(sales_quarter_data)
		# )

	return df

def _calculate_percentage_change(series: pd.Series) -> pd.Series:
	"""
	Calculate percentage change with special handling for negative values.
	
	Args:
		series: Pandas Series with numeric values
		
	Returns:
		Pandas Series with percentage changes
	"""
	result = []
	if len(series) > 0:
		for i in range(1, len(series)):
			prev = series.iloc[i - 1]
			curr = series.iloc[i]
			
			if prev < -1 and curr >= 0:
				# Transition from large negative to positive
				result.append((curr - prev) / (-1/prev))
			elif prev < 0 and curr >= 0:
				# Transition from negative to positive
				result.append((curr - prev) / (-prev))
			elif prev < 0 and curr < 0:
				# Both negative
				result.append((curr - prev) / (-prev))
			elif prev != 0:
				# Standard percentage change
				result.append((curr - prev) / prev)
			else:
				result.append(np.nan)  # Handle division by zero
		
		result = [round(e, 2) for e in result]
		result = pd.Series([np.nan] + result, index=series.index)
	return result

def _create_annual_eps(earnings: pd.DataFrame) -> None:
	"""Create annual EPS data by summing quarterly EPS."""
	earnings['fiscalDateEnding'] = pd.to_datetime(earnings['fiscalDateEnding'])
	earnings['reportedDate'] = pd.to_datetime(earnings['reportedDate'])
	earnings = earnings.sort_values("fiscalDateEnding")  # Sort by date (ascending) for feeding to pct change calculation
	earnings = _add_time_columns(earnings)
	annual_eps = earnings.groupby("year").agg({"reportedEPS": "sum"})
	annual_eps = annual_eps.reset_index()
	annual_eps['pct_change'] = _calculate_percentage_change(annual_eps['reportedEPS'])
	annual_eps = annual_eps.sort_values("year", ascending=False)  # Sort by date (descending) for displaying in UI
	return annual_eps

def _get_tickers_in_20_perc_of_52_w_high(tickers: list) -> list:
	"""Get tickers within 20% of 52W high price."""
	tickers_in_20_perc_of_52_w_high = []
	for ticker in tickers:
		# print(ticker)
		yf_ticker = yf.Ticker(ticker)
		try:
			price_history = yf_ticker.history(period="1y", interval="1wk")
		except YFException as e:
			# yfinance raises this when a split/dividend falls outside the returned price bars
			# (e.g. a renamed/delisted ticker with no recent prices). Log it and leave the ticker out.
			if "out-of-range" not in str(e):
				raise
			app.logger.warning(f"Skipping {ticker} in 52w-high check: {e}")
			continue
		if price_history.empty:
			continue
		high_price = price_history['High'].max()
		if price_history['Close'].iloc[-1] >= high_price * 0.8:
			tickers_in_20_perc_of_52_w_high.append(ticker)
	return tickers_in_20_perc_of_52_w_high

if __name__ == "__main__":
	port = int(os.environ.get("PORT", "8080"))
	app.run(host="0.0.0.0", port=port)


