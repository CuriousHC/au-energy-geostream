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

def to_pd(data, file_type='csv'):
    """
    Convert raw data (file path or URL) to a pandas DataFrame.
    Supports 'csv' and 'excel' file types.
    """
    if file_type == 'csv':
        return pd.read_csv(data)
    elif file_type == 'excel':
        all_sheets = pd.read_excel(data, sheet_name = None, header = 6)
        # Remove the 'Content' sheet if it exists
        all_sheets.pop('Contents', None)
        return all_sheets
    else:
        raise ValueError("Unsupported file type. Use 'csv' or 'excel'.")


def clean_abs_population(abs_sheets):
    """
    Apply cleaning to ABS dataset sheets.
    Example:
    - Standardize column names
    - Handle missing values
    """
    cleaned_sheets = {}
    for name, df in abs_sheets.items():
        
        df_cleaned = df.copy()

        # Changed the default value "-" to pd.NA
        df_cleaned.replace("-", pd.NA, inplace=True)

        # Standardize types 
        for col in df.columns:
            if "(no.)" in col or "(years)" in col:
                df[col] = pd.to_numeric(df[col], errors='coerce').astype('Int64')
            else:
                df[col] = pd.to_numeric(df[col], errors='coerce').astype(float)

    return cleaned_sheets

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

# Example usage:
abs = to_pd('../data/raw/abs/abs_data.xlsx', file_type='excel')
print(abs.keys())  # List sheet names
