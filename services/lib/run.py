import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf
import os
import logging
import warnings
import firebase_admin
from firebase_admin import credentials, firestore
from main import StockAnalyzer
import datetime
import tqdm
import json
import shutil
import time
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from logging_utils.logging_config import setup_logging, log_performance, log_error_with_context
from google.cloud import storage
import io

with open("conf/DEV/my_secrets.cfg", "r") as f:
    secrets = json.load(f)

# Initialize logger
logger = setup_logging(
    log_level=logging.INFO,
    log_file="logs/stock_analysis.log" if secrets["ENV"] == "DEV" else None
)
logging.captureWarnings(True)


@dataclass
class Config:
    """Configuration settings for the stock analysis system."""
    ENV: str = secrets["ENV"]
    start_date: datetime.datetime = datetime.datetime.strptime("2025-01-01", "%Y-%m-%d") if ENV == "DEV" else datetime.datetime.today()
    project_id: str = "stonks-420620"
    firestore_db_id: str = "stonks-dev" if ENV == "DEV" else "stonks-prod"
    data_bucket_name: str = os.getenv("DATA_BUCKET") or "stonks-data-dev"
    eps_dir: str = "lib/resources/input_data/EARNINGS" if ENV == "DEV" else "EARNINGS"
    sales_dir: str = "lib/resources/input_data/INCOME_STATEMENT" if ENV == "DEV" else "INCOME_STATEMENT"
    balance_sheet_dir: str = "lib/resources/input_data/BALANCE_SHEET" if ENV == "DEV" else "BALANCE_SHEET"
    exchanges = ["nasdaq", "nyse"]
    analysis_dir: str = "lib/resources/other_data/analysis" if ENV == "DEV" else None
    output_dir: str = "analysis_output/outdata" if ENV == "DEV" else None
    chart_service_url: str = secrets["CHART_SERVICE_URL"]


class FileManager:
    """Manages file operations."""
    
    def __init__(self, config: Config):
        """
        Initialize the file manager.
        """
        self.config = config
        if self.config.ENV != "DEV":
            self.client = storage.Client()
            self.bucket = self.client.bucket(self.config.data_bucket_name)
    

    def listdir(self, directory: str) -> List[str]:
        """List directory contents in GCS bucket."""
        if self.config.ENV != "DEV":
            blobs = self.bucket.list_blobs(prefix=directory)
            filepaths = [blob.name for blob in blobs]
            filenames = [filepath.split("/")[-1] for filepath in filepaths if filepath.lower().endswith(".csv")]
            logger.info(f"Found {len(filenames)} csv files in {directory}")
            logger.info(f"Filenames: {filenames}")
            return filenames
        else:
            return os.listdir(directory)

    def read_csv(self, filepath: str) -> pd.DataFrame:
        """Read a CSV file from GCS bucket."""
        if self.config.ENV != "DEV":
            blob = self.bucket.blob(filepath)
            if not blob.exists():
                raise FileNotFoundError(f"GCS object not found: {filepath}")
            data_bytes = blob.download_as_bytes()
            return pd.read_csv(io.BytesIO(data_bytes), index_col=0)
        else:
            return pd.read_csv(filepath)
    

