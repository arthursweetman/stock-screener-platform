import yfinance as yf
import datetime
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
import logging

class PriceFundamentals:
    """
    A class to get price and fundamentals data for a stock.
    """
    
    def __init__(self, index_price_data: pd.DataFrame):
        self.index_price_data = index_price_data
        self.logger = logging.getLogger('stock_analysis')

    def get_rs_and_volume_analysis(self, stock: str, curr_date: datetime.datetime, span:int=365, output_dir: str | None = None):
        """
        Get the relative strength and volume analysis of a stock.

        Args:
            stock: Stock ticker symbol
            curr_date: Current date
            span: Number of days to look back
        """

        stock_data = yf.Ticker(stock).history(
            start=curr_date - datetime.timedelta(days=span), 
            end=curr_date
        )
        rs_data, rs_metrics = self._get_relative_strength(stock_data, curr_date)
        if rs_metrics['score'] >= 80:
            chart_images = self._get_volume_analysis(stock_data, stock, rs_data, output_dir=output_dir)
        else:
            chart_images = None
        return rs_data, rs_metrics, chart_images, stock_data
        
    def _get_relative_strength(self, stock_data: pd.DataFrame, curr_date: datetime.datetime):
        """
        Get the relative strength of a stock.

        Relative strength is the ratio of the stock's price to the index's price.

        Args:
            stock_data: Stock data
        """
        # Align by index and compute RS = stock / index (forward-fill index for holidays)
        idx_close = self.index_price_data['Close'].reindex(stock_data.index).ffill()
        rs_data = (stock_data['Close'] / idx_close).dropna()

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
            '2w': annualized_alpha(rs_data, 14),
            '1m': annualized_alpha(rs_data, 30),
            '3m': annualized_alpha(rs_data, 90),
            '6m': annualized_alpha(rs_data, 180),
            '1y': annualized_alpha(rs_data, 365),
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

        return rs_data, rs_metrics
    
    def _get_volume_analysis(self, stock_data: pd.DataFrame, ticker: str, rs_data: pd.Series, output_dir: str | None = None):
        """
        Get the volume analysis of a stock, and plot RS line on daily & weekly charts.

        Args:
            stock_data: Stock data
            rs_data: Relative strength series (aligned with stock_data, index = date)
        """
        import matplotlib.dates as mdates
        from matplotlib.gridspec import GridSpec

        # Prep data for color
        stock_data = stock_data.copy()
        stock_data['prev_close'] = stock_data['Close'].shift(1)
        stock_data['up'] = stock_data['Close'] >= stock_data['prev_close']
        stock_data['90d_avg'] = stock_data['Volume'].rolling(window=90, min_periods=1).mean()
        stock_data['rs'] = rs_data
        stock_data['spy_close_adj'] = self.index_price_data.loc[stock_data.index, 'Close']
        spy_price_adjustment = float(stock_data['Close'].iloc[-1] / stock_data['spy_close_adj'].iloc[-1])
        stock_data['spy_close_adj'] = stock_data['spy_close_adj'] * spy_price_adjustment

        # Ensure output directory exists
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        resolved_ticker = ticker or getattr(stock_data, 'ticker', None)
        if resolved_ticker is None:
            resolved_ticker = getattr(stock_data.index, 'name', None) or "Ticker"

        # --- Combined Daily High, Low, Close & Volume (log) ---
        # To make the daily chart look continuous with no gaps for non-trading days,
        # plot using integer indices for the x-axis but format them as dates

        trading_days = stock_data.index
        x_range = np.arange(len(trading_days))  # continuous integer range for trading days

        fig = plt.figure(figsize=(18, 10), dpi=160)
        gs = GridSpec(4, 1, height_ratios=[3, 0, 0, 1], hspace=0.03)
        ax_price = fig.add_subplot(gs[:3, 0])
        ax_vol = fig.add_subplot(gs[3, 0], sharex=ax_price)
        ax_rs = ax_price.twinx()

        # Plot SPY daily close on a secondary y-axis
        ax_price.plot(
            x_range,
            stock_data['spy_close_adj'],
            color='black', linewidth=1, solid_capstyle="butt", zorder=2, alpha=0.75
        )

        # RS overlay on a secondary y-axis
        ax_rs.plot(
            x_range,
            stock_data['rs'],
            color='purple', linewidth=1, solid_capstyle="butt", zorder=2, alpha=0.5
        )

        width = 0.6
        for i, (idx, row) in enumerate(stock_data.iterrows()):
            color = 'green' if row['up'] else 'red'
            # Draw high-low line (continuous x-axis)
            ax_price.plot([i, i], [row['Low'], row['High']], color=color, linewidth=0.5, zorder=1)
            # Draw close as a dash "-"
            ax_price.plot(
                [i - width / 3, i + width / 3],
                [row['Close'], row['Close']],
                color=color, linewidth=1, solid_capstyle="butt", zorder=2
            )
        ax_price.set_yscale('log')
        ax_price.set_ylabel('Price ($, log scale)')
        ax_price.set_title(f'{resolved_ticker}: Daily High/Low/Close and Volume (Log Scales)')

        # Move y-axis ticks to the right for price and add very light gray gridlines
        ax_price.yaxis.tick_right()
        ax_price.yaxis.set_label_position("right")
        ax_price.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)
        
        ax_rs.set_ylabel('RS')
        ax_rs.set_yscale('log')
        ax_rs.yaxis.tick_left()
        ax_rs.yaxis.set_label_position("left")

        # --- Volume chart below ---
        vols = stock_data['Volume']
        bar_colors = ['green' if val else 'red' for val in stock_data['up']]
        ax_vol.bar(x_range, vols, color=bar_colors, width=0.75, alpha=0.7, label='Volume', zorder=1)
        ax_vol.plot(x_range, stock_data['90d_avg'], color='blue', linewidth=2, label='90-Day Avg', zorder=2)
        ax_vol.set_yscale('log')
        ax_vol.set_ylabel('Volume\n(log scale)')
        ax_vol.set_xlabel('Date')
        ax_vol.legend(loc="upper left")

        # Move y-axis ticks to the right for volume and add very light gray gridlines
        ax_vol.yaxis.tick_right()
        ax_vol.yaxis.set_label_position("right")
        ax_vol.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)

        # Format the x-axis to show date labels at appropriate ticks
        def format_date(x, pos=None):
            if 0 <= int(x) < len(trading_days):
                return trading_days[int(x)].strftime('%Y-%m-%d')
            else:
                return ""
        ax_vol.xaxis.set_major_locator(plt.MaxNLocator(12))
        ax_vol.xaxis.set_major_formatter(plt.FuncFormatter(format_date))
        ax_price.xaxis.set_major_locator(plt.MaxNLocator(12))
        ax_price.xaxis.set_major_formatter(plt.FuncFormatter(format_date))

        fig.autofmt_xdate()
        plt.setp(ax_price.get_xticklabels(), visible=False)
        plt.tight_layout()
        daily_path = None
        if output_dir:
            daily_filename = f"{resolved_ticker}_daily_log.png"
            daily_path = os.path.join(output_dir, daily_filename)
            plt.savefig(daily_path)
        plt.close()

        # -------- Weekly High, Low, Close & Volume (log, stacked) --------
        # Aggregate to weekly high, low, close, and volume
        weekly = stock_data.resample('W').agg({
            'High': 'max',
            'Low': 'min',
            'Close': 'last',
            'Volume': 'sum',
            'rs': 'last',
            'spy_close_adj': 'last'
        })

        weekly['prev_close'] = weekly['Close'].shift(1)
        weekly['up'] = weekly['Close'] >= weekly['prev_close']
        weekly['12w_avg'] = weekly['Volume'].rolling(window=12, min_periods=1).mean()
        
        # High resolution figure
        fig = plt.figure(figsize=(18, 10), dpi=160)
        gs = GridSpec(4, 1, height_ratios=[3, 0, 0, 1], hspace=0.03)
        ax_price = fig.add_subplot(gs[:3, 0])
        ax_vol = fig.add_subplot(gs[3, 0], sharex=ax_price)
        ax_rs = ax_price.twinx()

        ax_price.plot(
            weekly.index,
            weekly['spy_close_adj'],
            color='black', linewidth=1, solid_capstyle="butt", zorder=2, alpha=0.75
        )
        
        ax_rs.plot(
            weekly.index,
            weekly['rs'],
            color='purple', linewidth=1, solid_capstyle="butt", zorder=2, alpha=0.5
        )
        ax_rs.set_ylabel('RS')
        ax_rs.set_yscale('log')
        ax_rs.yaxis.tick_left()
        ax_rs.yaxis.set_label_position("left")

        width = 3  # wider bar for weeks
        for idx, row in weekly.iterrows():
            color = 'green' if row['up'] else 'red'
            # Draw high-low line
            ax_price.plot([idx, idx], [row['Low'], row['High']], color=color, linewidth=1.5, zorder=1)
            # Draw close price as a dash "-"
            ax_price.plot(
                [mdates.date2num(idx) - width / 2.5, mdates.date2num(idx) + width / 2.5],
                [row['Close'], row['Close']],
                color=color, linewidth=2, solid_capstyle="butt", zorder=2
            )
        ax_price.set_yscale('log')
        ax_price.set_ylabel('Price ($, log scale)')
        ax_price.set_title(f'{resolved_ticker}: Weekly High/Low/Close and Volume (Log Scales)')
        ax_price.xaxis.set_major_locator(mdates.AutoDateLocator())
        ax_price.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))

        # Move y-axis ticks to the right for price (weekly) and add very light gray gridlines
        ax_price.yaxis.tick_right()
        ax_price.yaxis.set_label_position("right")
        ax_price.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)

        # Volume for weeks
        vols = weekly['Volume']
        bar_colors = ['green' if val else 'red' for val in weekly['up']]
        ax_vol.bar(weekly.index, vols, color=bar_colors, width=2.9, alpha=0.7, label='Volume', zorder=1)
        ax_vol.plot(weekly.index, weekly['12w_avg'], color='blue', linewidth=2, label='12-Week Avg', zorder=2)
        ax_vol.set_yscale('log')
        ax_vol.set_ylabel('Volume\n(log scale)')
        ax_vol.set_xlabel('Date')
        ax_vol.xaxis.set_major_locator(mdates.AutoDateLocator())
        ax_vol.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
        ax_vol.legend(loc="upper left")

        # Move y-axis ticks to the right for volume (weekly) and add very light gray gridlines
        ax_vol.yaxis.tick_right()
        ax_vol.yaxis.set_label_position("right")
        ax_vol.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)

        fig.autofmt_xdate()
        plt.setp(ax_price.get_xticklabels(), visible=False)
        plt.tight_layout()
        weekly_path = None
        if output_dir:
            weekly_filename = f"{resolved_ticker}_weekly_log.png"
            weekly_path = os.path.join(output_dir, weekly_filename)
            plt.savefig(weekly_path)
        plt.close()
        return {"daily": daily_path, "weekly": weekly_path}

    def generate_spy_weekly_chart(self, curr_date: datetime.datetime, span: int = 365, output_dir: str | None = None) -> str | None:
        """Generate a SPY weekly chart over a limited range by re-querying yfinance.

        Args:
            curr_date: Anchor date for the chart end
            span: Lookback days from curr_date
            output_dir: Directory to save the chart

        Returns:
            Path to the saved SPY weekly chart or None
        """
        import matplotlib.dates as mdates
        from matplotlib.gridspec import GridSpec
        import yfinance as yf

        try:
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
            start_date = curr_date - datetime.timedelta(days=span)
            spy = yf.Ticker("SPY").history(start=start_date, end=curr_date)
            if spy.empty:
                return None

            weekly = spy.resample('W').agg({
                'High': 'max',
                'Low': 'min',
                'Close': 'last',
                'Volume': 'sum'
            })

            weekly['prev_close'] = weekly['Close'].shift(1)
            weekly['up'] = weekly['Close'] >= weekly['prev_close']
            weekly['12w_avg'] = weekly['Volume'].rolling(window=12, min_periods=1).mean()

            fig = plt.figure(figsize=(14, 8))
            gs = GridSpec(4, 1, height_ratios=[3, 0, 0, 1], hspace=0.03)
            ax_price = fig.add_subplot(gs[:3, 0])
            ax_vol = fig.add_subplot(gs[3, 0], sharex=ax_price)

            width = 3
            for idx, row in weekly.iterrows():
                color = 'green' if row['up'] else 'red'
                ax_price.plot([idx, idx], [row['Low'], row['High']], color=color, linewidth=1.5, zorder=1)
                ax_price.plot(
                    [mdates.date2num(idx) - width / 2.5, mdates.date2num(idx) + width / 2.5],
                    [row['Close'], row['Close']],
                    color=color, linewidth=2, solid_capstyle="butt", zorder=2
                )
            ax_price.set_yscale('log')
            ax_price.set_ylabel('Price ($, log scale)')
            ax_price.set_title('SPY: Weekly High/Low/Close and Volume (Log Scales)')
            ax_price.xaxis.set_major_locator(mdates.AutoDateLocator())
            ax_price.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))

            ax_price.yaxis.tick_right()
            ax_price.yaxis.set_label_position("right")
            ax_price.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)

            vols = weekly['Volume']
            bar_colors = ['green' if val else 'red' for val in weekly['up']]
            ax_vol.bar(weekly.index, vols, color=bar_colors, width=2.9, alpha=0.7, label='Volume', zorder=1)
            ax_vol.plot(weekly.index, weekly['12w_avg'], color='blue', linewidth=2, label='12-Week Avg', zorder=2)
            ax_vol.set_yscale('log')
            ax_vol.set_ylabel('Volume\n(log scale)')
            ax_vol.set_xlabel('Date')
            ax_vol.xaxis.set_major_locator(mdates.AutoDateLocator())
            ax_vol.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
            ax_vol.legend(loc="upper left")

            ax_vol.yaxis.tick_right()
            ax_vol.yaxis.set_label_position("right")
            ax_vol.grid(which='both', color="#E0E0E0", linestyle='-', linewidth=0.5, axis='y', zorder=0)

            fig.autofmt_xdate()
            plt.setp(ax_price.get_xticklabels(), visible=False)
            plt.tight_layout()

            if not output_dir:
                return None
            out_path = os.path.join(output_dir, "SPY_weekly_log.png")
            plt.savefig(out_path)
            plt.close()
            return out_path
        except Exception:
            plt.close()
            return None
    