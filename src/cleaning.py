"""
cleaning.py
=============
Handles **Data Cleaning + Integration**.

Original Assignment Statement:
--------------------------------
"Combine the retrieved data into a single, consolidated database. 
Tasks may include handling missing values, converting data types, and filtering out 
irrelevant or inconsistent data."
[COMP5339_2025s2_Assignment1.pdf]

Functions:
----------
- clean_datasets(): apply dataset-specific fixes (types, missing values, renaming)
- integrate(): merge NGER + Renewable + ABS data into a unified structure
"""

import pandas as pd

def clean_datasets(raw: dict):
    """
    Apply cleaning to each dataset (missing values, type conversion, column renaming).
    """
    cleaned = {}
    for name, df in raw.items():
        # TODO: implement cleaning rules per dataset
        cleaned[name] = df
    return cleaned

def integrate(cleaned: dict):
    """
    Merge datasets into consolidated dataframe(s).
    Example:
    - Join NGER emissions with ABS regions
    - Add renewable stations metadata
    """
    # TODO: implement integration logic
    return pd.DataFrame()