class FirebaseManager:
    """Manages Firebase/Firestore connections and operations."""
    
    def __init__(self, config: Config):
        """
        Initialize Firebase connection.
        
        Args:
            config: Configuration object containing Firebase settings
        """
        self.config = config
        self.db = None
        self.database_id = self.config.firestore_db_id
        self._initialize_firebase()
    
    def _initialize_firebase(self) -> None:
        """Initialize Firebase Admin SDK with proper error handling."""
        # Force clean initialization by deleting any existing apps
        try:
            firebase_admin.delete_app(firebase_admin.get_app())
            firebase_admin.initialize_app(
                credential = credentials.ApplicationDefault(), 
                options = {"projectId": self.config.project_id}
            )
            logger.info("Firebase Admin SDK initialized successfully with Application Default Credentials")
        except Exception as e:
            logger.error(f"Error initializing Firebase Admin SDK: {e}")
            raise
    
    def get_client(self) -> firestore.Client:
        """Get Firestore client with connection test."""
        if self.db is None:
            try:
                self.db = firestore.client(database_id=self.database_id)
                logger.info(f"Firestore client created successfully for database {self.database_id}")
                
                # Test the connection
                self._test_connection()
                
            except Exception as e:
                logger.error(f"Error connecting to Firestore: {e}")
                raise
        
        return self.db
    
    def _test_connection(self) -> None:
        """Test Firestore connection by accessing a collection."""
        try:
            products_ref = self.db.collection('active-picks')
            docs = products_ref.stream()
            
            logger.info(f"Connected to Firestore successfully")
            
            doc_count = 0
            for doc in docs:
                doc_count += 1
            
            if doc_count == 0:
                logger.info(f"No documents found in 'active-picks' collection for database {self.database_id}")
            else:
                logger.info(f"Found {doc_count} documents in 'active-picks' collection for database {self.database_id}")
                
        except Exception as e:
            logger.error(f"Error testing Firestore connection for database {self.database_id}: {e}")
    
    def clear_collection(self, collection_name: str, batch_size: int = 500) -> int:
        """
        Clear all documents in a Firestore collection using batch operations.
        
        Args:
            collection_name: Name of the collection to clear
            batch_size: Number of documents to delete in each batch (max 500)
        
        Returns:
            Number of documents deleted
        """
        try:
            collection_ref = self.db.collection(collection_name)
            deleted_count = 0
            
            # Get all documents in the collection
            docs = collection_ref.stream()
            
            # Process in batches
            batch = self.db.batch()
            batch_count = 0
            
            for doc in docs:
                batch.delete(doc.reference)
                batch_count += 1
                deleted_count += 1
                
                # Commit batch when it reaches the limit
                if batch_count >= batch_size:
                    batch.commit()
                    logger.info(f"Deleted batch of {batch_count} documents from {collection_name} for database {self.database_id}")
                    batch = self.db.batch()
                    batch_count = 0
            
            # Commit any remaining documents
            if batch_count > 0:
                batch.commit()
                logger.info(f"Deleted final batch of {batch_count} documents from {collection_name} for database {self.database_id}")
            
            logger.info(f"Total deleted: {deleted_count} documents from {collection_name} for database {self.database_id}")
            return deleted_count

        except Exception as e:
            logger.error(f"Error clearing collection {collection_name} for database {self.database_id}: {e}")
            return 0


