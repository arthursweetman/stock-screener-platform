import io, os
from flask import Flask, request, send_file, make_response
import yfinance as yf
import pandas as pd
import mplfinance as mpf
import numpy as np
from google.cloud import storage
import matplotlib
import matplotlib.ticker as mticker
import matplotlib.dates as mdates
matplotlib.use("Agg")

# Initialize a single Storage client; Cloud Run will reuse the process
_storage_client = storage.Client()
_data_bucket_name = os.environ.get("DATA_BUCKET") or os.environ.get("EPS_BUCKET")

app = Flask(__name__)

@app.get("/healthz")
def healthz():
    return ("ok", 200)

def _read_eps_from_gcs(ticker: str, exchange: str = "nasdaq") -> pd.DataFrame:
    """
    Read EPS CSV for a ticker from GCS and return a DataFrame with 'reportedEPS'.
    The CSV is expected at EARNINGS/{exchange}/{ticker}.csv with the earnings
    date index in column 2 (matching your local files).
    """
    if not _data_bucket_name:
        raise RuntimeError("DATA_BUCKET (or EPS_BUCKET) env var is not set.")
    bucket = _storage_client.bucket(_data_bucket_name)
    path = f"EARNINGS/{exchange}/{ticker}.csv"
    blob = bucket.blob(path)
    if not blob.exists():
        raise FileNotFoundError(f"GCS object not found: gs://{_data_bucket_name}/{path}")
    data_bytes = blob.download_as_bytes()
    df = pd.read_csv(io.BytesIO(data_bytes), index_col=2)
    if "reportedEPS" not in df.columns:
        raise ValueError(f"'reportedEPS' column missing in {path}")
    return df.loc[:, ["reportedEPS"]]

@app.get("/chart")
def chart():
    
    ticker = request.args.get("ticker", "AAPL")
    period = request.args.get("period", "2y")
    interval = request.args.get("interval", "1wk")
    exchange = request.args.get("exchange", "nasdaq")
    show_eps = request.args.get("eps", "1") == "1"

    # Helper function to give the stock chart a HLC appearance rather than a OHLC appearance
    def hlc(data):
        prev = data['Close'].shift()
        up = data['Close'] >= prev
        data['Open'] = data['Close'].copy()-(0.00001*up)
        return data

    # Get stock data
    data = yf.Ticker(f"{ticker}").history(period=f"{period}", interval=f"{interval}").loc[:,["Open","High","Low","Close","Volume"]]
    if data.empty:
        return ("No price data", 404)
    data = hlc(data)

    # Add volume moving average to the data
    data['vol_mav10'] = data['Volume'].rolling(window=10).mean()

    # Get SPY data
    spy = hlc(yf.Ticker("SPY").history(period=f"{period}", interval=f"{interval}").loc[:,["Open","High","Low","Close","Volume"]])
    if spy.empty:
        return ("No SPY data", 404)
    # Align the SPY data to the data index
    spy = spy.reindex(data.index)
    
    # Calculate RS relative to SPY
    rs = data / spy

    # Optionally get EPS data and merge
    if show_eps:
        try:
            eps = _read_eps_from_gcs(ticker=ticker, exchange=exchange)
        except FileNotFoundError:
            # Proceed without EPS overlay if not available
            eps = pd.DataFrame(columns=["reportedEPS"])
        except Exception as e:
            return (f"EPS load error: {e}", 500)

        d = pd.to_datetime(eps.index).isocalendar()
        eps['key'] = d.year.astype(str) + d.week.astype(str) 

        d = data.index.isocalendar()
        data['key'] = d.year.astype(str) + d.week.astype(str) 

        data = data.merge(eps, how="left", on="key").set_axis(data.index).drop("key", axis=1)
        data['reportedEPS'] = data['reportedEPS']*20
        data['eps_interpolated'] = np.exp(np.log(data['reportedEPS']).interpolate())
    
    # Add addplots to the chart
    adps = [
        mpf.make_addplot(spy, panel=0, type="ohlc", yscale="log", mav=10),
        mpf.make_addplot(rs, panel=1, type="ohlc"),
        mpf.make_addplot(data['vol_mav10'], panel=3),
    ]
    if show_eps and 'eps_interpolated' in data.columns:
        adps.append(mpf.make_addplot(data['reportedEPS'], type="scatter", panel=2, color="gray", yscale="log", secondary_y=False))
        adps.append(mpf.make_addplot(data['eps_interpolated'], type="line", panel=2, color="gray", yscale="log", secondary_y=False))
    # Plot the chart
    fig, axes = mpf.plot(data, type="ohlc", mav=10, volume=True, addplot=adps, 
        main_panel=2,
        volume_panel=3,
        figscale=3, 
        style="binancedark", 
        yscale="log",
        volume_yscale="log",
        panel_ratios=(.75,.5,2,.5),
        figratio = (1,1.5),
        returnfig=True,
        show_nontrading=True  # Needs to be True for the x-axis month formatting to work
    )

    # Increase x-axis tick density; if the period is yearly, align ticks to month starts
    period_str = str(period)
    if period_str.endswith("y") and period_str[:-1].isdigit():
        years = max(1, int(period_str[:-1]))
        month_interval = max(1, years)  # 1y -> 1 month, 2y -> 2 months, etc.
        month_locator = mdates.MonthLocator(interval=month_interval, bymonthday=1)
        month_formatter = mdates.DateFormatter("%Y-%m-%d")
        for ax in axes:
            ax.xaxis.set_major_locator(month_locator)
            ax.xaxis.set_major_formatter(month_formatter)
    else:
        for ax in axes:
            ax.xaxis.set_major_locator(mticker.MaxNLocator(nbins=16))
    axes[4].yaxis.set_minor_locator(mticker.MaxNLocator(nbins=8))  # Axis 4 is the main plot - Set number of minor ticks

    # Prepare the formatter for the y-axis ticks (no scientific notation)
    formatter = mticker.ScalarFormatter()
    formatter.set_scientific(False)

    # Apply the formatter for major and/or minor ticks (no scientific notation)
    # axes[4].yaxis.set_major_formatter(formatter)  # Axis 4 is the main plot
    axes[0].yaxis.set_minor_formatter(formatter)  # Axis 0 is the SPY plot
    axes[4].yaxis.set_minor_formatter(formatter)  # Axis 4 is the main plot

    # Prepare the figure for saving
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    buf.seek(0)
    
    resp = make_response(send_file(buf, mimetype="image/png"))
    resp.headers["Cache-Control"] = "no-store"  # always fresh on reload
    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8081"))
    app.run(host="0.0.0.0", port=port)