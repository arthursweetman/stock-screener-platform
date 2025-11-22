import time
import requests
import pandas as pd
import json
import numpy as np
import tqdm
import os

with open("conf/DEV/my_secrets.cfg", "r") as f:
    secrets = json.load(f)
    ALPHA_VANTAGE_PREMIUM_API_KEY = secrets["ALPHA_VANTAGE_PREMIUM_API_KEY"]


class DataFetcher():
    def __init__(self, exchange: str):
        self.exchange = exchange
        self.tickers = self._get_tickers()


    def _get_tickers(self):
        """Return the tickers to update."""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.75 Safari/537.36',
            'Accept': 'application/json'
        }
        ticker_url = f"https://api.nasdaq.com/api/screener/stocks?exchange={self.exchange}&download=true"
        response = requests.get(ticker_url, headers=headers)
        data = response.json()
        rows = data['data']['rows']
        tickers = [row['symbol'] for row in rows]
        return tickers


    def get_all_exchange_data(self, function):
        """
        Get all the sales data for all the tickers in the exchange
        Save the data to a csv file in the alphavantage_output/INCOME_STATEMENT/{exchange} directory
        If the data is empty, save the ticker to the empty_tickers.txt file
        If the data is not empty, save the data to the csv file

        Parameters:
            function: function to call for alphavantage api (EARNINGS, INCOME_STATEMENT, BALANCE_SHEET)

        Returns:
            None
        """
        for ticker in tqdm.tqdm(self.tickers):
            self.get_ticker_data(ticker, function)


    def write_to_txt_file(self, file_name, ticker, error_message=None):
        if not os.path.exists(file_name):
            with open(file_name, "w") as f:
                f.write(f"{ticker}\n")
        else:
            with open(file_name, "a") as f:
                f.write(f"{ticker}\n")


    def get_ticker_data(self, ticker, function):
        self.out_dir = f"lib/resources/alphavantage_output/{function}/{self.exchange}"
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
                    self.get_ticker_data(ticker, function)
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
            self.get_ticker_data(ticker, function)


if __name__=="__main__":
    exchange = "nyse"
    fns = ["EARNINGS", "INCOME_STATEMENT", "BALANCE_SHEET"]
    datafetch = DataFetcher(exchange)
    for fn in fns:
        print(f"Getting {fn} data for {exchange}")
        datafetch.get_all_exchange_data(fn)