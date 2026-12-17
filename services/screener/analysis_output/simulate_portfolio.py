import pandas as pd
import os
from datetime import datetime, timedelta
import yfinance as yf
import copy
import time
import matplotlib.pyplot as plt

SIM_FILENAME = "full_sim5.3-2019-01-01"
OUTPUT_FILENAME = "full_sim5.3-2019-01-01-results"
START_BALANCE = 10000
MAX_POSITIONS = 15

class Portfolio:
    def __init__(self, start_balance=10000, simulation_input = pd.DataFrame()):
        self.money_to_withdraw = start_balance
        self.portfolio = {}
        self.completed_transactions = []
        self.simulation_input = simulation_input

    def buy_stock(self, ticker, stock_price, amount, date):
        if stock_price == 0:
            print(f"WARNING: Stock {ticker} price is 0")
            print(f"Skipping buy of stock {ticker} on {date.strftime('%Y-%m-%d')}")
            return
        num_shares = amount / stock_price
        self.portfolio[ticker] = {
            "num_shares": num_shares,
            "buy_price": stock_price,
            "buy_date": date.strftime("%Y-%m-%d")
        }
        self.money_to_withdraw -= amount

    def sell_stock(self, ticker, stock_price, date, curr_portfolio_value = 0, sale_reason = ""):
        if ticker not in self.portfolio:
            print(f"WARNING: Stock {ticker} not found in portfolio")
            return
        amount = self.portfolio[ticker]["num_shares"] * stock_price
        purchase_value = self.portfolio[ticker]["num_shares"] * self.portfolio[ticker]["buy_price"]
        self.money_to_withdraw += amount
        if sale_reason == "underperformance":
            hypothetical_sale = self.simulation_input.set_index(["ticker", "buy_date"]).loc[(ticker, self.portfolio[ticker]["buy_date"])]
            if pd.isna(hypothetical_sale['sell_date']):
                wbsp, wbsd = None, None
            else:
                wbsp, wbsd = round(hypothetical_sale['sell_price'], 2), hypothetical_sale['sell_date'].strftime("%Y-%m-%d")
        else:
            wbsp, wbsd = None, None
        self.completed_transactions.append({
            "ticker": ticker,
            "buy_price": round(self.portfolio[ticker]["buy_price"], 2),
            "sell_price": round(stock_price, 2),
            "impact_on_portfolio": round(amount - purchase_value, 2),
            "n_shares_available": round(self.portfolio[ticker]["num_shares"], 2),
            "n_shares_sold": round(amount / stock_price, 2),
            "sale_amount": round(amount, 2),
            "buy_date": self.portfolio[ticker]["buy_date"],
            "sell_date": date.strftime("%Y-%m-%d"),
            "curr_portfolio_value": round(curr_portfolio_value, 2),
            "sale_type": "full",
            "sale_reason": sale_reason,
            "would_be_sell_date": wbsd,
            "would_be_sell_price": wbsp
        })
        del self.portfolio[ticker]
    
    def sell_portion(self, ticker, amount, date, curr_price = None, curr_portfolio_value = 0):
        if ticker not in self.portfolio:
            print(f"WARNING: Stock {ticker} not found in portfolio")
            return
        stock_price = curr_price if curr_price is not None else yf.Ticker(ticker).history(
            start=date,
            end=date + timedelta(days=7)
        )["Close"].iloc[0]
        num_shares_sold = amount / stock_price
        purchase_value = num_shares_sold * self.portfolio[ticker]["buy_price"]
        self.completed_transactions.append({
            "ticker": ticker,
            "buy_price": round(self.portfolio[ticker]["buy_price"], 2),
            "sell_price": round(stock_price, 2),
            "impact_on_portfolio": round(amount - purchase_value, 2),
            "n_shares_available": round(self.portfolio[ticker]["num_shares"], 2),
            "n_shares_sold": round(num_shares_sold, 2),
            "sale_amount": round(amount, 2),
            "buy_date": self.portfolio[ticker]["buy_date"],
            "sell_date": date.strftime("%Y-%m-%d"),
            "curr_portfolio_value": round(curr_portfolio_value, 2),
            "sale_type": "partial",
            "sale_reason": "underperformance"
        })
        self.portfolio[ticker]["num_shares"] -= num_shares_sold
        self.money_to_withdraw += amount

    def save_results(self, filename):
        pd.DataFrame(self.completed_transactions).to_csv(f"completed_sim_results/{filename}.csv", index=False)

    def get_value(self, date):
        portfolio_copy = copy.deepcopy(self.portfolio)
        time_start = time.time()
        for ticker in portfolio_copy:
            try:
                curr_price = yf.Ticker(ticker).history(start=date, end=date + timedelta(days=7))["Close"].iloc[0]
            except:
                curr_price = portfolio_copy[ticker]["buy_price"]
            portfolio_copy[ticker]["curr_price"] = curr_price
            portfolio_copy[ticker]["curr_value"] = portfolio_copy[ticker]["num_shares"] * curr_price
        total_value = self.money_to_withdraw + sum([portfolio_copy[ticker]["curr_value"] for ticker in portfolio_copy])
        time_end = time.time()
        print(f"{date.strftime("%Y-%m-%d")} - Time taken to get value: {round(time_end - time_start, 2)} seconds. Number of tickers: {len(portfolio_copy)}")
        return total_value, portfolio_copy
    
    def rebalance_portfolio(self, date, stocks_to_buy: pd.DataFrame, total_value: float, portfolio_snapshot: dict, strategy = "equal_value"):
        total_stocks_to_own = len(self.portfolio) + len(stocks_to_buy)
        amount_per_stock = total_value / total_stocks_to_own
        
        # Strategy 1: Every time we rebalance, make sure each stock represents the same percentage (dollar amount) of the portfolio
        if strategy == "equal_value":
            portfolio_stocks_to_ignore = []
            completed = False
            i=0
            while not completed:
                start_status = copy.deepcopy(total_stocks_to_own)
                for ticker in set(self.portfolio.keys()) - set(portfolio_stocks_to_ignore):
                    curr_price = portfolio_snapshot[ticker]["curr_price"]
                    curr_value = portfolio_snapshot[ticker]["curr_value"]
                    if curr_value < amount_per_stock:
                        total_value -= curr_value
                        total_stocks_to_own -= 1
                        amount_per_stock = total_value / total_stocks_to_own
                        # print(f"Ignoring stock {ticker} because it's value is less than amount_per_stock: {amount_per_stock}")
                        portfolio_stocks_to_ignore.append(ticker)
                end_status = copy.deepcopy(total_stocks_to_own)
                if start_status == end_status:
                    completed = True
                i+=1
            print(f"Completed in {i} iterations")
            # Now, sell the portions of stocks we need to sell
            for ticker in self.portfolio:
                if ticker not in portfolio_stocks_to_ignore:
                    curr_price = portfolio_snapshot[ticker]["curr_price"]
                    curr_value = portfolio_snapshot[ticker]["curr_value"]
                    amount_to_sell = curr_value - amount_per_stock
                    if amount_to_sell > 0:
                        self.sell_portion(ticker, amount_to_sell, date, curr_price, total_value)
                    else:
                        raise ValueError(f"Amount to sell is negative for stock {ticker}")

            # Now, buy the stocks we need to buy, each with a dollar amount of amount_per_stock
            for _, row in stocks_to_buy.iterrows():
                ticker = row["ticker"]
                self.buy_stock(ticker, row["price"], amount_per_stock, date)

        # Strategy 2: Every time we rebalance, prioritize selling the lowest-performing stocks
        # elif strategy == "priority_sell":
        #     # Order the portfolio by performance, lowest performance first
        #     for ticker in portfolio_snapshot:
        #         portfolio_snapshot[ticker]['performance'] = (portfolio_snapshot[ticker]["curr_price"] - portfolio_snapshot[ticker]["buy_price"]) / portfolio_snapshot[ticker]["buy_price"]
        #     portfolio_snapshot = sorted(portfolio_snapshot.items(), key=lambda x: x[1]["performance"])

        #     for ticker in portfolio_snapshot:
        #         # Calculate the performance of the stock so far
        #         # Give all stocks a 2-week grace period after buy_date
        #         buy_date = pd.to_datetime(portfolio_snapshot[ticker]["buy_date"])
        #         if date - buy_date <= timedelta(days=14):
        #             continue
        #         # Calculate the performance of the stock so far
        #         performance = (portfolio_snapshot[ticker]["curr_price"] - portfolio_snapshot[ticker]["buy_price"]) / portfolio_snapshot[ticker]["buy_price"]
        #         if performance < 0:
        #             self.sell_stock(ticker, portfolio_snapshot[ticker]["curr_price"], date, total_value)
        #             total_stocks_to_own -= 1
        #             amount_per_stock = total_value / total_stocks_to_own
        #             print(f"Sold stock {ticker} because it's performance is negative")
        #             if self.money_to_withdraw > amount_per_stock:
        #                 break

        #     # Now, buy the stocks we need to buy, each with a dollar amount of amount_per_stock
        #     for _, row in stocks_to_buy.iterrows():
        #         ticker = row["ticker"]
        #         self.buy_stock(ticker, row["price"], amount_per_stock, date)
        elif strategy == "priority_sell":
            # Only consider buy actions
            buys_df = stocks_to_buy.copy()
            if "action" in buys_df.columns:
                buys_df = buys_df[buys_df["action"] == "buy"]
            if buys_df.empty:
                return total_value, portfolio_snapshot

            max_positions = MAX_POSITIONS
            target_per = total_value / max_positions if max_positions > 0 else 0
            capacity = max(0, max_positions - len(self.portfolio))
            buys_to_exec = min(len(buys_df), capacity)
            cash_needed = max(0.0, buys_to_exec * target_per - self.money_to_withdraw)

            def build_holdings():
                hs = []
                for t in self.portfolio.keys():
                    cp = portfolio_snapshot[t]["curr_price"]
                    bp = portfolio_snapshot[t]["buy_price"]
                    bd = pd.to_datetime(portfolio_snapshot[t]["buy_date"])
                    days = max(1, (date - bd).days)
                    ratio = (cp / bp) if bp else 1.0
                    # Use Compound Annual Growth Rate (CAGR) as the APY proxy
                    cagr = ((ratio) ** (365.0 / days)) - 1
                    cv = portfolio_snapshot[t]["curr_value"]
                    hs.append({
                        "ticker": t,
                        "curr_price": cp,
                        "buy_price": bp,
                        "days": days,
                        "ratio": ratio,
                        "apy": cagr,
                        "curr_value": cv
                    })
                return hs

            def refresh_state():
                nonlocal total_value, portfolio_snapshot, target_per, buys_to_exec, cash_needed
                # total_value, portfolio_snapshot = self.get_value(date)
                target_per = total_value / max_positions if max_positions > 0 else 0
                capacity = max(0, max_positions - len(self.portfolio))
                buys_to_exec = min(len(buys_df), capacity)
                cash_needed = max(0.0, buys_to_exec * target_per - self.money_to_withdraw)

            def sell_full(h):
                self.sell_stock(h["ticker"], h["curr_price"], date, total_value, sale_reason = "underperformance")

            def sell_partial(h, amount):
                self.sell_portion(h["ticker"], amount, date, h["curr_price"], total_value)

            refresh_state()
            holdings = build_holdings()

            # Determine how many slots must be freed to respect max positions
            slots_to_free = max(0, len(self.portfolio) + len(buys_df) - max_positions)

            # Order helpers
            def losers(hs):
                return [h for h in hs if h["ratio"] < 1.0]

            def sort_by_apy(hs):
                return sorted(hs, key=lambda x: x["apy"])  # lowest APY (worst) first

            # A) Free slots: sell losers first (worst APY), then next lowest APY if still needed
            if slots_to_free > 0:
                ordered = sort_by_apy(losers(holdings)) + sort_by_apy([h for h in holdings if h["ratio"] >= 1.0])
                for h in ordered:
                    if slots_to_free <= 0:
                        break
                    sell_full(h)
                    slots_to_free -= 1
                    refresh_state()
                    holdings = build_holdings()

            # B) Ensure cash for buys
            refresh_state()
            if cash_needed > 0 and buys_to_exec > 0:
                # B1) Sell remaining losers fully (worst APY first)
                holdings = build_holdings()
                for h in sort_by_apy(losers(holdings)):
                    if cash_needed <= 0:
                        break
                    sell_full(h)
                    refresh_state()

                # B2) If still short, trim from next lowest APY positions (may still be positive)
                if cash_needed > 0:
                    holdings = build_holdings()
                    for h in sort_by_apy([x for x in holdings if x["ratio"] >= 1.0]):
                        if cash_needed <= 0:
                            break
                        to_sell = min(h["curr_value"], cash_needed)
                        if to_sell > 0:
                            if to_sell >= h["curr_value"]:
                                sell_full(h)
                            else:
                                sell_partial(h, to_sell)
                            refresh_state()

            # C) Execute buys (up to capacity)
            refresh_state()
            if buys_to_exec > 0:
                for _, row in buys_df.head(buys_to_exec).iterrows():
                    self.buy_stock(row["ticker"], row["price"], target_per, date)

        else:
            raise ValueError(f"Strategy {strategy} not found. Strategy must be either 'equal_value' or 'priority_sell'")
        
        return total_value, portfolio_snapshot

    def plot_portfolio_against_sp500(self):
        sp500 = yf.Ticker("SPY").history(
            start=pd.DataFrame(self.completed_transactions).buy_date.min(), 
            end=datetime.today(),
            interval="1wk"
        )["Close"]
        sp500 = sp500 * (10000/sp500.iloc[0])
        portfolio_value = pd.DataFrame(self.completed_transactions).loc[
            :,['sell_date','curr_portfolio_value']
        ].drop_duplicates().set_index('sell_date')
        portfolio_value.index = pd.to_datetime(portfolio_value.index)
        plt.plot(portfolio_value['curr_portfolio_value'], label="Portfolio")
        plt.plot(sp500, label="SP500")
        plt.legend()
        plt.savefig(f"portfolio_against_sp500_{datetime.today().strftime('%Y-%m-%d')}.png")


