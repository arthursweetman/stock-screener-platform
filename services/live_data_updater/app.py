import os
import io
from typing import Tuple, Dict, Optional

import pandas as pd
from google.cloud import storage
import yfinance as yf
import requests
import logging
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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


def get_tickers():
	"""Return the tickers to update. Leave empty for user implementation."""
	headers = {
	    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.75 Safari/537.36',
	    'Accept': 'application/json'
	}
	exchanges = ["nasdaq", "nyse"]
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
	bucket_name = os.getenv("DATA_BUCKET") or "stonks-data-dev"
	if not bucket_name:
		raise ValueError("Missing required environment variable: DATA_BUCKET")

	earnings_path = f"EARNINGS/{exchange}/{ticker}.csv"
	balance_sheet_path = f"BALANCE_SHEET/{exchange}/{ticker}.csv"
	income_statement_path = f"INCOME_STATEMENT/{exchange}/{ticker}.csv"

	earnings_df = _read_csv_from_gcs(bucket_name, earnings_path)
	balance_sheet_df = _read_csv_from_gcs(bucket_name, balance_sheet_path)
	income_statement_df = _read_csv_from_gcs(bucket_name, income_statement_path)
	if not earnings_df.empty: # If earnings data is found, convert the fiscalDateEnding and reportedDate columns to datetime
		earnings_df['fiscalDateEnding'] = pd.to_datetime(earnings_df['fiscalDateEnding'], errors='raise')
		earnings_df['reportedDate'] = pd.to_datetime(earnings_df['reportedDate'], errors='raise')
		
	if not income_statement_df.empty: # If income statement data is found, convert the fiscalDateEnding column to datetime
		income_statement_df['fiscalDateEnding'] = pd.to_datetime(income_statement_df['fiscalDateEnding'], errors='raise')

	return earnings_df, balance_sheet_df, income_statement_df


def get_yf_data_for_ticker(ticker: str) -> (pd.DataFrame, pd.DataFrame):
	"""Return yfinance data for the ticker."""
	yf_ticker = yf.Ticker(ticker)
	yf_earnings = yf_ticker.earnings_history.sort_index(ascending=False).reset_index()
	yf_income_stmt = yf_ticker.quarterly_income_stmt.T.reset_index(names='fiscalDateEnding')
	
	def align_dates(yf_earnings):
		test_df = yf_earnings.loc[~yf_earnings['quarter'].isna()]
		while not test_df['Earnings Date'].ge(test_df['quarter']).all():
			yf_earnings['Earnings Date'] = yf_earnings['Earnings Date'].shift()
			test_df = yf_earnings.loc[~yf_earnings['quarter'].isna()]
			if test_df['Earnings Date'].isna().all():
				raise Exception("Date alignment failed. Check code.")
		return test_df
	
	if not (yf_earnings is None or yf_earnings.empty):
		yf_earnings['quarter'] = pd.to_datetime(yf_earnings['quarter'], errors='raise')  # Ensure quarter is a datetime object
		earnings_dates = yf_ticker.earnings_dates.dropna(how="all").reset_index()['Earnings Date'].dt.tz_localize(None)  # Ensure earnings dates are a datetime object (UTC) - For comparison with the quarter column
		yf_earnings = pd.concat([earnings_dates,yf_earnings])

		yf_earnings = align_dates(yf_earnings)
		yf_earnings.columns = ['reportedDate','fiscalDateEnding','reportedEPS','estimatedEPS','surprise','surprisePercentage']
		yf_earnings = yf_earnings.loc[:,['fiscalDateEnding','reportedDate','reportedEPS','estimatedEPS','surprise','surprisePercentage']]

	else:
		yf_earnings = pd.DataFrame()

	if not (yf_income_stmt is None or yf_income_stmt.empty):
		name_map = {
			'fiscalDateEnding': 'fiscalDateEnding',
			'Gross Profit': 'grossProfit',
			'Total Revenue': 'totalRevenue',
			'Cost Of Revenue': 'costOfRevenue',
			'Operating Income': 'operatingIncome',
			'Selling General And Administration': 'sellingGeneralAndAdministrative',
			'Research And Development': 'researchAndDevelopment',
			'Operating Expense': 'operatingExpenses',
			'Pretax Income': 'incomeBeforeTax',
			'Net Income Continuous Operations': 'netIncomeFromContinuingOperations',
			'EBIT': 'ebit',
			'EBITDA': 'ebitda',
			'Net Income': 'netIncome',
		}
		yf_income_stmt.rename(columns=name_map, inplace=True)
		# Yahoo stopped sending Total Revenue in Dec 2026 (yfinance issue #3095). Per quarter, use it if present,
		# else grossProfit + costOfRevenue (only when both exist), else Operating Revenue (e.g. banks, REITs).
		col = lambda name: pd.to_numeric(yf_income_stmt.get(name, pd.Series(index=yf_income_stmt.index, dtype=float)), errors='coerce')
		yf_income_stmt['totalRevenue'] = col('totalRevenue').fillna(col('grossProfit') + col('costOfRevenue')).fillna(col('Operating Revenue'))
	else:
		yf_income_stmt = pd.DataFrame()

	return yf_earnings, yf_income_stmt


