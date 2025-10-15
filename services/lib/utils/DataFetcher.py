import time
import requests
import pandas as pd
from my_secrets import ALPHA_VANTAGE_PREMIUM_API_KEY
import numpy as np
import tqdm
import os


class DataFetcher():
    def __init__(self, nasdaq=None, nyse=None):
        # self.nasdaq = nasdaq
        # self.nyse = nyse
        # self.out_dir = "alphavantage_output/eps/nasdaq"
        # self.get_all_exchange_eps_data(nasdaq)
        # self.get_all_exchange_eps_data(nyse)
        pass

    def get_all_exchange_eps_data(self, exchange, exchange_name="UNK"):
        """
        Get all the eps data for all the tickers in the exchange
        Save the data to a csv file in the alphavantage_output/EARNINGS/{exchange} directory
        If the data is empty, save the ticker to the empty_tickers.txt file
        If the data is not empty, save the data to the csv file

        Parameters:
            exchange: list of tickers
            exchange_name: name of the exchange

        Returns:
            None
        """
        for ticker in tqdm.tqdm(exchange):
            self.get_alphavantage_data(ticker, "EARNINGS", exchange_name)

    def get_all_exchange_data(self, exchange, function, exchange_name="UNK"):
        """
        Get all the sales data for all the tickers in the exchange
        Save the data to a csv file in the alphavantage_output/INCOME_STATEMENT/{exchange} directory
        If the data is empty, save the ticker to the empty_tickers.txt file
        If the data is not empty, save the data to the csv file

        Parameters:
            exchange: list of tickers
            function: function to call for alphavantage api (EARNINGS, INCOME_STATEMENT, BALANCE_SHEET)
            exchange_name: name of the exchange

        Returns:
            None
        """
        for ticker in tqdm.tqdm(exchange):
            self.get_alphavantage_data(ticker, function, exchange_name)


    def write_to_txt_file(self, file_name, ticker, error_message=None):
        if not os.path.exists(file_name):
            with open(file_name, "w") as f:
                f.write(f"{ticker}\n")
        else:
            with open(file_name, "a") as f:
                f.write(f"{ticker}\n")

    def get_alphavantage_data(self, ticker, function, exchange_name="UNK"):
        self.out_dir = f"alphavantage_output/{function}/{exchange_name}"
        if not os.path.exists(self.out_dir):
            os.makedirs(self.out_dir)
        try:
            url = f'https://www.alphavantage.co/query?function={function}&symbol={ticker}&apikey={ALPHA_VANTAGE_PREMIUM_API_KEY}'
            r = requests.get(url)
            data = r.json()
            if "Error Message" in data.keys():
                if "Invalid API call" in data['Error Message']: # This is the error message when the ticker is not found
                    self.write_to_txt_file(f"{self.out_dir}/empty_tickers.txt", ticker)
                    self.write_to_txt_file(f"{self.out_dir}/empty_tickers_details.txt", f"{ticker} - {data['Error Message']}")
                else:
                    print(data['Error Message'])
                    time.sleep(5)
                    self.get_alphavantage_data(ticker, function, exchange_name)
            else:
                if len(data) > 0:
                    if function=="EARNINGS":
                        eps = pd.DataFrame(data['quarterlyEarnings'])
                        eps.to_csv(f"{self.out_dir}/{ticker}.csv")
                        return eps
                    elif function=="INCOME_STATEMENT" or function=="BALANCE_SHEET":
                        result = pd.DataFrame(data['quarterlyReports'])
                        result.to_csv(f"{self.out_dir}/{ticker}.csv")
                        return result
                    else:
                        return data
                else:
                    self.write_to_txt_file(f"{self.out_dir}/empty_tickers.txt", ticker)
        except Exception as e:
            print(f"ERROR: {e}")
            time.sleep(5)
            self.get_alphavantage_data(ticker, function, exchange_name)


if __name__=="__main__":
    # ticker="GTLB"
    # DataFetcher().get_alphavantage_data(ticker, function="INCOME_STATEMENT").to_csv(f"{ticker}_sales.csv")
    nasdaq = pd.read_csv("tickers/nasdaq-listed-symbols.csv")
    # # Filter out ETFs and 5-length symbols
    nasdaq = nasdaq.loc[(nasdaq['ETF']=="N") & (nasdaq['Symbol'].str.len()<=4), 'Symbol']
    # # nasdaq = nasdaq.iloc[np.where(nasdaq=="SKK")[0][0]:]
    datafetch = DataFetcher()
    datafetch.get_all_exchange_data(nasdaq, function="BALANCE_SHEET", exchange_name="nasdaq")