class StockDataProcessor:
    """Processes stock data and performs analysis."""
    
    def __init__(self, config: Config):
        """
        Initialize the stock data processor.
        
        Args:
            config: Configuration object
        """
        self.config = config
        self.fm = FileManager(config)
    
    def get_tickers(self) -> List[Tuple[str, str]]:
        """Get list of available tickers from EPS directory."""
        tickers_and_exchanges = list()
        non_common_stock_tickers = list()
        try:
            for exchange in self.config.exchanges:
                eps_dir = os.path.join(self.config.eps_dir, exchange)
                sales_dir = os.path.join(self.config.sales_dir, exchange)
                balance_sheet_dir = os.path.join(self.config.balance_sheet_dir, exchange)
                filenames = list(
                    set(self.fm.listdir(eps_dir)) & 
                    set(self.fm.listdir(sales_dir)) & 
                    set(self.fm.listdir(balance_sheet_dir))
                )
                logger.info(f"Found {len(filenames)} filenames in {exchange} directory")
                logger.info(f"Filenames: {filenames}")
                for filename in filenames:
                    ticker = filename.upper().split(".")[0]
                    # if yf_ticker.info.get("marketCap") is None:
                    #     # Proxy to detemine if the ticker is a common stock
                    #     non_common_stock_tickers.append(ticker)
                    #     continue
                    if filename.lower().endswith(".csv"):
                        tickers_and_exchanges.append((ticker, exchange))
            # Remove duplicates and also make note of duplicates in the logs
            tickers = pd.Series([t[0] for t in tickers_and_exchanges])
            duplicates = tickers[tickers.duplicated()]
            logger.info(f"Found {len(non_common_stock_tickers)} non-common stock tickers: {non_common_stock_tickers}")
            for d in duplicates:
                logger.info(f"Duplicate ticker: {d} - Found {d} in the NASDAQ and NYSE directories")
        except FileNotFoundError as e:
            logger.error(f"Error getting tickers: {e}")
            return []
        return tickers_and_exchanges
    
    def load_stock_data(self, ticker: str, exchange: str, curr_date: datetime.datetime) -> Optional[Dict[str, pd.DataFrame]]:
        """
        Load EPS and sales data for a ticker.
        
        Args:
            ticker: Stock ticker symbol
            exchange: Stock exchange
            curr_date: Current analysis date
            
        Returns:
            Dictionary containing EPS and sales DataFrames, or None if data unavailable
        """
        try:
            eps_path = f"{self.config.eps_dir}/{exchange}/{ticker}.csv"
            sales_path = f"{self.config.sales_dir}/{exchange}/{ticker}.csv"
            balance_sheet_path = f"{self.config.balance_sheet_dir}/{exchange}/{ticker}.csv"

            eps = self.fm.read_csv(eps_path)
            sales = self.fm.read_csv(sales_path)
            balance_sheet = self.fm.read_csv(balance_sheet_path)

            missing_data = []
            if eps.empty:
                missing_data.append("EPS")
            if sales.empty:
                missing_data.append("Sales")
            if balance_sheet.empty:
                missing_data.append("Balance Sheet")
            if missing_data:
                # logger.warning(f"No {', '.join(missing_data)} data found for {ticker}")
                return None
            
            # Filter data to current date
            eps = eps.loc[pd.to_datetime(eps.reportedDate) <= curr_date]
            sales = sales.loc[pd.to_datetime(sales.fiscalDateEnding) <= curr_date]
            balance_sheet = balance_sheet.loc[pd.to_datetime(balance_sheet.fiscalDateEnding) <= curr_date]
            
            if eps.empty or sales.empty or balance_sheet.empty:
                logger.debug(f"No EPS, Sales, and/or Balance Sheet data found for {ticker} before {curr_date.strftime('%Y-%m-%d')}")
                return None
            
            return {'eps': eps, 'sales': sales, 'balance_sheet': balance_sheet}
            
        except Exception as e:
            log_error_with_context(logger, e, "loading stock data", ticker)
            return None
    
    def analyze_ticker(self, ticker: str, stock_data: Dict[str, pd.DataFrame], curr_date: datetime.datetime) -> Optional[Dict[str, Any]]:
        """
        Analyze a single ticker with supplementary metrics.
        
        Args:
            ticker: Stock ticker symbol
            stock_data: Dictionary containing EPS and sales DataFrames
            
        Returns:
            Dictionary containing analysis results if successful, None otherwise
        """
        try:
            # Run main analysis
            self.analyzer = StockAnalyzer(
                ticker=ticker,
                eps_data=stock_data['eps'],
                sales_data=stock_data['sales'],
                balance_sheet=stock_data['balance_sheet'],
                curr_date=curr_date,
                config=self.config
            )
            
            # Check if stock meets sell criteria
            # if ticker=="WFRD":
            #     pass
            if self.analyzer.meets_sell_criteria():
                self.sell_stocks.append(ticker)
            
            # Check if stock meets criteria
            if not self.analyzer.meets_eps_criteria(min_conditions=4):
                return None
            
            # Get comprehensive results including supplementary metrics
            analysis_results = self.analyzer.get_comprehensive_results()
            
            return analysis_results
            
        except Exception as e:
            log_error_with_context(logger, e, "analyzing ticker", ticker)
            return None
    
    def process_all_tickers(self, curr_date: datetime.datetime) -> Dict[str, Any]:
        """
        Process all available tickers and return analysis results.
        
        Args:
            curr_date: Current analysis date
            
        Returns:
            Dictionary containing analysis results for qualifying stocks
        """
        start_time = time.time()
        curr_data = {}
        tickers_and_exchanges = self.get_tickers()
        self.sell_stocks = []  # Initialize array of stocks to sell when starting to process all tickers
        
        logger.info(f"Processing {len(tickers_and_exchanges)} tickers for date {curr_date.strftime('%Y-%m-%d')}")
        
        qualifying_count = 0
        error_count = 0

        non_analyzed_tickers = list()
        
        i = 0
        for ticker, exchange in tqdm.tqdm(tickers_and_exchanges, desc="Analyzing stocks") if self.config.ENV == "DEV" else tickers_and_exchanges:
            try:
                if self.config.ENV != "DEV":
                    i += 1
                    if i % 100 == 0:
                        logger.info(f"Processed {i} of {len(tickers_and_exchanges)} tickers")
                stock_data = self.load_stock_data(ticker, exchange, curr_date)
                
                if stock_data is None:
                    non_analyzed_tickers.append(ticker)
                    continue
                
                analysis_results = self.analyze_ticker(ticker, stock_data, curr_date)
                
                if analysis_results is not None:
                    curr_data[ticker] = analysis_results
                    qualifying_count += 1
                    
            except Exception as e:
                log_error_with_context(logger, e, "ticker processing", ticker)
                error_count += 1
        
        logger.info(f"Found {len(non_analyzed_tickers)} non-analyzed tickers: {non_analyzed_tickers}")
        end_time = time.time()
        log_performance(logger, "ticker processing", start_time, end_time, 
                       f"processed {len(tickers_and_exchanges)} tickers, {qualifying_count} qualifying, {error_count} errors")
        
        logger.info(f"Found {len(curr_data)} qualifying stocks out of {len(tickers_and_exchanges)} processed")
        return curr_data