def main():
    simulation = pd.read_csv(f"completed_sim_results/{SIM_FILENAME}.csv", index_col=0)
    simulation['buy_date'] = pd.to_datetime(simulation['buy_date'])
    simulation['sell_date'] = pd.to_datetime(simulation['sell_date'])
    portfolio = Portfolio(start_balance=START_BALANCE, simulation_input=simulation)
    # Separate buy and sell actions into individual rows
    # current rows: ticker, buy_price, buy_date, sell_price, sell_date, gain
    # new rows: ticker, action, price, date
    buy_actions = simulation.loc[:, ["ticker", "buy_price", "buy_date"]].copy()
    sell_actions = simulation.loc[:, ["ticker", "sell_price", "sell_date"]].dropna().copy()
    buy_actions.columns = ["ticker", "price", "date"]
    sell_actions.columns = ["ticker", "price", "date"]
    buy_actions["action"] = "buy"
    sell_actions["action"] = "sell"
    simulation = pd.concat([buy_actions, sell_actions])
    # Make sure simulation is ordered by date
    simulation = simulation.sort_values(by="date")
    for date, df in simulation.groupby("date"):
        total_value, portfolio_snapshot = portfolio.get_value(date)
        # First, process all sales
        sales = df[df["action"] == "sell"]
        for _, row in sales.iterrows():
            portfolio.sell_stock(
                row["ticker"], row["price"], row["date"], total_value, sale_reason = "unmet_conditions"
            )
        # Then, process all buys
        buys = df[df["action"] == "buy"]
        # # For this first strategy, simply put the same proportion of money_to_withdraw in each stock
        # if buys.shape[0] > 0:
        #     amount_per_stock = portfolio.money_to_withdraw / buys.shape[0]
        #     for _, row in buys.iterrows():
        #         portfolio.buy_stock(row["ticker"], row["price"], amount_per_stock, row["date"])
        # # For this second strategy, just buy $1000 of each stock
        # if buys.shape[0] > 0:
        #     amount_per_stock = 1000
        #     for _, row in buys.iterrows():
        #         portfolio.buy_stock(row["ticker"], row["price"], amount_per_stock, row["date"])
        # A third, more practical strategy, is to rebalance the portfolio to keep the same percentage of each stock
        if buys.shape[0] > 0:
            curr_portfolio_value, portfolio_snapshot = portfolio.rebalance_portfolio(date, df, total_value, portfolio_snapshot, strategy = "priority_sell")
        # print(round(portfolio.money_to_withdraw, 2))

    portfolio.plot_portfolio_against_sp500()
    portfolio.save_results(OUTPUT_FILENAME)
    print(round(portfolio.get_value(datetime.today())[0], 2))
    pass


if __name__ == "__main__":
    main()