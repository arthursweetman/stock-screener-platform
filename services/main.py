import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf
import os
import firebase_admin
from firebase_admin import credentials, firestore
from typing import Tuple, Dict, Any


if not firebase_admin._apps: # Avoids re-initializing if running in an environment that might call this multiple times
    firebase_admin.initialize_app(credentials.ApplicationDefault())

class StockAnalyzer:
    """
    A class to analyze stock EPS and sales data to identify growth opportunities.
    
    This class processes quarterly earnings and sales data to identify stocks that meet
    specific growth criteria including EPS acceleration, sales growth, and profit margins.
    """
    
    def __init__(self, ticker: str, eps_data: pd.DataFrame, sales_data: pd.DataFrame):
        """
        Initialize the StockAnalyzer with ticker and financial data.
        
        Args:
            ticker: Stock ticker symbol
            eps_data: DataFrame containing quarterly EPS data
            sales_data: DataFrame containing quarterly sales data
        """
        self.ticker = ticker
        self.eps_data = eps_data
        self.sales_data = sales_data
        
        # Analysis results
        self.conditions_df = pd.Series()
        self.sales_metrics = {}
        
        # Directory paths
        self.price_dir = "other_data/price"
        self.analysis_dir = "other_data/analysis"
        self.out_dir = "analysis_output"
        
        # Process the data
        self._process_data()
        self._analyze_conditions()
    
    def _process_data(self) -> None:
        """Process and clean the EPS and sales data."""
        try:
            # Convert date columns to datetime
            self.eps_data['fiscalDateEnding'] = pd.to_datetime(self.eps_data['fiscalDateEnding'])
            self.eps_data['reportedDate'] = pd.to_datetime(self.eps_data['reportedDate'])
            self.sales_data['fiscalDateEnding'] = pd.to_datetime(self.sales_data['fiscalDateEnding'])
            
            # Calculate profit margin
            self.sales_data['profit_margin'] = (
                self.sales_data['netIncome'] / self.sales_data['totalRevenue']
            )
            
            # Sort by date
            self.eps_data = self.eps_data.sort_values("fiscalDateEnding")
            self.sales_data = self.sales_data.sort_values("fiscalDateEnding")
            
            # Add time-based columns
            self._add_time_columns()
            
            # Calculate percentage changes
            self._calculate_percentage_changes()
            
            # Create annual EPS data
            self._create_annual_eps()
            
            # Save processed data
            self._save_processed_data()
            
        except Exception as e:
            print(f"Error processing data for {self.ticker}: {e}")
    
    def _add_time_columns(self) -> None:
        """Add year and quarter columns to the data."""
        self.eps_data['quarter'] = self.eps_data['fiscalDateEnding'].dt.quarter
        self.eps_data['year'] = self.eps_data['fiscalDateEnding'].dt.year
        self.sales_data['year'] = self.sales_data['fiscalDateEnding'].dt.year
        self.sales_data['quarter'] = self.sales_data['fiscalDateEnding'].dt.quarter
    
    def _calculate_percentage_changes(self) -> None:
        """Calculate percentage changes for EPS and sales by quarter."""
        for quarter in range(1, max(self.eps_data['quarter']) + 1):
            # EPS percentage change
            eps_quarter_data = self.eps_data[self.eps_data['quarter'] == quarter]['reportedEPS']
            self.eps_data.loc[self.eps_data['quarter'] == quarter, 'pct_change'] = (
                self._calculate_percentage_change(eps_quarter_data)
            )
            
            # Sales percentage change
            sales_quarter_data = self.sales_data[self.sales_data['quarter'] == quarter]['totalRevenue']
            self.sales_data.loc[self.sales_data['quarter'] == quarter, 'pct_change'] = (
                self._calculate_percentage_change(sales_quarter_data)
            )
    
    def _create_annual_eps(self) -> None:
        """Create annual EPS data by summing quarterly EPS."""
        self.annual_eps = self.eps_data.groupby("year").agg({"reportedEPS": "sum"})
    
    def _save_processed_data(self) -> None:
        """Save processed data to CSV files."""
        os.makedirs(self.analysis_dir, exist_ok=True)
        self.eps_data.to_csv(f"{self.analysis_dir}/{self.ticker}_analysis.csv", index=False)
        self.sales_data.to_csv(f"{self.analysis_dir}/{self.ticker}_sales.csv", index=False)
    
    def _calculate_percentage_change(self, series: pd.Series) -> pd.Series:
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
            
            result = pd.Series([np.nan] + result, index=series.index)
        return result
    
    def _analyze_conditions(self) -> None:
        """Analyze the data and set condition flags."""
        # Single quarter super high EPS growth (>300%)
        self.conditions_df['single_q_superhigh_eps'] = (
            self.eps_data['pct_change'].iloc[-1] > 3
        )
        
        # Past 2 quarters EPS growth (>40% each)
        self.conditions_df['2q_eps_growth'] = self._check_2q_eps_growth()
        
        # Accelerated growth in past 10 quarters
        self.conditions_df['acc_qs'] = self._check_accelerated_growth()
        
        # Recent EPS vs typical EPS
        self.conditions_df['2q_eps_vs_typical'] = self._check_eps_vs_typical()
        
        # Annual EPS growth
        self.conditions_df['annual_eps_growth'] = self._check_annual_eps_growth()
        
        # Sales metrics
        self._calculate_sales_metrics()
    
    def _check_2q_eps_growth(self) -> bool:
        """Check if past 2 quarters have >40% EPS growth."""
        past_2_qs = self.eps_data['pct_change'].iloc[-2:]
        return (past_2_qs > 0.4).all()
    
    def _check_accelerated_growth(self) -> bool:
        """Check for accelerated growth in past 10 quarters."""
        past_10_qs = self.eps_data['pct_change'].iloc[-10:]
        num_accelerating_qs = 3
        accelerating_count = 0
        
        for i in range(len(past_10_qs) - num_accelerating_qs):
            if (past_10_qs.diff().iloc[i:i + num_accelerating_qs] > 0).all():
                accelerating_count += 1
        
        return accelerating_count > 0
    
    def _check_eps_vs_typical(self) -> bool:
        """Check if recent EPS growth is significantly above typical growth."""
        self.eps_data['median_eps_growth'] = self.eps_data['pct_change'].expanding().median()
        return (self.eps_data['median_eps_growth'].iloc[-2:] > 0.6).all()
    
    def _check_annual_eps_growth(self) -> bool:
        """Check if annual EPS growth meets criteria."""
        annual_eps_growth = self._calculate_percentage_change(self.annual_eps['reportedEPS'])
        return annual_eps_growth.iloc[-3:].sum() >= 0.6
    
    def _calculate_sales_metrics(self) -> None:
        """Calculate and store sales-related metrics."""
        self.sales_metrics = {
            '4q_sales_growth': list(self.sales_data['pct_change'].iloc[-4:]),
            '12q_sales': list(self.sales_data['totalRevenue'].iloc[-12:]),
            '12q_profit_margin': list(self.sales_data['profit_margin'].iloc[-12:])
        }
    
    def get_results(self) -> Tuple[pd.Series, Dict[str, Any]]:
        """
        Get the analysis results.
        
        Returns:
            Tuple containing conditions DataFrame and sales metrics dictionary
        """
        return self.conditions_df, self.sales_metrics
    
    def meets_criteria(self, min_conditions: int = 4) -> bool:
        """
        Check if the stock meets the minimum criteria.
        
        Args:
            min_conditions: Minimum number of conditions that must be met
            
        Returns:
            True if stock meets criteria, False otherwise
        """
        return (self.conditions_df.sum() >= min_conditions and 
                self.conditions_df.get('2q_eps_growth', False))


