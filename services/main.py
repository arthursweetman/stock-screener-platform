import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf
import os
import firebase_admin
from firebase_admin import credentials, firestore


if not firebase_admin._apps: # Avoids re-initializing if running in an environment that might call this multiple times
    firebase_admin.initialize_app(credentials.ApplicationDefault())

class main():
    def __init__(self, ticker, eps, sales):
        self.price_dir = "other_data/price"
        self.analysis_dir = "other_data/analysis"
        self.out_dir = "analysis_output"
        self.ticker = ticker
        self.eps = eps
        self.sales = sales
        self.conditions_df = pd.Series()
        self.sales_data = {}
        self.ingest_data(eps, sales, ticker)
        self.run()

    def run(self):
        # quarters = [1,2,3,4]
        # curr_q = self.eps.quarter.iloc[-1]

        ## RULES:
        # Minimum eps gain past 2 q's: 40%
        # Accelerated eps growth sometime in the past 10 q's
        # Look at future earnings estimates, to see if the stock is projected future growth
        # "typical" eps growth compared to most recent eps growth (e.g. typically 15% per year and now is 40%)

        # eps growth MUST be paired with sales growth,
        # otherwise, eps can be temporary inflated due to cost-cutting and other measures
        # Latest q's after-tax profit-margins are at or near new high and among the best in the company's industry

        # Watch for decerleration in eps as well (substantial deceleration)

        # Annual growth rate of 25%-100% over the past 3-5 years

        self.conditions_df['single_q_superhigh_eps'] = self.eps['pct_change'].iloc[-1] > 3

        past_2_qs = self.eps['pct_change'].iloc[-2:]
        if (past_2_qs > .4).all():
            self.conditions_df['2q_eps_growth'] = True
        else:
            self.conditions_df['2q_eps_growth'] = False

        # Past 10 q's
        past_10_qs = self.eps['pct_change'].iloc[-10:]
        num_accelerating_qs = 3
        sum=0
        for i in range(len(past_10_qs) - num_accelerating_qs):
            if (past_10_qs.diff().iloc[i: i + num_accelerating_qs] > 0).all():
                sum += 1
        self.conditions_df['acc_qs'] = sum > 0

        # "Typical" eps vs recent eps:
        self.eps['median_eps_growth'] = self.eps['pct_change'].expanding().median()
        self.conditions_df['2q_eps_vs_typical'] = (self.eps['median_eps_growth'].iloc[-2:] > .6).all()
        # self.eps[['pct_change','median_eps_growth']].plot()
        # plt.show()

        # Annual eps growth
        annual_eps_growth = self.calc_pct_change(self.annual_eps['reportedEPS'])
        self.conditions_df['annual_eps_growth'] = annual_eps_growth.iloc[-3:].sum() >= .6

        # Sales data
        self.sales_data['4q_sales_growth'] = list(self.sales['pct_change'].iloc[-4:])
        self.sales_data['12q_sales'] = list(self.sales['totalRevenue'].iloc[-12:])
        self.sales_data['12q_profit_margin'] = list(self.sales['profit_margin'].iloc[-12:])


        return self.conditions_df, self.sales_data

    def ingest_data(self, eps, sales, ticker):
        try:
            eps.fiscalDateEnding = pd.to_datetime(eps.fiscalDateEnding)
            eps.reportedDate = pd.to_datetime(eps.reportedDate)
            sales.fiscalDateEnding = pd.to_datetime(sales.fiscalDateEnding)
            sales['profit_margin'] = sales['netIncome'] / sales['totalRevenue']

            # self.pricedat = yf.download(ticker, min(eps.fiscalDateEnding), datetime.datetime.today().strftime("%Y-%m-%d"))
            # self.pricedat.columns = self.pricedat.columns.droplevel(1)
            # self.pricedat.to_csv(f"{self.price_dir}/{ticker}_price.csv")

            eps = eps.sort_values("fiscalDateEnding")
            sales = sales.sort_values("fiscalDateEnding")
            eps['quarter'] = eps.fiscalDateEnding.dt.quarter
            eps['year'] = eps.fiscalDateEnding.dt.year
            sales['year'] = sales.fiscalDateEnding.dt.year
            sales['quarter'] = sales.fiscalDateEnding.dt.quarter

            self.annual_eps = eps[['year']].copy()
            self.annual_eps = eps.groupby("year").agg({"reportedEPS": "sum"})
            for q in range(1, max(eps.quarter) + 1):
                # eps.loc[eps.quarter == q, 'pct_change'] = eps.loc[eps.quarter == q, 'reportedEPS'].pct_change()
                eps.loc[eps.quarter == q, 'pct_change'] = self.calc_pct_change(eps.loc[eps.quarter == q, 'reportedEPS'])
                sales.loc[sales.quarter == q, 'pct_change'] = self.calc_pct_change(sales.loc[sales.quarter == q, 'totalRevenue'])

            # analysis = eps.merge(self.pricedat['Close'].copy(), how='left', left_on="reportedDate", right_index=True)
            eps.to_csv(f"{self.analysis_dir}/{ticker}_analysis.csv")
            sales.to_csv(f"{self.analysis_dir}/{ticker}_sales.csv")

            self.eps = eps.copy()
            self.sales = sales.copy()
        except Exception as e:
            print()


    def calc_pct_change(self, s: pd.Series):
        result = []
        if len(s) > 0:
            for i in range(1, len(s)):
                prev = s.iloc[i - 1]
                curr = s.iloc[i]
                if prev < -1 and curr >= 0:
                    # Assign a specific value or apply a different logic for this transition
                    result.append((curr - prev) / (-1/prev))  # Or a large positive number like 2.0 for 200%
                elif prev < 0 and curr >= 0:
                    result.append((curr - prev) / (-prev))
                elif prev < 0 and curr < 0:
                    result.append((curr - prev) / (-prev))
                elif prev != 0:
                    result.append((curr - prev) / prev)
                else:
                    result.append(np.nan)  # Handle division by zero
            result = pd.Series([np.nan] + result, index=s.index)
        return result


if __name__=="__main__":
    dir = "alphavantage_output/eps/nasdaq"
    out_dir = "analysis_output"
    tickers = [t.split(".")[0] for t in os.listdir(dir) if t.split(".")[-1] == "csv"]

    # ticker = "BKR"
    for ticker in tickers:
        eps = pd.read_csv(f"{dir}/{ticker}.csv")
        if eps.empty:
            print(f"{ticker} eps data is empty")
            continue
        run = main(eps, ticker)
        if run.conditions_df.sum() >= 5:
            run.conditions_df.to_csv(f"{out_dir}/{ticker}_output.csv")
