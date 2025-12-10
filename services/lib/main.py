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
import time
from typing import Tuple, Dict, Any
import json
from logging_utils.logging_config import setup_logging
from utils.price_fundamentals import PriceFundamentals

with open("conf/PROD/my_secrets.cfg", "r") as f:
    secrets = json.load(f)

# Initialize logger
logger = setup_logging(log_level="INFO", log_file="logs/stock_analysis.log" if secrets["ENV"] == "DEV" else None)
logging.captureWarnings(True)

index_price_data = yf.Ticker("SPY").history(
    start=datetime.datetime.today() - datetime.timedelta(days=365*8), 
    end=datetime.datetime.today()
)

if not firebase_admin._apps: # Avoids re-initializing if running in an environment that might call this multiple times
    firebase_admin.initialize_app(credentials.ApplicationDefault())

class StockAnalyzer:
    """
    A class to analyze stock EPS and sales data to identify growth opportunities.
    
    This class processes quarterly earnings and sales data to identify stocks that meet
    specific growth criteria including EPS acceleration, sales growth, and profit margins.
    """
    
    def __init__(
        self, ticker: str, 
        eps_data: pd.DataFrame, 
        sales_data: pd.DataFrame, 
        balance_sheet: pd.DataFrame, 
        curr_date: datetime.datetime,
        config
    ):
        """
        Initialize the StockAnalyzer with ticker and financial data.
        
        Args:
            ticker: Stock ticker symbol
            eps_data: DataFrame containing quarterly EPS data
            sales_data: DataFrame containing quarterly sales data
            balance_sheet: DataFrame containing balance sheet data
            curr_date: Current date
            config: Configuration object
        """
        self.ticker = ticker
        self.eps_data = eps_data
        self.sales_data = sales_data
        self.balance_sheet = balance_sheet
        self.curr_date = curr_date
        self.config = config
        self.price_fundamentals = PriceFundamentals(index_price_data)

        # Analysis results
        self.conditions_eps_df = pd.Series()
        self.conditions_price_df = pd.Series()
        self.sales_metrics = {}
        
        # Directory paths
        self.price_dir = "lib/resources/other_data/price"
        self.analysis_dir = "lib/resources/other_data/analysis"
        self.out_dir = "analysis_output/outdata"
        
        # Process the data
        self._process_data()
        self._analyze_eps_conditions()
        if self.meets_eps_criteria(min_conditions=4):
            self._analyze_price_conditions()
    
    def _process_data(self) -> None:
        """Process and clean the EPS and sales data."""
        try:
            # Convert date columns to datetime
            self.eps_data['fiscalDateEnding'] = pd.to_datetime(self.eps_data['fiscalDateEnding'])
            self.eps_data['reportedDate'] = pd.to_datetime(self.eps_data['reportedDate'])
            self.sales_data['fiscalDateEnding'] = pd.to_datetime(self.sales_data['fiscalDateEnding'])
            self.balance_sheet['fiscalDateEnding'] = pd.to_datetime(self.balance_sheet['fiscalDateEnding'])
            
            # Calculate profit margin
            self.sales_data['profit_margin'] = (
                self.sales_data['netIncome'] / self.sales_data['totalRevenue']
            )

            # Sort by date
            self.eps_data = self.eps_data.sort_values("fiscalDateEnding")
            self.sales_data = self.sales_data.sort_values("fiscalDateEnding")
            self.balance_sheet = self.balance_sheet.sort_values("fiscalDateEnding")
            
            # Add time-based columns
            self._add_time_columns()
            
            # Calculate percentage changes
            self._calculate_percentage_changes()
            
            # Create annual EPS data
            self._create_annual_eps()
            
            # Save processed data
            if self.config.ENV == "DEV":
                self._save_processed_data()
            
        except Exception as e:
            logger.error(f"Error processing data for {self.ticker}: {e}")
    
    def _add_time_columns(self) -> None:
        """Add year and quarter columns to the data."""
        self.eps_data['quarter'] = self.eps_data['fiscalDateEnding'].dt.quarter
        self.eps_data['year'] = self.eps_data['fiscalDateEnding'].dt.year
        self.sales_data['year'] = self.sales_data['fiscalDateEnding'].dt.year
        self.sales_data['quarter'] = self.sales_data['fiscalDateEnding'].dt.quarter
        self.balance_sheet['quarter'] = self.balance_sheet['fiscalDateEnding'].dt.quarter
        self.balance_sheet['year'] = self.balance_sheet['fiscalDateEnding'].dt.year
    
    def _calculate_percentage_changes(self) -> None:
        """Calculate percentage changes for EPS and sales by quarter."""
        for quarter in range(1, max(self.eps_data['quarter']) + 1):
            # EPS percentage change
            eps_quarter_data = self.eps_data[self.eps_data['quarter'] == quarter]['reportedEPS']
            self.eps_data.loc[self.eps_data['quarter'] == quarter, 'pct_change'] = (
                self._calculate_percentage_change(eps_quarter_data)
            )

            # # Balance sheet percentage change
            # balance_sheet_quarter_data = self.balance_sheet[self.balance_sheet['quarter'] == quarter]['totalShareholderEquity']
            # self.balance_sheet.loc[self.balance_sheet['quarter'] == quarter, 'pct_change'] = (
            #     self._calculate_percentage_change(balance_sheet_quarter_data)
            # )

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
    
    def _check_rs_score_conditions(self, min_score: int = 70) -> bool:
        """Check if the rs score conditions are met."""
        return self.rs_metrics['score'] > min_score
    
    def _check_volume_conditions(self) -> bool:
        """Check if the volume conditions are met."""
        # TODO: Implement this
        return True
    
    def _analyze_eps_conditions(self) -> None:
        """Analyze the data and set condition flags."""
        # Single quarter super high EPS growth (>300%)
        self.conditions_eps_df['single_q_superhigh_eps'] = (
            self.eps_data['pct_change'].iloc[-1] > 3
        )
        
        # Past 2 quarters EPS growth (>40% each)
        self.conditions_eps_df['2q_eps_growth'] = self._check_2q_eps_growth()
        
        # Accelerated growth in past 10 quarters
        self.conditions_eps_df['acc_qs'] = self._check_accelerated_growth()
        
        # Recent EPS vs typical EPS
        self.conditions_eps_df['2q_eps_vs_typical'] = self._check_eps_vs_typical()
        
        # Annual EPS growth >25% for the past 3 years or the 3 previous years before this one
        self.conditions_eps_df['annual_eps_growth'] = self._check_annual_eps_growth()
        
        # Sales metrics
        self._calculate_sales_metrics()

    def _analyze_price_conditions(self) -> None:
        """Analyze the price data and set condition flags."""
        self.rs, self.rs_metrics, self.stock_data = self.price_fundamentals.get_rs_and_volume_analysis(self.ticker, self.curr_date)
        self.conditions_price_df['rs_score'] = self._check_rs_score_conditions(min_score=80)
        # self.conditions_df['volume'] = self._check_volume_conditions()
    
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
        """Check if recent EPS growth is above typical growth."""
        self.eps_data['median_eps_growth'] = self.eps_data['pct_change'].expanding().median()
        return (self.eps_data['median_eps_growth'].iloc[-2:] > 0.6).all()
        # # Check if recent EPS growth is above typical growth
        # # 1. Calculate the difference between recent EPS growth and typical growth
        # # 2. Check if the difference is greater than 15% per quarter
        # threshold = 0.15
        # return (self.eps_data['pct_change'].iloc[-2:] - self.eps_data['median_eps_growth'].iloc[-2:] > threshold).all()
    
    def _check_annual_eps_growth(self) -> bool:
        """Check if annual EPS growth meets criteria."""
        annual_eps_growth = self._calculate_percentage_change(self.annual_eps['reportedEPS'])
        return annual_eps_growth.iloc[-3:].sum() >= 0.6
        # # Either of the following conditions must be met:
        # # 1. Past 3 years have >25% growth per year
        # # 2. The 3 previous years before this one have had >25% growth per year
        # threshold = 0.25
        # return (annual_eps_growth.iloc[-3:] >= threshold).all() | (annual_eps_growth.iloc[-4:-1] >= threshold).all()
    
    def _calculate_sales_metrics(self) -> None:
        """Calculate and store sales-related metrics."""
        self.sales_metrics = {
            '4q_sales_growth': list(self.sales_data['pct_change'].iloc[-4:]),
            '12q_sales': list(self.sales_data['totalRevenue'].iloc[-12:]),
            '12q_profit_margin': list(self.sales_data['profit_margin'].iloc[-12:])
        }
    
    def calculate_supplementary_metrics(self) -> Dict[str, Any]:
        """
        Calculate supplementary financial metrics for comprehensive analysis.
        
        Returns:
            Dictionary containing ROE, cash flow, and stability metrics
        """
        supplementary_metrics = {}
        
        try:
            # Record all available quarterly EPS growth (up to 3 quarters)
            quarterly_eps_series = self.eps_data['pct_change'].iloc[-3:]
            quarterly_eps_list = quarterly_eps_series.tolist()
            
            supplementary_metrics['quarterly_eps_growth'] = {
                '-2q_eps_yoy': round(quarterly_eps_list[-3], 2) if len(quarterly_eps_list) >= 3 else None,
                '-1q_eps_yoy': round(quarterly_eps_list[-2], 2) if len(quarterly_eps_list) >= 2 else None,
                '0q_eps_yoy': round(quarterly_eps_list[-1], 2) if len(quarterly_eps_list) >= 1 else None,
            }

            # Record all available annual EPS data (up to 5 years)
            annual_eps_series = self.annual_eps['reportedEPS']#.iloc[-6:]
            annual_eps_list = annual_eps_series.tolist()
            
            supplementary_metrics['annual_eps_metrics'] = {
                '-5y_eps': round(annual_eps_list[-6], 2) if len(annual_eps_list) >= 6 else None,
                '-4y_eps': round(annual_eps_list[-5], 2) if len(annual_eps_list) >= 5 else None,
                '-3y_eps': round(annual_eps_list[-4], 2) if len(annual_eps_list) >= 4 else None,
                '-2y_eps': round(annual_eps_list[-3], 2) if len(annual_eps_list) >= 3 else None,
                '-1y_eps': round(annual_eps_list[-2], 2) if len(annual_eps_list) >= 2 else None,
                '0y_eps': round(annual_eps_list[-1], 2) if len(annual_eps_list) >= 1 else None,
            }
            
            # Calculate ROE
            supplementary_metrics['roe_metrics'] = self._calculate_roe()
            
            # Calculate cash flow per share
            supplementary_metrics['cash_flow_metrics'] = self._calculate_cash_flow_per_share()

            # Relative strength metrics (include each RS metric and the composite score)
            supplementary_metrics['relative_strength'] = getattr(self, 'rs_metrics', None)
            
            # Calculate stability metrics
            # supplementary_metrics['stability_metrics'] = self._calculate_stability_metrics()
            
            # Calculate additional profitability metrics
            # supplementary_metrics['profitability_metrics'] = self._calculate_profitability_metrics()

            # TODO: Compare profit margins against those of other companies in this stock's industry group
            
        except Exception as e:
            logger.error(f"Error calculating supplementary metrics for {self.ticker}: {e}")
            supplementary_metrics = {
                'quarterly_eps_growth': None,
                'annual_eps_metrics': None,
                'roe_metrics': None,
                'cash_flow_metrics': None,
                # 'stability_metrics': None,
                # 'profitability_metrics': None
            }
        
        return supplementary_metrics
    
    def _calculate_roe(self) -> Dict[str, Any]:
        """
        Calculate ROE using shareholder equity and net income.
        
        Returns:
            Dictionary containing ROE-related metrics
        """
        try:    
            # Get shareholder equity from balance sheet
            # Get net income from income statement
            shareholder_equity = self.balance_sheet.loc[:, ['fiscalDateEnding', 'totalShareholderEquity']].dropna()
            net_income = self.sales_data.loc[:, ['fiscalDateEnding','netIncome']].dropna()
            roe_info = pd.merge(shareholder_equity, net_income, on='fiscalDateEnding', how='inner')

            # Calculate ROE - ROE is only positive when net income and shareholder equity are both positive
            roe_info['roe'] = (roe_info['netIncome'].abs() / roe_info['totalShareholderEquity'].abs()) * (
                (roe_info['netIncome'] >= 0) & (roe_info['totalShareholderEquity'] >= 0)
            ).astype(int)

            current_roe = roe_info['roe'].iloc[-1] if len(roe_info) > 0 else None
            
            
            return {
                'current_roe': round(current_roe, 2) if current_roe is not None else None
            }
            
        except Exception as e:
            logger.error(f"Error calculating ROE: {e}")
            return {'current_roe': None}
    
    def _calculate_cash_flow_per_share(self) -> Dict[str, Any]:
        """
        Calculate cash flow per share using operating income as proxy.
        
        Returns:
            Dictionary containing cash flow metrics
        """
        try:
            # Get required data and merge in one step
            cash_flow_info = pd.merge(
                self.balance_sheet[['fiscalDateEnding', 'commonStockSharesOutstanding']],
                self.sales_data[['fiscalDateEnding', 'netIncome', 'depreciationAndAmortization']],
                on='fiscalDateEnding'
            ).dropna()
            
            # Calculate cash flow per share
            cash_flow_info['cfps'] = (cash_flow_info['netIncome'] + 
                                    cash_flow_info['depreciationAndAmortization']) / cash_flow_info['commonStockSharesOutstanding']
            
            # Obtain eps and compare with cfps
            eps_info = self.eps_data.loc[:, ['fiscalDateEnding', 'reportedEPS']].dropna()
            cfps_vs_eps = pd.merge(eps_info, cash_flow_info, on='fiscalDateEnding', how='inner')
            cfps_vs_eps['cfps_vs_eps'] = (cfps_vs_eps['cfps'] / cfps_vs_eps['reportedEPS']) - 1
            
            if len(cash_flow_info) == 0:
                return {'0q_cfps_vs_eps': None, '-1q_cfps_vs_eps': None, '-2q_cfps_vs_eps': None, '0q_eps': None, '-1q_eps': None, '-2q_eps': None, '0q_cfps': None, '-1q_cfps': None, '-2q_cfps': None}
            
            return {
                '0q_cfps_vs_eps': round(cfps_vs_eps['cfps_vs_eps'].iloc[-1], 2) if cfps_vs_eps['cfps_vs_eps'].iloc[-1] is not None else None,
                # '-1q_cfps_vs_eps': round(cfps_vs_eps['cfps_vs_eps'].iloc[-2], 2) if cfps_vs_eps['cfps_vs_eps'].iloc[-2] is not None else None,
                # '-2q_cfps_vs_eps': round(cfps_vs_eps['cfps_vs_eps'].iloc[-3], 2) if cfps_vs_eps['cfps_vs_eps'].iloc[-3] is not None else None, 
                '0q_eps': round(eps_info['reportedEPS'].iloc[-1], 2) if eps_info['reportedEPS'].iloc[-1] is not None else None,
                # '-1q_eps': round(eps_info['reportedEPS'].iloc[-2], 2) if eps_info['reportedEPS'].iloc[-2] is not None else None,
                # '-2q_eps': round(eps_info['reportedEPS'].iloc[-3], 2) if eps_info['reportedEPS'].iloc[-3] is not None else None,
                '0q_cfps': round(cash_flow_info['cfps'].iloc[-1], 2) if cash_flow_info['cfps'].iloc[-1] is not None else None,
                # '-1q_cfps': round(cash_flow_info['cfps'].iloc[-2], 2) if cash_flow_info['cfps'].iloc[-2] is not None else None,
                # '-2q_cfps': round(cash_flow_info['cfps'].iloc[-3], 2) if cash_flow_info['cfps'].iloc[-3] is not None else None,
            }
            
        except Exception as e:
            logger.error(f"Error calculating cash flow per share: {e}")
            return {'0q_cfps_vs_eps': None, '-1q_cfps_vs_eps': None, '-2q_cfps_vs_eps': None, '0q_eps': None, '-1q_eps': None, '-2q_eps': None, '0q_cfps': None, '-1q_cfps': None, '-2q_cfps': None}
    
    def _calculate_stability_metrics(self) -> Dict[str, Any]:
        """
        Calculate stability metrics based on 3-year earnings record.
        
        Returns:
            Dictionary containing stability metrics
        """
        try:
            eps_values = self.eps_data['reportedEPS'].dropna()
            
            if len(eps_values) < 12:  # Need at least 3 years of data
                return {
                    'earnings_consistency': None,
                    'earnings_volatility': None,
                    'positive_quarters_ratio': None,
                    'earnings_stability_score': None
                }
            
            # Get last 3 years (12 quarters) of data
            recent_eps = eps_values.tail(12)
            
            # 1. Earnings consistency (standard deviation of EPS)
            eps_std = recent_eps.std()
            eps_mean = recent_eps.mean()
            earnings_volatility = eps_std / eps_mean if eps_mean != 0 and eps_mean is not None else None
            
            # 2. Positive quarters ratio
            positive_quarters = (recent_eps > 0).sum()
            positive_quarters_ratio = positive_quarters / len(recent_eps) if len(recent_eps) > 0 else None
            
            # 3. Earnings consistency (coefficient of variation)
            earnings_consistency = 1 - (eps_std / abs(eps_mean)) if eps_mean != 0 and eps_mean is not None else None
            
            # 4. Overall stability score (0-100)
            stability_score = 0
            if earnings_volatility is not None and earnings_volatility < 0.5:
                stability_score += 30
            elif earnings_volatility is not None and earnings_volatility < 1.0:
                stability_score += 20
            
            if positive_quarters_ratio is not None:
                if positive_quarters_ratio >= 0.9:
                    stability_score += 40
                elif positive_quarters_ratio >= 0.8:
                    stability_score += 30
                elif positive_quarters_ratio >= 0.7:
                    stability_score += 20
            
            if earnings_consistency is not None and earnings_consistency > 0.7:
                stability_score += 30
            elif earnings_consistency is not None and earnings_consistency > 0.5:
                stability_score += 20
            
            return {
                'earnings_consistency': round(earnings_consistency, 4) if earnings_consistency is not None else None,
                'earnings_volatility': round(earnings_volatility, 4) if earnings_volatility is not None else None,
                'positive_quarters_ratio': round(positive_quarters_ratio, 4) if positive_quarters_ratio is not None else None,
                'earnings_stability_score': stability_score
            }
            
        except Exception as e:
            logger.error(f"Error calculating stability metrics: {e}")
            return {
                'earnings_consistency': None,
                'earnings_volatility': None,
                'positive_quarters_ratio': None,
                'earnings_stability_score': None
            }
    
    def _calculate_profitability_metrics(self) -> Dict[str, Any]:
        """
        Calculate additional profitability metrics.
        
        Returns:
            Dictionary containing profitability metrics
        """
        try:
            # Gross profit margin
            gross_profit = self.sales_data['grossProfit'].dropna()
            total_revenue = self.sales_data['totalRevenue'].dropna()
            
            current_gross_margin = None
            avg_gross_margin_3y = None
            if len(gross_profit) > 0 and len(total_revenue) > 0:
                if total_revenue.iloc[-1] != 0:
                    current_gross_margin = gross_profit.iloc[-1] / total_revenue.iloc[-1]
                if len(gross_profit) >= 12 and total_revenue.tail(12).sum() != 0:
                    avg_gross_margin_3y = gross_profit.tail(12).sum() / total_revenue.tail(12).sum()
            
            # Operating margin
            operating_income = self.sales_data['operatingIncome'].dropna()
            current_operating_margin = None
            avg_operating_margin_3y = None
            if len(operating_income) > 0 and len(total_revenue) > 0:
                if total_revenue.iloc[-1] != 0:
                    current_operating_margin = operating_income.iloc[-1] / total_revenue.iloc[-1]
                if len(operating_income) >= 12 and total_revenue.tail(12).sum() != 0:
                    avg_operating_margin_3y = operating_income.tail(12).sum() / total_revenue.tail(12).sum()
            
            return {
                'current_gross_margin': round(current_gross_margin, 4) if current_gross_margin is not None else None,
                'avg_gross_margin_3y': round(avg_gross_margin_3y, 4) if avg_gross_margin_3y is not None else None,
                'current_operating_margin': round(current_operating_margin, 4) if current_operating_margin is not None else None,
                'avg_operating_margin_3y': round(avg_operating_margin_3y, 4) if avg_operating_margin_3y is not None else None
            }
            
        except Exception as e:
            logger.error(f"Error calculating profitability metrics: {e}")
            return {
                'current_gross_margin': None,
                'avg_gross_margin_3y': None,
                'current_operating_margin': None,
                'avg_operating_margin_3y': None
            }
    
    def get_results(self) -> Tuple[pd.Series, Dict[str, Any]]:
        """
        Get the analysis results.
        
        Returns:
            Tuple containing conditions DataFrame and sales metrics dictionary
        """
        return self.conditions_eps_df, self.sales_metrics
    
    def get_comprehensive_results(self) -> Dict[str, Any]:
        """
        Get comprehensive analysis results including supplementary metrics.
        
        Returns:
            Dictionary containing all analysis results
        """
        supplementary_metrics = self.calculate_supplementary_metrics()
        
        return {
            'conditions_df': pd.concat([self.conditions_eps_df, self.conditions_price_df]).to_dict(),
            'sales_metrics': self.sales_metrics,
            'supplementary_metrics': supplementary_metrics
        }
    
    def meets_eps_criteria(self, min_conditions: int = 4) -> bool:
        """
        Check if the stock meets the minimum criteria.

        Mandatory conditions:
        2q_eps_growth: Past 2 quarters have >25% EPS growth YoY.
        annual_eps_growth: Annual EPS growth is >25% for the past 3 years.
        
        Args:
            min_conditions: Minimum number of conditions that must be met
            
        Returns:
            True if stock meets criteria, False otherwise
        """
        return (self.conditions_eps_df.sum() >= min_conditions and 
                self.conditions_eps_df.get('2q_eps_growth', default=False))
    
    def meets_price_criteria(self, min_conditions: int = 1) -> bool:
        """
        Check if the stock meets the price criteria.
        
        Returns:
            True if stock meets criteria, False otherwise
        """
        return self.conditions_price_df.get('rs_score', default=False)
    
    def meets_all_criteria(self) -> bool:
        """
        Check if the stock meets all criteria.
        
        Returns:
            True if stock meets criteria, False otherwise
        """
        return self.meets_eps_criteria(min_conditions=4) and self.meets_price_criteria(min_conditions=1)
    
    def meets_sell_criteria(self) -> bool:
        """
        Check if the stock meets the sell criteria.
        
        Returns:
            True if stock meets criteria, False otherwise
        """
        return not self.meets_eps_criteria(min_conditions=4)


