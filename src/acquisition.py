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

import pandas as pd

def fetch_nger():
    # TODO: implement CSV download or API request
    return pd.DataFrame()

def fetch_renewables():
    # TODO: implement
    return pd.DataFrame()

def fetch_abs(dataset="population"):
    # TODO: implement; allow choice of ABS dataset
    return pd.DataFrame()

def fetch_all():
    return {
        "nger": fetch_nger(),
        "renewables": fetch_renewables(),
        "abs": fetch_abs()
    }
