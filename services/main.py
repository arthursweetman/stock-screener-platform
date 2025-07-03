import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf


class main():
    def __init__(self, eps, ticker):
        self.eps = eps
        self.ticker = ticker
        self.conditions_df = pd.Series()
        self.ingest_data(eps, ticker)
        self.run()

    def run(self):
        quarters = [1,2,3,4]
        curr_q = self.eps.quarter.iloc[-1]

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
        self.conditions_df['2q_eps_vs_typical'] = (self.eps['median_eps_growth'].iloc[-2:] > 2).all()
        # self.eps[['pct_change','median_eps_growth']].plot()
        # plt.show()

        # Annual eps growth
        annual_eps_growth = self.calc_pct_change(self.annual_eps['reportedEPS'])
        self.conditions_df['annual_eps_growth'] = annual_eps_growth.iloc[-3:].sum() >= .6

        return self.conditions_df

    def ingest_data(self, eps, ticker):
        eps.fiscalDateEnding = pd.to_datetime(eps.fiscalDateEnding)
        eps.reportedDate = pd.to_datetime(eps.reportedDate)

        self.pricedat = yf.download(ticker, min(eps.fiscalDateEnding), datetime.datetime.today().strftime("%Y-%m-%d"))
        self.pricedat.columns = self.pricedat.columns.droplevel(1)
        self.pricedat.to_csv(f"alphavantage_output/{ticker}_price.csv")

        eps = eps.sort_values("fiscalDateEnding")
        eps['quarter'] = eps.fiscalDateEnding.dt.quarter
        eps['year'] = self.eps.fiscalDateEnding.dt.year
        self.annual_eps = eps[['year']].copy()
        self.annual_eps = eps.groupby("year").agg({"reportedEPS": "sum"})
        for q in range(1, max(eps.quarter) + 1):
            # eps.loc[eps.quarter == q, 'pct_change'] = eps.loc[eps.quarter == q, 'reportedEPS'].pct_change()
            eps.loc[eps.quarter == q, 'pct_change'] = self.calc_pct_change(eps.loc[eps.quarter == q, 'reportedEPS'])

        analysis = eps.merge(self.pricedat['Close'].copy(), how='left', left_on="reportedDate", right_index=True)
        analysis.to_csv(f"alphavantage_output/{ticker}_analysis.csv")

        self.eps = analysis.copy()

    def calc_pct_change(self, s: pd.Series):
        result = []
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
    ticker = "BKR"
    eps = pd.read_csv(f"alphavantage_output/{ticker}.csv")
    main(eps, ticker)