def analyze_stock(ticker: str, eps_data: pd.DataFrame, sales_data: pd.DataFrame, balance_sheet: pd.DataFrame, curr_date: datetime.datetime) -> StockAnalyzer:
    """
    Convenience function to analyze a stock.
    
    Args:
        ticker: Stock ticker symbol
        eps_data: DataFrame containing quarterly EPS data
        sales_data: DataFrame containing quarterly sales data
        curr_date: Current date
        
    Returns:
        StockAnalyzer instance with analysis results
    """
    return StockAnalyzer(ticker, eps_data, sales_data, balance_sheet, curr_date=curr_date)


if __name__ == "__main__":
    # Example usage
    # TODO: Update this so that is uses both exchanges and not just nasdaq
    eps_dir = "alphavantage_output/EARNINGS/nasdaq"
    balance_sheet_dir = "alphavantage_output/BALANCE_SHEET/nasdaq"
    sales_dir = "alphavantage_output/INCOME_STATEMENT/nasdaq"
    out_dir = "analysis_output"
    curr_date = datetime.datetime.today()
    # Ensure output directory exists
    os.makedirs(out_dir, exist_ok=True)
    
    # Get list of tickers
    tickers = [t.split(".")[0] for t in os.listdir(eps_dir) if t.split(".")[-1] == "csv"]
    
    for ticker in tickers:
        try:
            eps_data = pd.read_csv(f"{eps_dir}/{ticker}.csv")
            balance_sheet = pd.read_csv(f"{balance_sheet_dir}/{ticker}.csv")
            sales_data = pd.read_csv(f"{sales_dir}/{ticker}.csv")
            if eps_data.empty or balance_sheet.empty or sales_data.empty:
                logger.warning(f"{ticker}: Data is empty")
                continue
            
            # Create analyzer instance
            analyzer = StockAnalyzer(ticker, eps_data, sales_data, balance_sheet, curr_date=curr_date)
            # Check if stock meets criteria
            if analyzer.meets_all_criteria():
                analyzer.conditions_eps_df.to_csv(f"{out_dir}/{ticker}_output.csv")
                logger.info(f"{ticker}: Meets criteria")
            
        except Exception as e:
            logger.error(f"Error processing {ticker}: {e}")
