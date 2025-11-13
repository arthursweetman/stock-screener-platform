import io, os
from flask import Flask, request, send_file, make_response
import yfinance as yf
import pandas as pd
import mplfinance as mpf
import numpy as np
from google.cloud import storage
import matplotlib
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
    
    # Calculate RS relative to SPY
    rs = data / spy

    # Get EPS data
    try:
        eps = _read_eps_from_gcs(ticker=ticker, exchange=exchange)
    except FileNotFoundError:
        # Proceed without EPS overlay if not available
        eps = pd.DataFrame(columns=["reportedEPS"])
    except Exception as e:
        return (f"EPS load error: {e}", 500)

    # Align EPS data to the data index for merging
    d = pd.to_datetime(eps.index).isocalendar()
    eps['key'] = d.year.astype(str) + d.week.astype(str) 

    d = data.index.isocalendar()
    data['key'] = d.year.astype(str) + d.week.astype(str) 

    # Merge EPS data to the data index
    data = data.merge(eps, how="left", on="key").set_axis(data.index).drop("key", axis=1)
    # Multiply EPS by 20 to see results with the stock price in the chart
    data['reportedEPS'] = data['reportedEPS']*20
    # Interpolate EPS data to fill in missing values on the chart (interpolate on a log scale so it shows up correctly on the chart)
    data['eps_interpolated'] = np.exp(np.log(data['reportedEPS']).interpolate())
    
    # Add addplots to the chart
    adps = [
        mpf.make_addplot(spy, panel=0, type="ohlc", yscale="log", mav=10),
        mpf.make_addplot(rs, panel=1, type="ohlc"),
        mpf.make_addplot(data['reportedEPS'], type="scatter", panel=2, color="gray", yscale="log", secondary_y=False),
        mpf.make_addplot(data['eps_interpolated'], type="line", panel=2, color="gray", yscale="log", secondary_y=False),
        mpf.make_addplot(data['vol_mav10'], panel=3),
    ]
    # Plot the chart
    fig, _ = mpf.plot(data, type="ohlc", mav=10, volume=True, addplot=adps, 
        main_panel=2,
        volume_panel=3,
        figscale=3, 
        style="binancedark", 
        yscale="log",
        volume_yscale="log",
        panel_ratios=(.75,.5,2,.5),
        figratio = (1,1.5),
        returnfig=True
    )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    buf.seek(0)
    
    resp = make_response(send_file(buf, mimetype="image/png"))
    resp.headers["Cache-Control"] = "no-store"  # always fresh on reload
    return resp

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)