import io, os
from flask import Flask, request, send_file, make_response
import firebase_admin
from firebase_admin import app_check
import yfinance as yf
import pandas as pd
import mplfinance as mpf
from yfinance.exceptions import YFException
import matplotlib
import matplotlib.ticker as mticker
import matplotlib.dates as mdates
matplotlib.use("Agg")
import matplotlib.pyplot as plt

firebase_admin.initialize_app(options={"projectId": "stonks-420620"})
app = Flask(__name__)

# Only the website (and local dev, via an App Check debug token) gets past this
@app.before_request
def require_app_check():
    if request.path == "/healthz":
        return None
    try:
        app_check.verify_token(request.headers.get("X-Firebase-AppCheck", ""))
    except Exception:
        return ("Unauthorized", 401)

@app.get("/healthz")
def healthz():
    return ("ok", 200)

@app.get("/chart")
def chart():
    
    ticker = request.args.get("ticker", "AAPL")
    period = request.args.get("period", "2y")
    interval = request.args.get("interval", "1wk")

    # Helper function to give the stock chart a HLC appearance rather than a OHLC appearance
    def hlc(data):
        prev = data['Close'].shift()
        up = data['Close'] >= prev
        data['Open'] = data['Close'].copy()-(0.00001*up)
        return data

    # Get stock data
    try:
        data = yf.Ticker(f"{ticker}").history(period=f"{period}", interval=f"{interval}").loc[:,["Open","High","Low","Close","Volume"]]
    except YFException as e:
        # yfinance raises this when a split/dividend falls outside the returned price bars
        # (e.g. a renamed/delisted ticker with no recent prices). Log it and return no chart.
        if "events are out-of-range" not in str(e):
            raise
        app.logger.warning(f"No chart for {ticker}: {e}")
        return ("No price data", 404)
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

    # Add addplots to the chart
    adps = [
        mpf.make_addplot(spy, panel=0, type="ohlc", yscale="log", mav=10),
        mpf.make_addplot(rs, panel=1, type="ohlc"),
        mpf.make_addplot(data['vol_mav10'], panel=3, secondary_y=False),  # Plot on the volume axis; 'auto' crashes when the MA is all NaN (< 10 bars)
    ]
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
    plt.close(fig)  # Free the figure; without this every request leaks memory
    buf.seek(0)
    
    resp = make_response(send_file(buf, mimetype="image/png"))
    resp.headers["Cache-Control"] = "no-store"  # always fresh on reload
    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8081"))
    app.run(host="0.0.0.0", port=port)