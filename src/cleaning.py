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
import re
import os
import glob
import json
import pandas as pd
import numpy as np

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

def combine_nger_csvs():
    """
    Combine all NGER CSV files in a folder into a single DataFrame.
    Adds a 'year' column extracted from the file names.

    Parameters:
    -----------
    folder_path : str
        Path to the folder containing NGER CSV files.

    Returns:
    --------
    pd.DataFrame
        Combined DataFrame with a 'year' column.
    """

    with open("data/raw/nger/nger_api_id.json") as f:
        id_map = json.load(f)
    id_to_year = {item["id"]: (item["start_year"], item["end_year"]) for item in id_map}

    files = [
    "data/raw/nger/nger_emissions_generation_2015_ID0075.csv",
    "data/raw/nger/nger_emissions_generation_2016_ID0076.csv",
    "data/raw/nger/nger_emissions_generation_2017_ID0077.csv",
    "data/raw/nger/nger_emissions_generation_2018_ID0078.csv",
    "data/raw/nger/nger_emissions_generation_2019_ID0079.csv",
    "data/raw/nger/nger_emissions_generation_2020_ID0080.csv",
    "data/raw/nger/nger_emissions_generation_2021_ID0081.csv",
    "data/raw/nger/nger_emissions_generation_2022_ID0082.csv",
    "data/raw/nger/nger_emissions_generation_2023_ID0083.csv",
    "data/raw/nger/nger_emissions_generation_2024_ID0243.csv"
    ]

    col_mapping = {
        # Reporting entity
        "Controlling corporation": "Reporting entity",
        "Reporting Entity": "Reporting entity",
        "reporting entity": "Reporting entity",
        
        # Facility name
        "Facility name": "Facility Name",
        "facility name": "Facility Name",

        # Type
        "type": "Type",

        # State
        "state": "State",
        
        # Energy production
        "Electricity production GJ": "Electricity Production GJ",
        "Electricity Production GJ": "Electricity Production GJ",
        "Electricity Production Mwh": "Electricity Production MWh",
        "Electricity production MWh": "Electricity Production MWh",
        "electricity production MWh": "Electricity Production MWh",
        
        # Emissions
        "Total Scope 1 Emissions t CO2 e": "Total scope 1 emissions t CO2e",
        "Scope 1 t CO2 e": "Total scope 1 emissions t CO2e",
        "Total scope 1 emissions t CO2 e": "Total scope 1 emissions t CO2e",
        "Total Scope 2 Emissions t CO2 e": "Total scope 2 emissions t CO2e",
        "Total Scope 2 Emissions t CO2 e 2": "Total scope 2 emissions t CO2e",
        "Total scope 2 emissions t CO2 e": "Total scope 2 emissions t CO2e",
        "Total emissions t CO2 e": "Total emissions t CO2e",
        "Scope 2 t CO2 e": "Total scope 2 emissions t CO2e",
        "Total Emissions t CO2 e": "Total emissions t CO2e",
        "total emissions t CO2 e": "Total emissions t CO2e",
        
        # Emission intensity
        "Emission Intensity t Mwh": "Emission intensity t CO2e MWh",
        "Emission intensity t CO2 e MWh": "Emission intensity t CO2e MWh",
        "Emission Intensity t CO2 e MWh": "Emission intensity t CO2e MWh",
        "Emission intensity": "Emission intensity t CO2e MWh",
        # Grid Connected
        "Grid connected": "Grid Connected",
        "Grid Connected2": "Grid Connected",
        
        # Grid
        "grid": "Grid",
        
        # Primary Fuel
        "Primary fuel": "Primary Fuel",
        "primary fuel": "Primary Fuel",
        
        # Important Notes
        "Important notes": "Important Notes",
        "important notes": "Important Notes"
    }
    
    final_columns = [
        "Reporting entity",
        "Facility Name",
        "Type",
        "State",
        "Electricity Production GJ",
        "Electricity Production MWh",
        "Total scope 1 emissions t CO2e",
        "Total scope 2 emissions t CO2e",
        "Total emissions t CO2e",
        "Emission intensity t CO2e MWh",
        "Grid Connected",
        "Grid",
        "Primary Fuel",
        "Important Notes"
    ]
    
    combined_df = pd.DataFrame()

    for f in files:
        fname = os.path.basename(f)
        file_id = fname.split("_")[-1].replace(".csv", "")
        df = to_pd(f, file_type="csv")
        if not isinstance(df, pd.DataFrame):
            raise ValueError(f"{f} did not return a DataFrame, got {type(df)}")

        # Rename inconsistent columns
        df = df.rename(columns=col_mapping)
        for col in final_columns:
            if col not in df.columns:
                df[col] = None
                print(f"Warning: Column '{col}' not found in {f}, filling with None.")
        df = df[final_columns]
        
        # Add reporting year from JSON mapping
        if file_id in id_to_year:
            df["ReportingYearStart"] = id_to_year[file_id][0]
            df["ReportingYearEnd"] = id_to_year[file_id][1]
        else:
            df["ReportingYearStart"] = None
            df["ReportingYearEnd"] = None
            print(f"Warning: File ID {file_id} not found in id_to_year mapping.")

        # Drop columns that are entirely NaN before concatenation
        df = df.dropna(how='all', axis=1)

        # Append to the combined DataFrame
        combined_df = pd.concat([combined_df, df], ignore_index=True)

        combined_df.to_csv("data/cleaned/nger_emissions_generation_all.csv", index=False)
        print("Combined NGER data saved to 'data/cleaned/nger_emissions_generation_all.csv'")


    return combined_df

