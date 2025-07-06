import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import datetime
import yfinance as yf
import os
import firebase_admin
from firebase_admin import credentials, firestore
from main import StockAnalyzer
import datetime
import tqdm
import json
import shutil

curr_date = datetime.datetime.strptime("2023-07-01", "%Y-%m-%d")

# Initialize Firebase Admin SDK with service account key
# This is the recommended approach for local development
service_account_path = "stonks-420620-27afe36c93eb.json"

# Force clean initialization by deleting any existing apps
try:
    # Delete the default app if it exists
    firebase_admin.delete_app(firebase_admin.get_app())
except ValueError:
    # No app exists, which is fine
    pass

try:
    # Use the service account key file with explicit project ID
    cred = credentials.Certificate(service_account_path)
    firebase_admin.initialize_app(cred, {
        'projectId': 'stonks-420620'
    })
    print("Firebase Admin SDK initialized successfully with service account key")
except FileNotFoundError:
    print(f"Service account key file not found: {service_account_path}")
    print("Please ensure the service account key file is in the correct location")
    exit(1)
except Exception as e:
    print(f"Error initializing Firebase Admin SDK: {e}")
    exit(1)

def initialize_firebase():
    try:
        db = firestore.client()
        print("Firestore client created successfully")

        # Test the connection by accessing a collection
        products_ref = db.collection('active-picks')
        docs = products_ref.stream()

        print("Connected to Firestore successfully!")
        print("Documents in 'active-picks' collection:")
        
        doc_count = 0
        for doc in docs:
            print(f"{doc.id} => {doc.to_dict()}")
            doc_count += 1
        
        if doc_count == 0:
            print("No documents found in 'active-picks' collection")
        return db
            
    except Exception as e:
        print(f"Error connecting to Firestore: {e}")


def clear_collection(db, collection_name, batch_size=500):
    """
    Clear all documents in a Firestore collection using batch operations.
    
    Args:
        db: Firestore client
        collection_name: Name of the collection to clear
        batch_size: Number of documents to delete in each batch (max 500)
    
    Returns:
        int: Number of documents deleted
    """
    collection_ref = db.collection(collection_name)
    deleted_count = 0
    
    # Get all documents in the collection
    docs = collection_ref.stream()
    
    # Process in batches
    batch = db.batch()
    batch_count = 0
    
    for doc in docs:
        batch.delete(doc.reference)
        batch_count += 1
        deleted_count += 1
        
        # Commit batch when it reaches the limit
        if batch_count >= batch_size:
            batch.commit()
            print(f"Deleted batch of {batch_count} documents from {collection_name}")
            batch = db.batch()
            batch_count = 0
    
    # Commit any remaining documents
    if batch_count > 0:
        batch.commit()
        print(f"Deleted final batch of {batch_count} documents from {collection_name}")
    
    print(f"Total deleted: {deleted_count} documents from {collection_name}")
    return deleted_count


