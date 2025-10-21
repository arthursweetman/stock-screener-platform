import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf
import os
import firebase_admin
from firebase_admin import credentials, firestore
from main import StockAnalyzer
import datetime
import tqdm
import json
import shutil
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from logging_utils.logging_config import setup_logging, get_logger, log_performance, log_error_with_context

# Initialize logger
logger = setup_logging(log_level="INFO", log_file="logs/stock_analysis.log")


@dataclass
class Config:
    """Configuration settings for the stock analysis system."""
    start_date: datetime.datetime = datetime.datetime.strptime("2019-01-01", "%Y-%m-%d")
    service_account_path: str = "conf/DEV/stonks-420620-27afe36c93eb.json"
    project_id: str = "stonks-420620"
    eps_dir: str = "lib/resources/alphavantage_output/EARNINGS/nasdaq"
    sales_dir: str = "lib/resources/alphavantage_output/INCOME_STATEMENT/nasdaq"
    balance_sheet_dir: str = "lib/resources/alphavantage_output/BALANCE_SHEET/nasdaq"
    analysis_dir: str = "lib/resources/other_data/analysis"
    output_dir: str = "analysis_output/outdata"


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
        self._initialize_firebase()
    
    def _initialize_firebase(self) -> None:
        """Initialize Firebase Admin SDK with proper error handling."""
        # Force clean initialization by deleting any existing apps
        try:
            firebase_admin.delete_app(firebase_admin.get_app())
        except ValueError:
            # No app exists, which is fine
            pass
        
        try:
            # Use the service account key file with explicit project ID
            cred = credentials.Certificate(self.config.service_account_path)
            firebase_admin.initialize_app(cred, {
                'projectId': self.config.project_id
            })
            logger.info("Firebase Admin SDK initialized successfully with service account key")
        except FileNotFoundError:
            logger.error(f"Service account key file not found: {self.config.service_account_path}")
            logger.error("Please ensure the service account key file is in the correct location")
            exit(1)
        except Exception as e:
            logger.error(f"Error initializing Firebase Admin SDK: {e}")
            exit(1)
    
    def get_client(self) -> firestore.Client:
        """Get Firestore client with connection test."""
        if self.db is None:
            try:
                self.db = firestore.client()
                logger.info("Firestore client created successfully")
                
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
            
            logger.info("Connected to Firestore successfully!")
            
            doc_count = 0
            for doc in docs:
                doc_count += 1
            
            if doc_count == 0:
                logger.info("No documents found in 'active-picks' collection")
            else:
                logger.info(f"Found {doc_count} documents in 'active-picks' collection")
                
        except Exception as e:
            logger.error(f"Error testing Firestore connection: {e}")
    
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
                    logger.info(f"Deleted batch of {batch_count} documents from {collection_name}")
                    batch = self.db.batch()
                    batch_count = 0
            
            # Commit any remaining documents
            if batch_count > 0:
                batch.commit()
                logger.info(f"Deleted final batch of {batch_count} documents from {collection_name}")
            
            logger.info(f"Total deleted: {deleted_count} documents from {collection_name}")
            return deleted_count

        except Exception as e:
            logger.error(f"Error clearing collection {collection_name}: {e}")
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
    
    def get_tickers(self) -> List[str]:
        """Get list of available tickers from EPS directory."""
        try:
            return [t.split(".")[0] for t in os.listdir(self.config.eps_dir) 
                   if t.split(".")[-1] == "csv"]
        except FileNotFoundError:
            logger.error(f"EPS directory not found: {self.config.eps_dir}")
            return []
    
    def load_stock_data(self, ticker: str, curr_date: datetime.datetime) -> Optional[Dict[str, pd.DataFrame]]:
        """
        Load EPS and sales data for a ticker.
        
        Args:
            ticker: Stock ticker symbol
            curr_date: Current analysis date
            
        Returns:
            Dictionary containing EPS and sales DataFrames, or None if data unavailable
        """
        try:
            eps_path = f"{self.config.eps_dir}/{ticker}.csv"
            sales_path = f"{self.config.sales_dir}/{ticker}.csv"
            balance_sheet_path = f"{self.config.balance_sheet_dir}/{ticker}.csv"
            
            eps = pd.read_csv(eps_path)
            sales = pd.read_csv(sales_path)
            balance_sheet = pd.read_csv(balance_sheet_path)

            if eps.empty or sales.empty or balance_sheet.empty:
                return None
            
            # Filter data to current date
            eps = eps.loc[pd.to_datetime(eps.reportedDate) <= curr_date]
            sales = sales.loc[pd.to_datetime(sales.fiscalDateEnding) <= curr_date]
            balance_sheet = balance_sheet.loc[pd.to_datetime(balance_sheet.fiscalDateEnding) <= curr_date]
            
            if eps.empty or sales.empty or balance_sheet.empty:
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
            self.analyzer = StockAnalyzer(ticker, stock_data['eps'], stock_data['sales'], stock_data['balance_sheet'], curr_date)
            
            # Check if stock meets sell criteria
            if ticker=="WFRD":
                pass
            if self.analyzer.meets_sell_criteria():
                self.sell_stocks.append(ticker)
            
            # Check if stock meets criteria
            if not self.analyzer.meets_all_criteria():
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
        tickers = self.get_tickers()
        self.sell_stocks = []  # Initialize array of stocks to sell when starting to process all tickers
        
        logger.info(f"Processing {len(tickers)} tickers for date {curr_date.strftime('%Y-%m-%d')}")
        
        qualifying_count = 0
        error_count = 0
        
        for ticker in tqdm.tqdm(tickers, desc="Analyzing stocks"):
            try:
                stock_data = self.load_stock_data(ticker, curr_date)
                
                if stock_data is None:
                    continue
                
                analysis_results = self.analyze_ticker(ticker, stock_data, curr_date)
                
                if analysis_results is not None:
                    curr_data[ticker] = analysis_results
                    qualifying_count += 1
                    
            except Exception as e:
                log_error_with_context(logger, e, "ticker processing", ticker)
                error_count += 1
        
        end_time = time.time()
        log_performance(logger, "ticker processing", start_time, end_time, 
                       f"processed {len(tickers)} tickers, {qualifying_count} qualifying, {error_count} errors")
        
        logger.info(f"Found {len(curr_data)} qualifying stocks out of {len(tickers)} processed")
        return curr_data


class DataExporter:
    """Handles data export and file operations."""
    
    def __init__(self, config: Config):
        """
        Initialize the data exporter.
        
        Args:
            config: Configuration object
        """
        self.config = config
    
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
        out_dir = f"{self.config.output_dir}/{action}_tickers_{curr_date.strftime('%Y-%m-%d')}"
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
                # Copy analysis files
                self._copy_analysis_files(ticker, out_subdir)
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
        """Copy analysis files to output directory."""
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
