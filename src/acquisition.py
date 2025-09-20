"""
acquisition.py
================
Handles **Data Acquisition** only.

Original Assignment Statement:
--------------------------------
"Retrieve the following datasets:
• electricity sector emissions and generation data (2014–2024) from NGER
• proposed/planned renewable power stations from CER
• ABS Data by Regions (‘population and people’ OR ‘economy and industry’)"
[COMP5339_2025s2_Assignment1.pdf]

Functions:
----------
- fetch_nger(): download NGER emissions & generation dataset
- fetch_renewables(): download CER renewable registry
- fetch_abs(): download ABS Data by Regions (one chosen dataset)
- fetch_all(): wrapper to return all raw dataframes
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import os

def fetch_nger():
    # TODO: implement CSV download or API request
    return pd.DataFrame()

def fetch_renewables():
    # TODO: implement
    return pd.DataFrame()

def fetch_abs(dataset="population and people"):
    """
    Downloads an ABS Data by Regions Excel dataset to the local data directory.

    This function scrapes the ABS Data by Regions methodology webpage to find the download link for the specified dataset
    (e.g., "population and people" or "economy and industry") by searching for the dataset name in the aria-label attribute
    of anchor tags. It then downloads the corresponding .xlsx file and saves it to '../data/raw/abs/abs_data.xlsx'.

    Parameters
    ----------
    dataset : str, optional
        The dataset name to search for in the aria-label attribute (default is "population and people").

    Returns
    -------
    bool
        True if the file was downloaded and saved successfully, False if the dataset was not found.
    """
    webpage_source = requests.get("https://www.abs.gov.au/methodologies/data-region-methodology/2011-24#data-downloads").text
    content = BeautifulSoup(webpage_source, 'html5lib')

    # Get the URL for the chosen dataset
    for link in content.find_all('a', href=True):
        aria_label = link.get('aria-label', '')
        if (dataset.lower() in aria_label.lower()) and (link['href'].endswith('.xlsx')):
            data_url = link['href']
            if data_url.startswith('/'):
                data_url = "https://www.abs.gov.au" + data_url
            download_response = requests.get(data_url)
            
            # Download the file to disk in ../data/raw/abs/
            data_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'raw', 'abs')
            os.makedirs(data_dir, exist_ok=True)
            local_filename = os.path.join(data_dir, "abs_data.xlsx")
            with open(local_filename, "wb") as f:
                f.write(download_response.content)
            print("Downloaded ABS dataset and saved to:", local_filename)
            return True

    # None found
    print("Dataset not found, please check the name.")
    return False

def fetch_all():
    return {
        "nger": fetch_nger(),
        "renewables": fetch_renewables(),
        "abs": fetch_abs()
    }

fetch_abs()