def update_firebase(db, curr_data, curr_date):
    # Compare the current conditions_df with the one in firebase
    # If the conditions_df is different, update the firebase and record any new tickers that are added
    # If there are any tickers that are removed, record them
    # If the conditions_df is the same, do nothing
    active_picks = db.collection('active-picks')
    docs = active_picks.stream()
    old_data = {}
    for doc in docs:
        old_data[doc.id] = doc.to_dict()
    
    # Find all tickers that are in the new data but not in the old data
    new_tickers = set(curr_data.keys()) - set(old_data.keys())
    output = []
    sales_output = []
    out_dir = f"analysis_output/new_tickers_{curr_date.strftime('%Y-%m-%d')}"
    out_subdir = f"{out_dir}/data"
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(out_subdir, exist_ok=True)

    # Find the price of all the tickers on this date using yfinance (for DEV purposes only)
    for ticker in new_tickers:
        try:
            ticker_data = yf.Ticker(ticker)
            # Obtain the price of the ticker on the current date and only the current date
            price = ticker_data.history(period='1d',
                                        start=curr_date,
                                        end=curr_date+datetime.timedelta(days=7)
                                        )['Close'].iloc[0]
            # Obtain price of this ticker today
            today_price = ticker_data.history(period='1d',
                                              start=datetime.datetime.today()-datetime.timedelta(days=7),
                                              end=datetime.datetime.today()
                                              )['Close'].iloc[-1]

            # Save the data
            sales_support = ((curr_data[ticker]['sales_data']['4q_sales_growth'][-1] >= 0.25) or
                             (pd.Series(curr_data[ticker]['sales_data']['4q_sales_growth']).diff().iloc[-3:]>0).all())
            output.append({
                'ticker': ticker,
                'buy_price': price,
                'curr_price': today_price,
                'sales_support': sales_support,
                'prev_q_sales_growth': round(curr_data[ticker]['sales_data']['4q_sales_growth'][-1], 2),
                'buy_date': curr_date
            })
            sales_output.append({
                'ticker': ticker,
                'sales_data': curr_data[ticker]['sales_data']
            })
            # Create a new directory for the ticker in the analysis_output directory
            # Copy the eps, sales, and analysis data to the new directory
            shutil.copy(f"alphavantage_output/EARNINGS/nasdaq/{ticker}.csv", f"{out_subdir}/{ticker}_eps.csv")
            shutil.copy(f"alphavantage_output/INCOME_STATEMENT/nasdaq/{ticker}.csv", f"{out_subdir}/{ticker}_sales.csv")
            shutil.copy(f"other_data/analysis/{ticker}_analysis.csv", f"{out_subdir}/{ticker}_analysis.csv")

        except Exception as e:
            print(f"Error getting price data for {ticker}: {e}")

    # Save the output to CSV
    if output:
        pd.DataFrame(output).to_csv(f"{out_dir}/new_tickers.csv", index=False)
    if sales_output:
        with open(f"{out_dir}/sales_output.json", "w") as f:
            json.dump(sales_output, f, indent=4)

    # Clear the collection using the utility function
    clear_collection(db, 'active-picks')

    # Add the new tickers to the firebase
    for ticker in curr_data.keys():
        db.collection('active-picks').document(ticker).set(curr_data[ticker])
    
    # Record any new tickers that are added
    for ticker in new_tickers:
        db.collection('new-tickers').add({'ticker': ticker, 'date_added': curr_date})

    return output


def run(curr_date):
    curr_data = {}
    eps_dir = "alphavantage_output/EARNINGS/nasdaq"
    sales_dir = "alphavantage_output/INCOME_STATEMENT/nasdaq"
    out_dir = "analysis_output"
    tickers = [t.split(".")[0] for t in os.listdir(eps_dir) if t.split(".")[-1] == "csv"]

    for ticker in tqdm.tqdm(tickers):
        eps = pd.read_csv(f"{eps_dir}/{ticker}.csv")
        sales = pd.read_csv(f"{sales_dir}/{ticker}.csv")

        if eps.empty or sales.empty:
            # print(f"{ticker} eps data is empty")
            continue
        else:
            # If in DEV, delete all eps data and sales data AFTER curr_date
            eps = eps.loc[pd.to_datetime(eps.reportedDate) <= curr_date]
            sales = sales.loc[pd.to_datetime(sales.fiscalDateEnding) <= curr_date]
            if eps.empty or sales.empty:
                # print(f"{ticker} eps data is empty")
                continue


        process = StockAnalyzer(ticker, eps, sales)
        if (process.conditions_df.sum() >= 4) & process.conditions_df['2q_eps_growth']:
            # process.conditions_df.to_csv(f"{out_dir}/{ticker}_output.csv")
            # update the current data dict with ticker and eps information+sales information
            curr_data[ticker] = process.conditions_df.to_dict()
            curr_data[ticker]['sales_data'] = process.sales_metrics

    return curr_data



if __name__ == "__main__":
    # Simulate a run through time, iterating one month at a time
    #     1. Get all eps data for the current month
    #     2. Run the main function
    #     3. Update the firebase with the results
    #     4. Wait for one month
    #     5. Repeat
    db = initialize_firebase()

    while curr_date < datetime.datetime.now():
        print(curr_date.strftime("%Y-%m-%d"))
        curr_data = run(curr_date)

        # After the run is complete for this current date, compare the current data with the previous
        # existing data recorded in Firebase
        update_firebase(db, curr_data, curr_date)

        curr_date += datetime.timedelta(days=30)