def clean_nger():
    """
    Clean and standardize the combined NGER dataset:
    - unify dtypes
    - normalize categorical values
    - handle missing values
    - add validation checks (GJ vs MWh, Scope totals)
    """
    # Combine NGER data
    df = combine_nger_csvs()

    # Drop redundant rows 
    # Drop Type is - or C (corporate totals)
    df = df[df["Type"].isin(["F", "FA"])]

    # Drop grand total rows
    df = df[~df["Reporting entity"].isin(["Grand Total", "Grid connected Total"])]

    # Unify dtypes
    numeric_cols = [
        "Electricity Production GJ",
        "Electricity Production MWh",
        "Total scope 1 emissions t CO2e",
        "Total scope 2 emissions t CO2e",
        "Total emissions t CO2e",
        "Emission intensity t CO2e MWh",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    # Handle categorical values
    replace_missing = ["Type", "State", "Grid Connected", "Grid", "Primary Fuel", "Important Notes"]
    for col in replace_missing:
        if col in df.columns:
            df[col] = df[col].replace("-", np.nan)

    # Standardize Grid Connected → On/Off/Unknown
    if "Grid Connected" in df.columns:
        df["Grid Connected"] = df["Grid Connected"].map(
            {"On": "On", "Off": "Off"}
        ).fillna("Unknown").astype("category")

    df.to_csv("data/cleaned/nger_emissions_generation_cleaned.csv", index=False)
    print("Combined NGER data saved to 'data/cleaned/nger_emissions_generation_cleaned.csv'")

    return df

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

# # Example usage - abs:
# abs = to_pd('../data/raw/abs/abs_data.xlsx', file_type='excel')
cleaned_abs = clean_abs_population(abs['Table 1'])
# print(cleaned_abs.head(3))

# NGER - Example usage:
# combined_nger = clean_nger()
# summary = pd.DataFrame({
#     "dtype": combined_nger.dtypes,
#     "unique_count": combined_nger.nunique(),
#     "sample_values": combined_nger.apply(lambda x: x.dropna().unique()[:5])
# })
# print(summary)
# print(combined_nger.head())

# for col in combined_nger.columns:
#     print(f"\n--- {col} ---")
#     print("dtype:", combined_nger[col].dtype)
#     print("unique values:", combined_nger[col].nunique())
#     print(combined_nger[col].value_counts().head(10))  # show top 10