def analyze_stock(ticker: str, eps_data: pd.DataFrame, sales_data: pd.DataFrame) -> StockAnalyzer:
    """
    Convenience function to analyze a stock.
    
    Args:
        ticker: Stock ticker symbol
        eps_data: DataFrame containing quarterly EPS data
        sales_data: DataFrame containing quarterly sales data
        
    Returns:
        StockAnalyzer instance with analysis results
    """
    return StockAnalyzer(ticker, eps_data, sales_data)


if __name__ == "__main__":
    # Example usage
    eps_dir = "alphavantage_output/EARNINGS/nasdaq"
    out_dir = "analysis_output"
    
    # Ensure output directory exists
    os.makedirs(out_dir, exist_ok=True)
    
    # Get list of tickers
    tickers = [t.split(".")[0] for t in os.listdir(eps_dir) if t.split(".")[-1] == "csv"]
    
    for ticker in tickers:
        try:
            eps_data = pd.read_csv(f"{eps_dir}/{ticker}.csv")
            
            if eps_data.empty:
                print(f"{ticker}: EPS data is empty")
                continue
            
            # Create analyzer instance
            analyzer = StockAnalyzer(ticker, eps_data, None)  # Note: sales_data not available in this example
            
            # Check if stock meets criteria
            if analyzer.meets_criteria(min_conditions=5):
                analyzer.conditions_df.to_csv(f"{out_dir}/{ticker}_output.csv")
                print(f"{ticker}: Meets criteria")
            
        except Exception as e:
            print(f"Error processing {ticker}: {e}")
