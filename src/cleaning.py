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

def to_pd(data, file_type='csv', sheets=None):
    """
    Convert raw data (file path or URL) to a pandas DataFrame.
    Supports 'csv' and 'excel' file types.
    """
    if file_type == 'csv':
        return pd.read_csv(data)
    elif file_type == 'excel':
        all_sheets = pd.read_excel(data, sheet_name=sheets, header=6)
        return all_sheets
    else:
        raise ValueError("Unsupported file type. Use 'csv' or 'excel'.")


def clean_abs_population(abs_sheet):
    """
    Apply cleaning to ABS dataset Table 1.

    Includes:
    - Filter to only States and Territories
    - Rename columns for clarity
    - Standardize state names to abbreviations
    - Convert data types appropriately
    - Handle missing values
    - Save cleaned data to CSV
    - Return cleaned DataFrame
    """
    abs_cleaned = abs_sheet.copy()

    # Only retain relevant rows - States and Territories
    code_to_keep = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
    abs_cleaned = abs_cleaned[abs_cleaned['Code'].isin(code_to_keep)]

    # Change "Label" column to "States"
    abs_cleaned.rename(columns={"Label": "States"}, inplace=True)

    # Change naming convention to abbreviation
    abbr = {
        "New South Wales": "NSW",
        "Victoria": "VIC",
        "Queensland": "QLD",
        "South Australia": "SA",
        "Western Australia": "WA",
        "Tasmania": "TAS",
        "Northern Territory": "NT",
        "Australian Capital Territory": "ACT",
        "Other Territories": "Other"
    }
    abs_cleaned['States'] = abs_cleaned['States'].replace(abbr)

    # Changed the default value "-" to pd.NA
    abs_cleaned.replace("-", pd.NA, inplace=True)

    # Standardize types 
    for col in abs_cleaned.columns:
        if col == "States" or col == "Code":
            continue
        elif col == "Year" or "(no.)" in col:
            abs_cleaned[col] = pd.to_numeric(abs_cleaned[col], errors='coerce').astype('Int64')
        else:
            abs_cleaned[col] = pd.to_numeric(abs_cleaned[col], errors='coerce').astype(float)
    
    # Standardize column names
    abs_cleaned.columns = [col.lower().replace(" - ", "_").replace(" ", "_").replace("(", "").\
                           replace(")", "").replace(".", "").replace(",", "").replace("/", "_per_").\
                            replace("%", "percent").replace("_no", "_count") for col in abs_cleaned.columns]

    # Save cleaned ABS data to CSV
    abs_cleaned.to_csv('../data/cleaned/abs/abs_population_cleaned.csv', index=False)
    print("Cleaned ABS Population data saved to '../data/cleaned/abs/abs_population_cleaned.csv'")

    return abs_cleaned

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

# Example usage - abs:
abs = to_pd('../data/raw/abs/abs_data.xlsx', file_type='excel')
cleaned_abs = clean_abs_population(abs['Table 1'])
print(cleaned_abs.head(3))