def merge_earnings(earnings_df: pd.DataFrame, yf_earnings_df: pd.DataFrame) -> pd.DataFrame:
	if earnings_df is None:  # If no earnings data is found, return the yf earnings data without merging
		return yf_earnings_df
	is_new_row = ~(yf_earnings_df['fiscalDateEnding'].isin(earnings_df.get('fiscalDateEnding', [])))
	new_rows = yf_earnings_df.loc[is_new_row]
	updated_df = pd.concat([earnings_df, new_rows])

	# Set the fiscalDateEnding column as the index in order to do combine_first operation
	updated_df = updated_df.set_index('fiscalDateEnding')
	yf_earnings_df = yf_earnings_df.set_index('fiscalDateEnding')
	# combine_first operation to fill in any previous null values that are now present in the yf earnings data
	write_to_gcloud = updated_df.combine_first(yf_earnings_df)
	# Reset the index and sort the dataframe by fiscalDateEnding in descending order
	write_to_gcloud = write_to_gcloud.reset_index()
	write_to_gcloud = write_to_gcloud.sort_values("fiscalDateEnding", ascending=False)
	return write_to_gcloud


def merge_income_statement(income_statement_df: pd.DataFrame, yf_income_statement_df: pd.DataFrame) -> pd.DataFrame:
	if income_statement_df is None:  # If no income statement data is found, return the yf income statement data without merging
		return yf_income_statement_df
	is_new_row = ~(yf_income_statement_df['fiscalDateEnding'].isin(income_statement_df.get('fiscalDateEnding', [])))
	new_rows = yf_income_statement_df.loc[is_new_row]
	updated_df = pd.concat([income_statement_df, new_rows])

	# Set the fiscalDateEnding column as the index in order to do combine_first operation
	updated_df = updated_df.set_index('fiscalDateEnding')
	yf_income_statement_df = yf_income_statement_df.set_index('fiscalDateEnding')
	# combine_first operation to fill in any previous null values that are now present in the yf income statement data
	write_to_gcloud = updated_df.combine_first(yf_income_statement_df)
	# Reset the index and sort the dataframe by fiscalDateEnding in descending order
	write_to_gcloud = write_to_gcloud.reset_index()
	write_to_gcloud = write_to_gcloud.sort_values("fiscalDateEnding", ascending=False)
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
	bucket_name = os.getenv("DATA_BUCKET") or "stonks-data-dev"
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


def update_ticker(ticker: str, exchange: str) -> Dict[str, str]:
	try:
		# s = time.time()
		earnings_df, balance_sheet_df, income_statement_df = get_data_for_ticker(ticker, exchange)
		# print(f"GCS data fetch: {round(time.time() - s, 2)} s")
		# s = time.time()
		yf_earnings_df, yf_income_statement_df = get_yf_data_for_ticker(ticker)
		# print(f"yFinance data fetch: {round(time.time() - s, 2)} s")
		status = ""
		if yf_earnings_df.empty:  # If no earnings data is found, skip the ticker
			status += "no_earnings_data "
			updated_earnings_df = None
		else:
			updated_earnings_df = merge_earnings(earnings_df, yf_earnings_df)
		if yf_income_statement_df.empty:  # If no income statement data is found, skip the ticker
			status += "no_income_statement_data "
			updated_income_statement_df = None
		else:
			updated_income_statement_df = merge_income_statement(income_statement_df, yf_income_statement_df)
		# s = time.time()
		write_data_for_ticker(
			ticker,
			exchange=exchange,
			earnings_df=updated_earnings_df,
			income_statement_df=updated_income_statement_df,
		)
		# print(f"GCS data writing: {round(time.time() - s, 2)} s")
		return {"status": "success" + (" - " + status if status else ""), "ticker": ticker, "exchange": exchange}
	except Exception as e:
		return {"status": "error", "error": str(e), "ticker": ticker, "exchange": exchange}


def entry() -> Dict[str, list]:
	"""Batch entry point for Cloud Run Jobs."""
	tickers = get_tickers()
	n = len(tickers)
	logger.info(f"Updating {n} tickers...")
	results: list[Dict[str, str]] = []
	i = 0
	for ticker, exchange in tickers:
		results.append(update_ticker(ticker, exchange))
		# print(results[-1])
		if results[-1]['status'] == "error":
			logger.error(f"Error updating ticker {ticker}: {results[-1]['error']}")
		i += 1
		if i % 100 == 0:
			logger.info(f"Updated {i} of {n} tickers...")
	return {"updated": results}


if __name__ == "__main__":
	# Local execution: run once
	logger.info(entry())