class DataExporter:
    """Handles data export and file operations."""
    
    def __init__(self, config: Config, run_dir: Optional[str] = None):
        """
        Initialize the data exporter.
        
        Args:
            config: Configuration object
        """
        self.config = config
        self.run_dir = run_dir
    
    def export_tickers_data(self, tickers: List[str], curr_date: datetime.datetime, 
                           data: Dict[str, Any], action: str = "buy") -> List[Dict[str, Any]]:
        """
        Export data for tickers with action column (buy or sell).
        
        Args:
            tickers: List of ticker symbols
            curr_date: Current analysis date
            data: Data dictionary (current or old)
            action: 'buy' or 'sell'
        Returns:
            List of dictionaries containing ticker data
        """
        output = []
        # Store results under the per-run directory
        base_results_dir = os.path.join(self.run_dir or self.config.output_dir, "results")
        out_dir = os.path.join(base_results_dir, f"{action}_tickers_{curr_date.strftime('%Y-%m-%d')}")
        out_subdir = f"{out_dir}/data"
        os.makedirs(out_dir, exist_ok=True)
        os.makedirs(out_subdir, exist_ok=True)
        for ticker in tickers:
            try:
                # Get price info from yfinance
                price = None
                today_price = None
                import yfinance as yf
                ticker_data = yf.Ticker(ticker)
                # For both buy and sell actions, get historical price at action date
                price = self._get_historical_price(ticker_data, curr_date)
                # For both actions, get current price
                today_price = self._get_current_price(ticker_data)
                # Get sales support
                sales_support = self._calculate_sales_support(data[ticker]) if ticker in data else None
                # Get supplementary metrics
                supplementary_metrics = data[ticker].get('supplementary_metrics', {}) if ticker in data else {}
                # Create output record
                output_record = {
                    'ticker': ticker,
                    'action': action,
                    'price': round(price, 2) if price is not None else None,
                    'today_price': round(today_price, 2) if today_price is not None else None,
                    'sales_support': sales_support,
                    'date': curr_date,
                }
                # Add sales metrics if available
                if 'sales_metrics' in data.get(ticker, {}) and '4q_sales_growth' in data[ticker]['sales_metrics']:
                    output_record['prev_q_sales_growth'] = round(data[ticker]['sales_metrics']['4q_sales_growth'][-1], 2)
                # Dynamically add all supplementary metrics
                for category, metrics in supplementary_metrics.items():
                    for metric_name, value in metrics.items():
                        output_record[f"{metric_name}"] = value
                output.append(output_record)
                # If buy action, also render help report into the run directory
                if action == "buy":
                    try:
                        self._render_help_report(
                            ticker=ticker,
                            curr_date=curr_date,
                            price=price,
                            today_price=today_price,
                            sales_support=sales_support,
                            data=data
                        )
                    except Exception as e:
                        log_error_with_context(logger, e, "rendering help report", ticker)
            except Exception as e:
                log_error_with_context(logger, e, f"exporting ticker data ({action})", ticker)
        # Save output files
        self._save_output_files(output, out_dir)
        return output
    
    def _get_historical_price(self, ticker_data: yf.Ticker, curr_date: datetime.datetime) -> float:
        """Get historical price for a specific date."""
        try:
            price_data = ticker_data.history(
                start=curr_date,
                end=curr_date + datetime.timedelta(days=7)
            )
            return price_data['Close'].iloc[0]
        except Exception as e:
            logger.warning(f"Error getting historical price: {e}")
            return 0.0
    
    def _get_current_price(self, ticker_data: yf.Ticker) -> float:
        """Get current price."""
        try:
            price_data = ticker_data.history(
                start=datetime.datetime.today() - datetime.timedelta(days=7),
                end=datetime.datetime.today()
            )
            return price_data['Close'].iloc[-1]
        except Exception as e:
            logger.warning(f"Error getting current price: {e}")
            return 0.0
    
    def _calculate_sales_support(self, ticker_data: Dict[str, Any]) -> bool:
        """Calculate if sales support criteria are met."""
        try:
            sales_metrics = ticker_data.get('sales_metrics', {})
            if not sales_metrics or '4q_sales_growth' not in sales_metrics:
                return False
                
            sales_growth = sales_metrics['4q_sales_growth'][-1]
            recent_growth = pd.Series(sales_metrics['4q_sales_growth']).diff().iloc[-3:]
            
            return (sales_growth >= 0.25) or (recent_growth > 0).all()
        except Exception:
            return False
    
    def _copy_analysis_files(self, ticker: str, out_subdir: str) -> None:
        """DEPRICATED - Copy analysis files to output directory."""
        try:
            shutil.copy(f"{self.config.eps_dir}/{ticker}.csv", f"{out_subdir}/{ticker}_eps.csv")
            shutil.copy(f"{self.config.sales_dir}/{ticker}.csv", f"{out_subdir}/{ticker}_sales.csv")
            shutil.copy(f"{self.config.analysis_dir}/{ticker}_analysis.csv", f"{out_subdir}/{ticker}_analysis.csv")
        except Exception as e:
            log_error_with_context(logger, e, "copying analysis files", ticker)
    
    def _save_output_files(self, output: List[Dict[str, Any]], out_dir: str) -> None:
        """Save output data to files."""
        if output:
            pd.DataFrame(output).to_csv(f"{out_dir}/new_tickers.csv", index=False)

    def _ensure_run_dirs(self) -> Dict[str, str]:
        """Ensure the per-run directory and subdirectories exist; copy CSS."""
        if not self.run_dir:
            # Fallback to dated run dir under output_dir
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            self.run_dir = os.path.join(self.config.output_dir, f"run_{ts}")
        os.makedirs(self.run_dir, exist_ok=True)
        charts_dir = os.path.join(self.run_dir, "charts")
        os.makedirs(charts_dir, exist_ok=True)
        help_dir = os.path.join(self.run_dir, "help_files")
        os.makedirs(help_dir, exist_ok=True)
        # Copy CSS once per run
        css_src = os.path.join("lib", "resources", "help.css")
        css_dst = os.path.join(help_dir, "help.css")
        try:
            if os.path.exists(css_src):
                shutil.copy(css_src, css_dst)
        except Exception as e:
            log_error_with_context(logger, e, "copying help.css", css_src)
        return {"charts_dir": charts_dir, "help_dir": help_dir, "css": css_dst}

    def _render_help_report(self, ticker: str, curr_date: datetime.datetime, price: float, today_price: float, sales_support: Optional[bool], data: Dict[str, Any]) -> None:
        """Render the HTML help report for a bought ticker into the run directory."""
        dirs = self._ensure_run_dirs()
        help_dir = dirs["help_dir"]

        # Build RS metrics and sales metrics
        rs_metrics = {}
        try:
            rs_metrics = data.get(ticker, {}).get("supplementary_metrics", {}).get("relative_strength", {}) or {}
        except Exception:
            rs_metrics = {}

        sales_metrics = data.get(ticker, {}).get("sales_metrics", {}) if ticker in data else {}

        # Load EPS table from saved analysis (sorted by fiscalDateEnding desc)
        eps_table_html = "<div>No EPS data available.</div>"
        annual_eps_table_html = "<div>No annual EPS available.</div>"
        try:
            eps_csv = os.path.join(self.config.analysis_dir, f"{ticker}_analysis.csv")
            if os.path.exists(eps_csv):
                eps_df = pd.read_csv(eps_csv)
                # Ensure sorting by fiscalDateEnding desc if present
                if "fiscalDateEnding" in eps_df.columns:
                    try:
                        eps_df["fiscalDateEnding"] = pd.to_datetime(eps_df["fiscalDateEnding"], errors="coerce")
                        eps_df = eps_df.sort_values("fiscalDateEnding", ascending=False)
                    except Exception:
                        pass
                cols = [c for c in ["fiscalDateEnding", "reportedEPS", "quarter", "year", "pct_change"] if c in eps_df.columns]
                if cols:
                    eps_table_html = pd.DataFrame(eps_df[cols]).to_html(index=False)
                else:
                    eps_table_html = eps_df.to_html(index=False)

                # Build annual EPS by summing reportedEPS by year
                if "year" in eps_df.columns and "reportedEPS" in eps_df.columns:
                    try:
                        annual = eps_df.dropna(subset=["year", "reportedEPS"]).groupby("year", as_index=False)["reportedEPS"].sum()
                        annual = annual.sort_values("year", ascending=False)
                        annual = annual.rename(columns={"reportedEPS": "annualReportedEPS"})
                        annual_eps_table_html = annual.to_html(index=False)
                    except Exception:
                        pass
        except Exception as e:
            log_error_with_context(logger, e, "loading EPS analysis csv", ticker)

        # Build RS table HTML
        rs_table_html = "<div>No RS metrics.</div>"
        try:
            if rs_metrics:
                rs_df = pd.DataFrame([rs_metrics])
                rs_table_html = rs_df.to_html(index=False)
        except Exception as e:
            log_error_with_context(logger, e, "building RS table", ticker)

        # Build sales table HTML
        sales_table_html = "<div>No sales metrics.</div>"
        try:
            if sales_metrics:
                # Convert list values to JSON strings for compact display
                normalized = {}
                for k, v in sales_metrics.items():
                    if isinstance(v, list):
                        try:
                            normalized[k] = json.dumps(v)
                        except Exception:
                            normalized[k] = str(v)
                    else:
                        normalized[k] = v
                sales_df = pd.DataFrame([normalized])
                sales_table_html = sales_df.to_html(index=False)
        except Exception as e:
            log_error_with_context(logger, e, "building sales table", ticker)

        # Build combined EPS + Sales quarterly table
        eps_sales_table_html = "<div>No combined EPS + Sales data available.</div>"
        try:
            # Load raw EPS and Sales CSVs
            eps_csv = os.path.join(self.config.analysis_dir, f"{ticker}_analysis.csv")
            sales_csv = os.path.join(self.config.sales_dir, f"{ticker}.csv")
            if os.path.exists(eps_csv) and os.path.exists(sales_csv):
                eps_df = pd.read_csv(eps_csv)
                sales_df = pd.read_csv(sales_csv)
                # Ensure dates
                if "fiscalDateEnding" in eps_df.columns:
                    eps_df["fiscalDateEnding"] = pd.to_datetime(eps_df["fiscalDateEnding"], errors="coerce")
                if "fiscalDateEnding" in sales_df.columns:
                    sales_df["fiscalDateEnding"] = pd.to_datetime(sales_df["fiscalDateEnding"], errors="coerce")
                # Minimal columns
                eps_cols = [c for c in ["fiscalDateEnding", "reportedEPS", "pct_change"] if c in eps_df.columns]
                sales_cols = [c for c in ["fiscalDateEnding", "totalRevenue", "netIncome"] if c in sales_df.columns]
                if "totalRevenue" in sales_cols and "netIncome" in sales_cols:
                    sales_df["profit_margin"] = sales_df["netIncome"] / sales_df["totalRevenue"]
                # Compute sales YoY growth per quarter (by same quarter last year)
                if "totalRevenue" in sales_cols:
                    sales_df = sales_df.sort_values("fiscalDateEnding")
                    sales_df["sales_yoy"] = sales_df.set_index("fiscalDateEnding")["totalRevenue"].pct_change(4).values
                # Merge on date
                merged = None
                if eps_cols and sales_cols:
                    merged = pd.merge(
                        eps_df[eps_cols],
                        sales_df[[c for c in ["fiscalDateEnding", "totalRevenue", "profit_margin", "sales_yoy"] if c in sales_df.columns]],
                        on="fiscalDateEnding",
                        how="inner"
                    )
                if merged is not None and not merged.empty:
                    merged = merged.sort_values("fiscalDateEnding", ascending=False)
                    # Rename columns for clarity
                    rename_map = {"pct_change": "eps_yoy", "totalRevenue": "revenue"}
                    merged = merged.rename(columns=rename_map)
                    # Format numeric columns reasonably for HTML display
                    for col in ["reportedEPS", "eps_yoy", "revenue", "profit_margin", "sales_yoy"]:
                        if col in merged.columns:
                            if col in ["eps_yoy", "profit_margin", "sales_yoy"]:
                                merged[col] = merged[col].apply(lambda x: None if pd.isna(x) else round(float(x), 2))
                            elif col == "reportedEPS":
                                merged[col] = merged[col].apply(lambda x: None if pd.isna(x) else round(float(x), 3))
                            elif col == "revenue":
                                # format with commas, keep as string for HTML
                                merged[col] = merged[col].apply(lambda x: None if pd.isna(x) else f"{float(x):,.0f}")
                    eps_sales_table_html = merged.to_html(index=False)
        except Exception as e:
            log_error_with_context(logger, e, "building EPS + Sales table", ticker)

        # Prepare template placeholders
        try:
            template_path = os.path.join("lib", "resources", "help.html")
            with open(template_path, "r", encoding="utf-8") as f:
                template = f.read()
        except Exception as e:
            log_error_with_context(logger, e, "reading help.html template", ticker)
            return

        # Company name via yfinance (best-effort)
        company_name = None
        try:
            yf_info = yf.Ticker(ticker).info
            company_name = yf_info.get("longName") or yf_info.get("shortName") or ticker
        except Exception:
            company_name = ticker

        # Live chart URL (required)
        weekly_rel = ""
        rs_score_val = rs_metrics.get("score") if isinstance(rs_metrics, dict) else None
        help_html = template
        help_html = help_html.replace("{{TICKER}}", ticker)
        help_html = help_html.replace("{{COMPANY_NAME}}", str(company_name))
        help_html = help_html.replace("{{REPORT_DATE}}", curr_date.strftime("%Y-%m-%d"))
        help_html = help_html.replace("{{ACTION}}", "BUY")
        help_html = help_html.replace("{{ENTRY_PRICE}}", f"{price:.2f}" if price is not None else "")
        help_html = help_html.replace("{{CURRENT_PRICE}}", f"{today_price:.2f}" if today_price is not None else "")
        help_html = help_html.replace("{{RS_SCORE}}", f"{rs_score_val}" if rs_score_val is not None else "")
        help_html = help_html.replace("{{SALES_SUPPORT}}", "Yes" if sales_support else "No")
        # Use the live chart endpoint
        weekly_rel = f"{self.config.chart_service_url}ticker={ticker}&period=2y&interval=1wk&exchange=nasdaq"

        help_html = help_html.replace("{{WEEKLY_CHART_IMAGE}}", weekly_rel)
        help_html = help_html.replace("{{EPS_TABLE_HTML}}", eps_table_html)
        help_html = help_html.replace("{{ANNUAL_EPS_TABLE_HTML}}", annual_eps_table_html)
        help_html = help_html.replace("{{EPS_SALES_TABLE_HTML}}", eps_sales_table_html)
        help_html = help_html.replace("{{RS_TABLE_HTML}}", rs_table_html)
        help_html = help_html.replace("{{SALES_TABLE_HTML}}", sales_table_html)

        # Save HTML
        out_name = f"{curr_date.strftime('%Y-%m-%d')}_{ticker}.html"
        out_path = os.path.join(help_dir, out_name)
        try:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(help_html)
        except Exception as e:
            log_error_with_context(logger, e, "writing help report html", out_path)


