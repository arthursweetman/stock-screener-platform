"""
This script will be upsed to update the historical data retreived from the
premium Alphavatange API with current data, fetched for free using yFinance

This class sghould be called from the main script (run.py) and updated each time
the main program runs

If there is ever a period of time where the main program is not running,
this script should also have the ability to be ran as a standalone script

For fetching all-time historical data from Alphavantage, use the DataFetcher script
"""

import yfinance as yf
import pandas as pd
import numpy as np
import os
import json


class DataUpdater():
    def __init__(self):
        pass

    def update_data(self):
        pass


if __name__=="__main__":
    dataupdater = DataUpdater()
    dataupdater.update_data()