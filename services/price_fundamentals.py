import yfinance as yf
import datetime
import pandas as pd
import numpy as np

class PriceFundamentals:
    """
    A class to get price and fundamentals data for a stock.
    """
    
    def __init__(self, index_price_data: pd.DataFrame):
        self.index_price_data = index_price_data


    def get_rs_and_volume_analysis(self, stock: str, curr_date: datetime.datetime, span:int=365):
        """
        Get the relative strength and volume analysis of a stock.

        Args:
            stock: Stock ticker symbol
            curr_date: Current date
            span: Number of days to look back
        """

        stock = yf.Ticker(stock)
        stock_data = stock.history(
            start=curr_date - datetime.timedelta(days=span), 
            end=curr_date
        )
        rs, rs_metrics = self._get_relative_strength(stock_data, curr_date)
        volume = self._get_volume_analysis(stock_data)
        return rs, rs_metrics, volume, stock_data
        
    def _get_relative_strength(self, stock_data: pd.DataFrame, curr_date: datetime.datetime):
        """
        Get the relative strength of a stock.

        Relative strength is the ratio of the stock's price to the index's price.

        Args:
            stock_data: Stock data
        """
        # Align by index and compute RS = stock / index (forward-fill index for holidays)
        idx_close = self.index_price_data['Close'].reindex(stock_data.index).ffill()
        rs = (stock_data['Close'] / idx_close).dropna()

        # Helper: annualized alpha from log(RS) slope over a window (per-day x-axis)
        def annualized_alpha(series: pd.Series, days: int):
            window = series.tail(min(len(series), days))
            if len(window) < 5:
                return None
            y = np.log(window.values)
            x = np.arange(len(y))
            try:
                daily = np.polyfit(x, y, 1)[0]  # log-RS slope per day
                return float(np.exp(daily * 252) - 1)
            except Exception:
                return None

        rs_metrics = {
            '2w': annualized_alpha(rs, 14),
            '1m': annualized_alpha(rs, 30),
            '3m': annualized_alpha(rs, 90),
            '6m': annualized_alpha(rs, 180),
            '1y': annualized_alpha(rs, 365),
        }

        # Normalize each window's alpha: map -50%..+50% to 0..1, clamp
        def norm(a):
            if a is None or np.isnan(a):
                return 0.0
            return float(max(0.0, min(1.0, (a + 0.5) / 1.0)))

        score = (
            0.3 * norm(rs_metrics['2w']) +
            0.3 * norm(rs_metrics['1m']) +
            0.2 * norm(rs_metrics['3m']) +
            0.1 * norm(rs_metrics['6m']) +
            0.1 * norm(rs_metrics['1y'])
        )
        rs_metrics['score'] = float(round(score * 100, 1))  # 0..100

        return rs, rs_metrics
    
    def _get_volume_analysis(self, stock_data: pd.DataFrame):
        """
        Get the volume analysis of a stock.

        Args:
            stock_data: Stock data
        """
        return stock_data['Volume']
    
    