class StockAnalysisSystem:
    """Main system class that orchestrates the entire analysis process."""
    
    def __init__(self, config: Config):
        """
        Initialize the stock analysis system.
        
        Args:
            config: Configuration object
        """
        self.config = config
        self.firebase_manager = FirebaseManager(config)
        self.data_processor = StockDataProcessor(config)
        # Create a per-run directory using the time when the system starts
        if self.config.ENV == "DEV":
            self.run_dir = os.path.join(self.config.output_dir, f"run_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}")
            os.makedirs(self.run_dir, exist_ok=True)
            self.data_exporter = DataExporter(config, run_dir=self.run_dir)
        else:
            self.run_dir = None
            self.data_exporter = DataExporter(config)
        self.db = self.firebase_manager.get_client()
    
    def update_firebase(self, curr_data: Dict[str, Any], curr_date: datetime.datetime) -> List[Dict[str, Any]]:
        """
        Update Firebase with current analysis results, recording both buy and sell actions.
        
        Args:
            curr_data: Current analysis data
            curr_date: Current analysis date
            
        Returns:
            List of new ticker data (buy actions)
        """
        # Get existing data from Firebase
        active_picks = self.db.collection('active-picks')
        docs = active_picks.stream()
        old_data = {doc.id: doc.to_dict() for doc in docs}
        
        # Find new tickers (buy) and removed tickers (sell)
        new_tickers = list(set(curr_data.keys()) - set(old_data.keys()))
        removed_tickers = [s for s in old_data.keys() if s in self.data_processor.sell_stocks]
        
        if self.config.ENV == "DEV":
            # Export data for new tickers (buy)
            buy_output = self.data_exporter.export_tickers_data(new_tickers, curr_date, curr_data, action="buy")
            # Export data for removed tickers (sell)
            sell_output = self.data_exporter.export_tickers_data(removed_tickers, curr_date, old_data, action="sell")
        
        # Clear and update Firebase
        self.firebase_manager.clear_collection('active-picks')
        tickers_to_add = (set(curr_data.keys()) | set(old_data.keys())) - set(removed_tickers)
        # Add new data to Firebase (flatten the structure for Firebase)
        for ticker in tickers_to_add:
            ticker_dict = curr_data[ticker] if ticker in curr_data else old_data[ticker]
            firebase_data = {
                'conditions_df': ticker_dict['conditions_df'],
                'sales_metrics': ticker_dict['sales_metrics'],
                'supplementary_metrics': ticker_dict['supplementary_metrics']
            }
            self.db.collection('active-picks').document(ticker).set(firebase_data)
        
        # Record new tickers (buy)
        for ticker in new_tickers:
            self.db.collection('new-tickers').add({
                'ticker': ticker, 
                'date_added': curr_date,
                'action': 'buy'
            })
        # Record removed tickers (sell)
        for ticker in removed_tickers:
            self.db.collection('sell-tickers').add({
                'ticker': ticker,
                'date_removed': curr_date,
                'action': 'sell'
            })
        
        return buy_output + sell_output

    def update_firebase_history(self, curr_data: Dict[str, Any], curr_date: datetime.datetime) -> firestore.DocumentReference:
        """
        Update Firebase with historical analysis results.
        
        Args:
            curr_data: Current analysis data
            curr_date: Current analysis date
        """
        history = self.db.collection('picks-history')
        # Omit unnecessary data for efficient Firebase storage
        data_to_save = {ticker: {
            'conditions_df':curr_data[ticker]['conditions_df'],
            '4q_sales_growth':curr_data[ticker]['sales_metrics']['4q_sales_growth'],
            'roe':curr_data[ticker]['supplementary_metrics']['roe_metrics']['current_roe']
        } for ticker in curr_data}
        history.document(curr_date.strftime('%Y-%m-%d')).set({
            'date': curr_date,
            'tickers': data_to_save
        })
        return history
    
    def run_analysis(self, curr_date: datetime.datetime) -> Dict[str, Any]:
        """
        Run analysis for a specific date.
        
        Args:
            curr_date: Date to analyze
            
        Returns:
            Analysis results
        """
        logger.info(f"Running analysis for {curr_date.strftime('%Y-%m-%d')}")
        return self.data_processor.process_all_tickers(curr_date)
    
    def run_historical_analysis(self) -> None:
        """Run analysis for the entire historical period."""
        start_time = time.time()
        curr_date = self.config.start_date
        total_dates_processed = 0
        total_qualifying_stocks = 0
        
        logger.info(f"Starting historical analysis from {curr_date.strftime('%Y-%m-%d')} to present")
        
        # Ensure active picks are cleared at the very beginning of historical analysis
        self.firebase_manager.clear_collection('active-picks')
        if self.config.ENV == "DEV":
            self.firebase_manager.clear_collection('picks-history')

        while curr_date < datetime.datetime.now():
            # Display current date in console
            print(f"\n{'='*60}")
            print(f"Processing date: {curr_date.strftime('%Y-%m-%d')}")
            print(f"{'='*60}")
            
            # Log to file (no console output)
            logger.info(f"{'='*60}")
            logger.info(f"Processing date: {curr_date.strftime('%Y-%m-%d')}")
            logger.info(f"{'='*60}")
            
            try:
                # Run analysis
                curr_data = self.run_analysis(curr_date)
                
                # Update Firebase
                if curr_data:
                    history = self.update_firebase_history(curr_data, curr_date)  # 
                    new_tickers = self.update_firebase(curr_data, curr_date)
                    total_qualifying_stocks += len(curr_data)
                    logger.info(f"Found {len(curr_data)} qualifying stocks for {curr_date.strftime('%Y-%m-%d')}")
                    if new_tickers:
                        logger.info(f"Added {len(new_tickers)} new tickers to Firebase")
                else:
                    logger.info(f"No qualifying stocks found for {curr_date.strftime('%Y-%m-%d')}")
                
                total_dates_processed += 1
                
            except Exception as e:
                log_error_with_context(logger, e, "historical analysis", f"date {curr_date.strftime('%Y-%m-%d')}")
            
            # Move to next month
            curr_date += datetime.timedelta(days=30)
        
        end_time = time.time()
        log_performance(logger, "historical analysis", start_time, end_time, 
                       f"processed {total_dates_processed} dates, found {total_qualifying_stocks} total qualifying stocks")
        
        # Display summary in console
        print(f"\n{'='*60}")
        print(f"Historical analysis completed!")
        print(f"Total dates processed: {total_dates_processed}")
        print(f"Total qualifying stocks found: {total_qualifying_stocks}")
        print(f"Total execution time: {end_time - start_time:.2f} seconds")
        print(f"{'='*60}")
        
        logger.info("Historical analysis completed")


def main():
    """Main entry point for the stock analysis system."""
    try:
        logger.info("Starting stock analysis system")
        
        # Initialize configuration
        config = Config()
        logger.info(f"Configuration loaded - Start date: {config.start_date.strftime('%Y-%m-%d')}")
        
        # Create and run the analysis system
        system = StockAnalysisSystem(config)
        logger.info("Stock analysis system initialized successfully")
        
        system.run_historical_analysis()
        
        logger.info("Stock analysis system completed successfully")
        
    except Exception as e:
        log_error_with_context(logger, e, "main function", "system startup")
        raise


if __name__ == "__main__":
    main()
