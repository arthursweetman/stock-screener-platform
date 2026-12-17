import pandas as pd
import os
import json
from collections import defaultdict
from tqdm import tqdm
import glob


class Institutional_ownership_data_manipulation():
	def __init__(self):
		# Initialize the directory to put the output
		self.out_path = "institutional_ownership"
		os.makedirs(self.out_path, exist_ok=True)

		# Load tickers and company names once (avoid yfinance in hot path)
		self.ticker_meta = self._load_ticker_company_mapping()
		self.tickers = self.ticker_meta["symbol"].tolist()

		self.master_cache_dir = "master_quarter_cache"
		self._cusip_df_cache = {}

	def _load_ticker_company_mapping(self) -> pd.DataFrame:
		"""
		Load ticker→company mapping prioritizing 'ticker-to-company-name.csv'.
		Falls back to 'tickers/nasdaq-listed-symbols.csv' if needed.
		Returns DataFrame with columns: symbol (upper), company_name_norm (upper)
		"""
		mapping_file = "ticker-to-company-name.csv"
		if os.path.exists(mapping_file):
			df = pd.read_csv(mapping_file)
			# Try common column names
			possible_ticker_cols = ["ticker", "Ticker", "symbol", "Symbol"]
			possible_name_cols = ["name","company_name", "Company Name", "CompanyName", "Issuer Name", "IssuerName", "Security Name", "SecurityName", "Name"]
			t_col = next((c for c in possible_ticker_cols if c in df.columns), None)
			n_col = next((c for c in possible_name_cols if c in df.columns), None)
			if t_col is None or n_col is None:
				raise ValueError("ticker-to-company-name.csv must have ticker and company name columns")
			out = pd.DataFrame({
				"symbol": df[t_col].astype(str).str.upper().str.strip(),
				"company_name_norm": df[n_col].astype(str).str.upper().str.strip(),
			})
		else:
			# Fallback to NASDAQ list
			base = pd.read_csv("tickers/nasdaq-listed-symbols.csv")
			name_cols = [
				'Company Name', 'CompanyName', 'Security Name', 'SecurityName', 'Name', 'Issuer Name', 'IssuerName'
			]
			company_col = next((c for c in name_cols if c in base.columns), None)
			if company_col is None:
				base["company_name"] = base["Symbol"].astype(str)
			else:
				base["company_name"] = base[company_col].astype(str)
			out = pd.DataFrame({
				"symbol": base["Symbol"].astype(str).str.upper().str.strip(),
				"company_name_norm": base["company_name"].astype(str).str.upper().str.strip(),
			})
		# Keep 1-4 char tickers only
		out = out.loc[out["symbol"].str.len() < 5, ["symbol", "company_name_norm"]].dropna().drop_duplicates().reset_index(drop=True)
		return out

	def _iter_quarter_dirs(self):
		for name in os.listdir(self.master_cache_dir):
			path = os.path.join(self.master_cache_dir, name)
			if not os.path.isdir(path):
				continue
			# Expecting directory names like 2024_Q2
			parts = name.split('_Q')
			if len(parts) != 2:
				continue
			try:
				year = int(parts[0])
				quarter = int(parts[1])
			except Exception:
				continue
			yield year, quarter, path

	def _scan_cache_once(self):
		# Map of (year, quarter, institution, cusip) -> {date, shares}
		best_position_by_key = {}
		quarters = list(self._iter_quarter_dirs())
		for year, quarter, qdir in tqdm(quarters, desc="Scanning quarters"):
			# Collect JSON filing files for this quarter to get a bounded progress bar
			file_paths = []
			for root, _, files in os.walk(qdir):
				for fname in files:
					if not fname.lower().endswith('.json'):
						continue
					if fname.startswith('entries_'):
						continue
					file_paths.append(os.path.join(root, fname))
			for fpath in tqdm(file_paths, desc=f"{year} Q{quarter} filings", leave=False):
				try:
					with open(fpath, 'r', encoding='utf-8') as f:
						data = json.load(f)
				except Exception:
					continue
				inst_name = data.get('name')
				file_date = data.get('date_filed') or ''
				holdings = data.get('holdings', []) or []
				for h in holdings:
					cusip_raw = (h.get('cusip') or '').upper().replace(' ', '')
					if not cusip_raw:
						continue
					shares_raw = h.get('sshPrnamt')
					try:
						shares_val = float(str(shares_raw).replace(',', ''))
					except Exception:
						shares_val = 0.0
					key = (year, quarter, inst_name, cusip_raw)
					prev = best_position_by_key.get(key)
					# Keep the record with the latest filing date if duplicates appear
					if not prev or (file_date and file_date > prev['date']):
						best_position_by_key[key] = {'date': file_date, 'shares': shares_val}
		return best_position_by_key

	def _aggregate_by_cusip(self, best_position_by_key):
		# Build per (year, quarter, cusip) aggregates: unique institutions and total shares
		institutions_by_cusip_q = defaultdict(set)
		total_shares_by_cusip_q = defaultdict(float)
		for (year, quarter, inst_name, cusip), rec in best_position_by_key.items():
			institutions_by_cusip_q[(year, quarter, cusip)].add(inst_name)
			total_shares_by_cusip_q[(year, quarter, cusip)] += rec.get('shares', 0.0)
		return institutions_by_cusip_q, total_shares_by_cusip_q

	def _get_cusip_df(self, year: int, quarter: int):
		key = (year, quarter)
		if key in self._cusip_df_cache:
			return self._cusip_df_cache[key]
		files = sorted(glob.glob("cusips/cusips_*_cleaned.csv"))
		csv_file = None
		for f in files:
			if f"_{year}_q{quarter}_" in f:
				csv_file = f
				break
		if not csv_file:
			# If exact not found, skip mapping for this quarter
			self._cusip_df_cache[key] = None
			return None
		df = pd.read_csv(csv_file)
		# Normalize issuer names and CUSIP
		if 'ISSUER_NAME' not in df.columns or 'CUSIP' not in df.columns:
			self._cusip_df_cache[key] = None
			return None
		df['ISSUER_NAME_NORM'] = df['ISSUER_NAME'].astype(str).str.upper()
		df['CUSIP_NORM'] = df['CUSIP'].astype(str).str.upper().str.replace(' ', '', regex=False)
		self._cusip_df_cache[key] = df
		return df

	def _build_ticker_to_cusips_for_quarter(self, year: int, quarter: int):
		cusip_df = self._get_cusip_df(year, quarter)
		mapping = {}
		if cusip_df is None or cusip_df.empty:
			return mapping
		issuer_series = cusip_df['ISSUER_NAME_NORM']
		for _, row in tqdm(self.ticker_meta.iterrows(), total=self.ticker_meta.shape[0], desc=f"Map {year} Q{quarter}", leave=False):
			ticker = row['symbol']
			company_upper = row['company_name_norm']
			if not isinstance(company_upper, str) or len(company_upper) < 3:
				continue
			mask = issuer_series.str.contains(company_upper, na=False, regex=False)
			if not mask.any():
				continue
			cusips = cusip_df.loc[mask, 'CUSIP_NORM'].dropna().unique().tolist()
			if cusips:
				mapping[ticker] = cusips
		return mapping

	def run(self):
		# Scan cache once and aggregate by CUSIP per quarter
		best_positions = self._scan_cache_once()
		institutions_by_cusip_q, total_shares_by_cusip_q = self._aggregate_by_cusip(best_positions)

		# Organize available quarters directly from aggregate keys
		quarters = sorted({(y, q) for (y, q, _cusip) in institutions_by_cusip_q.keys()})

		# Build results per ticker, per quarter
		rows = []
		for (year, quarter) in tqdm(quarters, desc="Quarters"):
			# Pre-collect cusips present for this quarter to skip unnecessary tickers later
			cusips_this_q = {cusip for (y, q, cusip) in institutions_by_cusip_q.keys() if y == year and q == quarter}
			if not cusips_this_q:
				continue
			# Build per-quarter in-memory mapping once (no network I/O)
			ticker_to_cusips = self._build_ticker_to_cusips_for_quarter(year, quarter)
			if not ticker_to_cusips:
				continue
			for ticker, cusips_for_ticker in tqdm(ticker_to_cusips.items(), desc=f"{year} Q{quarter} tickers", leave=False):
				# Fast skip if none of this ticker's cusips are in the quarter snapshot
				relevant_cusips = [c for c in cusips_for_ticker if c in cusips_this_q]
				if not relevant_cusips:
					continue
				# Union institutions across all cusips for this ticker and sum shares
				inst_union = set()
				total_shares = 0.0
				for c in relevant_cusips:
					inst_union |= institutions_by_cusip_q.get((year, quarter, c), set())
					total_shares += total_shares_by_cusip_q.get((year, quarter, c), 0.0)
				rows.append({
					'ticker': str(ticker).upper(),
					'year': year,
					'quarter': quarter,
					'num_institutional_investors': len(inst_union),
					'total_institutional_shares_held': int(total_shares)
				})

		if rows:
			df = pd.DataFrame(rows)
			# Optional: sort for readability
			df = df.sort_values(['year', 'quarter', 'ticker'])
			out_file = os.path.join(self.out_path, 'institutional_ownership_master.csv')
			df.to_csv(out_file, index=False)
			print(f"Saved master institutional ownership to {out_file} with {len(df)} rows.")
		else:
			print("No data found in master_quarter_cache to aggregate.")


if __name__=="__main__":
	iodm = Institutional_ownership_data_manipulation()
	iodm.run()