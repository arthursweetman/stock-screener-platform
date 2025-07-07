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
from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class Config:
    """Configuration settings for the stock analysis system."""
    start_date: datetime.datetime = datetime.datetime.strptime("2023-07-01", "%Y-%m-%d")
    service_account_path: str = "stonks-420620-27afe36c93eb.json"
    project_id: str = "stonks-420620"
    eps_dir: str = "alphavantage_output/EARNINGS/nasdaq"
    sales_dir: str = "alphavantage_output/INCOME_STATEMENT/nasdaq"
    balance_sheet_dir: str = "alphavantage_output/BALANCE_SHEET/nasdaq"
    analysis_dir: str = "other_data/analysis"
    output_dir: str = "analysis_output"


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
            print("Firebase Admin SDK initialized successfully with service account key")
        except FileNotFoundError:
            print(f"Service account key file not found: {self.config.service_account_path}")
            print("Please ensure the service account key file is in the correct location")
            exit(1)
        except Exception as e:
            print(f"Error initializing Firebase Admin SDK: {e}")
            exit(1)
    
    def get_client(self) -> firestore.Client:
        """Get Firestore client with connection test."""
        if self.db is None:
            try:
                self.db = firestore.client()
                print("Firestore client created successfully")
                
                # Test the connection
                self._test_connection()
                
            except Exception as e:
                print(f"Error connecting to Firestore: {e}")
                raise
        
        return self.db
    
    def _test_connection(self) -> None:
        """Test Firestore connection by accessing a collection."""
        try:
            products_ref = self.db.collection('active-picks')
            docs = products_ref.stream()
            
            print("Connected to Firestore successfully!")
            print("Documents in 'active-picks' collection:")
            
            doc_count = 0
            for doc in docs:
                print(f"{doc.id} => {doc.to_dict()}")
                doc_count += 1
            
            if doc_count == 0:
                print("No documents found in 'active-picks' collection")
                
        except Exception as e:
            print(f"Error testing Firestore connection: {e}")
    
    def clear_collection(self, collection_name: str, batch_size: int = 500) -> int:
        """
        Clear all documents in a Firestore collection using batch operations.
        
        Args:
            collection_name: Name of the collection to clear
            batch_size: Number of documents to delete in each batch (max 500)
        
        Returns:
            Number of documents deleted
        """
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
                print(f"Deleted batch of {batch_count} documents from {collection_name}")
                batch = self.db.batch()
                batch_count = 0
        
        # Commit any remaining documents
        if batch_count > 0:
            batch.commit()
            print(f"Deleted final batch of {batch_count} documents from {collection_name}")
        
        print(f"Total deleted: {deleted_count} documents from {collection_name}")
        return deleted_count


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
            print(f"EPS directory not found: {self.config.eps_dir}")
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
            print(f"Error loading data for {ticker}: {e}")
            return None
    
    def analyze_ticker(self, ticker: str, stock_data: Dict[str, pd.DataFrame]) -> Optional[Dict[str, Any]]:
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
            analyzer = StockAnalyzer(ticker, stock_data['eps'], stock_data['sales'], stock_data['balance_sheet'])
            
            # Check if stock meets criteria
            if not analyzer.meets_criteria(min_conditions=4):
                return None
            
            # Get comprehensive results including supplementary metrics
            analysis_results = analyzer.get_comprehensive_results()
            
            return analysis_results
            
        except Exception as e:
            print(f"Error analyzing {ticker}: {e}")
            return None
    
    def process_all_tickers(self, curr_date: datetime.datetime) -> Dict[str, Any]:
        """
        Process all available tickers and return analysis results.
        
        Args:
            curr_date: Current analysis date
            
        Returns:
            Dictionary containing analysis results for qualifying stocks
        """
        curr_data = {}
        tickers = self.get_tickers()
        
        print(f"Processing {len(tickers)} tickers...")
        
        for ticker in tqdm.tqdm(tickers, desc="Analyzing stocks"):
            stock_data = self.load_stock_data(ticker, curr_date)
            
            if stock_data is None:
                continue
            
            analysis_results = self.analyze_ticker(ticker, stock_data)
            
            if analysis_results is not None:
                curr_data[ticker] = analysis_results
        
        print(f"Found {len(curr_data)} qualifying stocks")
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
    
    def export_new_tickers_data(self, new_tickers: List[str], curr_date: datetime.datetime, 
                               curr_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Export data for new tickers including price information and supplementary metrics.
        
        Args:
            new_tickers: List of new ticker symbols
            curr_date: Current analysis date
            curr_data: Current analysis data
            
        Returns:
            List of dictionaries containing ticker data
        """
        output = []
        out_dir = f"{self.config.output_dir}/new_tickers_{curr_date.strftime('%Y-%m-%d')}"
        out_subdir = f"{out_dir}/data"
        
        os.makedirs(out_dir, exist_ok=True)
        os.makedirs(out_subdir, exist_ok=True)
        
        for ticker in new_tickers:
            try:
                ticker_data = yf.Ticker(ticker)
                
                # Get historical price data
                price = self._get_historical_price(ticker_data, curr_date)
                today_price = self._get_current_price(ticker_data)
                
                # Calculate sales support
                sales_support = self._calculate_sales_support(curr_data[ticker])
                
                # Get supplementary metrics
                supplementary_metrics = curr_data[ticker].get('supplementary_metrics', {})
                
                # Create comprehensive output record
                output_record = {
                    'ticker': ticker,
                    'buy_price': price,
                    'curr_price': today_price,
                    'sales_support': sales_support,
                    'prev_q_sales_growth': round(curr_data[ticker]['sales_metrics']['4q_sales_growth'][-1], 2),
                    'buy_date': curr_date,
                    
                    # ROE Metrics
                    'current_roe': supplementary_metrics.get('roe_metrics', {}).get('current_roe'),
                    'avg_roe_3y': supplementary_metrics.get('roe_metrics', {}).get('avg_roe_3y'),
                    'roe_trend': supplementary_metrics.get('roe_metrics', {}).get('roe_trend'),
                    
                    # Cash Flow Metrics
                    'current_cfps': supplementary_metrics.get('cash_flow_metrics', {}).get('current_cfps'),
                    'avg_cfps_3y': supplementary_metrics.get('cash_flow_metrics', {}).get('avg_cfps_3y'),
                    'cfps_growth': supplementary_metrics.get('cash_flow_metrics', {}).get('cfps_growth'),
                    
                    # Stability Metrics
                    'earnings_consistency': supplementary_metrics.get('stability_metrics', {}).get('earnings_consistency'),
                    'earnings_volatility': supplementary_metrics.get('stability_metrics', {}).get('earnings_volatility'),
                    'positive_quarters_ratio': supplementary_metrics.get('stability_metrics', {}).get('positive_quarters_ratio'),
                    'earnings_stability_score': supplementary_metrics.get('stability_metrics', {}).get('earnings_stability_score'),
                    
                    # Profitability Metrics
                    'current_gross_margin': supplementary_metrics.get('profitability_metrics', {}).get('current_gross_margin'),
                    'avg_gross_margin_3y': supplementary_metrics.get('profitability_metrics', {}).get('avg_gross_margin_3y'),
                    'current_operating_margin': supplementary_metrics.get('profitability_metrics', {}).get('current_operating_margin'),
                    'avg_operating_margin_3y': supplementary_metrics.get('profitability_metrics', {}).get('avg_operating_margin_3y')
                }
                output.append(output_record)
                
                # Copy analysis files
                self._copy_analysis_files(ticker, out_subdir)
                
            except Exception as e:
                print(f"Error processing {ticker}: {e}")
        
        # Save output files
        self._save_output_files(output, out_dir)
        
        return output
    
    def _get_historical_price(self, ticker_data: yf.Ticker, curr_date: datetime.datetime) -> float:
        """Get historical price for a specific date."""
        try:
            price_data = ticker_data.history(
                period='1d',
                start=curr_date,
                end=curr_date + datetime.timedelta(days=7)
            )
            return price_data['Close'].iloc[0]
        except Exception as e:
            print(f"Error getting historical price: {e}")
            return 0.0
    
    def _get_current_price(self, ticker_data: yf.Ticker) -> float:
        """Get current price."""
        try:
            price_data = ticker_data.history(
                period='1d',
                start=datetime.datetime.today() - datetime.timedelta(days=7),
                end=datetime.datetime.today()
            )
            return price_data['Close'].iloc[-1]
        except Exception as e:
            print(f"Error getting current price: {e}")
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
            print(f"Error copying files for {ticker}: {e}")
    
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
        Update Firebase with current analysis results.
        
        Args:
            curr_data: Current analysis data
            curr_date: Current analysis date
            
        Returns:
            List of new ticker data
        """
        # Get existing data from Firebase
        active_picks = self.db.collection('active-picks')
        docs = active_picks.stream()
        old_data = {doc.id: doc.to_dict() for doc in docs}
        
        # Find new tickers
        new_tickers = list(set(curr_data.keys()) - set(old_data.keys()))
        
        # Export data for new tickers
        output = self.data_exporter.export_new_tickers_data(new_tickers, curr_date, curr_data)
        
        # Clear and update Firebase
        self.firebase_manager.clear_collection('active-picks')
        
        # Add new data to Firebase (flatten the structure for Firebase)
        for ticker in curr_data.keys():
            # Create a flattened structure for Firebase
            firebase_data = {
                'conditions_df': curr_data[ticker]['conditions_df'],
                'sales_metrics': curr_data[ticker]['sales_metrics'],
                'supplementary_metrics': curr_data[ticker]['supplementary_metrics']
            }
            self.db.collection('active-picks').document(ticker).set(firebase_data)
        
        # Record new tickers
        for ticker in new_tickers:
            self.db.collection('new-tickers').add({
                'ticker': ticker, 
                'date_added': curr_date
            })
        
        return output
    
    def run_analysis(self, curr_date: datetime.datetime) -> Dict[str, Any]:
        """
        Run analysis for a specific date.
        
        Args:
            curr_date: Date to analyze
            
        Returns:
            Analysis results
        """
        print(f"Running analysis for {curr_date.strftime('%Y-%m-%d')}")
        return self.data_processor.process_all_tickers(curr_date)
    
    def run_historical_analysis(self) -> None:
        """Run analysis for the entire historical period."""
        curr_date = self.config.start_date
        
        while curr_date < datetime.datetime.now():
            print(f"\n{'='*50}")
            print(f"Processing date: {curr_date.strftime('%Y-%m-%d')}")
            print(f"{'='*50}")
            
            # Run analysis
            curr_data = self.run_analysis(curr_date)
            
            # Update Firebase
            if curr_data:
                self.update_firebase(curr_data, curr_date)
            
            # Move to next month
            curr_date += datetime.timedelta(days=30)


def main():
    """Main entry point for the stock analysis system."""
    # Initialize configuration
    config = Config()
    
    # Create and run the analysis system
    system = StockAnalysisSystem(config)
    system.run_historical_analysis()


if __name__ == "__main__":
    main()
